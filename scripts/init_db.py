"""Initialize an empty MeinMSC database with schema.

Run: uv run python scripts/init_db.py
"""
import sqlite3
from pathlib import Path

DB_PATH = Path("data/meinmsc.db")

def init():
    DB_PATH.parent.mkdir(exist_ok=True)
    if DB_PATH.exists():
        print(f"Database already exists at {DB_PATH}")
        return

    conn = sqlite3.connect(str(DB_PATH))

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
            created_at TEXT NOT NULL,
            num_notes INTEGER DEFAULT 0,
            num_instruments INTEGER DEFAULT 1,
            pitch_min INTEGER DEFAULT 0,
            pitch_max INTEGER DEFAULT 127,
            pitch_mean REAL DEFAULT 60,
            velocity_mean REAL DEFAULT 80,
            velocity_std REAL DEFAULT 0,
            key_mode TEXT DEFAULT '',
            difficulty REAL DEFAULT 0,
            note_density REAL DEFAULT 0,
            file_size INTEGER DEFAULT 0,
            is_drum_only INTEGER DEFAULT 0,
            nas_path TEXT DEFAULT '',
            feature_vector TEXT DEFAULT '',
            collection TEXT DEFAULT '',
            era TEXT DEFAULT '',
            group_id TEXT DEFAULT NULL,
            instrument TEXT DEFAULT NULL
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

        CREATE VIRTUAL TABLE IF NOT EXISTS pieces_fts USING fts5(
            title, composer,
            content='pieces', content_rowid='rowid'
        );

        CREATE INDEX IF NOT EXISTS idx_pieces_composer ON pieces(composer);
        CREATE INDEX IF NOT EXISTS idx_pieces_source ON pieces(source);
        CREATE INDEX IF NOT EXISTS idx_pieces_tempo ON pieces(tempo);
        CREATE INDEX IF NOT EXISTS idx_pieces_era ON pieces(era);
        CREATE INDEX IF NOT EXISTS idx_pieces_instrument ON pieces(instrument);
        CREATE INDEX IF NOT EXISTS idx_pieces_collection ON pieces(collection);

        CREATE TRIGGER IF NOT EXISTS pieces_ai AFTER INSERT ON pieces BEGIN
            INSERT INTO pieces_fts(rowid, title, composer) VALUES (new.rowid, new.title, new.composer);
        END;

        CREATE TRIGGER IF NOT EXISTS pieces_ad AFTER DELETE ON pieces BEGIN
            INSERT INTO pieces_fts(pieces_fts, rowid, title, composer) VALUES ('delete', old.rowid, old.title, old.composer);
        END;

        CREATE TRIGGER IF NOT EXISTS pieces_au AFTER UPDATE ON pieces BEGIN
            INSERT INTO pieces_fts(pieces_fts, rowid, title, composer) VALUES ('delete', old.rowid, old.title, old.composer);
            INSERT INTO pieces_fts(rowid, title, composer) VALUES (new.rowid, new.title, new.composer);
        END;
    """)

    # Create default Favorites playlist
    from datetime import datetime, timezone
    conn.execute(
        "INSERT INTO playlists (name, created_at) VALUES (?, ?)",
        ("Favorites", datetime.now(timezone.utc).isoformat())
    )
    conn.commit()
    conn.close()
    print(f"Database initialized at {DB_PATH}")

if __name__ == "__main__":
    init()
