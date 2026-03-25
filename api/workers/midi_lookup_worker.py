"""MIDI lookup worker — find and download reference MIDIs for well-known pieces.

Searches free MIDI libraries (midiworld.com) by composer and piece name.
Falls back to OMR if no reference MIDI is found.
"""

import logging
import re
import shutil
import urllib.request
import urllib.error
from pathlib import Path

from api.config import OUTPUT_MIDI_DIR, OUTPUT_AUDIO_DIR


# Mapping of composer names to midiworld.com directory names
COMPOSER_ALIASES = {
    "bach": "bach",
    "beethoven": "beethoven",
    "chopin": "chopin",
    "mozart": "mozart",
    "haydn": "haydn",
    "handel": "handel",
    "schubert": "schubert",
    "schumann": "schumann",
    "brahms": "brahms",
    "liszt": "liszt",
    "debussy": "debussy",
    "ravel": "ravel",
    "grieg": "grieg",
    "tchaikovsky": "tchaikovsky",
    "rachmaninoff": "rachmaninoff",
    "rachmaninov": "rachmaninoff",
    "satie": "satie",
    "mendelssohn": "mendelssohn",
    "vivaldi": "vivaldi",
}

# Known MIDI filenames on midiworld.com for popular pieces
# Format: (composer_dir, filename) keyed by searchable identifiers
KNOWN_MIDIS = {
    # Bach (verified working)
    "bwv846": ("bach", "bwv846.mid"),
    "bwv847": ("bach", "bwv847.mid"),
    "bwv848": ("bach", "bwv848.mid"),
    "bwv849": ("bach", "bwv849.mid"),
    "bwv850": ("bach", "bwv850.mid"),
    "bwv855": ("bach", "bwv855.mid"),
    "bwv869": ("bach", "bwv869.mid"),
    "bwv772": ("bach", "bwv772.mid"),
    "bwv775": ("bach", "bwv775.mid"),
    "bwv779": ("bach", "bwv779.mid"),
    "bwv787": ("bach", "bwv787.mid"),
    "bwv903": ("bach", "bwv903.mid"),
    "bwv988": ("bach", "bwv988.mid"),
    "anna magdalena": ("bach", "bwv841.mid"),
    "minuet in g": ("bach", "bwv841.mid"),
    # Beethoven (verified working)
    "moonlight": ("beethoven", "beet27m1.mid"),
    "op27no2": ("beethoven", "beet27m1.mid"),
    "pathetique": ("beethoven", "pathet1.mid"),
    "op13": ("beethoven", "pathet1.mid"),
    "fur elise": ("beethoven", "furelise.mid"),
    "elise": ("beethoven", "furelise.mid"),
    # Chopin (verified working)
    "op9no1": ("chopin", "chno0901.mid"),
    "op9no2": ("chopin", "chno0902.mid"),
    "nocturne op 9": ("chopin", "chno0902.mid"),
    "op10no3": ("chopin", "chet1003.mid"),
    "tristesse": ("chopin", "chet1003.mid"),
    "op10no12": ("chopin", "chet1012.mid"),
    "revolutionary": ("chopin", "chet1012.mid"),
    "ballade no 1": ("chopin", "ballade1.mid"),
    "ballade 1": ("chopin", "ballade1.mid"),
    # Mozart (fixed filenames)
    "k331": ("mozart", "mozk331a.mid"),
    "k545": ("mozart", "mozk545a.mid"),
    "rondo alla turca": ("mozart", "mozk331c.mid"),
    "alla turca": ("mozart", "mozk331c.mid"),
    "eine kleine": ("mozart", "mozeine.mid"),
    # Satie, Debussy, Grieg — NOT on midiworld.com
    # These will be found via library fuzzy search or AI-assisted search
}

MIDIWORLD_BASE = "https://www.midiworld.com/midis/other"

# Cached library: {composer: [{filename, title, url}]}
_library_cache: dict[str, list[dict]] = {}


def get_library(log: logging.Logger) -> dict[str, list[dict]]:
    """Get the full MIDI library by scraping midiworld.com composer pages.
    Results are cached after first call.
    """
    if _library_cache:
        return _library_cache

    import html.parser

    class MidiLinkParser(html.parser.HTMLParser):
        def __init__(self):
            super().__init__()
            self.links = []
            self._in_a = False
            self._href = ""
            self._text = ""

        def handle_starttag(self, tag, attrs):
            if tag == "a":
                for k, v in attrs:
                    if k == "href" and v and v.endswith(".mid"):
                        self._in_a = True
                        self._href = v
                        self._text = ""

        def handle_data(self, data):
            if self._in_a:
                self._text += data

        def handle_endtag(self, tag):
            if tag == "a" and self._in_a:
                self._in_a = False
                if self._href:
                    self.links.append({"href": self._href, "text": self._text.strip()})

    # Only composers that actually have pages on midiworld.com
    composers_to_scrape = [
        ("bach", "Bach"), ("beethoven", "Beethoven"), ("chopin", "Chopin"),
        ("mozart", "Mozart"), ("schubert", "Schubert"),
        ("schumann", "Schumann"), ("liszt", "Liszt"), ("brahms", "Brahms"),
        ("tchaikovsky", "Tchaikovsky"), ("handel", "Handel"),
        ("haydn", "Haydn"), ("mendelssohn", "Mendelssohn"),
        ("vivaldi", "Vivaldi"),
        # NOT on midiworld: debussy, satie, grieg, ravel, rachmaninoff
    ]

    for comp_dir, comp_name in composers_to_scrape:
        url = f"https://www.midiworld.com/{comp_dir}.htm"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MeinMSC/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                page_html = resp.read().decode("utf-8", errors="replace")

            parser = MidiLinkParser()
            parser.feed(page_html)

            pieces = []
            for link in parser.links:
                filename = link["href"].split("/")[-1]
                title = link["text"] or filename.replace(".mid", "").replace("_", " ").title()
                # Build full download URL
                if link["href"].startswith("http"):
                    dl_url = link["href"]
                elif link["href"].startswith("/"):
                    dl_url = f"https://www.midiworld.com{link['href']}"
                else:
                    dl_url = f"https://www.midiworld.com/{link['href']}"

                pieces.append({
                    "filename": filename,
                    "title": title,
                    "url": dl_url,
                    "composer": comp_name,
                })

            if pieces:
                _library_cache[comp_name] = pieces
                log.info("Library: %s — %d pieces", comp_name, len(pieces))
        except Exception as exc:
            log.warning("Library: failed to scrape %s: %s", comp_name, exc)

    return _library_cache


def download_from_library(composer: str, filename: str, log: logging.Logger) -> Path | None:
    """Download a specific MIDI from the library by composer and filename."""
    library = get_library(log)
    pieces = library.get(composer, [])
    for piece in pieces:
        if piece["filename"] == filename:
            return _download_midi(piece["url"], filename, log)
    return None


def _extract_identifiers(filename: str) -> list[str]:
    """Extract searchable identifiers from a PDF/score filename.

    E.g., 'Prelude_in_C_Major_BWV_846.pdf' → ['bwv846', 'prelude c major']
    """
    stem = Path(filename).stem.lower()
    # Replace underscores/hyphens with spaces
    clean = re.sub(r"[_\-]+", " ", stem)

    identifiers = []

    # Extract BWV/Op/K numbers
    bwv = re.search(r"bwv\s*(\d+)", clean)
    if bwv:
        identifiers.append(f"bwv{bwv.group(1)}")

    opus = re.search(r"op\.?\s*(\d+)\s*(?:no\.?\s*(\d+))?", clean)
    if opus:
        op_str = f"op{opus.group(1)}"
        if opus.group(2):
            op_str += f"no{opus.group(2)}"
        identifiers.append(op_str)

    k_num = re.search(r"\bk\.?\s*(\d+)", clean)
    if k_num:
        identifiers.append(f"k{k_num.group(1)}")

    # Add the full cleaned name for fuzzy matching
    identifiers.append(clean)

    # Add individual notable words
    for keyword in ["moonlight", "pathetique", "fur elise", "elise",
                     "gymnopedie", "gnossienne", "clair de lune",
                     "alla turca", "revolutionary", "raindrop",
                     "tristesse", "anna magdalena", "morning mood"]:
        if keyword in clean:
            identifiers.append(keyword)

    return identifiers


def _detect_composer(filename: str) -> str | None:
    """Try to detect composer from filename or parent directory."""
    path = Path(filename)
    parts = [path.stem.lower(), path.parent.name.lower()]
    full = " ".join(parts)

    for name, alias in COMPOSER_ALIASES.items():
        if name in full:
            return alias

    return None


def lookup_midi(input_file: str, log: logging.Logger) -> Path | None:
    """Try to find a reference MIDI for the given score file.

    Returns the downloaded MIDI path, or None if not found.
    """
    identifiers = _extract_identifiers(input_file)
    composer = _detect_composer(input_file)
    log.info("MIDI lookup: identifiers=%s, composer=%s", identifiers, composer)

    # Search known MIDIs by identifier
    for ident in identifiers:
        if ident in KNOWN_MIDIS:
            comp_dir, midi_file = KNOWN_MIDIS[ident]
            url = f"{MIDIWORLD_BASE}/{comp_dir}/{midi_file}"
            log.info("MIDI lookup: found known match '%s' → %s", ident, url)
            return _download_midi(url, midi_file, log)

    # Try constructing a URL from BWV/opus number + composer
    if composer:
        for ident in identifiers:
            if re.match(r"^bwv\d+$", ident):
                url = f"{MIDIWORLD_BASE}/{composer}/{ident}.mid"
                result = _download_midi(url, f"{ident}.mid", log)
                if result:
                    return result

    log.info("MIDI lookup: no reference MIDI found")
    return None


def _download_midi(url: str, filename: str, log: logging.Logger) -> Path | None:
    """Download a MIDI file from URL. Returns path or None on failure."""
    output_dir = OUTPUT_MIDI_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    dest = output_dir / f"ref_{filename}"

    # Check if already cached AND valid
    if dest.exists():
        header = dest.read_bytes()[:4]
        if header == b"MThd":
            log.info("MIDI lookup: using cached %s", dest.name)
            return dest
        else:
            # Bad cached file — delete and re-download
            dest.unlink()
            log.info("MIDI lookup: deleted bad cached %s", dest.name)

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MeinMSC/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status == 200:
                data = resp.read()
                # Validate: real MIDI files start with "MThd"
                if len(data) < 100 or data[:4] != b"MThd":
                    log.warning("MIDI lookup: %s is not a valid MIDI file (got %d bytes, header=%s)",
                                filename, len(data), data[:4])
                    return None
                dest.write_bytes(data)
                log.info("MIDI lookup: downloaded %s (%d bytes)", dest.name, len(data))
                return dest
    except (urllib.error.HTTPError, urllib.error.URLError, OSError) as exc:
        log.warning("MIDI lookup: download failed for %s: %s", url, exc)

    return None


def smart_search(query: str, log: logging.Logger) -> Path | None:
    """Smart MIDI search — tries multiple strategies to find any classical piece.

    Strategy order:
    1. Known MIDI database (exact match)
    2. Library fuzzy title match
    3. Construct URLs from composer + common naming patterns on midiworld.com
    """
    # Strategy 1: Known database
    midi_path = lookup_midi(query, log)
    if midi_path:
        return midi_path

    q_lower = query.lower().strip()
    log.info("Smart search: trying library for '%s'", query)

    # Strategy 2: Library fuzzy match (word overlap scoring)
    library = get_library(log)
    q_words = set(re.findall(r'[a-z]+', q_lower))

    best_match = None
    best_score = 0
    detected_composer = _detect_composer(query)

    for composer, pieces in library.items():
        composer_words = set(re.findall(r'[a-z]+', composer.lower()))
        composer_match = bool(q_words & composer_words)

        # If user specified a composer, skip non-matching composers
        if detected_composer and not composer_match:
            continue

        composer_bonus = 3 if composer_match else 0

        for p in pieces:
            title_words = set(re.findall(r'[a-z]+', p["title"].lower()))
            file_words = set(re.findall(r'[a-z]+', p["filename"].lower()))
            all_words = title_words | file_words
            overlap = len(q_words & all_words) + composer_bonus

            # Bonus for number matches (opus, no, bwv)
            q_nums = set(re.findall(r'\d+', q_lower))
            t_nums = set(re.findall(r'\d+', p["title"].lower() + " " + p["filename"].lower()))
            num_overlap = len(q_nums & t_nums)
            score = overlap + num_overlap * 2

            if score > best_score and score >= 2:
                best_score = score
                best_match = (composer, p)

    if best_match:
        composer, p = best_match
        log.info("Smart search: library match '%s' by %s (score=%d)", p["title"], composer, best_score)
        midi_path = download_from_library(composer, p["filename"], log)
        if midi_path:
            return midi_path

    # Strategy 3: Try constructing midiworld URLs from composer name
    composer = _detect_composer(query)
    if composer:
        # Try common filename patterns
        clean = re.sub(r'[^a-z0-9\s]', '', q_lower)
        words = clean.split()
        # Remove composer name from words
        words = [w for w in words if w not in COMPOSER_ALIASES]

        # Try BWV/Op patterns
        bwv = re.search(r'bwv\s*(\d+)', q_lower)
        if bwv:
            for pattern in [f"bwv{bwv.group(1)}.mid", f"bwv{bwv.group(1)}pre.mid"]:
                url = f"{MIDIWORLD_BASE}/{composer}/{pattern}"
                result = _download_midi(url, pattern, log)
                if result:
                    return result

        opus = re.search(r'op\.?\s*(\d+).*?no\.?\s*(\d+)', q_lower)
        if opus:
            op, no = opus.group(1), opus.group(2)
            # Try various naming conventions
            for pattern in [f"op{op}no{no}.mid", f"op{op}_{no}.mid", f"op{op}-{no}.mid"]:
                url = f"{MIDIWORLD_BASE}/{composer}/{pattern}"
                result = _download_midi(url, pattern, log)
                if result:
                    return result

    # Strategy 4: Search bitmidi.com
    log.info("Smart search: trying bitmidi.com for '%s'", query)
    midi_path = _search_bitmidi(query, log)
    if midi_path:
        return midi_path

    # Strategy 5: AI-assisted search — ask LLM to suggest MIDI filenames/URLs
    log.info("Smart search: trying AI-assisted search for '%s'", query)
    midi_path = _ai_assisted_search(query, log)
    if midi_path:
        return midi_path

    log.info("Smart search: no MIDI found for '%s'", query)
    return None


def _search_bitmidi(query: str, log: logging.Logger) -> Path | None:
    """Search bitmidi.com for a MIDI file. Returns first valid result."""
    results = _search_bitmidi_multi(query, log, limit=1)
    if results:
        return _download_midi(results[0]["url"], f"bitmidi_{results[0]['filename']}", log)
    return None


def _search_bitmidi_multi(query: str, log: logging.Logger, limit: int = 8) -> list[dict]:
    """Search bitmidi.com, return multiple candidates with metadata."""
    try:
        q = query.lower().replace(" ", "+")
        search_url = f"https://bitmidi.com/search?q={q}"
        req = urllib.request.Request(search_url, headers={"User-Agent": "MeinMSC/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("utf-8")

        links = re.findall(r'href="(/[^"]+?-mid)"', html)
        if not links:
            log.info("bitmidi: no results for '%s'", query)
            return []

        # Extract download URLs directly from search page JSON data
        # bitmidi embeds downloadUrl in the search page HTML
        all_downloads = re.findall(r'"downloadUrl":"(/uploads/\d+\.mid)"', html)
        all_slugs = [l.strip("/").replace("-mid", "") for l in links]

        candidates = []
        for i, link in enumerate(links[:limit]):
            title = link.strip("/").replace("-mid", "").replace("-", " ").title()
            filename = link.strip("/").replace("-mid", ".mid")

            # Try to get download URL from search page first
            if i < len(all_downloads):
                dl_url = f"https://bitmidi.com{all_downloads[i]}"
            else:
                # Fallback: fetch individual page
                try:
                    piece_url = f"https://bitmidi.com{link}"
                    req2 = urllib.request.Request(piece_url, headers={"User-Agent": "MeinMSC/1.0"})
                    with urllib.request.urlopen(req2, timeout=5) as resp2:
                        page = resp2.read().decode("utf-8")
                    downloads = re.findall(r'"downloadUrl":"(/uploads/\d+\.mid)"', page)
                    if not downloads:
                        continue
                    dl_url = f"https://bitmidi.com{downloads[0]}"
                except Exception:
                    continue

            candidates.append({
                "title": title,
                "filename": filename,
                "url": dl_url,
                "source": "bitmidi",
            })

        log.info("bitmidi: found %d candidates for '%s'", len(candidates), query)
        return candidates

    except Exception as exc:
        log.warning("bitmidi multi-search failed: %s", exc)
        return []


def _quick_analyze_midi(midi_path: Path, log: logging.Logger) -> dict:
    """Quick MIDI analysis — track count + instruments without full parse."""
    import mido
    try:
        mid = mido.MidiFile(str(midi_path))
        instruments = []
        for track in mid.tracks:
            for msg in track:
                if msg.type == "program_change":
                    from api.services.midi_parser import GM_INSTRUMENTS
                    name = GM_INSTRUMENTS[msg.program] if 0 <= msg.program < 128 else f"Program {msg.program}"
                    if name not in instruments:
                        instruments.append(name)

        note_tracks = sum(1 for t in mid.tracks if any(m.type == "note_on" for m in t))
        return {
            "track_count": note_tracks,
            "instruments": instruments,
            "duration": round(mid.length, 1),
        }
    except Exception as exc:
        log.warning("Quick analyze failed for %s: %s", midi_path, exc)
        return {"track_count": 0, "instruments": [], "duration": 0}


def search_multi(query: str, log: logging.Logger) -> list[dict]:
    """Search multiple sources, return candidates with metadata for user selection.

    For known/exact matches, returns a single-item list (auto-play).
    For fuzzy/bitmidi matches, returns multiple candidates.
    """
    # Strategy 1: Known DB exact match → auto-play (single result)
    midi_path = lookup_midi(query, log)
    if midi_path:
        info = _quick_analyze_midi(midi_path, log)
        return [{
            "title": Path(midi_path).stem.replace("_", " ").replace("-", " ").title(),
            "filename": Path(midi_path).name,
            "source": "known",
            "midi_path": str(midi_path),
            "auto_play": True,
            **info,
        }]

    # Strategy 2: bitmidi multi-results — return titles only, don't download yet
    candidates = _search_bitmidi_multi(query, log, limit=6)

    results = []
    for c in candidates:
        results.append({
            **c,
            "midi_path": "",  # not downloaded yet
            "auto_play": False,
            "track_count": 0,
            "instruments": [],
            "duration": 0,
        })

    if results:
        log.info("search_multi: %d candidates for '%s'", len(results), query)

    return results


def _ai_assisted_search(query: str, log: logging.Logger) -> Path | None:
    """Use AI to find a MIDI file by suggesting download URLs to try."""
    import os
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        return None

    try:
        from openai import OpenAI
        client = OpenAI()

        # Get list of composers we have in library
        library = get_library(log)
        composers = list(library.keys())

        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "user",
                "content": f"""I need to find a free MIDI file for: "{query}"

Our MIDI library has these composers: {', '.join(composers)}

Suggest 3-5 possible download URLs to try. Use these URL patterns:
- https://www.midiworld.com/midis/other/{{composer}}/{{filename}}.mid

Also suggest alternative piece names or similar pieces by composers we have, in case the exact piece isn't available.

Reply in JSON only (no markdown):
{{
  "urls": ["url1", "url2", ...],
  "alternatives": [
    {{"query": "search query", "reason": "why this is similar"}}
  ]
}}"""
            }],
            max_tokens=300,
            temperature=0.3,
        )

        import json
        text = resp.choices[0].message.content.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
        if text.endswith("```"):
            text = text.rsplit("```", 1)[0]
        start = text.find("{")
        if start > 0:
            text = text[start:]
        data = json.loads(text)

        # Try each suggested URL
        for url in data.get("urls", []):
            if not url.endswith(".mid"):
                continue
            filename = url.split("/")[-1]
            log.info("AI search: trying %s", url)
            result = _download_midi(url, filename, log)
            if result:
                return result

        # Try alternative pieces via our existing search
        for alt in data.get("alternatives", []):
            alt_query = alt.get("query", "")
            if alt_query and alt_query.lower() != query.lower():
                log.info("AI search: trying alternative '%s'", alt_query)
                result = lookup_midi(alt_query, log)
                if result:
                    return result

    except Exception as exc:
        log.warning("AI-assisted search failed: %s", exc)

    return None


def run(job_id: str, input_file: str, log: logging.Logger) -> list[str]:
    """Look up a reference MIDI for the given score, render to WAV.

    Returns list of artifact paths, or empty list if not found.
    """
    ref_midi = lookup_midi(input_file, log)
    if not ref_midi:
        return []

    artifacts = [str(ref_midi)]

    # Render to WAV via FluidSynth
    try:
        from api.workers.render_worker import run as run_render
        render_id = f"{job_id}_ref"
        render_artifacts = run_render(render_id, str(ref_midi), log)
        artifacts.extend(render_artifacts)
    except Exception as exc:
        log.warning("MIDI lookup: render failed: %s", exc)

    # Run quality analysis
    try:
        from api.workers.analysis_worker import run as run_analysis
        analysis_artifacts = run_analysis(f"{job_id}_ref", str(ref_midi), log)
        artifacts.extend(analysis_artifacts)
    except Exception as exc:
        log.warning("MIDI lookup: analysis failed: %s", exc)

    return artifacts
