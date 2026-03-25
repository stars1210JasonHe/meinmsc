"""Batch embed ALL MIDI files in data/midi_local/ using CLaMP 3.

Picks up from existing checkpoint, processes remaining files, saves incrementally.
Run from project root: uv run python scripts/batch_embed.py
"""
import sys, os, torch, time, json, numpy as np

# Setup paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLAMP3_DIR = os.path.join(PROJECT_ROOT, "clamp3")
MIDI_DIR = os.path.join(PROJECT_ROOT, "data", "midi_local")
EMBED_DIR = os.path.join(PROJECT_ROOT, "data", "embeddings")
VECTORS_FILE = os.path.join(EMBED_DIR, "all_vectors.npy")
IDS_FILE = os.path.join(EMBED_DIR, "all_ids.json")
ERRORS_FILE = os.path.join(EMBED_DIR, "error_ids.json")

sys.path.insert(0, os.path.join(CLAMP3_DIR, "code"))
os.chdir(CLAMP3_DIR)

from config import *
from utils import CLaMP3Model, M3Patchilizer
from transformers import BertConfig
import mido

CHECKPOINT_EVERY = 2000


def build_model():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device} ({torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'})")

    audio_cfg = BertConfig(
        vocab_size=1, hidden_size=AUDIO_HIDDEN_SIZE, num_hidden_layers=AUDIO_NUM_LAYERS,
        num_attention_heads=AUDIO_HIDDEN_SIZE // 64, intermediate_size=AUDIO_HIDDEN_SIZE * 4,
        max_position_embeddings=MAX_AUDIO_LENGTH,
    )
    sym_cfg = BertConfig(
        vocab_size=1, hidden_size=M3_HIDDEN_SIZE, num_hidden_layers=PATCH_NUM_LAYERS,
        num_attention_heads=M3_HIDDEN_SIZE // 64, intermediate_size=M3_HIDDEN_SIZE * 4,
        max_position_embeddings=PATCH_LENGTH,
    )
    model = CLaMP3Model(
        audio_config=audio_cfg, symbolic_config=sym_cfg,
        text_model_name=TEXT_MODEL_NAME, hidden_size=CLAMP3_HIDDEN_SIZE, load_m3=CLAMP3_LOAD_M3,
    )
    ckpt = torch.load(CLAMP3_WEIGHTS_PATH, map_location="cpu", weights_only=True)
    model.load_state_dict(ckpt["model"])
    model = model.to(device).eval()
    print("Model loaded")
    return model, M3Patchilizer(), device


def midi_to_mtf(path):
    mid = mido.MidiFile(path)
    msgs = ["ticks_per_beat " + str(mid.ticks_per_beat)]
    for msg in mid.merged_track:
        if msg.is_meta and msg.type in [
            "text", "copyright", "track_name", "instrument_name",
            "lyrics", "marker", "cue_marker", "device_name",
        ]:
            continue
        s = ""
        for k, v in msg.dict().items():
            s += " " + str(v)
        msgs.append(s.strip().encode("unicode_escape").decode("utf-8"))
    return "\n".join(msgs)


def encode_midi(path, model, patchilizer, device):
    mtf = midi_to_mtf(path)
    patches = patchilizer.encode(mtf, add_special_patches=True)
    inp = torch.tensor(patches)
    segs = []
    for i in range(0, len(inp), PATCH_LENGTH):
        segs.append(inp[i : i + PATCH_LENGTH])
    segs[-1] = inp[-PATCH_LENGTH:]

    hs = []
    for seg in segs:
        masks = torch.ones(seg.size(0))
        pad = PATCH_LENGTH - seg.size(0)
        if pad > 0:
            seg = torch.cat((seg, torch.ones((pad, PATCH_SIZE)).long() * patchilizer.pad_token_id), 0)
            masks = torch.cat((masks, torch.zeros(pad)), 0)
        with torch.no_grad():
            feat = model.get_symbolic_features(
                seg.unsqueeze(0).to(device), masks.unsqueeze(0).to(device), get_global=True
            )
        hs.append(feat)

    full = len(inp) // PATCH_LENGTH
    rem = len(inp) % PATCH_LENGTH
    w = torch.tensor([PATCH_LENGTH] * full + ([rem] if rem else []), device=device).view(-1, 1).float()
    all_f = torch.cat(hs, 0)
    emb = (all_f * w).sum(0) / w.sum()
    return emb.cpu().numpy()


def save_checkpoint(all_ids, all_embs, error_ids):
    os.makedirs(EMBED_DIR, exist_ok=True)
    np.save(VECTORS_FILE, np.array(all_embs))
    with open(IDS_FILE, "w") as f:
        json.dump(all_ids, f)
    with open(ERRORS_FILE, "w") as f:
        json.dump(error_ids, f)


def load_checkpoint():
    all_ids = []
    all_embs = []
    error_ids = []

    if os.path.exists(IDS_FILE) and os.path.exists(VECTORS_FILE):
        with open(IDS_FILE) as f:
            all_ids = json.load(f)
        all_embs = list(np.load(VECTORS_FILE))
        print(f"Loaded checkpoint: {len(all_ids)} vectors")

    if os.path.exists(ERRORS_FILE):
        with open(ERRORS_FILE) as f:
            error_ids = json.load(f)

    return all_ids, all_embs, error_ids


def main():
    model, patchilizer, device = build_model()

    # Load existing progress
    all_ids, all_embs, error_ids = load_checkpoint()
    done_set = set(all_ids) | set(error_ids)

    # Get all local MIDI files
    files = sorted(f for f in os.listdir(MIDI_DIR) if f.lower().endswith((".mid", ".midi")))
    remaining = [(f, f.replace(".mid", "").replace(".MID", "")) for f in files if f.replace(".mid", "").replace(".MID", "") not in done_set]

    print(f"Total local files: {len(files)}")
    print(f"Already done: {len(done_set)} ({len(all_ids)} ok + {len(error_ids)} errors)")
    print(f"Remaining: {len(remaining)}")

    if not remaining:
        print("Nothing to do!")
        return

    t_start = time.time()
    new_ok = 0
    new_err = 0

    for i, (fname, piece_id) in enumerate(remaining):
        try:
            emb = encode_midi(os.path.join(MIDI_DIR, fname), model, patchilizer, device)
            all_ids.append(piece_id)
            all_embs.append(emb)
            new_ok += 1
        except Exception:
            error_ids.append(piece_id)
            new_err += 1

        if (i + 1) % 1000 == 0:
            elapsed = time.time() - t_start
            rate = (i + 1) / elapsed
            eta_min = (len(remaining) - i - 1) / rate / 60
            total_ok = len(all_ids)
            total_err = len(error_ids)
            print(f"  {i+1}/{len(remaining)} | {rate:.1f}/s | total={total_ok}ok+{total_err}err | ETA {eta_min:.0f}min")

        if (i + 1) % CHECKPOINT_EVERY == 0:
            save_checkpoint(all_ids, all_embs, error_ids)

    # Final save
    save_checkpoint(all_ids, all_embs, error_ids)
    elapsed = time.time() - t_start
    print(f"\nDone: +{new_ok} ok, +{new_err} errors in {elapsed:.0f}s ({len(remaining)/max(elapsed,1):.1f}/s)")
    print(f"Total: {len(all_ids)} vectors ({len(all_ids)*768*4/1e6:.0f}MB), {len(error_ids)} errors")
    print(f"Saved to: {VECTORS_FILE}")


if __name__ == "__main__":
    main()
