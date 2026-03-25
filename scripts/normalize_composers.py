"""Normalize composer names in the pieces table.

Merges variant spellings (Bach, Johann Sebastian Bach, J.S. Bach) into
a single canonical name using Wikidata geo data + manual overrides.

Run from project root: uv run python scripts/normalize_composers.py
"""
import json
import sqlite3
import sys
from collections import defaultdict

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DB_PATH = "data/meinmsc.db"
GEO_PATH = "data/composer_geo.json"


# Manual overrides for known variant → canonical mappings
# Format: variant (lowercase) → canonical name
MANUAL_OVERRIDES = {
    # Bach family
    "bach": "Johann Sebastian Bach",
    "j.s. bach": "Johann Sebastian Bach",
    "js bach": "Johann Sebastian Bach",
    "j s bach": "Johann Sebastian Bach",
    # Beethoven
    "beethoven": "Ludwig van Beethoven",
    "ludwig van beethoven": "Ludwig van Beethoven",
    "ludwig von beethoven": "Ludwig van Beethoven",
    # Mozart
    "mozart": "Wolfgang Amadeus Mozart",
    # Chopin
    "chopin": "Frederic Chopin",
    "frederic chopin": "Frederic Chopin",
    "fryderyk chopin": "Frederic Chopin",
    # Schubert
    "schubert": "Franz Schubert",
    # Schumann
    "schumann": "Robert Schumann",
    # Brahms
    "brahms": "Johannes Brahms",
    # Handel
    "handel": "George Frideric Handel",
    "george friedrich handel": "George Frideric Handel",
    "georg friedrich handel": "George Frideric Handel",
    "george friedrich handel": "George Frideric Handel",
    # Haydn
    "haydn": "Joseph Haydn",
    "franz joseph haydn": "Joseph Haydn",
    # Tchaikovsky
    "tchaikovsky": "Pyotr Ilyich Tchaikovsky",
    "pyotr ilyich tchaikovsky": "Pyotr Ilyich Tchaikovsky",
    # Vivaldi
    "vivaldi": "Antonio Vivaldi",
    # Scarlatti
    "scarlatti": "Domenico Scarlatti",
    # Liszt
    "liszt": "Franz Liszt",
    # Debussy
    "debussy": "Claude Debussy",
    # Ravel
    "ravel": "Maurice Ravel",
    # Grieg
    "grieg": "Edvard Grieg",
    # Rachmaninoff
    "rachmaninoff": "Sergei Rachmaninoff",
    "rachmaninov": "Sergei Rachmaninoff",
    # Prokofiev
    "prokofiev": "Sergei Prokofiev",
    # Stravinsky
    "stravinsky": "Igor Stravinsky",
    # Shostakovich
    "shostakovich": "Dmitri Shostakovich",
    # Bartok
    "bartok": "Bela Bartok",
    # Sibelius
    "sibelius": "Jean Sibelius",
    # Mendelssohn
    "mendelssohn": "Felix Mendelssohn",
    # Dvorak
    "dvorak": "Antonin Dvorak",
    # Satie
    "satie": "Erik Satie",
    # Wagner
    "wagner": "Richard Wagner",
    # Verdi
    "verdi": "Giuseppe Verdi",
    # Puccini
    "puccini": "Giacomo Puccini",
    # Rossini
    "rossini": "Gioachino Rossini",
    # Bizet
    "bizet": "Georges Bizet",
    # Faure
    "faure": "Gabriel Faure",
    # Saint-Saens
    "saint-saens": "Camille Saint-Saens",
    # Elgar
    "elgar": "Edward Elgar",
    # Mahler
    "mahler": "Gustav Mahler",
    # Bruch
    "bruch": "Max Bruch",
    # Holst
    "holst": "Gustav Holst",
    # Scriabin
    "scriabin": "Alexander Scriabin",
    # Czerny
    "czerny": "Carl Czerny",
    # Clementi
    "clementi": "Muzio Clementi",
    # Burgmuller
    "burgmuller": "Friedrich Burgmuller",
    # Pachelbel
    "pachelbel": "Johann Pachelbel",
    # Buxtehude
    "buxtehude": "Dietrich Buxtehude",
    # Corelli
    "corelli": "Arcangelo Corelli",
    # Albeniz
    "albeniz": "Isaac Albeniz",
    "isaac albeniz": "Isaac Albeniz",
    # Paganini
    "paganini": "Niccolo Paganini",
    "nicolo paganini": "Niccolo Paganini",
    # Joplin
    "joplin": "Scott Joplin",
    # Sousa
    "sousa": "John Philip Sousa",
    # Gershwin
    "gershwin": "George Gershwin",
    # Gottschalk
    "gottschalk": "Louis Moreau Gottschalk",
    # Coleridge-Taylor
    "coleridge-taylor": "Samuel Coleridge-Taylor",
    # MacDowell
    "macdowell": "Edward MacDowell",
    # Tarrega
    "tarrega": "Francisco Tarrega",
    "francisco tarrega": "Francisco Tarrega",
    # Sor
    "sor": "Fernando Sor",
    # Borodin
    "borodin": "Alexander Borodin",
    # Rimsky-Korsakov
    "rimsky-korsakov": "Nikolai Rimsky-Korsakov",
    # Moszkowski
    "moszkowski": "Moritz Moszkowski",
    # Respighi
    "respighi": "Ottorino Respighi",
    # Byrd
    "byrd": "William Byrd",
    # Delius
    "delius": "Frederick Delius",
    # Franck
    "franck": "Cesar Franck",
    # Godowsky
    "godowsky": "Leopold Godowsky",
    # Heller
    "heller": "Stephen Heller",
    # Kuhlau
    "kuhlau": "Friedrich Kuhlau",
    # Weber
    "weber": "Carl Maria von Weber",
    # Strauss
    "johann strauss": "Johann Strauss II",
    # Soler
    "soler": "Antonio Soler",
    # Alkan
    "alkan": "Charles-Valentin Alkan",
    # Chaminade
    "chaminade": "Cecile Chaminade",
    # Villa-Lobos variants
    "heitor villa lobos": "Heitor Villa-Lobos",
    "heitor villa-lobos": "Heitor Villa-Lobos",
    # Barrios
    "agustin barrios mangore": "Agustin Barrios Mangore",
    "augustin barrios mangore": "Agustin Barrios Mangore",
}


def build_mapping(db_composers):
    """Build variant → canonical name mapping."""
    # Start with manual overrides
    mapping = {}  # db_name → canonical_name

    # Load geo data for full names
    geo_names = {}  # surname_lower → full_name from wikidata
    try:
        with open(GEO_PATH, encoding="utf-8") as f:
            geo_data = json.load(f)
        for entry in geo_data:
            name = entry["name"]
            surname = name.split()[-1].lower() if " " in name else name.lower()
            # Prefer the entry with most pieces as canonical
            if surname not in geo_names or entry.get("piece_count", 0) > geo_names[surname].get("piece_count", 0):
                geo_names[surname] = entry
    except FileNotFoundError:
        pass

    # Group DB composers by likely identity
    # First pass: identify which names refer to the same person
    groups = defaultdict(list)  # canonical_lower → [db_names]

    for c in db_composers:
        name = c["composer"]
        name_lower = name.lower().strip()

        # Check manual override first
        if name_lower in MANUAL_OVERRIDES:
            canonical = MANUAL_OVERRIDES[name_lower]
            groups[canonical.lower()].append(name)
            continue

        # Check if it's a single-word surname that matches a full-name entry
        parts = name.split()
        if len(parts) == 1:
            surname_lower = name_lower
            # Look for any other DB entry that has this as a surname
            found = False
            for other in db_composers:
                other_parts = other["composer"].split()
                if len(other_parts) > 1 and other_parts[-1].lower() == surname_lower:
                    # This surname matches a full-name entry
                    groups[other["composer"].lower()].append(name)
                    found = True
                    break
            if not found:
                # Check geo data
                if surname_lower in geo_names:
                    geo_full = geo_names[surname_lower]["name"]
                    groups[geo_full.lower()].append(name)
                else:
                    groups[name_lower].append(name)
        else:
            groups[name_lower].append(name)

    # Build final mapping: pick canonical name (longest / most complete) for each group
    for canonical_lower, variants in groups.items():
        if len(variants) <= 1 and variants[0].lower() == canonical_lower:
            continue  # No merge needed

        # Pick canonical: manual override > longest name > first
        override_values_lower = {v.lower() for v in MANUAL_OVERRIDES.values()}
        if canonical_lower in override_values_lower:
            canonical = next((v for v in MANUAL_OVERRIDES.values() if v.lower() == canonical_lower), variants[0])
        else:
            # Pick the longest variant as canonical (usually the full name)
            canonical = max(variants, key=len)

        # Also check manual overrides for canonical
        if canonical.lower() in MANUAL_OVERRIDES:
            canonical = MANUAL_OVERRIDES[canonical.lower()]

        for v in variants:
            if v != canonical:
                mapping[v] = canonical

    return mapping


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # Get all distinct composers
    rows = conn.execute("""
        SELECT composer, COUNT(*) as piece_count
        FROM pieces
        WHERE composer != '' AND composer != 'Unknown'
        GROUP BY composer
        ORDER BY piece_count DESC
    """).fetchall()
    db_composers = [dict(r) for r in rows]
    print(f"Distinct composers in DB: {len(db_composers)}")

    # Build mapping
    mapping = build_mapping(db_composers)
    print(f"\nMerges to apply: {len(mapping)}")

    if not mapping:
        print("Nothing to merge!")
        return

    # Show what will be merged
    for old, new in sorted(mapping.items(), key=lambda x: x[1]):
        old_count = next((c["piece_count"] for c in db_composers if c["composer"] == old), 0)
        print(f"  {old} ({old_count}) -> {new}")

    # Apply
    print("\nApplying...")
    total_updated = 0
    for old_name, new_name in mapping.items():
        cur = conn.execute("UPDATE pieces SET composer = ? WHERE composer = ?", (new_name, old_name))
        if cur.rowcount > 0:
            total_updated += cur.rowcount
            print(f"  {old_name} -> {new_name}: {cur.rowcount} pieces")
    conn.commit()

    # Verify
    new_count = conn.execute("SELECT COUNT(DISTINCT composer) FROM pieces WHERE composer != '' AND composer != 'Unknown'").fetchone()[0]
    print(f"\nDone! Updated {total_updated} pieces. Distinct composers: {len(db_composers)} -> {new_count}")


if __name__ == "__main__":
    main()
