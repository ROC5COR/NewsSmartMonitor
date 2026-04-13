"""
Optional LLM integration.
Communicates with a local LLM via HTTP (e.g., Ollama, LM Studio).
All functions gracefully degrade when LLM is disabled or unavailable.
"""
import json
import logging
from typing import Any, Dict, List, Optional

import httpx

from backend.utils.config import get_config

logger = logging.getLogger(__name__)


def _llm_cfg() -> Dict[str, Any]:
    return get_config().get("llm", {})


def is_enabled() -> bool:
    return _llm_cfg().get("enabled", False)


def _call_llm(prompt: str) -> Optional[str]:
    """Send a prompt to the local LLM endpoint and return the response text."""
    cfg = _llm_cfg()
    endpoint: str = cfg.get("endpoint", "http://localhost:11434/api/generate")
    model: str = cfg.get("model", "llama3")
    timeout: int = cfg.get("timeout_seconds", 60)
    max_tokens: int = cfg.get("max_tokens", 512)

    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"num_predict": max_tokens},
    }

    try:
        resp = httpx.post(endpoint, json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        # Ollama response format
        if "response" in data:
            return data["response"].strip()
        # OpenAI-compatible format
        if "choices" in data:
            return data["choices"][0]["message"]["content"].strip()
        return str(data)
    except Exception as exc:
        logger.warning("LLM call failed: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Summarization
# ---------------------------------------------------------------------------

def summarize_event(titles: List[str], contents: List[str]) -> Optional[str]:
    """Generate a structured summary for a cluster of articles."""
    if not is_enabled():
        return None

    combined = "\n".join(
        f"- {t}: {c[:300]}" for t, c in zip(titles, contents) if t
    )
    prompt = (
        "You are a news analyst. Based on the following article excerpts, "
        "provide a brief structured summary with three sections:\n"
        "1. What happened\n2. Why it matters\n3. Possible implications\n\n"
        f"Articles:\n{combined}\n\nSummary:"
    )
    return _call_llm(prompt)


# ---------------------------------------------------------------------------
# Entity extraction
# ---------------------------------------------------------------------------

_ENTITY_PROMPT_TEMPLATE = """Extract named entities from the following news text.
Return a JSON object with keys: "countries", "organizations", "people", "weapons".
Each value is a list of strings. Only include entities actually mentioned.

Text: {text}

JSON:"""


def extract_entities(text: str) -> Dict[str, List[str]]:
    """Extract named entities via LLM. Falls back to empty dict."""
    empty: Dict[str, List[str]] = {
        "countries": [], "organizations": [], "people": [], "weapons": []
    }
    if not is_enabled():
        return empty

    prompt = _ENTITY_PROMPT_TEMPLATE.format(text=text[:1500])
    response = _call_llm(prompt)
    if not response:
        return empty

    # Try to parse JSON from the response
    try:
        # Find the JSON object in the response
        start = response.find("{")
        end = response.rfind("}") + 1
        if start >= 0 and end > start:
            parsed = json.loads(response[start:end])
            return {
                "countries": parsed.get("countries", []),
                "organizations": parsed.get("organizations", []),
                "people": parsed.get("people", []),
                "weapons": parsed.get("weapons", []),
            }
    except json.JSONDecodeError:
        logger.debug("LLM entity extraction: JSON parse failed for response: %s", response[:200])
    return empty


# ---------------------------------------------------------------------------
# Trend narration
# ---------------------------------------------------------------------------

def narrate_trends(trending_keywords: List[Dict[str, Any]]) -> Optional[str]:
    """Generate natural-language trend insights from keyword data."""
    if not is_enabled():
        return None

    kw_list = ", ".join(
        f"{k['keyword']} ({k['total_freq']})" for k in trending_keywords[:15]
    )
    prompt = (
        "You are a geopolitical analyst. The following keywords are currently trending "
        f"in news coverage: {kw_list}.\n\n"
        "In 2-3 sentences, describe what these trends suggest about the current global situation."
    )
    return _call_llm(prompt)


# ---------------------------------------------------------------------------
# Anomaly narration
# ---------------------------------------------------------------------------

def narrate_anomaly(keyword: str, z_score: float, current_count: int,
                     historical_mean: float) -> Optional[str]:
    """Generate an explanation for a detected keyword spike."""
    if not is_enabled():
        return None

    prompt = (
        f"The keyword '{keyword}' has spiked in news coverage "
        f"(current: {current_count} mentions, historical average: {historical_mean:.1f}, "
        f"z-score: {z_score:.1f}). "
        "In one sentence, suggest a possible reason for this spike based on current events."
    )
    return _call_llm(prompt)
