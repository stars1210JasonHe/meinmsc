"""Full MIDI pipeline: search → download → render to WAV.

Usage:
    python scripts/midi_pipeline.py "Bach Prelude BWV 846"
    python scripts/midi_pipeline.py "Chopin Nocturne Op 9 No 2"
    python scripts/midi_pipeline.py "Beethoven Moonlight Sonata"
    python scripts/midi_pipeline.py path/to/file.mid
"""

import argparse
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.config import FLUIDSYNTH_BIN, SOUNDFONT_PATH, OUTPUT_AUDIO_DIR, OUTPUT_MIDI_DIR


def setup_logger() -> logging.Logger:
    log = logging.getLogger("midi_pipeline")
    log.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(handler)
    return log


def run_pipeline(query: str, gain: float = 2.0, log: logging.Logger | None = None) -> dict:
    """Run the full MIDI pipeline.

    Args:
        query: piece name ("Bach BWV 846"), composer ("Chopin Nocturne"), or path to .mid file
        gain: FluidSynth volume gain (default 2.0)
        log: logger instance

    Returns:
        dict with keys: midi_path, wav_path, duration, notes, success, error
    """
    import subprocess

    if log is None:
        log = setup_logger()

    result = {"midi_path": None, "wav_path": None, "duration": 0, "notes": 0,
              "success": False, "error": None}

    # Step 1: Get MIDI — either from file or by searching online
    query_path = Path(query)
    if query_path.exists() and query_path.suffix.lower() in (".mid", ".midi"):
        midi_path = query_path
        log.info("Using local MIDI: %s", midi_path)
    else:
        log.info("Searching for: %s", query)
        midi_path = _search_and_download(query, log)
        if not midi_path:
            result["error"] = f"Could not find MIDI for: {query}"
            log.error(result["error"])
            return result

    result["midi_path"] = str(midi_path)

    # Step 2: Analyze MIDI
    try:
        import mido
        mid = mido.MidiFile(str(midi_path))
        result["duration"] = round(mid.length, 1)
        result["notes"] = sum(
            1 for track in mid.tracks
            for msg in track
            if msg.type == "note_on" and msg.velocity > 0
        )
        log.info("MIDI: %s | %.1fs | %d notes | %d tracks",
                 midi_path.name, result["duration"], result["notes"], len(mid.tracks))
    except Exception as exc:
        result["error"] = f"Invalid MIDI file: {exc}"
        log.error(result["error"])
        return result

    # Step 3: Render to WAV
    if not FLUIDSYNTH_BIN.exists():
        result["error"] = f"FluidSynth not found at {FLUIDSYNTH_BIN}"
        log.error(result["error"])
        return result

    if not SOUNDFONT_PATH.exists():
        result["error"] = f"SoundFont not found at {SOUNDFONT_PATH}"
        log.error(result["error"])
        return result

    OUTPUT_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    wav_name = midi_path.stem + ".wav"
    wav_path = OUTPUT_AUDIO_DIR / wav_name

    log.info("Rendering with FluidSynth (gain=%.1f)...", gain)
    cmd = [
        str(FLUIDSYNTH_BIN), "-ni", "-g", str(gain),
        str(SOUNDFONT_PATH), str(midi_path),
        "-F", str(wav_path), "-r", "44100",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        result["error"] = f"FluidSynth failed: {proc.stderr[:200]}"
        log.error(result["error"])
        return result

    if not wav_path.exists():
        result["error"] = "FluidSynth produced no output"
        log.error(result["error"])
        return result

    wav_size = wav_path.stat().st_size
    result["wav_path"] = str(wav_path)
    result["success"] = True
    log.info("Output: %s (%.1f MB, %.1fs)",
             wav_path, wav_size / 1024 / 1024, wav_size / 44100 / 2 / 2)

    return result


def _search_and_download(query: str, log: logging.Logger) -> Path | None:
    """Search for a MIDI by piece name and download it."""
    from api.workers.midi_lookup_worker import lookup_midi, _extract_identifiers, _detect_composer

    # Try the lookup system with a fake filename based on query
    # Convert "Bach Prelude BWV 846" → "Bach/Prelude_BWV_846.pdf" for identifier extraction
    fake_path = query.replace(" ", "_") + ".pdf"

    # Detect composer from query
    composer = _detect_composer(query)
    if composer:
        # Put composer in parent dir for detection
        fake_path = f"{composer}/{fake_path}"

    result = lookup_midi(fake_path, log)
    if result:
        return result

    # Try with original query as-is
    result = lookup_midi(query, log)
    return result


def list_available() -> list[str]:
    """List all known pieces that can be downloaded."""
    from api.workers.midi_lookup_worker import KNOWN_MIDIS
    pieces = sorted(KNOWN_MIDIS.keys())
    return pieces


def main():
    parser = argparse.ArgumentParser(description="MIDI Pipeline: search → download → render")
    parser.add_argument("query", nargs="?", help="Piece name or .mid file path")
    parser.add_argument("--gain", type=float, default=2.0, help="Volume gain (default: 2.0)")
    parser.add_argument("--list", action="store_true", help="List all available pieces")
    args = parser.parse_args()

    if args.list:
        pieces = list_available()
        print(f"\n{len(pieces)} known pieces:")
        for p in pieces:
            print(f"  {p}")
        return

    if not args.query:
        parser.print_help()
        return

    log = setup_logger()
    result = run_pipeline(args.query, gain=args.gain, log=log)

    if result["success"]:
        print(f"\nDone! WAV: {result['wav_path']}")
    else:
        print(f"\nFailed: {result['error']}")
        sys.exit(1)


if __name__ == "__main__":
    main()
