"""Library API — search, filter, and find similar pieces from the 134K MIDI library."""

import json
import logging
from pathlib import Path

import numpy as np
from fastapi import APIRouter, HTTPException

from api.services.database import search_library, _get_conn

router = APIRouter(prefix="/api/library", tags=["library"])
log = logging.getLogger(__name__)

# CLaMP3 embedding matrix loaded on first request
_feature_matrix = None
_feature_ids = None
_feature_id_index = None
_EMBED_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "embeddings"


def _load_feature_matrix():
    """Load CLaMP3 768D embeddings for fast cosine similarity search."""
    global _feature_matrix, _feature_ids, _feature_id_index

    vectors_path = _EMBED_DIR / "all_vectors.npy"
    ids_path = _EMBED_DIR / "all_ids.json"

    if not vectors_path.exists() or not ids_path.exists():
        log.warning("Embedding files not found at %s", _EMBED_DIR)
        _feature_ids = []
        _feature_matrix = np.empty((0, 768), dtype=np.float32)
        _feature_id_index = {}
        return

    _feature_matrix = np.load(str(vectors_path)).astype(np.float32)
    with open(ids_path) as f:
        _feature_ids = json.load(f)

    # Normalize to unit vectors for cosine similarity
    norms = np.linalg.norm(_feature_matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1
    _feature_matrix = _feature_matrix / norms

    # Build O(1) lookup index
    _feature_id_index = {pid: i for i, pid in enumerate(_feature_ids)}
    log.info("CLaMP3 embeddings loaded: %d pieces, %dD", len(_feature_ids), _feature_matrix.shape[1])


@router.get("/search")
async def library_search(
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
):
    """Search the local MIDI library with multi-dimensional filters."""
    return search_library(
        q=q, key=key, mode=mode,
        tempo_min=tempo_min, tempo_max=tempo_max,
        duration_min=duration_min, duration_max=duration_max,
        difficulty_min=difficulty_min, difficulty_max=difficulty_max,
        instruments_min=instruments_min,
        sort=sort, order=order, limit=limit, offset=offset,
    )


@router.get("/{piece_id}/similar")
async def similar_pieces(piece_id: str, limit: int = 10):
    """Find musically similar pieces using CLaMP3 embeddings."""
    global _feature_matrix, _feature_ids, _feature_id_index
    if _feature_matrix is None:
        _load_feature_matrix()

    if piece_id not in _feature_id_index:
        raise HTTPException(404, "Piece not found in embedding index")

    idx = _feature_id_index[piece_id]
    query_vec = _feature_matrix[idx]

    similarities = _feature_matrix @ query_vec
    top_indices = np.argsort(similarities)[::-1]

    results = []
    conn = _get_conn()
    for i in top_indices:
        if len(results) >= limit:
            break
        pid = _feature_ids[i]
        if pid == piece_id:
            continue
        piece = conn.execute(
            "SELECT id, title, composer, difficulty, duration, tempo, key_signature, key_mode, era, instrument FROM pieces WHERE id = ?",
            (pid,)
        ).fetchone()
        if piece:
            result = dict(piece)
            result["similarity"] = round(float(similarities[i]), 4)
            results.append(result)

    return results
