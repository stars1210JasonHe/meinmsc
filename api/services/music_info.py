"""Music background info + AI image generation service.

Generates historical context and cover art for music pieces.
Supports OpenAI (GPT + DALL-E) and Google (Gemini + Nano Banana).
"""

import base64
import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

log = logging.getLogger(__name__)

CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "cache"


def _get_cache_path(piece_key: str, kind: str, suffix: str = ".json") -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe_key = piece_key.replace(" ", "_").replace("/", "_")[:60]
    return CACHE_DIR / f"{safe_key}_{kind}{suffix}"


# ──────────────────────────────────────────────
# Historical background
# ──────────────────────────────────────────────

def get_background(title: str, composer: str = "", provider: str = "openai") -> dict:
    """Get historical background for a music piece.

    Returns: {"background": str, "era": str, "year": str, "fun_fact": str}
    Caches results to avoid repeated API calls.
    """
    cache = _get_cache_path(f"{composer}_{title}", "bg")
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))

    prompt = f"""Tell me about this music piece in 3-4 sentences:
Title: {title}
Composer: {composer or 'Unknown'}

Answer in JSON (no markdown):
{{
  "background": "2-3 sentence historical context — when/why it was written, what inspired it",
  "era": "musical era (e.g. Baroque, Classical, Romantic, Impressionist)",
  "year": "approximate year of composition",
  "fun_fact": "one interesting fact most people don't know"
}}"""

    try:
        if provider == "google":
            result = _call_gemini_text(prompt)
        else:
            result = _call_openai_text(prompt)

        cache.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return result
    except Exception as exc:
        log.warning("Background generation failed: %s", exc)
        return {"background": "", "era": "", "year": "", "fun_fact": ""}


# ──────────────────────────────────────────────
# Cover image generation
# ──────────────────────────────────────────────

IMAGE_STYLES = {
    "oil_painting": "oil painting, rich textures, classical art style",
    "watercolor": "Chinese/Japanese watercolor ink painting, elegant, minimal strokes",
    "cyberpunk": "cyberpunk neon style, futuristic, glowing lights, digital art",
    "minimal": "minimalist illustration, clean lines, flat colors, modern design",
    "impressionist": "impressionist painting style, soft light, visible brushstrokes",
    "fantasy": "fantasy art, magical atmosphere, dreamlike, ethereal",
}


def generate_cover(
    title: str,
    composer: str = "",
    mood: str = "",
    user_query: str = "",
    style: str = "oil_painting",
    provider: str = "openai",
) -> dict:
    """Generate a cover image for a music piece.

    Args:
        title: piece title
        composer: composer name
        mood: mood description
        user_query: user's original query (e.g. "I'm feeling sad")
        style: one of IMAGE_STYLES keys
        provider: "openai" (DALL-E) or "google" (Nano Banana)

    Returns: {"image_url": str or None, "image_path": str or None, "prompt_used": str}
    Caches results by piece + style.
    """
    cache_img = _get_cache_path(f"{composer}_{title}_{style}", "cover", ".png")
    if cache_img.exists():
        return {
            "image_path": str(cache_img),
            "image_url": f"/api/midi/cover/{cache_img.name}",
            "prompt_used": "(cached)",
        }

    style_desc = IMAGE_STYLES.get(style, IMAGE_STYLES["oil_painting"])

    image_prompt = f"""A beautiful album cover for classical music:
Piece: {title} by {composer or 'Unknown'}
Mood: {mood or 'emotional'}
User feeling: {user_query or 'appreciating music'}
Style: {style_desc}
No text, no words, no letters. Pure visual art. Wide landscape composition, 16:9 aspect ratio."""

    try:
        if provider == "google":
            img_bytes = _call_nanobanana(image_prompt)
        else:
            img_bytes = _call_dalle(image_prompt)

        if img_bytes:
            cache_img.write_bytes(img_bytes)
            return {
                "image_path": str(cache_img),
                "image_url": f"/api/midi/cover/{cache_img.name}",
                "prompt_used": image_prompt,
            }
    except Exception as exc:
        log.warning("Cover generation failed (%s): %s", provider, exc)

    return {"image_path": None, "image_url": None, "prompt_used": image_prompt}


def list_styles() -> list[dict]:
    """Return available image styles."""
    return [{"id": k, "name": k.replace("_", " ").title(), "description": v}
            for k, v in IMAGE_STYLES.items()]


# ──────────────────────────────────────────────
# Provider implementations
# ──────────────────────────────────────────────

def _call_openai_text(prompt: str) -> dict:
    from openai import OpenAI
    client = OpenAI()
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=300,
        temperature=0.7,
    )
    text = resp.choices[0].message.content.strip()
    return _parse_json(text)


def _call_gemini_text(prompt: str) -> dict:
    from google import genai
    client = genai.Client()
    resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    return _parse_json(resp.text)


def _call_dalle(prompt: str) -> bytes | None:
    from openai import OpenAI
    client = OpenAI()
    resp = client.images.generate(
        model="dall-e-3",
        prompt=prompt,
        size="1792x1024",
        quality="standard",
        n=1,
        response_format="b64_json",
    )
    b64 = resp.data[0].b64_json
    return base64.b64decode(b64)


def _call_nanobanana(prompt: str) -> bytes | None:
    import signal
    from google import genai
    client = genai.Client()
    try:
        resp = client.models.generate_content(
            model="gemini-3.1-flash-image-preview",
            contents=f"Generate an image: {prompt}",
            config=genai.types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"]),
        )
        for part in resp.candidates[0].content.parts:
            if part.inline_data is not None:
                return part.inline_data.data
    except Exception as exc:
        log.warning("Nano Banana failed: %s", exc)
    return None


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0]
    start = text.find("{")
    if start > 0:
        text = text[start:]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"background": text, "era": "", "year": "", "fun_fact": ""}
