"""Bulk import MIDI library CSV into pieces table.

Usage: uv run python scripts/import_library.py [--csv path/to/midi_stats_v2.csv]

Computes difficulty grading and feature vectors during import.
Safe to re-run — uses INSERT OR IGNORE.
"""
import bisect
import csv
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# Ensure project root is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.services.database import _get_conn, init_db

NAS_BASE = "//10.144.138.116/OpenClaw/User/Data/midi_library"
DEFAULT_CSV = Path("data/midi_stats_v2.csv")
BATCH_SIZE = 1000


def make_id(nas_path: str) -> str:
    return hashlib.sha256(nas_path.encode()).hexdigest()[:16]


def extract_title(filename: str) -> str:
    name = Path(filename).stem
    name = name.replace("_", " ").replace("-", " ")
    # Title case with apostrophe fix
    title = name.title()
    # Fix "Bach'S" -> "Bach's"
    title = re.sub(r"'S\b", "'s", title)
    return title


def extract_composer(folder: str) -> str:
    """Use top-level folder as composer."""
    parts = folder.replace("\\", "/").split("/")
    return parts[0] if parts else folder


def compute_difficulty_and_vectors(rows: list[dict]) -> list[dict]:
    """Two-pass: collect raw values, compute percentiles, assign difficulty + feature vector."""
    # Collect raw metrics for valid rows
    metrics = {
        "note_density": [],
        "tempo": [],
        "pitch_range": [],
        "duration": [],
        "velocity_std": [],
    }
    feature_keys = ["tempo", "duration", "note_density", "pitch_mean", "pitch_range",
                    "velocity_mean", "velocity_std", "num_instruments"]
    raw_features = {k: [] for k in feature_keys}

    valid_indices = []
    for i, row in enumerate(rows):
        if row.get("_skip"):
            continue
        dur = float(row.get("duration_sec", 0) or 0)
        notes = int(row.get("num_notes", 0) or 0)
        if dur <= 0 or notes == 0:
            row["_skip"] = True
            continue
        if row.get("is_drum_only", "False") == "True":
            row["_skip"] = True
            continue

        valid_indices.append(i)
        nd = notes / dur
        row["_note_density"] = nd
        row["_pitch_range"] = int(row.get("pitch_max", 0) or 0) - int(row.get("pitch_min", 0) or 0)

        metrics["note_density"].append(nd)
        metrics["tempo"].append(float(row.get("tempo_bpm", 120) or 120))
        metrics["pitch_range"].append(row["_pitch_range"])
        metrics["duration"].append(dur)
        metrics["velocity_std"].append(float(row.get("velocity_std", 0) or 0))

        for k in feature_keys:
            if k == "note_density":
                raw_features[k].append(nd)
            elif k == "pitch_range":
                raw_features[k].append(row["_pitch_range"])
            elif k == "num_instruments":
                raw_features[k].append(int(row.get("num_instruments", 1) or 1))
            elif k == "pitch_mean":
                raw_features[k].append(float(row.get("pitch_mean", 60) or 60))
            elif k == "velocity_mean":
                raw_features[k].append(float(row.get("velocity_mean", 80) or 80))
            elif k == "velocity_std":
                raw_features[k].append(float(row.get("velocity_std", 0) or 0))
            elif k == "tempo":
                raw_features[k].append(float(row.get("tempo_bpm", 120) or 120))
            elif k == "duration":
                raw_features[k].append(dur)

    # Compute sorted arrays for percentile lookup
    sorted_metrics = {k: sorted(v) for k, v in metrics.items()}
    feat_mins = {k: min(v) if v else 0 for k, v in raw_features.items()}
    feat_maxs = {k: max(v) if v else 1 for k, v in raw_features.items()}

    def percentile(sorted_arr, value):
        if not sorted_arr:
            return 0.5
        idx = bisect.bisect_left(sorted_arr, value)
        return idx / len(sorted_arr)

    def min_max_norm(value, vmin, vmax):
        if vmax == vmin:
            return 0.5
        return (value - vmin) / (vmax - vmin)

    # Pass 2: assign difficulty + feature vectors
    weights = {
        "note_density": 0.30,
        "tempo": 0.20,
        "pitch_range": 0.20,
        "duration": 0.15,
        "velocity_std": 0.15,
    }

    valid_set = set(valid_indices)
    for i, row in enumerate(rows):
        if row.get("_skip") or i not in valid_set:
            row["_difficulty"] = 0
            row["_feature_vector"] = json.dumps([0] * 8)
            continue

        # Difficulty
        score = 0
        score += percentile(sorted_metrics["note_density"], row["_note_density"]) * weights["note_density"]
        score += percentile(sorted_metrics["tempo"], float(row.get("tempo_bpm", 120) or 120)) * weights["tempo"]
        score += percentile(sorted_metrics["pitch_range"], row["_pitch_range"]) * weights["pitch_range"]
        score += percentile(sorted_metrics["duration"], float(row.get("duration_sec", 0) or 0)) * weights["duration"]
        score += percentile(sorted_metrics["velocity_std"], float(row.get("velocity_std", 0) or 0)) * weights["velocity_std"]
        row["_difficulty"] = round(1 + score * 9, 1)  # Scale 1-10

        # Feature vector (min-max normalized)
        vec = []
        for k in feature_keys:
            if k == "note_density":
                val = row["_note_density"]
            elif k == "pitch_range":
                val = row["_pitch_range"]
            elif k == "num_instruments":
                val = int(row.get("num_instruments", 1) or 1)
            elif k == "pitch_mean":
                val = float(row.get("pitch_mean", 60) or 60)
            elif k == "velocity_mean":
                val = float(row.get("velocity_mean", 80) or 80)
            elif k == "velocity_std":
                val = float(row.get("velocity_std", 0) or 0)
            elif k == "tempo":
                val = float(row.get("tempo_bpm", 120) or 120)
            elif k == "duration":
                val = float(row.get("duration_sec", 0) or 0)
            else:
                val = 0
            vec.append(round(min_max_norm(val, feat_mins[k], feat_maxs[k]), 4))
        row["_feature_vector"] = json.dumps(vec)

    return rows


def main():
    csv_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV
    if not csv_path.exists():
        print(f"CSV not found: {csv_path}")
        sys.exit(1)

    init_db()
    conn = _get_conn()

    # Check how many library pieces already exist
    existing = conn.execute("SELECT COUNT(*) FROM pieces WHERE source = 'library'").fetchone()[0]
    print(f"Existing library pieces in DB: {existing}")

    # Read CSV
    print(f"Reading {csv_path}...")
    with open(csv_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    print(f"CSV rows: {len(rows)}")

    # Check if velocity_std / key_mode columns exist in CSV
    sample_keys = rows[0].keys() if rows else []
    has_velocity_std = "velocity_std" in sample_keys
    has_key_mode = "key_mode" in sample_keys
    if not has_velocity_std:
        print("Note: CSV lacks 'velocity_std' column — defaulting to 0")
    if not has_key_mode:
        print("Note: CSV lacks 'key_mode' column — defaulting to ''")

    # Filter out error rows
    valid_rows = [r for r in rows if not r.get("error")]
    print(f"Valid rows (no errors): {len(valid_rows)}")

    # Compute difficulty + feature vectors
    print("Computing difficulty + feature vectors (two-pass)...")
    valid_rows = compute_difficulty_and_vectors(valid_rows)

    # Import in batches
    now = datetime.now(timezone.utc).isoformat()
    inserted = 0
    skipped = 0

    for batch_start in range(0, len(valid_rows), BATCH_SIZE):
        batch = valid_rows[batch_start:batch_start + BATCH_SIZE]
        for row in batch:
            nas_path = NAS_BASE + "/" + row["path"]
            piece_id = make_id(nas_path)
            composer = extract_composer(row.get("folder", ""))
            title = extract_title(row.get("filename", ""))

            try:
                conn.execute("""
                    INSERT OR IGNORE INTO pieces (
                        id, title, composer, duration, tempo, key_signature, time_signature,
                        track_count, midi_path, source, created_at,
                        num_notes, num_instruments, pitch_min, pitch_max, pitch_mean,
                        velocity_mean, velocity_std, key_mode, difficulty, note_density,
                        file_size, is_drum_only, nas_path, feature_vector
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    piece_id,
                    title,
                    composer,
                    float(row.get("duration_sec", 0) or 0),
                    int(float(row.get("tempo_bpm", 120) or 120)),
                    row.get("key", "C"),
                    row.get("time_sig", "4/4"),
                    int(row.get("num_instruments", 1) or 1),
                    "pending",  # midi_path — lazy copy
                    "library",
                    now,
                    int(row.get("num_notes", 0) or 0),
                    int(row.get("num_instruments", 1) or 1),
                    int(row.get("pitch_min", 0) or 0),
                    int(row.get("pitch_max", 127) or 127),
                    float(row.get("pitch_mean", 60) or 60),
                    float(row.get("velocity_mean", 80) or 80),
                    float(row.get("velocity_std", 0) or 0),
                    row.get("key_mode", ""),
                    float(row.get("_difficulty", 0)),
                    float(row.get("_note_density", 0)),
                    int(row.get("file_size", 0) or 0),
                    1 if row.get("is_drum_only", "False") == "True" else 0,
                    nas_path,
                    row.get("_feature_vector", "[]"),
                ))
                inserted += 1
            except Exception as e:
                skipped += 1
                if skipped <= 5:
                    print(f"  Error inserting row: {e}")

        conn.commit()
        pct = min(100, (batch_start + len(batch)) / len(valid_rows) * 100)
        print(f"  {batch_start + len(batch)}/{len(valid_rows)} ({pct:.1f}%) — inserted: {inserted}, skipped: {skipped}")

    print(f"\nDone. Inserted: {inserted}, Skipped: {skipped}")

    # Verify
    total = conn.execute("SELECT COUNT(*) FROM pieces WHERE source = 'library'").fetchone()[0]
    print(f"Total library pieces in DB: {total}")


if __name__ == "__main__":
    main()
