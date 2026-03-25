import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from api.routes.midi import router as midi_router
from api.routes.playlist import router as playlist_router
from api.routes.library import router as library_router
from api.routes.composers import router as composers_router
from api.services.database import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(name)-20s  %(levelname)s  %(message)s",
)

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
WEB_DIR = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(
    title="MIDI Visualizer",
    description="Search, play, and visualize music in the browser",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()
app.include_router(midi_router)
app.include_router(playlist_router)
app.include_router(library_router)
app.include_router(composers_router)


@app.on_event("startup")
async def preload_library():
    """Pre-load the MIDI library on startup so AI recommendations have full piece list."""
    import threading
    def _load():
        try:
            from api.workers.midi_lookup_worker import get_library
            lib = get_library(logging.getLogger("startup"))
            total = sum(len(v) for v in lib.values())
            logging.getLogger("startup").info("Library pre-loaded: %d pieces from %d composers", total, len(lib))
        except Exception as e:
            logging.getLogger("startup").warning("Library pre-load failed: %s", e)
    threading.Thread(target=_load, daemon=True).start()

# Serve frontend: prefer Vue build (frontend/dist/), fall back to old web/static/
if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
    # Vue 3 production build
    if (FRONTEND_DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    # Also serve old static files for cover images, audio, etc.
    if (WEB_DIR / "static").exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_frontend():
        return FileResponse(str(FRONTEND_DIST / "index.html"))
else:
    # Fallback: serve old vanilla JS frontend
    if (WEB_DIR / "static").exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_frontend():
        index = WEB_DIR / "index.html"
        if index.exists():
            return FileResponse(str(index))
        return {"message": "MIDI Visualizer API is running. Visit /docs for Swagger UI."}


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("api.main:app", host="0.0.0.0", port=port, reload=True)
