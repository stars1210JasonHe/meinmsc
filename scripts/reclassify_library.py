"""Reclassify library: fix composers, assign eras, compute dedup group_ids, rebuild FTS5.

Usage: uv run python scripts/reclassify_library.py
"""
import hashlib
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api.services.database import init_db, _get_conn

NAS_PREFIX = "//10.144.138.116/OpenClaw/User/Data/midi_library/"

# --- Era mapping ---
ERA_MAP = {
    # Baroque
    "bach": "baroque", "handel": "baroque", "haendel": "baroque",
    "vivaldi": "baroque", "telemann": "baroque", "purcell": "baroque",
    "scarlatti": "baroque", "corelli": "baroque", "couperin": "baroque",
    "rameau": "baroque", "lully": "baroque", "byrd": "baroque",
    "dowland": "baroque", "pachelbel": "baroque", "pergolesi": "baroque",
    "albinoni": "baroque",
    # Classical
    "mozart": "classical", "haydn": "classical", "beethoven": "classical",
    "clementi": "classical", "diabelli": "classical", "hummel": "classical",
    "kuhlau": "classical", "boccherini": "classical", "gluck": "classical",
    "soler": "classical",
    # Romantic
    "chopin": "romantic", "liszt": "romantic", "brahms": "romantic",
    "tchaikovsky": "romantic", "schumann": "romantic", "schubert": "romantic",
    "grieg": "romantic", "dvorak": "romantic", "rachmaninoff": "romantic",
    "debussy": "romantic", "ravel": "romantic", "mendelssohn": "romantic",
    "bruch": "romantic", "bruckner": "romantic", "elgar": "romantic",
    "faure": "romantic", "franck": "romantic", "granados": "romantic",
    "mahler": "romantic", "mussorgsky": "romantic", "albeniz": "romantic",
    "field": "romantic", "heller": "romantic", "moszkowski": "romantic",
    "paderewski": "romantic", "paganini": "romantic", "rossini": "romantic",
    "smetana": "romantic", "strauss": "romantic", "verdi": "romantic",
    "wagner": "romantic", "weber": "romantic", "wieniawski": "romantic",
    "sibelius": "romantic", "arensky": "romantic", "balakirev": "romantic",
    "borodin": "romantic", "chabrier": "romantic", "delibes": "romantic",
    "delius": "romantic", "donizetti": "romantic", "dohnanyi": "romantic",
    "godowsky": "romantic", "gounod": "romantic", "lalo": "romantic",
    "massenet": "romantic", "medtner": "romantic", "offenbach": "romantic",
    "puccini": "romantic", "respighi": "romantic", "rubinstein": "romantic",
    "saint-saens": "romantic", "sgambati": "romantic", "sullivan": "romantic",
    "busoni": "romantic", "scriabin": "romantic", "bellini": "romantic",
    "bizet": "romantic", "berlioz": "romantic", "burgmuller": "romantic",
    "czerny": "romantic", "lecuona": "romantic", "lehar": "romantic",
    "meyerbeer": "romantic", "szymanowski": "romantic",
    "rimsky-korsakov": "romantic", "chaminade": "romantic",
    # Modern
    "prokofiev": "modern", "stravinsky": "modern", "shostakovich": "modern",
    "gershwin": "modern", "copland": "modern", "bartok": "modern",
    "satie": "modern", "holst": "modern", "poulenc": "modern",
    "mompou": "modern", "joplin": "modern", "sousa": "modern",
    "villa-lobos": "modern", "macdowell": "modern", "bacewitz": "modern",
}

# Folders that are bulk collections (not named after composers)
BULK_FOLDERS = {
    "Magic-MIDI", "Midi", "GUS-MIDI", "a_h", "i_o", "mfiles", "IA-Various",
}

# Pattern: "Title by Composer.mid"
BY_PATTERN = re.compile(r'^(.+?)\s+by\s+(.+)$', re.IGNORECASE)


def clean_folder_name(folder: str) -> str:
    """Convert CamelCase folder names to readable composer names."""
    name = re.sub(r'([a-z])([A-Z])', r'\1 \2', folder)
    name = name.replace("Saint Saens", "Saint-Saëns")
    name = name.replace("Rimsky Korsakov", "Rimsky-Korsakov")
    name = name.replace("Villa Lobos", "Villa-Lobos")
    name = name.replace("Rubinstein A", "Rubinstein")
    name = name.replace("Berlioz H", "Berlioz")
    name = name.replace("Clementi M", "Clementi")
    name = name.replace("Adam A", "Adam")
    name = name.replace("Adams S", "Adams")
    name = name.replace("Abt F", "Abt")
    name = name.replace("Aguado D", "Aguado")
    return name.strip()


def normalize_for_era(name: str) -> str:
    """Normalize composer name for era lookup: lowercase, strip accents."""
    name = name.lower().strip()
    # Strip accents
    nfkd = unicodedata.normalize('NFKD', name)
    name = ''.join(c for c in nfkd if not unicodedata.combining(c))
    # Take last word (surname) for matching
    parts = name.split()
    return parts[-1] if parts else name


def get_era(composer: str) -> str:
    """Look up era for a composer name."""
    if composer == "Unknown":
        return "unknown"
    key = normalize_for_era(composer)
    if key in ERA_MAP:
        return ERA_MAP[key]
    # Try full name match for multi-word entries
    full = composer.lower().strip()
    if full in ERA_MAP:
        return ERA_MAP[full]
    return "popular"


def normalize_for_dedup(text: str) -> str:
    """Normalize text for dedup grouping: lowercase, strip accents/punctuation, normalize opus/BWV numbering."""
    text = text.lower().strip()
    nfkd = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in nfkd if not unicodedata.combining(c))
    text = re.sub(r'[^\w\s]', ' ', text)
    # Normalize opus/BWV/op/no numbering: strip and re-append at end
    # "BWV 846 Prelude in C" and "Prelude in C BWV846" both → "prelude in c bwv 846"
    catalog_nums = re.findall(r'\b(bwv|op|opus|no|k|hob|woo?|rv|hwv|twv|d)\s*\.?\s*(\d+)', text)
    text = re.sub(r'\b(bwv|op|opus|no|k|hob|woo?|rv|hwv|twv|d)\s*\.?\s*\d+', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    # Append catalog numbers in sorted canonical form
    for prefix, num in sorted(catalog_nums):
        text += f" {prefix} {num}"
    return text.strip()


def make_group_id(composer: str, title: str) -> str:
    """Generate group_id hash from normalized composer + title."""
    key = normalize_for_dedup(composer) + "|" + normalize_for_dedup(title)
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def main():
    init_db()
    conn = _get_conn()

    # Drop FTS5 sync triggers before bulk updates — the triggers fail when the FTS index
    # is empty (trying to delete rows that aren't indexed yet). We'll rebuild FTS5 at the
    # end and then re-create the triggers.
    print("Dropping FTS5 sync triggers for bulk update...")
    for t in ["pieces_ai", "pieces_ad", "pieces_au"]:
        conn.execute(f"DROP TRIGGER IF EXISTS {t}")
    conn.commit()

    rows = conn.execute(
        "SELECT id, title, composer, nas_path, duration FROM pieces WHERE source = 'library'"
    ).fetchall()
    print(f"Library pieces: {len(rows)}")

    # Pass 1: Fix composer, title, collection, era
    updates = []
    for row in rows:
        nas_path = row["nas_path"] or ""
        filename = nas_path.split("/")[-1] if nas_path else ""
        stem = Path(filename).stem if filename else ""

        # Extract collection
        collection = ""
        if nas_path.startswith(NAS_PREFIX):
            rest = nas_path[len(NAS_PREFIX):]
            collection = rest.split("/")[0]

        # Determine composer + title
        new_composer = row["composer"]
        new_title = row["title"]

        if collection in BULK_FOLDERS:
            if collection == "Midi":
                m = BY_PATTERN.match(stem)
                if m:
                    new_title = m.group(1).strip().replace("_", " ").replace("-", " ")
                    new_title = re.sub(r'\s+', ' ', new_title).title()
                    new_composer = re.sub(r'^by\s+', '', m.group(2).strip(), flags=re.IGNORECASE).strip()
                else:
                    new_composer = "Unknown"
            else:
                new_composer = "Unknown"
        elif collection:
            new_composer = clean_folder_name(collection)
            new_title = stem.replace("_", " ").replace("-", " ")
            new_title = re.sub(r'\s+', ' ', new_title).strip().title()
            new_title = re.sub(r"'S\b", "'s", new_title)

        era = get_era(new_composer)

        updates.append((new_composer, new_title, collection, era, row["id"]))

    # Batch update
    print("Updating composer/title/collection/era...")
    for i in range(0, len(updates), 2000):
        batch = updates[i:i+2000]
        conn.executemany(
            "UPDATE pieces SET composer=?, title=?, collection=?, era=? WHERE id=?",
            batch
        )
        conn.commit()
        print(f"  {min(i+2000, len(updates))}/{len(updates)}")

    # Pass 2: Compute group_id for dedup (only known-composer pieces)
    print("Computing dedup groups...")
    known = conn.execute(
        "SELECT id, composer, title, duration FROM pieces WHERE source='library' AND composer != 'Unknown'"
    ).fetchall()

    # Group by normalized (composer, title)
    groups = {}
    for row in known:
        gid = make_group_id(row["composer"], row["title"])
        if gid not in groups:
            groups[gid] = []
        groups[gid].append(row)

    # Filter: only groups with 2+ pieces, and remove duration outliers
    group_updates = []
    multi_groups = 0
    for gid, members in groups.items():
        if len(members) < 2:
            # Single piece — no group needed (NULL = ungrouped per spec)
            continue
        multi_groups += 1
        durations = [m["duration"] for m in members]
        median_dur = sorted(durations)[len(durations) // 2]
        for m in members:
            if median_dur > 0 and abs(m["duration"] - median_dur) / median_dur > 0.5:
                group_updates.append((None, m["id"]))  # outlier, no group
            else:
                group_updates.append((gid, m["id"]))

    print(f"  {len(groups)} unique titles, {multi_groups} with duplicates")
    for i in range(0, len(group_updates), 2000):
        batch = group_updates[i:i+2000]
        conn.executemany("UPDATE pieces SET group_id=? WHERE id=?", batch)
        conn.commit()

    # Rebuild FTS5 index
    print("Rebuilding FTS5 index...")
    conn.execute("INSERT INTO pieces_fts(pieces_fts) VALUES('rebuild')")
    conn.commit()

    # Re-create FTS5 sync triggers now that the index is populated
    print("Re-creating FTS5 sync triggers...")
    for trigger_sql in [
        """CREATE TRIGGER IF NOT EXISTS pieces_ai AFTER INSERT ON pieces BEGIN
            INSERT INTO pieces_fts(rowid, title, composer)
            VALUES (new.rowid, new.title, new.composer);
        END""",
        """CREATE TRIGGER IF NOT EXISTS pieces_ad AFTER DELETE ON pieces BEGIN
            INSERT INTO pieces_fts(pieces_fts, rowid, title, composer)
            VALUES ('delete', old.rowid, old.title, old.composer);
        END""",
        """CREATE TRIGGER IF NOT EXISTS pieces_au AFTER UPDATE ON pieces BEGIN
            INSERT INTO pieces_fts(pieces_fts, rowid, title, composer)
            VALUES ('delete', old.rowid, old.title, old.composer);
            INSERT INTO pieces_fts(rowid, title, composer)
            VALUES (new.rowid, new.title, new.composer);
        END""",
    ]:
        conn.execute(trigger_sql)
    conn.commit()
    print("Triggers re-created.")

    # Stats
    print("\n=== Stats ===")
    for row in conn.execute(
        "SELECT era, COUNT(*) c FROM pieces WHERE source='library' GROUP BY era ORDER BY c DESC"
    ).fetchall():
        print(f"  {row['era']:15s} {row['c']:8d}")

    dups = conn.execute(
        "SELECT COUNT(DISTINCT group_id) FROM pieces WHERE group_id IS NOT NULL"
    ).fetchone()[0]
    print(f"\nDedup groups: {dups}")

    print("\nDone.")


if __name__ == "__main__":
    main()
