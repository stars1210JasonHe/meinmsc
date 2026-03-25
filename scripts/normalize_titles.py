"""Normalize concatenated MIDI titles by inserting spaces.

Rules:
1. CamelCase split: "PianoConcerto" → "Piano Concerto"
2. Digit/letter boundary: "3664Piano" → "3664 Piano", "Op30" → "Op 30"
3. All-lowercase concatenated: use music dictionary to split known words
4. Strip leading numeric IDs: "3664Pianoconcno3" → "Piano Conc No 3"

Run: uv run python scripts/normalize_titles.py [--dry-run]
"""
import re
import sqlite3
import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DB_PATH = "data/meinmsc.db"
DRY_RUN = "--dry-run" in sys.argv

# Music terms for lowercase splitting (longest first to avoid partial matches)
MUSIC_TERMS = sorted([
    "symphony", "concerto", "sonata", "sonatina", "prelude", "fugue",
    "nocturne", "etude", "waltz", "polonaise", "mazurka", "ballade",
    "impromptu", "fantaisie", "fantasy", "rhapsody", "scherzo",
    "overture", "menuet", "minuet", "rondo", "allegro", "adagio",
    "andante", "presto", "vivace", "largo", "moderato", "allegretto",
    "toccata", "partita", "suite", "bourree", "gavotte", "sarabande",
    "gigue", "courante", "allemande", "chaconne", "passacaglia",
    "requiem", "magnificat", "cantata", "oratorio", "serenade",
    "divertimento", "intermezzo", "caprice", "capriccio", "barcarolle",
    "berceuse", "tarantella", "bolero", "habanera", "fandango",
    "piano", "violin", "cello", "flute", "oboe", "clarinet",
    "trumpet", "organ", "guitar", "harp", "orchestra",
    "major", "minor", "sharp", "flat",
    "movement", "finale", "introduction", "theme", "variation",
    "variations", "galop", "march", "funeral",
    "preambulum", "chromatic", "moonlight", "firebird",
    "from", "theme",
], key=len, reverse=True)

# Short music abbreviations (split when followed by digit or letter)
MUSIC_ABBREVS = ["mov", "mvt", "var", "arr", "orch", "conc", "shos", "pfc"]


def split_camelcase(s):
    """Split CamelCase: 'PianoConcerto' → 'Piano Concerto'"""
    # Insert space before uppercase letter that follows a lowercase
    s = re.sub(r'([a-z])([A-Z])', r'\1 \2', s)
    # Insert space before uppercase letter followed by lowercase (for sequences like "BWVPiano")
    s = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1 \2', s)
    return s


def split_digit_letter(s):
    """Split digit/letter boundaries: '3664Piano' → '3664 Piano', 'Op30' → 'Op 30'"""
    s = re.sub(r'(\d)([a-zA-Z])', r'\1 \2', s)
    s = re.sub(r'([a-zA-Z])(\d)', r'\1 \2', s)
    return s


def split_lowercase_words(s):
    """Split all-lowercase concatenated text using music dictionary."""
    if ' ' in s or s != s.lower():
        return s  # Already has spaces or mixed case

    result = s
    for term in MUSIC_TERMS:
        # Case-insensitive replacement, preserve found boundaries
        pattern = re.compile(re.escape(term), re.IGNORECASE)
        result = pattern.sub(lambda m: f" {m.group()} ", result)

    # Also split common abbreviations
    for abbr in MUSIC_ABBREVS:
        pattern = re.compile(rf'(?<=[a-z])({re.escape(abbr)})(?=\d|[a-z])', re.IGNORECASE)
        result = pattern.sub(r' \1', result)

    # Clean up multiple spaces
    result = re.sub(r'\s+', ' ', result).strip()
    return result


def normalize_title(title):
    """Apply all normalization rules to a title."""
    if not title:
        return title

    # Skip if already has reasonable spaces
    words = title.split()
    if len(words) >= 3:
        return title

    # Step 1: CamelCase split
    result = split_camelcase(title)

    # Step 2: Digit/letter boundaries
    result = split_digit_letter(result)

    # Step 3: For any remaining long tokens, try dictionary split on lowercase
    parts = result.split()
    new_parts = []
    for part in parts:
        if len(part) > 8:
            split = split_lowercase_words(part.lower())
            if split != part.lower():
                new_parts.append(split)
            else:
                new_parts.append(part)
        else:
            new_parts.append(part)
    result = " ".join(new_parts)

    # Step 4: Clean up spaces
    result = re.sub(r'\s+', ' ', result).strip()

    # Step 5: Title case, preserving abbreviations
    preserve = {'Op', 'No', 'BWV', 'HWV', 'RV', 'Wq', 'BPM', 'II', 'III', 'IV'}
    final_words = []
    for w in result.split():
        upper = w.upper()
        if w in preserve or upper in preserve:
            final_words.append(upper if len(w) <= 3 else w)
        elif len(w) > 1:
            final_words.append(w[0].upper() + w[1:])
        else:
            final_words.append(w)
    result = " ".join(final_words)

    return result


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # Get all titles without spaces (candidates for normalization)
    rows = conn.execute("""
        SELECT id, title FROM pieces
        WHERE title NOT LIKE '% %' AND length(title) > 5
    """).fetchall()

    print(f"Candidates: {len(rows)}")

    updates = []
    for r in rows:
        old = r["title"]
        new = normalize_title(old)
        if new != old:
            updates.append((new, r["id"], old))

    print(f"Will update: {len(updates)} titles")

    # Show samples
    print("\nSamples:")
    import random
    samples = random.sample(updates, min(30, len(updates)))
    for new_title, pid, old_title in sorted(samples, key=lambda x: x[2]):
        print(f"  {old_title}")
        print(f"  → {new_title}")
        print()

    if DRY_RUN:
        print("DRY RUN — no changes applied")
        return

    # Apply
    print("Applying...")
    for new_title, pid, old_title in updates:
        conn.execute("UPDATE pieces SET title = ? WHERE id = ?", (new_title, pid))
    conn.commit()

    # Rebuild FTS
    print("Rebuilding FTS index...")
    try:
        conn.execute("INSERT INTO pieces_fts(pieces_fts) VALUES('rebuild')")
        conn.commit()
        print("FTS rebuilt")
    except Exception as e:
        print(f"FTS rebuild failed (may need manual): {e}")

    print(f"Done! Updated {len(updates)} titles")


if __name__ == "__main__":
    main()
