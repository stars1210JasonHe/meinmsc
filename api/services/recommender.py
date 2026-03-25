"""RAG-powered music recommendation service.

Routes queries through a 3-tier pipeline:
1. Cache hit -> instant return
2. Direct search (simple queries with composer/title) -> FTS5 only
3. Reasoning (mood/vibe queries) -> GPT Function Calling -> library search
"""
import hashlib
import json
import logging
import os
import time
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

from api.services.recommend_cache import cache_get, cache_set

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Tool definition for Function Calling
# ---------------------------------------------------------------------------
SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "search_library",
        "description": "Search the MIDI music library by filters. Returns matching pieces.",
        "parameters": {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "Title or composer text search (e.g. 'nocturne', 'Bach prelude')",
                },
                "era": {
                    "type": "string",
                    "enum": ["baroque", "classical", "romantic", "modern"],
                    "description": "Musical era filter",
                },
                "instrument": {
                    "type": "string",
                    "enum": ["Piano", "Guitar", "Strings", "Organ", "Winds", "Brass", "Synth", "Ensemble"],
                    "description": "Primary instrument filter",
                },
                "tempo_min": {
                    "type": "integer",
                    "description": "Minimum tempo BPM",
                },
                "tempo_max": {
                    "type": "integer",
                    "description": "Maximum tempo BPM",
                },
                "difficulty_max": {
                    "type": "number",
                    "description": "Maximum difficulty (1-10 scale)",
                },
                "composer": {
                    "type": "string",
                    "description": "Composer name (partial match)",
                },
                "duration_min": {
                    "type": "number",
                    "description": "Minimum duration in seconds (e.g. 300 for 5 minutes)",
                },
                "duration_max": {
                    "type": "number",
                    "description": "Maximum duration in seconds (e.g. 180 for 3 minutes)",
                },
            },
        },
    },
}

# ---------------------------------------------------------------------------
# System prompts
# ---------------------------------------------------------------------------
ROUTER_EXTRACT_PROMPT = """Classify this music query and extract search terms.
Reply with ONLY a JSON object, no other text:
{"route": "direct" or "reasoning", "composer": "name or null", "keyword": "search term or null", "duration_min": seconds or null, "duration_max": seconds or null}

Rules:
- "direct": user names a specific composer, piece title, opus/BWV/K number, or genre by a composer
- "reasoning": user describes a mood, feeling, or vague preference without naming a specific piece or composer
- "composer": extract the composer name exactly as recognized (e.g. "Bach", "Chopin", "Hummel"). null if none mentioned.
- "keyword": extract the piece identifier — title, opus number, genre, BWV/K number. Strip punctuation like dots. null if none mentioned.
- "duration_min"/"duration_max": extract duration constraints in SECONDS. "over 5 minutes" -> duration_min:300. "short pieces" -> duration_max:180. null if none.
- When in doubt, choose "direct".

Examples:
"Hummel Opus 1"           -> {"route":"direct","composer":"Hummel","keyword":"Opus 1","duration_min":null,"duration_max":null}
"play Bach"               -> {"route":"direct","composer":"Bach","keyword":null,"duration_min":null,"duration_max":null}
"pieces over 5 minutes"   -> {"route":"reasoning","composer":null,"keyword":null,"duration_min":300,"duration_max":null}
"short calm piano pieces" -> {"route":"reasoning","composer":null,"keyword":null,"duration_min":null,"duration_max":180}
"something calm"          -> {"route":"reasoning","composer":null,"keyword":null,"duration_min":null,"duration_max":null}
"Moonlight Sonata"        -> {"route":"direct","composer":"Beethoven","keyword":"Moonlight Sonata","duration_min":null,"duration_max":null}
"""

REASONING_SYSTEM = """You are a music recommendation assistant for a MIDI library with 134,000+ pieces.
Use the search_library tool to find pieces that match the user's request.

Guidelines:
- Search our library first. Prefer pieces we actually have.
- You can call search_library multiple times with different filters if needed.
- After getting search results, pick the 2-3 BEST matches using your music knowledge (most famous, best fit for mood, etc.)
- If the search returns no results, suggest well-known classical pieces from your knowledge.
- Always include 2-3 follow_ups: short clickable follow-up questions the user might want to ask next.
- Do NOT repeat pieces you already recommended in this conversation.

Respond in JSON (no markdown fences):
{
  "message": "Your friendly response",
  "suggestions": [
    {"query": "composer + piece", "title": "...", "composer": "...", "reason": "why this fits", "in_library": true, "id": "piece_id_if_known"}
  ],
  "follow_ups": ["Show me more like these", "What's his most famous piece?", "Similar composers?"]
}"""

# ---------------------------------------------------------------------------
# Conversation memory
# ---------------------------------------------------------------------------
_chat_history: list[dict] = []
MAX_HISTORY = 10


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------
def recommend(user_message: str, provider: str = "openai") -> dict:
    """RAG-powered music recommendation.

    Args:
        user_message: user's mood/question/request
        provider: "openai" (used for all tiers, provider param kept for API compat)

    Returns:
        {"message": str, "suggestions": [{"query", "title", "composer", "reason"}]}
    """
    t0 = time.time()

    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        return {"message": "OpenAI API key not configured. RAG mode requires OpenAI.", "suggestions": []}

    # 1. Cache check (include recent history to handle follow-ups like "more like that")
    history_ctx = "".join(m.get("content", "")[:50] for m in _chat_history[-4:])
    cache_key = hashlib.md5((user_message.lower().strip() + history_ctx).encode()).hexdigest()
    cached = cache_get(cache_key)
    if cached:
        log.info("RAG cache hit for: %s", user_message[:60])
        return cached

    route = "unknown"
    try:
        # 2. Route + extract search params in one nano call
        extraction = _route_and_extract(user_message)
        route = extraction["route"]
        log.info("RAG route=%s composer=%s keyword=%s for: %s",
                 route, extraction.get("composer"), extraction.get("keyword"), user_message[:60])

        if route == "direct":
            result = _handle_direct_search(user_message, extraction)
        else:
            result = _handle_reasoning(user_message)

        # 3. Cache and return
        cache_set(cache_key, result)

        elapsed = time.time() - t0
        n_suggestions = len(result.get("suggestions", []))
        in_lib = sum(1 for s in result.get("suggestions", []) if s.get("in_library"))
        log.info("RAG done: route=%s, %d suggestions (%d in-library), %.1fs",
                 route, n_suggestions, in_lib, elapsed)

        return result

    except Exception as exc:
        log.warning("RAG recommendation failed: %s", exc)
        return {"message": f"Sorry, recommendation failed: {exc}", "suggestions": []}


# ---------------------------------------------------------------------------
# Tier 1: Route + extract (GPT-4.1-nano)
# ---------------------------------------------------------------------------
def _route_and_extract(user_message: str) -> dict:
    """Use GPT-4.1-nano to classify intent AND extract search params in one call."""
    from openai import OpenAI
    client = OpenAI()

    resp = client.chat.completions.create(
        model="gpt-4.1-nano",
        messages=[
            {"role": "system", "content": ROUTER_EXTRACT_PROMPT},
            {"role": "user", "content": user_message},
        ],
        max_tokens=80,
        temperature=0,
    )
    text = resp.choices[0].message.content.strip()

    try:
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        if text.endswith("```"):
            text = text.rsplit("```", 1)[0]
        result = json.loads(text.strip())
    except (json.JSONDecodeError, IndexError):
        log.warning("Router extraction parse failed: %s", text)
        return {"route": "direct", "composer": None, "keyword": user_message}

    return {
        "route": "direct" if result.get("route", "").startswith("direct") else "reasoning",
        "composer": result.get("composer") or None,
        "keyword": result.get("keyword") or None,
        "duration_min": result.get("duration_min") or None,
        "duration_max": result.get("duration_max") or None,
    }


# ---------------------------------------------------------------------------
# Tier 2a: Direct search (FTS5 only, no AI reasoning)
# ---------------------------------------------------------------------------
def _handle_direct_search(user_message: str, extraction: dict) -> dict:
    """Structured search using extracted composer + keyword, with fallbacks."""
    from api.services.database import search_for_rag

    composer = extraction.get("composer")
    keyword = extraction.get("keyword")
    dur_min = extraction.get("duration_min")
    dur_max = extraction.get("duration_max")
    dur_kwargs = {}
    if dur_min is not None:
        dur_kwargs["duration_min"] = float(dur_min)
    if dur_max is not None:
        dur_kwargs["duration_max"] = float(dur_max)

    # Build keyword variants for catalog numbers (BWV 846 -> BWV846)
    # and plurals (nocturnes -> nocturne)
    kw_variants = []
    if keyword:
        kw_variants.append(keyword)
        collapsed = keyword.replace(" ", "")
        if collapsed != keyword:
            kw_variants.append(collapsed)
        if keyword.endswith("s") and len(keyword) > 4:
            kw_variants.append(keyword[:-1])

    # Strategy 1: search with composer + keyword variants
    results = []
    if composer and kw_variants:
        for kw in kw_variants:
            results = search_for_rag(composer=composer, keyword=kw, limit=30, **dur_kwargs)
            if results:
                break

    # Strategy 2: keyword variants in FTS (with composer name prepended)
    if not results:
        for kw in kw_variants:
            fts_kw = f"{composer} {kw}" if composer else kw
            results = search_for_rag(keyword=fts_kw, limit=30, **dur_kwargs)
            if results:
                break

    # Strategy 3: composer only
    if not results and composer:
        results = search_for_rag(composer=composer, limit=30, **dur_kwargs)

    # Strategy 4: raw user message as FTS (original behavior)
    if not results:
        results = search_for_rag(keyword=user_message, limit=30, **dur_kwargs)

    if not results:
        # Fallback to reasoning if all strategies find nothing
        return _handle_reasoning(user_message)

    suggestions = []
    for p in results[:3]:
        suggestions.append({
            "query": f"{p['composer']} {p['title']}",
            "title": p["title"],
            "composer": p["composer"],
            "reason": _build_reason(p),
            "in_library": True,
            "id": p["id"],
        })

    return {
        "message": f"Found {len(results)} {'piece' if len(results) == 1 else 'pieces'} matching your search. Here are the top picks:",
        "suggestions": suggestions,
        "follow_ups": [
            "Show me more results",
            "Something similar but different composer",
            "Most famous piece by this composer",
        ],
    }


def _build_reason(piece: dict) -> str:
    """Build a short description from piece metadata."""
    parts = []
    if piece.get("duration"):
        mins = int(piece["duration"]) // 60
        secs = int(piece["duration"]) % 60
        parts.append(f"{mins}:{secs:02d}")
    if piece.get("era"):
        parts.append(piece["era"].title())
    if piece.get("instrument"):
        parts.append(piece["instrument"])
    if piece.get("tempo"):
        parts.append(f"{piece['tempo']} BPM")
    return ", ".join(parts) if parts else ""


# ---------------------------------------------------------------------------
# Tier 2b: Reasoning with Function Calling (GPT-4.1-mini)
# ---------------------------------------------------------------------------
def _handle_reasoning(user_message: str) -> dict:
    """Use GPT-4.1-mini with Function Calling to search and recommend."""
    from openai import OpenAI
    from api.services.database import search_for_rag

    client = OpenAI()

    # Add to conversation history
    _chat_history.append({"role": "user", "content": user_message})

    messages = [{"role": "system", "content": REASONING_SYSTEM}]
    messages.extend(_chat_history[-MAX_HISTORY:])

    # Step 1: Let AI decide what to search
    resp = client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=messages,
        tools=[SEARCH_TOOL],
        tool_choice="required",
        max_tokens=500,
        temperature=0.7,
    )

    msg = resp.choices[0].message

    # If AI wants to call the tool
    if msg.tool_calls:
        # Execute all tool calls (AI might search multiple times)
        tool_results = []
        all_pieces = []

        for tc in msg.tool_calls:
            if tc.function.name == "search_library":
                args = json.loads(tc.function.arguments)
                log.info("RAG search: %s", args)
                pieces = search_for_rag(**args)
                all_pieces.extend(pieces)

                # Format results for AI
                if pieces:
                    result_text = "\n".join(
                        f"- [{p['id']}] {p['composer']}: {p['title']} "
                        f"({p.get('era','')}, {p.get('instrument','')}, "
                        f"{p.get('tempo','')} BPM, diff {p.get('difficulty','?')})"
                        for p in pieces[:20]
                    )
                    result_text = f"Found {len(pieces)} pieces:\n{result_text}"
                else:
                    result_text = "No pieces found matching these filters."

                tool_results.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result_text,
                })

        # Step 2: Send tool results back to AI for curation
        # AI picks the best matches using its music knowledge (most famous,
        # best mood fit, etc.) and generates follow-up questions.
        messages.append(msg)
        messages.extend(tool_results)

        if not all_pieces:
            messages.append({
                "role": "user",
                "content": "Our library didn't have good matches. Please suggest 2-3 well-known classical pieces that would fit, even if they're not in our library. Include follow_ups.",
            })

        resp2 = client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=messages,
            max_tokens=600,
            temperature=0.7,
        )
        result = _parse_response(resp2.choices[0].message.content)

        # Enrich in-library suggestions with piece IDs from search results
        if all_pieces:
            piece_map = {f"{p['composer']} {p['title']}".lower(): p for p in all_pieces}
            for s in result.get("suggestions", []):
                key = f"{s.get('composer','')} {s.get('title','')}".lower()
                match = piece_map.get(key)
                if match:
                    s["in_library"] = True
                    s["id"] = match["id"]

    else:
        # AI responded without tool call -- parse as direct response
        result = _parse_response(msg.content)

    # Update history
    _chat_history.append({"role": "assistant", "content": json.dumps(result)})
    if len(_chat_history) > MAX_HISTORY * 2:
        _chat_history[:] = _chat_history[-MAX_HISTORY:]

    return result


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------
def _parse_response(text: str) -> dict:
    """Parse LLM response JSON, with fallback."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0]
    text = text.strip()

    start = text.find("{")
    if start > 0:
        text = text[start:]

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"message": text, "suggestions": []}


def rank_candidates(query: str, candidates: list[dict]) -> list[dict]:
    """Use AI to rank search candidates by relevance. (Kept for search-multi endpoint.)"""
    if not candidates or len(candidates) <= 1:
        return candidates

    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        return candidates

    try:
        from openai import OpenAI
        client = OpenAI()

        cand_text = "\n".join(
            f'{i+1}. "{c["title"]}" ({c.get("track_count",0)} tracks, instruments: {", ".join(c.get("instruments",[]) or ["Unknown"])})'
            for i, c in enumerate(candidates)
        )

        resp = client.chat.completions.create(
            model="gpt-4.1-nano",
            messages=[{
                "role": "user",
                "content": f'User searched: "{query}"\n\nCandidates:\n{cand_text}\n\nRank these by how well they match. Reply JSON only:\n{{"ranked": [{{"index": 1, "reason": "..."}}, ...]}}'
            }],
            max_tokens=300,
            temperature=0.2,
        )

        result = _parse_response(resp.choices[0].message.content)
        ranked_indices = [r["index"] - 1 for r in result.get("ranked", []) if 0 <= r["index"] - 1 < len(candidates)]
        reasons = {r["index"] - 1: r.get("reason", "") for r in result.get("ranked", [])}

        ranked = []
        for idx in ranked_indices:
            c = candidates[idx].copy()
            c["ai_reason"] = reasons.get(idx, "")
            c["ai_rank"] = len(ranked) + 1
            ranked.append(c)
        for i, c in enumerate(candidates):
            if i not in ranked_indices:
                c2 = c.copy()
                c2["ai_reason"] = ""
                c2["ai_rank"] = len(ranked) + 1
                ranked.append(c2)
        return ranked

    except Exception as exc:
        log.warning("AI ranking failed: %s", exc)
        return candidates
