"""MIDI API — search, upload, parse, serve."""

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse

from api.config import OUTPUT_MIDI_DIR
from api.services.database import save_piece, get_piece, record_play, get_recent_unique
from api.services.midi_parser import parse_midi_to_events
from api.services.music_info import get_background, generate_cover, list_styles
from api.services.recommender import recommend
from api.workers.midi_lookup_worker import get_library, download_from_library, smart_search, search_multi

import logging
log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/midi", tags=["midi"])


def _lazy_copy_from_nas(piece: dict, log) -> Path | None:
    """Copy MIDI from NAS to local disk on first play."""
    nas_path = piece.get("nas_path", "")
    if not nas_path:
        return None
    src = Path(nas_path)
    if not src.exists():
        log.warning("NAS file not reachable: %s", nas_path)
        return None
    OUTPUT_MIDI_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUTPUT_MIDI_DIR / src.name
    # Avoid name collision
    if dest.exists():
        dest = OUTPUT_MIDI_DIR / f"{piece['id']}_{src.name}"
    shutil.copy2(str(src), str(dest))
    # Update midi_path in DB
    from api.services.database import _get_conn
    conn = _get_conn()
    conn.execute("UPDATE pieces SET midi_path = ? WHERE id = ?", (str(dest), piece["id"]))
    conn.commit()
    log.info("Lazy copy: %s -> %s", src.name, dest)
    return dest


def _save_and_return(midi_path: Path, source: str = "search") -> dict:
    """Parse MIDI, save to DB, record play, return response."""
    events = parse_midi_to_events(midi_path)
    piece_id = uuid.uuid4().hex[:12]
    # Extract composer from title
    title_parts = events["meta"]["title"].split(" ")
    composer = title_parts[0] if title_parts[0] != "Ref" else (title_parts[1] if len(title_parts) > 1 else "")
    meta_with_composer = {**events["meta"], "composer": composer}
    save_piece(piece_id, meta_with_composer, str(midi_path), source)
    record_play(piece_id)
    return {"id": piece_id, **events}


def _audio_to_midi(audio_path: Path, file_id: str, log) -> Path | None:
    """Convert audio file to MIDI using Basic Pitch (optional dependency)."""
    try:
        from basic_pitch.inference import predict
        from basic_pitch import ICASSP_2022_MODEL_PATH
    except ImportError:
        log.warning("basic-pitch not installed. Install with: uv pip install 'meinmsc[audio]'")
        return None
    try:

        log.info("Basic Pitch: converting %s to MIDI...", audio_path.name)
        model_output, midi_data, note_events = predict(str(audio_path))

        midi_path = OUTPUT_MIDI_DIR / f"upload_{file_id}.mid"
        midi_data.write(str(midi_path))
        log.info("Basic Pitch: saved %s (%d bytes)", midi_path.name, midi_path.stat().st_size)
        return midi_path
    except Exception as exc:
        log.warning("Basic Pitch failed: %s", exc)
        return None


@router.get("/search")
async def search_midi(q: str):
    """Search for a MIDI by piece name, download it, return parsed events."""
    midi_path = smart_search(q, log)
    if not midi_path:
        raise HTTPException(404, f"No MIDI found for: {q}. Try a different name or upload a .mid file.")
    try:
        return _save_and_return(midi_path, "search")
    except Exception as exc:
        log.warning("MIDI parse failed for %s: %s", midi_path, exc)
        raise HTTPException(404, f"Downloaded file for '{q}' is not a valid MIDI. Try a different name.")


@router.post("/upload")
async def upload_midi(file: UploadFile):
    """Upload a MIDI file and return parsed events."""
    if not file.filename:
        raise HTTPException(400, "No file provided")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".mid", ".midi", ".wav", ".mp3"):
        raise HTTPException(422, f"Unsupported format: {suffix}. Upload .mid, .wav, or .mp3 files.")

    OUTPUT_MIDI_DIR.mkdir(parents=True, exist_ok=True)
    file_id = uuid.uuid4().hex[:12]

    if suffix in (".wav", ".mp3"):
        # Save audio file, then convert to MIDI via Basic Pitch
        from api.config import INPUT_AUDIO_DIR
        INPUT_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        audio_path = INPUT_AUDIO_DIR / f"upload_{file_id}{suffix}"
        with open(audio_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        import asyncio
        loop = asyncio.get_event_loop()
        midi_path = await loop.run_in_executor(None, lambda: _audio_to_midi(audio_path, file_id, log))
        if not midi_path:
            raise HTTPException(500, "Audio to MIDI conversion failed. Install basic-pitch: uv pip install 'meinmsc[audio]'")
        return _save_and_return(midi_path, "upload_audio")
    else:
        dest = OUTPUT_MIDI_DIR / f"upload_{file_id}{suffix}"
        with open(dest, "wb") as f:
            shutil.copyfileobj(file.file, f)
        return _save_and_return(dest, "upload")


@router.get("/library/browse")
async def browse_library(mode: str = "source"):
    """Browse library by source, composer, or instrument."""
    from api.services.database import browse_by_source, browse_by_composer, browse_by_instrument
    if mode == "source":
        return {"mode": "source", "groups": browse_by_source()}
    elif mode == "composer":
        return {"mode": "composer", "eras": browse_by_composer()}
    elif mode == "instrument":
        return {"mode": "instrument", "groups": browse_by_instrument()}
    else:
        raise HTTPException(400, f"Invalid browse mode: {mode}")


@router.get("/library/search")
async def search_library_endpoint(
    q: str = "",
    source_key: str = "",
    composer: str = "",
    era: str = "",
    instrument: str = "",
    dedupe: bool = True,
    sort: str = "rank",
    order: str = "asc",
    limit: int = 50,
    offset: int = 0,
):
    """Search library with FTS5 + filters."""
    from api.services.database import search_library_fts
    return search_library_fts(
        q=q, source_key=source_key, composer=composer, era=era,
        instrument=instrument, dedupe=dedupe, sort=sort, order=order,
        limit=limit, offset=offset,
    )


@router.get("/library/group/{group_id}")
async def get_piece_group(group_id: str):
    """Get all versions of a piece."""
    from api.services.database import get_group_versions
    pieces = get_group_versions(group_id)
    if not pieces:
        raise HTTPException(404, "Group not found")
    return {"group_id": group_id, "pieces": pieces}


@router.get("/{midi_id}/events")
async def get_events(midi_id: str):
    """Return parsed note events for a previously loaded MIDI."""
    piece = get_piece(midi_id)
    if not piece:
        raise HTTPException(404, "MIDI not found")
    path = Path(piece["midi_path"])
    # Lazy copy from NAS if pending
    if piece["midi_path"] == "pending" or not path.exists():
        path = _lazy_copy_from_nas(piece, log)
        if not path:
            raise HTTPException(503, "MIDI file not available. Network library may be offline.")
    result = parse_midi_to_events(path)
    # Enrich with DB metadata
    result["meta"]["composer"] = piece.get("composer", "")
    return result


@router.get("/{midi_id}/file")
async def get_file(midi_id: str):
    """Serve the raw MIDI file for browser download/playback."""
    piece = get_piece(midi_id)
    if not piece:
        raise HTTPException(404, "MIDI not found")
    path = Path(piece["midi_path"])
    if piece["midi_path"] == "pending" or not path.exists():
        path = _lazy_copy_from_nas(piece, log)
        if not path:
            raise HTTPException(503, "MIDI file not available. Network library may be offline.")
    return FileResponse(path, media_type="audio/midi", filename=path.name)


@router.get("/library")
async def get_midi_library():
    """Browse the full MIDI library by composer."""
    return get_library(log)


@router.post("/library/play")
async def play_from_library(body: dict):
    """Download and parse a specific piece from the library."""
    composer = body.get("composer", "")
    filename = body.get("filename", "")
    if not composer or not filename:
        raise HTTPException(400, "composer and filename are required")
    midi_path = download_from_library(composer, filename, log)
    if not midi_path:
        raise HTTPException(404, f"Could not download {filename}")
    return _save_and_return(midi_path, "library")


@router.get("/search-multi")
async def search_midi_multi(q: str):
    """Search and return multiple candidates for user selection."""
    import asyncio
    from api.services.recommender import rank_candidates
    loop = asyncio.get_event_loop()
    candidates = await loop.run_in_executor(None, lambda: search_multi(q, log))

    if not candidates:
        raise HTTPException(404, f"No MIDI found for: {q}")

    # If single exact match, auto-play
    if len(candidates) == 1 and candidates[0].get("auto_play"):
        return _save_and_return(Path(candidates[0]["midi_path"]), candidates[0].get("source", "search"))

    # AI rank the candidates
    try:
        candidates = await loop.run_in_executor(None, lambda: rank_candidates(q, candidates))
    except Exception:
        pass  # ranking is optional

    return {"candidates": candidates}


@router.get("/search-smart")
async def search_smart(q: str, limit: int = 10):
    """Smart search: FTS → nano extraction → bitmidi fallback."""
    import asyncio
    from api.services.database import search_for_rag

    query = q.strip()
    if not query:
        raise HTTPException(400, "Query is required")

    # Strategy 1: direct FTS on 134K library
    fts_results = search_for_rag(keyword=query, limit=limit)
    if len(fts_results) > 3:
        return {"total": len(fts_results), "pieces": fts_results, "source": "fts"}

    # Strategy 2: nano LLM extraction → structured FTS
    # Also runs when FTS returns ≤3 (might be incomplete)
    try:
        from api.services.recommender import _route_and_extract
        extraction = _route_and_extract(query)
        composer = extraction.get("composer")
        keyword = extraction.get("keyword")

        if composer or keyword:
            kw_variants = []
            if keyword:
                import re
                # Convert ordinal words to digits: "Seventh Symphony" → "7 Symphony"
                _ORDINALS = {
                    'first': '1', 'second': '2', 'third': '3', 'fourth': '4',
                    'fifth': '5', 'sixth': '6', 'seventh': '7', 'eighth': '8',
                    'ninth': '9', 'tenth': '10', 'eleventh': '11', 'twelfth': '12',
                }
                kw_num = keyword
                for word, digit in _ORDINALS.items():
                    kw_num = re.sub(rf'\b{word}\b', digit, kw_num, flags=re.IGNORECASE)
                kw_variants.append(keyword)
                if kw_num != keyword:
                    kw_variants.append(kw_num)
                collapsed = keyword.replace(" ", "")
                if collapsed != keyword:
                    kw_variants.append(collapsed)
                if keyword.endswith("s") and len(keyword) > 4:
                    kw_variants.append(keyword[:-1])
                # For long keywords, try individual significant tokens
                # e.g. "Violin Partita No 2 BWV 1004 Chaconne" → try "BWV 1004", "Chaconne"
                tokens = keyword.split()
                if len(tokens) > 3:
                    # Try catalog numbers (BWV/Op/K/RV + number)
                    cat_match = re.search(r'\b(BWV|Op|K|RV|HWV|Wq|D|S)\s*\.?\s*(\d+)', keyword, re.IGNORECASE)
                    if cat_match:
                        cat = cat_match.group(0).replace(" ", "")
                        kw_variants.append(cat)
                        kw_variants.append(cat_match.group(0))
                    # Try each long token individually (skip noise like "No", "2")
                    for tok in tokens:
                        if len(tok) > 4 and tok.lower() not in ('violin', 'piano', 'cello', 'flute', 'minor', 'major', 'partita', 'sonata', 'suite', 'concerto'):
                            kw_variants.append(tok)

            for kw in kw_variants:
                results = search_for_rag(composer=composer or "", keyword=kw, limit=limit)
                if results:
                    return {"total": len(results), "pieces": results, "source": "nano"}

            if composer:
                results = search_for_rag(composer=composer, limit=limit)
                if results:
                    return {"total": len(results), "pieces": results, "source": "nano"}
    except Exception:
        pass

    # If FTS had some results but nano didn't improve, use FTS results
    if fts_results:
        return {"total": len(fts_results), "pieces": fts_results, "source": "fts"}

    # Strategy 3: bitmidi external search
    loop = asyncio.get_event_loop()
    try:
        candidates = await loop.run_in_executor(
            None, lambda: search_multi(query, log)
        )
        if candidates:
            return {"total": len(candidates), "pieces": candidates, "source": "bitmidi"}
    except Exception:
        pass

    raise HTTPException(404, f"No results found for: {query}")


@router.post("/play-candidate")
async def play_candidate(body: dict):
    """Download and play a specific candidate from search-multi results."""
    import asyncio
    midi_path = body.get("midi_path", "")
    url = body.get("url", "")
    filename = body.get("filename", "")
    source = body.get("source", "search")

    # If already downloaded, use it
    if midi_path:
        path = Path(midi_path)
        if path.exists():
            return _save_and_return(path, source)

    # Otherwise download from URL
    if not url or not filename:
        raise HTTPException(400, "url and filename are required")

    from api.workers.midi_lookup_worker import _download_midi
    loop = asyncio.get_event_loop()
    path = await loop.run_in_executor(
        None, lambda: _download_midi(url, f"bitmidi_{filename}", log)
    )
    if not path:
        raise HTTPException(404, "Failed to download MIDI file")
    return _save_and_return(path, source)


@router.get("/recent")
async def recent_pieces():
    """Get recently played pieces (deduplicated)."""
    return get_recent_unique(10)


@router.post("/recommend")
async def recommend_music(body: dict):
    """AI-powered music recommendation based on mood/preference."""
    message = body.get("message", "")
    provider = body.get("provider", "openai")
    if not message:
        raise HTTPException(400, "Message is required")
    return recommend(message, provider)


@router.post("/background")
async def get_piece_background(body: dict):
    """Get historical background for a music piece."""
    import asyncio
    title = body.get("title", "")
    composer = body.get("composer", "")
    provider = body.get("provider", "openai")
    if not title:
        raise HTTPException(400, "title is required")
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, lambda: get_background(title, composer, provider))


@router.post("/cover")
async def generate_piece_cover(body: dict):
    """Generate AI cover art for a music piece."""
    import asyncio
    title = body.get("title", "")
    composer = body.get("composer", "")
    mood = body.get("mood", "")
    user_query = body.get("user_query", "")
    style = body.get("style", "oil_painting")
    provider = body.get("provider", "openai")
    if not title:
        raise HTTPException(400, "title is required")
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None, lambda: generate_cover(title, composer, mood, user_query, style, provider)
    )


@router.get("/cover/{filename}")
async def serve_cover(filename: str):
    """Serve a cached cover image."""
    from api.services.music_info import CACHE_DIR
    path = CACHE_DIR / filename
    if not path.exists():
        raise HTTPException(404, "Cover not found")
    return FileResponse(path, media_type="image/png")


@router.get("/styles")
async def get_image_styles():
    """List available cover art styles."""
    return list_styles()


@router.post("/render-hq")
async def render_high_quality(body: dict):
    """Render MIDI to high-quality WAV using FluidSynth + SoundFont."""
    import asyncio
    piece_id = body.get("piece_id", "")
    instrument = body.get("instrument", None)  # GM program number or None for original
    if not piece_id:
        raise HTTPException(400, "piece_id is required")

    piece = get_piece(piece_id)
    if not piece:
        raise HTTPException(404, "Piece not found")

    midi_path = Path(piece["midi_path"])
    if not midi_path.exists():
        raise HTTPException(404, "MIDI file missing")

    loop = asyncio.get_event_loop()
    wav_path = await loop.run_in_executor(None, lambda: _render_fluidsynth(midi_path, piece_id, log, instrument))
    if not wav_path:
        raise HTTPException(500, "Render failed")

    return {"wav_url": f"/api/midi/audio/{wav_path.name}"}


@router.get("/audio/{filename}")
async def serve_audio(filename: str):
    """Serve rendered WAV file."""
    from api.config import OUTPUT_AUDIO_DIR
    path = OUTPUT_AUDIO_DIR / filename
    if not path.exists():
        raise HTTPException(404, "Audio not found")
    return FileResponse(path, media_type="audio/wav", filename=filename)


def _convert_midi_to_musicxml(midi_path: Path, piece_id: str) -> dict:
    """Convert MIDI to MusicXML + time map. Runs in thread executor."""
    import json
    from music21 import converter as m21_converter
    from api.config import MUSICXML_CACHE_DIR

    score = m21_converter.parse(str(midi_path))

    # Write MusicXML directly to cache path (avoids temp file)
    cache_xml = MUSICXML_CACHE_DIR / f"{piece_id}.musicxml"
    cache_tm = MUSICXML_CACHE_DIR / f"{piece_id}.timemap.json"
    score.write("musicxml", fp=str(cache_xml))
    xml_string = cache_xml.read_text(encoding="utf-8")

    # Build time map (pass midi_path so we use the same tempo as the player)
    time_map = _build_time_map(score, midi_path)
    cache_tm.write_text(json.dumps(time_map), encoding="utf-8")

    return {"musicxml": xml_string, "time_map": time_map}


def _build_time_map(score, midi_path: Path) -> list[dict]:
    """Build time map from music21 score for OSMD cursor sync.

    Uses the MIDI file's tempo (via mido) to match the frontend playback
    timing, which also uses mido's single-tempo tick-to-second conversion.
    """
    import mido

    # Read the same tempo value the MIDI parser uses (last set_tempo event)
    mid = mido.MidiFile(str(midi_path))
    tempo_us = 500_000  # default 120 BPM
    for track in mid.tracks:
        for msg in track:
            if msg.type == "set_tempo":
                tempo_us = msg.tempo
    bpm = 60_000_000 / tempo_us
    sec_per_ql = 60.0 / bpm  # seconds per quarter-length

    flat = score.flatten()

    # Deduplicate by offset — multiple notes at same offset = chord, one cursor step
    # Use el.offset directly (Fraction) for exact hash equality
    seen_offsets = set()
    step_index = 0
    time_map = []

    for el in flat.notesAndRests:
        offset = el.offset  # Fraction — hashable and exact
        if offset in seen_offsets:
            continue
        seen_offsets.add(offset)

        time_map.append({
            "time": float(offset),
            "seconds": float(offset) * sec_per_ql,
            "measure": el.measureNumber if hasattr(el, "measureNumber") else 0,
            "cursor_step": step_index,
        })
        step_index += 1

    # Sort by seconds for binary search on the frontend
    time_map.sort(key=lambda x: x["seconds"])
    return time_map


def _render_fluidsynth(midi_path: Path, piece_id: str, log, instrument: int | None = None) -> Path | None:
    """Render MIDI to WAV using FluidSynth. Optionally override all instruments."""
    import subprocess
    import mido
    from api.config import FLUIDSYNTH_BIN, SOUNDFONT_PATH, OUTPUT_AUDIO_DIR

    if not FLUIDSYNTH_BIN.exists():
        log.warning("FluidSynth not found at %s", FLUIDSYNTH_BIN)
        return None
    if not SOUNDFONT_PATH.exists():
        log.warning("SoundFont not found at %s", SOUNDFONT_PATH)
        return None

    OUTPUT_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    suffix = f"_inst{instrument}" if instrument is not None else ""
    wav_path = OUTPUT_AUDIO_DIR / f"{piece_id}_hq{suffix}.wav"

    # Skip if already rendered
    if wav_path.exists():
        return wav_path

    # If instrument override, create a modified MIDI
    render_midi = midi_path
    if instrument is not None:
        import tempfile
        mid = mido.MidiFile(str(midi_path))

        for track in mid.tracks:
            # Find all channels with notes in this track
            note_channels = set(m.channel for m in track if m.type == "note_on" and m.velocity > 0)
            if not note_channels:
                continue

            # Replace existing program_change events
            has_pc = False
            for i, msg in enumerate(track):
                if msg.type == "program_change":
                    track[i] = msg.copy(program=instrument)
                    has_pc = True

            # If no program_change exists, insert one at the start for each channel
            if not has_pc:
                inserts = []
                for ch in sorted(note_channels):
                    inserts.append(mido.Message("program_change", program=instrument, channel=ch, time=0))
                for pc in reversed(inserts):
                    track.insert(0, pc)

        tmp = tempfile.NamedTemporaryFile(suffix=".mid", delete=False)
        tmp.close()
        mid.save(tmp.name)
        render_midi = Path(tmp.name)
        log.info("FluidSynth: overriding all instruments to program %d", instrument)

    cmd = [
        str(FLUIDSYNTH_BIN), "-ni",
        "-g", "1.0",           # gain: 1.0 avoids clipping (was 2.0)
        "-C", "0",             # chorus off — removes background hum
        "-R", "1",             # reverb on  — keeps natural space
        "-r", "44100",
        "-F", str(wav_path),
        str(SOUNDFONT_PATH), str(render_midi),
    ]
    log.info("FluidSynth rendering: %s", midi_path.name)
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

    # Cleanup temp file (ignore if locked on Windows)
    if instrument is not None and render_midi != midi_path:
        try:
            render_midi.unlink(missing_ok=True)
        except PermissionError:
            pass

    if result.returncode != 0:
        log.warning("FluidSynth failed: %s", result.stderr[:200])
        return None

    log.info("Rendered: %s (%d KB)", wav_path.name, wav_path.stat().st_size // 1024)
    return wav_path


@router.get("/{midi_id}/musicxml")
async def get_musicxml(midi_id: str):
    """Convert MIDI to MusicXML + time map for sheet music display."""
    # Check if music21 is available
    try:
        from music21 import converter as m21_converter
    except ImportError:
        raise HTTPException(501, "Sheet music not available. Install music21: uv pip install 'meinmsc[notation]'")

    piece = get_piece(midi_id)
    if not piece:
        raise HTTPException(404, "Piece not found")

    # Drum-only check (done before NAS copy — avoids unnecessary network I/O
    # for pieces we already know are percussion-only from import metadata)
    if piece.get("is_drum_only"):
        raise HTTPException(422, "Notation not available for percussion tracks")

    # Resolve MIDI path
    midi_path = Path(piece["midi_path"])
    if piece["midi_path"] == "pending" or not midi_path.exists():
        midi_path = _lazy_copy_from_nas(piece, log)
        if not midi_path:
            raise HTTPException(503, "MIDI file not available. Network library may be offline.")

    # Check cache
    from api.config import MUSICXML_CACHE_DIR
    import json
    cache_xml = MUSICXML_CACHE_DIR / f"{midi_id}.musicxml"
    cache_tm = MUSICXML_CACHE_DIR / f"{midi_id}.timemap.json"
    if cache_xml.exists() and cache_tm.exists():
        return {
            "musicxml": cache_xml.read_text(encoding="utf-8"),
            "time_map": json.loads(cache_tm.read_text(encoding="utf-8")),
        }

    # Convert in thread executor (CPU-bound, 2-10 seconds)
    import asyncio
    loop = asyncio.get_event_loop()
    try:
        result = await loop.run_in_executor(
            None, lambda: _convert_midi_to_musicxml(midi_path, midi_id)
        )
    except Exception as exc:
        log.warning("MusicXML conversion failed for %s: %s", midi_id, exc)
        raise HTTPException(500, f"Failed to generate notation: {exc}")

    return result
