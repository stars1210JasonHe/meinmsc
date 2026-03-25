"""Convenience entry point - delegates to the FastAPI app."""

from api.main import app  # noqa: F401

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="127.0.0.1", port=8000, reload=True)
