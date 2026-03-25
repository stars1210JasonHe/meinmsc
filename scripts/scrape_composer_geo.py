"""Scrape composer birthplace coordinates from Wikidata SPARQL.

Strategy: batch-fetch ALL composers with occupation=composer from Wikidata,
then match against our DB names locally. Much faster than per-composer queries.

Run from project root: uv run python scripts/scrape_composer_geo.py
"""
import json
import re
import sqlite3
import sys
import urllib.request
import urllib.parse

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

DB_PATH = "data/meinmsc.db"
OUTPUT = "data/composer_geo.json"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"


def get_db_composers():
    """Get distinct composers with piece counts and era from DB."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT composer, COUNT(*) as piece_count,
               (SELECT era FROM pieces p2 WHERE p2.composer = p1.composer
                AND era != '' AND era != 'unknown' LIMIT 1) as era
        FROM pieces p1
        WHERE composer != 'Unknown' AND composer != '' AND composer != 'Anonymous'
              AND composer != 'Traditional'
        GROUP BY composer
        ORDER BY piece_count DESC
    """).fetchall()
    return [dict(r) for r in rows]


def fetch_all_wikidata_composers():
    """Batch fetch all composers with birthplace coords from Wikidata.

    Returns dict keyed by lowercase name variants for matching.
    """
    # Fetch composers in batches by birth year range to avoid timeouts
    all_results = {}

    ranges = [
        (1000, 1600),
        (1600, 1700),
        (1700, 1750),
        (1750, 1790),
        (1790, 1820),
        (1820, 1850),
        (1850, 1880),
        (1880, 1910),
        (1910, 1940),
        (1940, 1960),
        (1960, 1980),
        (1980, 2010),
    ]

    for start_year, end_year in ranges:
        print(f"Fetching Wikidata composers {start_year}-{end_year}...")
        sparql = """
        SELECT ?person ?personLabel ?birthPlaceLabel ?coord ?birthYear ?deathYear ?countryLabel WHERE {
          ?person wdt:P106 wd:Q36834 .
          ?person wdt:P19 ?birthPlace .
          ?birthPlace wdt:P625 ?coord .
          ?person wdt:P569 ?birth .
          BIND(YEAR(?birth) AS ?birthYear)
          FILTER(?birthYear >= %d && ?birthYear < %d)
          OPTIONAL { ?person wdt:P570 ?death . BIND(YEAR(?death) AS ?deathYear) }
          OPTIONAL { ?person wdt:P27 ?country }
          SERVICE wikibase:label { bd:serviceParam wikibase:language "en" . }
        }
        """ % (start_year, end_year)

        url = WIKIDATA_SPARQL + "?" + urllib.parse.urlencode({
            "query": sparql, "format": "json"
        })
        req = urllib.request.Request(url, headers={"User-Agent": "MeinMSC/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                raw = resp.read()
                # Fix invalid JSON control characters from Wikidata
                raw = re.sub(rb'[\x00-\x08\x0b\x0c\x0e-\x1f]', b' ', raw)
                data = json.loads(raw)
                bindings = data.get("results", {}).get("bindings", [])
                print(f"  Got {len(bindings)} results")

                for b in bindings:
                    coord = b.get("coord", {}).get("value", "")
                    if not coord or "Point(" not in coord:
                        continue
                    lng, lat = coord.replace("Point(", "").replace(")", "").split()
                    name = b.get("personLabel", {}).get("value", "")
                    if not name:
                        continue

                    entry = {
                        "full_name": name,
                        "lat": float(lat),
                        "lng": float(lng),
                        "birth_year": int(b["birthYear"]["value"]) if "birthYear" in b else None,
                        "death_year": int(b["deathYear"]["value"]) if "deathYear" in b else None,
                        "city": b.get("birthPlaceLabel", {}).get("value", ""),
                        "nationality": b.get("countryLabel", {}).get("value", ""),
                        "wikidata_id": b.get("person", {}).get("value", "").split("/")[-1],
                    }

                    # Index by multiple name variants for matching
                    name_lower = name.lower()
                    all_results[name_lower] = entry

                    # Also index by surname only (last word)
                    parts = name.split()
                    if len(parts) > 1:
                        surname = parts[-1].lower()
                        # Only store surname if not already taken by a more famous composer
                        if surname not in all_results:
                            all_results[surname] = entry

        except Exception as e:
            print(f"  Error: {e}")

    return all_results


def match_composers(db_composers, wiki_index):
    """Match DB composer names against Wikidata index."""
    results = []
    matched = 0
    unmatched = []

    for c in db_composers:
        name = c["composer"]
        name_lower = name.lower()

        # Try exact full name match
        entry = wiki_index.get(name_lower)

        # Try surname match (e.g., "Bach" → "Johann Sebastian Bach")
        if not entry:
            parts = name.split()
            if len(parts) > 1:
                # Try last name only
                surname = parts[-1].lower()
                entry = wiki_index.get(surname)
                # Try "first last" as key directly (some indexed as full name)
                if not entry:
                    entry = wiki_index.get(f"{parts[0].lower()} {parts[-1].lower()}")

        # Try without accents/hyphens/special chars
        if not entry:
            clean = re.sub(r'[^a-z\s]', '', name_lower).strip()
            if clean != name_lower:
                entry = wiki_index.get(clean)

        # Try partial match: search wiki_index for names containing our name
        if not entry and len(name) >= 4:
            for wiki_name, wiki_entry in wiki_index.items():
                if name_lower in wiki_name or wiki_name.endswith(name_lower):
                    entry = wiki_entry
                    break

        if entry:
            results.append({
                "name": name,
                "piece_count": c["piece_count"],
                "era": c["era"] or _guess_era(entry.get("birth_year")),
                "lat": entry["lat"],
                "lng": entry["lng"],
                "birth_year": entry["birth_year"],
                "death_year": entry["death_year"],
                "city": entry["city"],
                "nationality": entry["nationality"],
                "wikidata_id": entry["wikidata_id"],
            })
            matched += 1
        else:
            if c["piece_count"] >= 10:
                unmatched.append(f"  {name} ({c['piece_count']} pieces)")

    return results, matched, unmatched


def _guess_era(birth_year):
    if not birth_year:
        return "unknown"
    if birth_year < 1600:
        return "renaissance"
    if birth_year < 1750:
        return "baroque"
    if birth_year < 1820:
        return "classical"
    if birth_year < 1910:
        return "romantic"
    return "modern"


def main():
    db_composers = get_db_composers()
    print(f"DB composers: {len(db_composers)}")

    wiki_index = fetch_all_wikidata_composers()
    print(f"\nWikidata index: {len(wiki_index)} name variants")

    results, matched, unmatched = match_composers(db_composers, wiki_index)
    print(f"\nMatched: {matched}/{len(db_composers)}")

    if unmatched:
        print(f"\nUnmatched with 10+ pieces ({len(unmatched)}):")
        for u in unmatched[:30]:
            print(u)

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nSaved {len(results)} composers to {OUTPUT}")


if __name__ == "__main__":
    main()
