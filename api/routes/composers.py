"""Composers API — geo data for map explorer."""

import json
import logging
import os
from pathlib import Path

from fastapi import APIRouter

from api.services.database import _get_conn

router = APIRouter(prefix="/api/composers", tags=["composers"])
log = logging.getLogger(__name__)

_geo_data = None
_GEO_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "composer_geo.json"


def _load_geo():
    global _geo_data
    if not _GEO_PATH.exists():
        log.warning("composer_geo.json not found")
        _geo_data = []
        return
    with open(_GEO_PATH) as f:
        _geo_data = json.load(f)
    # Enrich with live piece counts from DB
    conn = _get_conn()
    for c in _geo_data:
        row = conn.execute(
            "SELECT COUNT(*) as cnt FROM pieces WHERE composer = ? AND source = 'library'",
            (c["name"],)
        ).fetchone()
        c["piece_count"] = row["cnt"] if row else c.get("piece_count", 0)
    log.info("Loaded %d composers with geo data", len(_geo_data))


@router.get("/geo")
async def get_composer_geo():
    """Return composer geo data for map explorer."""
    if _geo_data is None:
        _load_geo()
    return _geo_data


@router.get("/maps-key")
async def get_maps_key():
    """Return Google Maps API key (avoids exposing in frontend source)."""
    key = os.environ.get("GOOGLE_MAPS_API_KEY", "")
    if not key:
        return {"key": ""}
    return {"key": key}
