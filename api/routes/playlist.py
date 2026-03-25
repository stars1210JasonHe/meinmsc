"""Playlist API — create, manage, and browse playlists + history."""

from fastapi import APIRouter, HTTPException

from api.services.database import (
    create_playlist, get_playlists, get_playlist_items,
    add_to_playlist, remove_from_playlist, reorder_playlist,
    delete_playlist, get_play_history, get_recent_unique,
)

router = APIRouter(prefix="/api/playlists", tags=["playlists"])


@router.get("")
async def list_playlists():
    """Get all playlists with item counts."""
    return get_playlists()


@router.post("")
async def new_playlist(body: dict):
    """Create a new playlist."""
    name = body.get("name", "").strip()
    if not name:
        raise HTTPException(400, "Playlist name is required")
    pid = create_playlist(name)
    return {"id": pid, "name": name}


@router.get("/{playlist_id}")
async def get_playlist(playlist_id: int):
    """Get all items in a playlist."""
    return get_playlist_items(playlist_id)


@router.post("/{playlist_id}/add")
async def add_item(playlist_id: int, body: dict):
    """Add a piece to a playlist."""
    piece_id = body.get("piece_id", "")
    if not piece_id:
        raise HTTPException(400, "piece_id is required")
    add_to_playlist(playlist_id, piece_id)
    return {"ok": True}


@router.post("/{playlist_id}/remove")
async def remove_item(playlist_id: int, body: dict):
    """Remove a piece from a playlist."""
    piece_id = body.get("piece_id", "")
    if not piece_id:
        raise HTTPException(400, "piece_id is required")
    remove_from_playlist(playlist_id, piece_id)
    return {"ok": True}


@router.put("/{playlist_id}/reorder")
async def reorder_items(playlist_id: int, body: dict):
    """Reorder playlist items."""
    piece_ids = body.get("piece_ids", [])
    if not piece_ids:
        raise HTTPException(400, "piece_ids list is required")
    reorder_playlist(playlist_id, piece_ids)
    return {"ok": True}


@router.delete("/{playlist_id}")
async def remove_playlist(playlist_id: int):
    """Delete a playlist."""
    delete_playlist(playlist_id)
    return {"ok": True}


@router.get("/history/all")
async def history():
    """Get full play history."""
    return get_play_history(50)
