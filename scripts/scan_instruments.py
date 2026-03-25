"""Scan NAS MIDI files to extract primary instrument (GM program number).

Usage: uv run python scripts/scan_instruments.py
Resumes from checkpoint. Safe to re-run.
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api.services.database import init_db, _get_conn
from api.config import GM_INSTRUMENTS

CHECKPOINT_FILE = Path("data/instrument_scan_checkpoint.txt")


def gm_program_to_category(program: int) -> str:
    """Map GM program number to broad instrument category."""
    if 0 <= program <= 7:
        return "Piano"
    elif 16 <= program <= 23:
        return "Organ"
    elif 24 <= program <= 31:
        return "Guitar"
    elif 40 <= program <= 47:
        return "Strings"
    elif 56 <= program <= 63:
        return "Brass"
    elif 64 <= program <= 79:
        return "Winds"
    elif 80 <= program <= 103:
        return "Synth"
    else:
        return "Other"


def scan_midi_instrument(midi_path: str) -> str | None:
    """Read a MIDI file and return the GM instrument name if solo, else None."""
    import mido
    try:
        mid = mido.MidiFile(str(midi_path))
    except Exception:
        return None

    programs = set()
    for track in mid.tracks:
        for msg in track:
            if msg.type == "program_change" and msg.channel != 9:
                programs.add(msg.program)

    if len(programs) == 0:
        return GM_INSTRUMENTS[0]  # Default: Acoustic Grand Piano
    elif len(programs) == 1:
        prog = programs.pop()
        if 0 <= prog < len(GM_INSTRUMENTS):
            return GM_INSTRUMENTS[prog]
        return "Other"
    else:
        return None  # Ensemble


def main():
    init_db()
    conn = _get_conn()

    # Get checkpoint
    start = 0
    if CHECKPOINT_FILE.exists():
        start = int(CHECKPOINT_FILE.read_text().strip())
        print(f"Resuming from checkpoint: {start}")

    # Get pieces needing instrument scan
    rows = conn.execute(
        "SELECT id, nas_path FROM pieces WHERE source='library' AND instrument IS NULL "
        "ORDER BY rowid LIMIT -1 OFFSET ?",
        (start,)
    ).fetchall()
    total = len(rows) + start
    print(f"Pieces to scan: {len(rows)} (from offset {start})")

    updated = 0
    not_found = 0
    batch = []
    for i, row in enumerate(rows):
        nas_path = row["nas_path"]
        p = Path(nas_path)
        if not p.exists():
            not_found += 1
            if not_found == 1:
                print(f"  WARNING: first missing file: {nas_path}")
            if not_found == 50:
                print(f"  WARNING: 50+ files not found — is NAS mounted?")
            batch.append((None, row["id"]))
        else:
            instrument = scan_midi_instrument(nas_path)
            batch.append((instrument, row["id"]))
            if instrument:
                updated += 1

        if len(batch) >= 500:
            conn.executemany("UPDATE pieces SET instrument=? WHERE id=?", batch)
            conn.commit()
            CHECKPOINT_FILE.write_text(str(start + i + 1))
            pct = (start + i + 1) / total * 100 if total else 0
            print(f"  {start+i+1}/{total} ({pct:.1f}%) — instruments found: {updated}")
            batch = []

    if batch:
        conn.executemany("UPDATE pieces SET instrument=? WHERE id=?", batch)
        conn.commit()

    CHECKPOINT_FILE.unlink(missing_ok=True)
    print(f"\nDone. Instruments assigned: {updated}")

    # Stats
    print("\n=== Instrument distribution ===")
    for row in conn.execute(
        "SELECT instrument, COUNT(*) c FROM pieces WHERE source='library' AND instrument IS NOT NULL "
        "GROUP BY instrument ORDER BY c DESC LIMIT 20"
    ).fetchall():
        cat = gm_program_to_category(GM_INSTRUMENTS.index(row["instrument"])) if row["instrument"] in GM_INSTRUMENTS else "?"
        print(f"  {row['instrument']:30s} ({cat:8s}) {row['c']:8d}")


if __name__ == "__main__":
    main()
