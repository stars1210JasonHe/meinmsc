"""Re-parse MIDI files from NAS to extract velocity_std and key_mode.

Usage: uv run python scripts/reparse_midi.py

Reads: midi_stats.csv from NAS
Writes: midi_stats_v2.csv to data/
Checkpoint: data/reparse_checkpoint.txt (resume on failure)
"""
import csv
import os
import sys
import numpy as np
from pathlib import Path

import mido

NAS_BASE = Path("//10.144.138.116/OpenClaw/User/Data/midi_library")
INPUT_CSV = NAS_BASE / "midi_stats.csv"
OUTPUT_CSV = Path("data/midi_stats_v2.csv")
CHECKPOINT = Path("data/reparse_checkpoint.txt")
BATCH_SIZE = 100

# Krumhansl-Kessler key profiles
MAJOR_PROFILE = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
MINOR_PROFILE = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def detect_key_mode(midi_path: Path) -> str:
    """Detect major/minor from pitch class histogram using KK profiles."""
    try:
        mid = mido.MidiFile(str(midi_path))
    except Exception:
        return ""

    histogram = [0] * 12
    for track in mid.tracks:
        for msg in track:
            if msg.type == "note_on" and msg.velocity > 0:
                histogram[msg.note % 12] += 1

    if sum(histogram) == 0:
        return ""

    # Normalize
    total = sum(histogram)
    histogram = [h / total for h in histogram]

    # Correlate against all 24 key profiles
    best_corr = -2
    best_mode = ""
    for shift in range(12):
        rotated = histogram[shift:] + histogram[:shift]
        # Major correlation
        maj_corr = np.corrcoef(rotated, MAJOR_PROFILE)[0, 1]
        if maj_corr > best_corr:
            best_corr = maj_corr
            best_mode = "major"
        # Minor correlation
        min_corr = np.corrcoef(rotated, MINOR_PROFILE)[0, 1]
        if min_corr > best_corr:
            best_corr = min_corr
            best_mode = "minor"

    return best_mode


def compute_velocity_std(midi_path: Path) -> float:
    """Compute standard deviation of note velocities."""
    try:
        mid = mido.MidiFile(str(midi_path))
    except Exception:
        return 0.0

    velocities = []
    for track in mid.tracks:
        for msg in track:
            if msg.type == "note_on" and msg.velocity > 0:
                velocities.append(msg.velocity)

    if len(velocities) < 2:
        return 0.0
    return float(np.std(velocities))


def main():
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    # Resume from checkpoint
    start_row = 0
    if CHECKPOINT.exists():
        start_row = int(CHECKPOINT.read_text().strip())
        print(f"Resuming from row {start_row}")

    # Read input CSV
    with open(INPUT_CSV, "r", encoding="utf-8") as f:
        reader = list(csv.DictReader(f))

    total = len(reader)
    print(f"Total rows: {total}, starting from {start_row}")

    # Open output (append if resuming)
    mode = "a" if start_row > 0 else "w"
    out_file = open(OUTPUT_CSV, mode, newline="", encoding="utf-8")
    fieldnames = list(reader[0].keys()) + ["velocity_std", "key_mode"]
    writer = csv.DictWriter(out_file, fieldnames=fieldnames)
    if start_row == 0:
        writer.writeheader()

    for i, row in enumerate(reader):
        if i < start_row:
            continue

        if row["error"]:
            # Skip broken files
            row["velocity_std"] = ""
            row["key_mode"] = ""
            writer.writerow(row)
        else:
            midi_path = NAS_BASE / row["path"]
            row["velocity_std"] = round(compute_velocity_std(midi_path), 2)
            row["key_mode"] = detect_key_mode(midi_path)
            writer.writerow(row)

        # Checkpoint every BATCH_SIZE rows
        if (i + 1) % BATCH_SIZE == 0:
            out_file.flush()
            CHECKPOINT.write_text(str(i + 1))
            pct = (i + 1) / total * 100
            print(f"  {i + 1}/{total} ({pct:.1f}%)")

    out_file.close()
    if CHECKPOINT.exists():
        CHECKPOINT.unlink()
    print(f"Done. Output: {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
