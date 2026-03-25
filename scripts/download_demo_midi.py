"""Download a curated set of public domain MIDI files for demo.

These are classical pieces by composers whose works are in the public domain.
Source: bitmidi.com (free MIDI sharing site).

Run: uv run python scripts/download_demo_midi.py
"""
import hashlib
import json
import sqlite3
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DB_PATH = Path("data/meinmsc.db")
MIDI_DIR = Path("data/output_midi")
MIDI_DIR.mkdir(parents=True, exist_ok=True)

# Curated public domain MIDI files from bitmidi
# Format: (search_query, expected_composer, era)
DEMO_PIECES = [
    # Baroque
    ("bach prelude fugue c major", "Johann Sebastian Bach", "baroque"),
    ("bach toccata fugue d minor", "Johann Sebastian Bach", "baroque"),
    ("bach cello suite", "Johann Sebastian Bach", "baroque"),
    ("bach air on g string", "Johann Sebastian Bach", "baroque"),
    ("bach brandenburg concerto 3", "Johann Sebastian Bach", "baroque"),
    ("vivaldi four seasons spring", "Antonio Vivaldi", "baroque"),
    ("handel messiah hallelujah", "George Frideric Handel", "baroque"),
    ("pachelbel canon d", "Johann Pachelbel", "baroque"),
    # Classical
    ("mozart eine kleine nachtmusik", "Wolfgang Amadeus Mozart", "classical"),
    ("mozart rondo alla turca", "Wolfgang Amadeus Mozart", "classical"),
    ("mozart symphony 40", "Wolfgang Amadeus Mozart", "classical"),
    ("beethoven fur elise", "Ludwig van Beethoven", "classical"),
    ("beethoven moonlight sonata", "Ludwig van Beethoven", "classical"),
    ("beethoven symphony 5", "Ludwig van Beethoven", "classical"),
    ("beethoven ode to joy", "Ludwig van Beethoven", "classical"),
    # Romantic
    ("chopin nocturne op 9 no 2", "Frederic Chopin", "romantic"),
    ("chopin waltz minute", "Frederic Chopin", "romantic"),
    ("chopin revolutionary etude", "Frederic Chopin", "romantic"),
    ("chopin ballade no 1", "Frederic Chopin", "romantic"),
    ("liszt hungarian rhapsody", "Franz Liszt", "romantic"),
    ("liszt la campanella", "Franz Liszt", "romantic"),
    ("schubert ave maria", "Franz Schubert", "romantic"),
    ("tchaikovsky swan lake", "Pyotr Ilyich Tchaikovsky", "romantic"),
    ("tchaikovsky nutcracker", "Pyotr Ilyich Tchaikovsky", "romantic"),
    ("dvorak new world symphony", "Antonin Dvorak", "romantic"),
    ("grieg peer gynt morning", "Edvard Grieg", "romantic"),
    ("brahms hungarian dance", "Johannes Brahms", "romantic"),
    # Impressionist / Modern
    ("debussy clair de lune", "Claude Debussy", "modern"),
    ("debussy arabesque", "Claude Debussy", "modern"),
    ("ravel bolero", "Maurice Ravel", "modern"),
    ("satie gymnopedies", "Erik Satie", "modern"),
    # Other classics
    ("scott joplin entertainer", "Scott Joplin", "romantic"),
    ("scott joplin maple leaf rag", "Scott Joplin", "romantic"),
]

BITMIDI_SEARCH = "https://bitmidi.com/search?q={}"


def search_bitmidi(query):
    """Search bitmidi.com for a MIDI file."""
    url = BITMIDI_SEARCH.format(urllib.parse.quote(query))
    req = urllib.request.Request(url, headers={"User-Agent": "MeinMSC/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="replace")
            # Extract first MIDI link: /midi/filename.mid
            import re
            matches = re.findall(r'href="(/[^"]+\.mid)"', html)
            if matches:
                midi_url = "https://bitmidi.com" + matches[0]
                filename = matches[0].split("/")[-1]
                return midi_url, filename
    except Exception as e:
        print(f"    Search error: {e}")
    return None, None


def download_midi(url, filename):
    """Download a MIDI file."""
    dest = MIDI_DIR / filename
    if dest.exists():
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": "MeinMSC/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
            dest.write_bytes(data)
            return dest
    except Exception as e:
        print(f"    Download error: {e}")
    return None


def register_piece(db_conn, midi_path, composer, era):
    """Parse MIDI and register in database."""
    from api.services.midi_parser import parse_midi_to_events

    try:
        data = parse_midi_to_events(midi_path)
    except Exception as e:
        print(f"    Parse error: {e}")
        return False

    piece_id = hashlib.md5(str(midi_path).encode()).hexdigest()[:16]
    now = datetime.now(timezone.utc).isoformat()

    existing = db_conn.execute("SELECT id FROM pieces WHERE id = ?", (piece_id,)).fetchone()
    if existing:
        return True  # Already registered

    meta = data.get("meta", {})
    db_conn.execute("""
        INSERT INTO pieces (id, title, composer, duration, tempo, key_signature,
                          time_signature, track_count, midi_path, source, created_at, era)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        piece_id,
        meta.get("title", midi_path.stem),
        composer,
        meta.get("duration", 0),
        meta.get("tempo", 120),
        meta.get("keySignature", "C"),
        "/".join(str(x) for x in meta.get("timeSignature", [4, 4])),
        meta.get("trackCount", 1),
        str(midi_path),
        "demo",
        now,
        era,
    ))
    return True


def main():
    if not DB_PATH.exists():
        print("Database not found. Run: uv run python scripts/init_db.py")
        return

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    downloaded = 0
    failed = 0

    for query, composer, era in DEMO_PIECES:
        print(f"  {query}...", end=" ")
        url, filename = search_bitmidi(query)
        if not url:
            print("NOT FOUND")
            failed += 1
            continue

        path = download_midi(url, filename)
        if not path:
            print("DOWNLOAD FAILED")
            failed += 1
            continue

        if register_piece(conn, path, composer, era):
            print(f"OK ({filename})")
            downloaded += 1
        else:
            print("PARSE FAILED")
            failed += 1

        time.sleep(0.5)  # Rate limit

    conn.commit()

    # Rebuild FTS
    try:
        conn.execute("INSERT INTO pieces_fts(pieces_fts) VALUES('rebuild')")
        conn.commit()
    except Exception:
        pass

    conn.close()
    print(f"\nDone! Downloaded {downloaded} pieces, {failed} failed.")


if __name__ == "__main__":
    main()
