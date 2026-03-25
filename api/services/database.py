"""SQLite database service for persistent storage.

Stores pieces, playlists, playlist items, and play history.
"""

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "meinmsc.db"

_local = threading.local()


def _get_conn() -> sqlite3.Connection:
    if not hasattr(_local, "conn"):
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _local.conn = sqlite3.connect(str(DB_PATH))
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
    return _local.conn


def init_db():
    conn = _get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS pieces (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            composer TEXT DEFAULT '',
            duration REAL DEFAULT 0,
            tempo INTEGER DEFAULT 120,
            key_signature TEXT DEFAULT 'C',
            time_signature TEXT DEFAULT '4/4',
            track_count INTEGER DEFAULT 1,
            midi_path TEXT NOT NULL,
            cover_path TEXT,
            background TEXT,
            source TEXT DEFAULT 'search',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS playlists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS playlist_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            playlist_id INTEGER NOT NULL,
            piece_id TEXT NOT NULL,
            position INTEGER NOT NULL DEFAULT 0,
            added_at TEXT NOT NULL,
            FOREIGN KEY (playlist_id) REFERENCES playlists(id) ON DELETE CASCADE,
            FOREIGN KEY (piece_id) REFERENCES pieces(id)
        );

        CREATE TABLE IF NOT EXISTS play_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            piece_id TEXT NOT NULL,
            played_at TEXT NOT NULL,
            FOREIGN KEY (piece_id) REFERENCES pieces(id)
        );
    """)
    conn.commit()

    # --- Schema migration: add library columns ---
    _new_columns = [
        ("num_notes", "INTEGER DEFAULT 0"),
        ("num_instruments", "INTEGER DEFAULT 1"),
        ("pitch_min", "INTEGER DEFAULT 0"),
        ("pitch_max", "INTEGER DEFAULT 127"),
        ("pitch_mean", "REAL DEFAULT 60"),
        ("velocity_mean", "REAL DEFAULT 80"),
        ("velocity_std", "REAL DEFAULT 0"),
        ("key_mode", "TEXT DEFAULT ''"),
        ("difficulty", "REAL DEFAULT 0"),
        ("note_density", "REAL DEFAULT 0"),
        ("file_size", "INTEGER DEFAULT 0"),
        ("is_drum_only", "INTEGER DEFAULT 0"),
        ("nas_path", "TEXT DEFAULT ''"),
        ("feature_vector", "TEXT DEFAULT ''"),
        ("collection", "TEXT DEFAULT ''"),
        ("era", "TEXT DEFAULT ''"),
        ("group_id", "TEXT DEFAULT NULL"),
        ("instrument", "TEXT DEFAULT NULL"),
    ]
    for col, defn in _new_columns:
        try:
            conn.execute(f"ALTER TABLE pieces ADD COLUMN {col} {defn}")
        except sqlite3.OperationalError:
            pass  # column already exists
    conn.commit()

    # --- Indexes ---
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_pieces_composer ON pieces(composer)",
        "CREATE INDEX IF NOT EXISTS idx_pieces_key ON pieces(key_signature)",
        "CREATE INDEX IF NOT EXISTS idx_pieces_key_mode ON pieces(key_mode)",
        "CREATE INDEX IF NOT EXISTS idx_pieces_difficulty ON pieces(difficulty)",
        "CREATE INDEX IF NOT EXISTS idx_pieces_source ON pieces(source)",
        "CREATE INDEX IF NOT EXISTS idx_pieces_tempo ON pieces(tempo)",
        "CREATE INDEX IF NOT EXISTS idx_pieces_collection ON pieces(collection)",
        "CREATE INDEX IF NOT EXISTS idx_pieces_era ON pieces(era)",
        "CREATE INDEX IF NOT EXISTS idx_pieces_group_id ON pieces(group_id)",
        "CREATE INDEX IF NOT EXISTS idx_pieces_instrument ON pieces(instrument)",
    ]:
        conn.execute(idx_sql)
    conn.commit()

    # --- FTS5 full-text search index ---
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS pieces_fts USING fts5(
            title, composer,
            content='pieces', content_rowid='rowid'
        )
    """)
    # Sync triggers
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
        try:
            conn.execute(trigger_sql)
        except sqlite3.OperationalError:
            pass
    conn.commit()


# --- Pieces ---

def save_piece(piece_id: str, meta: dict, midi_path: str, source: str = "search") -> None:
    conn = _get_conn()
    conn.execute("""
        INSERT OR REPLACE INTO pieces (id, title, composer, duration, tempo,
            key_signature, time_signature, track_count, midi_path, source, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        piece_id,
        meta.get("title", ""),
        meta.get("composer", ""),
        meta.get("duration", 0),
        meta.get("tempo", 120),
        meta.get("keySignature", "C"),
        "/".join(str(x) for x in meta.get("timeSignature", [4, 4])),
        meta.get("trackCount", 1),
        str(midi_path),
        source,
        datetime.now(timezone.utc).isoformat(),
    ))
    conn.commit()


def get_piece(piece_id: str) -> dict | None:
    conn = _get_conn()
    row = conn.execute("SELECT * FROM pieces WHERE id = ?", (piece_id,)).fetchone()
    return dict(row) if row else None


def update_piece_cover(piece_id: str, cover_path: str) -> None:
    conn = _get_conn()
    conn.execute("UPDATE pieces SET cover_path = ? WHERE id = ?", (cover_path, piece_id))
    conn.commit()


def update_piece_background(piece_id: str, background: str) -> None:
    conn = _get_conn()
    conn.execute("UPDATE pieces SET background = ? WHERE id = ?", (background, piece_id))
    conn.commit()


def list_recent_pieces(limit: int = 20) -> list[dict]:
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM pieces ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


# --- Playlists ---

def create_playlist(name: str) -> int:
    conn = _get_conn()
    cur = conn.execute(
        "INSERT INTO playlists (name, created_at) VALUES (?, ?)",
        (name, datetime.now(timezone.utc).isoformat())
    )
    conn.commit()
    return cur.lastrowid


def get_playlists() -> list[dict]:
    conn = _get_conn()
    rows = conn.execute("""
        SELECT p.*, COUNT(pi.id) as item_count
        FROM playlists p
        LEFT JOIN playlist_items pi ON p.id = pi.playlist_id
        GROUP BY p.id
        ORDER BY p.created_at DESC
    """).fetchall()
    return [dict(r) for r in rows]


def get_playlist_items(playlist_id: int) -> list[dict]:
    conn = _get_conn()
    rows = conn.execute("""
        SELECT pi.position, pc.*
        FROM playlist_items pi
        JOIN pieces pc ON pi.piece_id = pc.id
        WHERE pi.playlist_id = ?
        ORDER BY pi.position
    """, (playlist_id,)).fetchall()
    return [dict(r) for r in rows]


def add_to_playlist(playlist_id: int, piece_id: str) -> None:
    conn = _get_conn()
    # Prevent duplicates
    exists = conn.execute(
        "SELECT 1 FROM playlist_items WHERE playlist_id = ? AND piece_id = ?",
        (playlist_id, piece_id)
    ).fetchone()
    if exists:
        return
    # Get next position
    row = conn.execute(
        "SELECT COALESCE(MAX(position), -1) + 1 as next_pos FROM playlist_items WHERE playlist_id = ?",
        (playlist_id,)
    ).fetchone()
    pos = row["next_pos"]
    conn.execute(
        "INSERT INTO playlist_items (playlist_id, piece_id, position, added_at) VALUES (?, ?, ?, ?)",
        (playlist_id, piece_id, pos, datetime.now(timezone.utc).isoformat())
    )
    conn.commit()


def remove_from_playlist(playlist_id: int, piece_id: str) -> None:
    conn = _get_conn()
    conn.execute(
        "DELETE FROM playlist_items WHERE playlist_id = ? AND piece_id = ?",
        (playlist_id, piece_id)
    )
    conn.commit()
    # Recompact positions
    rows = conn.execute(
        "SELECT id FROM playlist_items WHERE playlist_id = ? ORDER BY position",
        (playlist_id,)
    ).fetchall()
    for i, r in enumerate(rows):
        conn.execute("UPDATE playlist_items SET position = ? WHERE id = ?", (i, r["id"]))
    conn.commit()


def reorder_playlist(playlist_id: int, piece_ids: list[str]) -> None:
    conn = _get_conn()
    for i, pid in enumerate(piece_ids):
        conn.execute(
            "UPDATE playlist_items SET position = ? WHERE playlist_id = ? AND piece_id = ?",
            (i, playlist_id, pid)
        )
    conn.commit()


def delete_playlist(playlist_id: int) -> None:
    conn = _get_conn()
    conn.execute("DELETE FROM playlist_items WHERE playlist_id = ?", (playlist_id,))
    conn.execute("DELETE FROM playlists WHERE id = ?", (playlist_id,))
    conn.commit()


# --- Play History ---

def record_play(piece_id: str) -> None:
    conn = _get_conn()
    conn.execute(
        "INSERT INTO play_history (piece_id, played_at) VALUES (?, ?)",
        (piece_id, datetime.now(timezone.utc).isoformat())
    )
    conn.commit()


def get_play_history(limit: int = 50) -> list[dict]:
    conn = _get_conn()
    rows = conn.execute("""
        SELECT ph.played_at, pc.*
        FROM play_history ph
        JOIN pieces pc ON ph.piece_id = pc.id
        ORDER BY ph.played_at DESC
        LIMIT ?
    """, (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_recent_unique(limit: int = 10) -> list[dict]:
    """Get recently played pieces, deduplicated."""
    conn = _get_conn()
    rows = conn.execute("""
        SELECT pc.*, MAX(ph.played_at) as last_played
        FROM play_history ph
        JOIN pieces pc ON ph.piece_id = pc.id
        GROUP BY ph.piece_id
        ORDER BY last_played DESC
        LIMIT ?
    """, (limit,)).fetchall()
    return [dict(r) for r in rows]


# --- Library Search ---

# --- Source label mapping ---
_SOURCE_LABELS = {
    "Magic-MIDI": "magic-midi.com",
    "Midi": "midi.com",
    "GUS-MIDI": "GUS MIDI Archive",
    "IA-Various": "Internet Archive",
    "mfiles": "mfiles.co.uk",
    "a_h": "Unknown (a_h)",
    "i_o": "Unknown (i_o)",
    "bitmidi": "bitmidi.com",
    "search": "midiworld.com",
    "known": "Built-in",
    "upload_audio": "User Upload",
}

_BULK_COLLECTIONS = ('Magic-MIDI', 'Midi', 'GUS-MIDI', 'IA-Various', 'mfiles', 'a_h', 'i_o')

_ERA_LABELS = {
    "baroque": "Baroque (1600-1750)",
    "classical": "Classical (1750-1820)",
    "romantic": "Romantic (1820-1900)",
    "modern": "Modern (1900+)",
    "popular": "Popular & Other",
    "unknown": "Unknown",
}

_INSTRUMENT_CATEGORIES = {
    "Piano": list(range(0, 8)),
    "Organ": list(range(16, 24)),
    "Guitar": list(range(24, 32)),
    "Strings": list(range(40, 48)),
    "Brass": list(range(56, 64)),
    "Winds": list(range(64, 80)),
    "Synth": list(range(80, 104)),
}


def browse_by_source() -> list[dict]:
    """Return source groups with counts."""
    conn = _get_conn()
    groups = []

    # Library collections
    for coll in _BULK_COLLECTIONS:
        count = conn.execute(
            "SELECT COUNT(*) c FROM pieces WHERE source='library' AND collection=?", (coll,)
        ).fetchone()["c"]
        groups.append({"key": coll, "label": _SOURCE_LABELS.get(coll, coll), "count": count})

    # Curated (all other library collections)
    placeholders = ",".join("?" for _ in _BULK_COLLECTIONS)
    count = conn.execute(
        f"SELECT COUNT(*) c FROM pieces WHERE source='library' AND collection NOT IN ({placeholders})",
        _BULK_COLLECTIONS
    ).fetchone()["c"]
    groups.append({"key": "curated", "label": "Curated Collections", "count": count})

    # Non-library sources
    for source in ("bitmidi", "search", "known", "upload_audio"):
        count = conn.execute(
            "SELECT COUNT(*) c FROM pieces WHERE source=?", (source,)
        ).fetchone()["c"]
        if count > 0:
            groups.append({"key": source, "label": _SOURCE_LABELS.get(source, source), "count": count})

    return groups


def browse_by_composer() -> list[dict]:
    """Return eras with nested composer lists."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT era, composer, COUNT(*) c FROM pieces "
        "WHERE source='library' AND is_drum_only=0 "
        "GROUP BY era, composer ORDER BY era, c DESC"
    ).fetchall()

    eras_map = {}
    for row in rows:
        era = row["era"] or "unknown"
        if era not in eras_map:
            eras_map[era] = {"era": era, "label": _ERA_LABELS.get(era, era), "count": 0, "composers": []}
        eras_map[era]["composers"].append({"name": row["composer"], "count": row["c"]})
        eras_map[era]["count"] += row["c"]

    # Sort eras in display order
    era_order = ["baroque", "classical", "romantic", "modern", "popular", "unknown"]
    return [eras_map[e] for e in era_order if e in eras_map]


def browse_by_instrument() -> list[dict]:
    """Return instrument category groups with counts."""
    conn = _get_conn()
    from api.config import GM_INSTRUMENTS

    # Count per instrument
    rows = conn.execute(
        "SELECT instrument, COUNT(*) c FROM pieces "
        "WHERE source='library' AND is_drum_only=0 AND instrument IS NOT NULL "
        "GROUP BY instrument"
    ).fetchall()

    # Aggregate into categories
    cat_counts = {}
    for row in rows:
        inst = row["instrument"]
        idx = GM_INSTRUMENTS.index(inst) if inst in GM_INSTRUMENTS else -1
        cat = "Other"
        for cat_name, programs in _INSTRUMENT_CATEGORIES.items():
            if idx in programs:
                cat = cat_name
                break
        cat_counts[cat] = cat_counts.get(cat, 0) + row["c"]

    # Ensemble count
    ensemble = conn.execute(
        "SELECT COUNT(*) c FROM pieces WHERE source='library' AND is_drum_only=0 AND num_instruments > 1"
    ).fetchone()["c"]

    groups = [{"key": k.lower(), "label": k, "count": v} for k, v in sorted(cat_counts.items(), key=lambda x: -x[1])]
    groups.append({"key": "ensemble", "label": "Ensemble (multi-instrument)", "count": ensemble})
    return groups


def search_library_fts(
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
) -> dict:
    """Search library with FTS5 + filters. Returns {total, pieces}."""
    conn = _get_conn()
    limit = min(limit, 200)

    # Build WHERE clauses
    where = ["is_drum_only = 0"]
    params = []

    # Dedupe: only show primary piece per group (longest duration).
    # Ungrouped pieces (NULL group_id) are always included.
    # Note: both FTS (alias p) and non-FTS branches use this clause.
    # We use a subquery pattern that works with either table reference.
    if dedupe:
        where.append("""(group_id IS NULL OR rowid = (
            SELECT rowid FROM pieces p2 WHERE p2.group_id = group_id
            ORDER BY p2.duration DESC, p2.num_notes DESC LIMIT 1
        ))""")

    if source_key:
        if source_key == "curated":
            placeholders = ",".join("?" for _ in _BULK_COLLECTIONS)
            where.append(f"source = 'library' AND collection NOT IN ({placeholders})")
            params.extend(_BULK_COLLECTIONS)
        elif source_key in _BULK_COLLECTIONS:
            where.append("collection = ?")
            params.append(source_key)
        else:
            where.append("source = ?")
            params.append(source_key)

    if composer:
        where.append("composer = ?")
        params.append(composer)
    if era:
        where.append("era = ?")
        params.append(era)
    if instrument:
        from api.config import GM_INSTRUMENTS
        if instrument == "ensemble":
            where.append("num_instruments > 1")
        else:
            # Map category to GM instrument names
            cat_programs = _INSTRUMENT_CATEGORIES.get(instrument.title(), [])
            if cat_programs:
                inst_names = [GM_INSTRUMENTS[p] for p in cat_programs if p < len(GM_INSTRUMENTS)]
                placeholders = ",".join("?" for _ in inst_names)
                where.append(f"instrument IN ({placeholders})")
                params.extend(inst_names)

    where_sql = " AND ".join(where)
    # For the FTS JOIN branch, qualify ambiguous bare column refs with table alias p.
    # Use negative lookbehind for '.' to avoid double-qualifying already-aliased refs (e.g. p2.group_id).
    import re as _re
    _qualify = lambda col, sql: _re.sub(rf'(?<!\.)\b{col}\b', f'p.{col}', sql)
    fts_where_sql = where_sql
    for _col in ('rowid', 'group_id', 'is_drum_only', 'source', 'collection',
                 'composer', 'era', 'instrument', 'num_instruments'):
        fts_where_sql = _qualify(_col, fts_where_sql)

    if q:
        # FTS5 search with BM25 ranking
        fts_query = _sanitize_fts(q)
        if fts_query:
            terms = fts_query.split()
            terms[-1] = terms[-1] + '*'
            fts_query = ' '.join(terms)

            count_sql = f"""
                SELECT COUNT(*) as total FROM pieces_fts fts
                JOIN pieces p ON p.rowid = fts.rowid
                WHERE pieces_fts MATCH ? AND {fts_where_sql}
            """
            total = conn.execute(count_sql, [fts_query] + params).fetchone()["total"]

            allowed_sorts = {"title", "composer", "difficulty", "tempo", "duration", "num_notes"}
            sort_col = sort if sort in allowed_sorts else "title"
            sort_dir = "DESC" if order == "desc" else "ASC"
            sort_clause = "rank" if sort == "rank" else f"p.{sort_col} {sort_dir}"
            query_sql = f"""
                SELECT p.id, p.title, p.composer, p.duration, p.tempo, p.difficulty,
                       p.key_signature, p.key_mode, p.group_id, p.collection, p.source,
                       p.num_instruments, p.instrument, p.era,
                       rank
                FROM pieces_fts fts
                JOIN pieces p ON p.rowid = fts.rowid
                WHERE pieces_fts MATCH ? AND {fts_where_sql}
                ORDER BY {sort_clause}
                LIMIT ? OFFSET ?
            """
            pieces = conn.execute(query_sql, [fts_query] + params + [limit, offset]).fetchall()
        else:
            total = 0
            pieces = []
    else:
        # No search query — just filter
        allowed_sorts = {"title", "composer", "difficulty", "tempo", "duration", "num_notes"}
        sort_col = sort if sort in allowed_sorts else "title"
        sort_dir = "DESC" if order == "desc" else "ASC"

        count_sql = f"SELECT COUNT(*) as total FROM pieces WHERE {where_sql}"
        total = conn.execute(count_sql, params).fetchone()["total"]

        query_sql = f"""
            SELECT id, title, composer, duration, tempo, difficulty,
                   key_signature, key_mode, group_id, collection, source,
                   num_instruments, instrument, era
            FROM pieces WHERE {where_sql}
            ORDER BY {sort_col} {sort_dir}
            LIMIT ? OFFSET ?
        """
        pieces = conn.execute(query_sql, params + [limit, offset]).fetchall()

    # Enrich with source_label and version_count
    result_pieces = []
    for p in pieces:
        d = dict(p)
        # source_label
        if d.get("source") == "library":
            d["source_key"] = d.get("collection", "")
            d["source_label"] = _SOURCE_LABELS.get(d["source_key"], "Curated Collections")
        else:
            d["source_key"] = d.get("source", "")
            d["source_label"] = _SOURCE_LABELS.get(d["source_key"], d["source_key"])

        # version_count
        if d.get("group_id"):
            vc = conn.execute(
                "SELECT COUNT(*) c FROM pieces WHERE group_id = ?", (d["group_id"],)
            ).fetchone()["c"]
            d["version_count"] = vc if vc > 1 else 0
        else:
            d["version_count"] = 0

        # Clean up internal fields
        d.pop("rank", None)
        d.pop("collection", None)
        d.pop("source", None)
        result_pieces.append(d)

    return {"total": total, "pieces": result_pieces}


def get_group_versions(group_id: str) -> list[dict]:
    """Get all versions of a piece by group_id."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT id, title, composer, duration, tempo, difficulty, collection, source, num_instruments "
        "FROM pieces WHERE group_id = ? ORDER BY duration DESC",
        (group_id,)
    ).fetchall()

    pieces = []
    for i, row in enumerate(rows):
        d = dict(row)
        if d.get("source") == "library":
            d["source_key"] = d.get("collection", "")
            d["source_label"] = _SOURCE_LABELS.get(d["source_key"], "Curated Collections")
        else:
            d["source_key"] = d.get("source", "")
            d["source_label"] = _SOURCE_LABELS.get(d["source_key"], d["source_key"])
        d["primary"] = (i == 0)
        d.pop("collection", None)
        d.pop("source", None)
        pieces.append(d)

    return pieces


def search_library(
    q: str = "",
    key: str = "",
    mode: str = "",
    tempo_min: int = 0,
    tempo_max: int = 9999,
    duration_min: float = 0,
    duration_max: float = 99999,
    difficulty_min: float = 0,
    difficulty_max: float = 10,
    instruments_min: int = 0,
    sort: str = "title",
    order: str = "asc",
    limit: int = 50,
    offset: int = 0,
) -> dict:
    conn = _get_conn()
    where_clauses = ["source = 'library'", "is_drum_only = 0"]
    params: list = []

    if q:
        where_clauses.append("(title LIKE ? OR composer LIKE ?)")
        params.extend([f"%{q}%", f"%{q}%"])
    if key:
        where_clauses.append("key_signature = ?")
        params.append(key)
    if mode:
        where_clauses.append("key_mode = ?")
        params.append(mode)
    if tempo_min > 0:
        where_clauses.append("tempo >= ?")
        params.append(tempo_min)
    if tempo_max < 9999:
        where_clauses.append("tempo <= ?")
        params.append(tempo_max)
    if duration_min > 0:
        where_clauses.append("duration >= ?")
        params.append(duration_min)
    if duration_max < 99999:
        where_clauses.append("duration <= ?")
        params.append(duration_max)
    if difficulty_min > 0:
        where_clauses.append("difficulty >= ?")
        params.append(difficulty_min)
    if difficulty_max < 10:
        where_clauses.append("difficulty <= ?")
        params.append(difficulty_max)
    if instruments_min > 0:
        where_clauses.append("num_instruments >= ?")
        params.append(instruments_min)

    where = " AND ".join(where_clauses)
    allowed_sorts = {"title", "composer", "difficulty", "tempo", "duration", "num_notes"}
    sort_col = sort if sort in allowed_sorts else "title"
    sort_dir = "DESC" if order == "desc" else "ASC"

    # Hard cap
    limit = min(limit, 200)

    count_sql = f"SELECT COUNT(*) as total FROM pieces WHERE {where}"
    total = conn.execute(count_sql, params).fetchone()["total"]

    query_sql = f"""
        SELECT id, title, composer, duration, tempo, key_signature, key_mode,
               time_signature, num_instruments, num_notes, difficulty,
               pitch_min, pitch_max, velocity_mean, nas_path, midi_path
        FROM pieces WHERE {where}
        ORDER BY {sort_col} {sort_dir}
        LIMIT ? OFFSET ?
    """
    params.extend([limit, offset])
    rows = conn.execute(query_sql, params).fetchall()
    return {"total": total, "pieces": [dict(r) for r in rows]}


# --- RAG Search ---

def _sanitize_fts(text: str) -> str:
    """Strip characters that break FTS5 syntax."""
    import re
    text = re.sub(r'(?<=\w)-(?=\w)', ' ', text)  # word-word hyphens -> space
    text = re.sub(r'[\.,:;!?\-@#$%^&*()\[\]{}<>\/\\|`~"\'=+]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def search_for_rag(
    keyword: str = "",
    composer: str = "",
    era: str = "",
    instrument: str = "",
    tempo_min: int | None = None,
    tempo_max: int | None = None,
    difficulty_max: float | None = None,
    duration_min: float | None = None,
    duration_max: float | None = None,
    limit: int = 30,
) -> list[dict]:
    """Search library for RAG pipeline. Returns compact piece dicts."""
    conn = _get_conn()

    where = ["is_drum_only = 0", "source = 'library'"]
    params: list = []

    if composer:
        where.append("composer LIKE ?")
        params.append(f"%{composer}%")
    if era:
        where.append("era = ?")
        params.append(era)
    if instrument:
        cat_programs = _INSTRUMENT_CATEGORIES.get(instrument.title(), [])
        if instrument.lower() == "ensemble":
            where.append("num_instruments > 1")
        elif cat_programs:
            from api.config import GM_INSTRUMENTS
            inst_names = [GM_INSTRUMENTS[p] for p in cat_programs if p < len(GM_INSTRUMENTS)]
            if inst_names:
                placeholders = ",".join("?" for _ in inst_names)
                where.append(f"instrument IN ({placeholders})")
                params.extend(inst_names)
    if tempo_min is not None:
        where.append("tempo >= ?")
        params.append(tempo_min)
    if tempo_max is not None:
        where.append("tempo <= ?")
        params.append(tempo_max)
    if difficulty_max is not None:
        where.append("(difficulty IS NULL OR difficulty <= ?)")
        params.append(difficulty_max)
    if duration_min is not None:
        where.append("duration >= ?")
        params.append(duration_min)
    if duration_max is not None:
        where.append("duration <= ?")
        params.append(duration_max)

    where_sql = " AND ".join(where)

    if keyword:
        fts_query = _sanitize_fts(keyword)
        if fts_query:
            terms = fts_query.split()
            terms[-1] = terms[-1] + "*"
            fts_query = " ".join(terms)
        else:
            fts_query = None

        if fts_query:
            # Qualify columns for FTS JOIN
            import re as _re
            fts_where = where_sql
            for col in ("rowid", "is_drum_only", "source", "collection",
                         "composer", "era", "instrument", "num_instruments", "tempo", "difficulty"):
                fts_where = _re.sub(rf"(?<!\.)\b{col}\b", f"p.{col}", fts_where)

            sql = f"""
                SELECT p.id, p.title, p.composer, p.era, p.instrument, p.tempo,
                       p.difficulty, p.duration, p.key_signature
                FROM pieces_fts fts
                JOIN pieces p ON p.rowid = fts.rowid
                WHERE pieces_fts MATCH ? AND {fts_where}
                ORDER BY rank
                LIMIT ?
            """
            rows = conn.execute(sql, [fts_query] + params + [limit]).fetchall()
            # FTS5 can't do substring match — narrow LIKE fallback within composer only
            if len(rows) < limit and keyword and composer:
                seen = {r["id"] for r in rows}
                like_sql = """
                    SELECT id, title, composer, era, instrument, tempo,
                           difficulty, duration, key_signature
                    FROM pieces WHERE composer LIKE ? AND title LIKE ?
                    AND is_drum_only = 0 AND source = 'library'
                    LIMIT ?
                """
                like_rows = conn.execute(like_sql, [f"%{composer}%", f"%{keyword}%", limit]).fetchall()
                for r in like_rows:
                    if r["id"] not in seen:
                        rows.append(r)
                        seen.add(r["id"])
                        if len(rows) >= limit:
                            break
        else:
            rows = []
    else:
        sql = f"""
            SELECT id, title, composer, era, instrument, tempo,
                   difficulty, duration, key_signature
            FROM pieces WHERE {where_sql}
            ORDER BY RANDOM()
            LIMIT ?
        """
        rows = conn.execute(sql, params + [limit]).fetchall()

    return [dict(r) for r in rows]
