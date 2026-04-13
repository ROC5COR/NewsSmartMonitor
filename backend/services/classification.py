"""
Event classification service.
Assigns categories to articles and events using keyword matching.
Optionally uses an LLM if configured.
"""
import json
import logging
import re
from collections import Counter
from typing import Dict, List, Any

from backend.database import get_connection
from backend.utils.text import clean_text
from backend.utils.config import get_config

logger = logging.getLogger(__name__)

_DEFAULT_CATEGORY = "General News"


def _build_patterns(cfg: Dict[str, Any]) -> Dict[str, List[re.Pattern]]:
    """Compile keyword lists into regex patterns per category."""
    kw_cfg: Dict[str, List[str]] = (
        cfg.get("classification", {}).get("keywords", {})
    )
    patterns: Dict[str, List[re.Pattern]] = {}
    for category, keywords in kw_cfg.items():
        compiled = []
        for kw in keywords:
            try:
                compiled.append(re.compile(r"\b" + re.escape(kw.lower()) + r"\b"))
            except re.error:
                pass
        if compiled:
            patterns[category] = compiled
    return patterns


def classify_text(text: str, patterns: Dict[str, List[re.Pattern]]) -> str:
    """Return the best-matching category for a block of text."""
    text_lower = clean_text(text)
    scores: Dict[str, int] = {}
    for category, pats in patterns.items():
        hits = sum(1 for p in pats if p.search(text_lower))
        if hits:
            scores[category] = hits

    if not scores:
        return _DEFAULT_CATEGORY

    return max(scores, key=lambda c: scores[c])


def run_classification() -> Dict[str, Any]:
    """
    Classify all unclassified articles and update their category.
    Also re-assigns event categories based on majority vote.
    """
    cfg = get_config()
    patterns = _build_patterns(cfg)
    if not patterns:
        logger.warning("No classification keywords configured.")
        return {"classified": 0}

    conn = get_connection()
    try:
        # Convert to plain dicts immediately to avoid sqlite3.Row key-access issues
        articles = [
            dict(r) for r in conn.execute(
                "SELECT id, title, content_clean FROM articles"
                " WHERE category IS NULL OR category = 'General News'"
            ).fetchall()
        ]

        classified = 0
        with conn:
            for art in articles:
                try:
                    text = f"{art.get('title', '')} {art.get('content_clean') or ''}"
                    new_category = classify_text(text, patterns)
                    conn.execute(
                        "UPDATE articles SET category = ? WHERE id = ?",
                        (new_category, art["id"]),
                    )
                    classified += 1
                except Exception as exc:
                    logger.warning("Classification skipped for article %s: %s", art.get("id"), exc)

            # Update event categories via majority vote of their articles
            event_ids = [
                r[0] for r in conn.execute("SELECT id FROM events").fetchall()
            ]
            for event_id in event_ids:
                try:
                    cats = [
                        r[0] for r in conn.execute(
                            """SELECT a.category FROM articles a
                               JOIN event_clusters ec ON ec.article_id = a.id
                               WHERE ec.event_id = ? AND a.category IS NOT NULL""",
                            (event_id,),
                        ).fetchall()
                    ]
                    if cats:
                        majority = Counter(cats).most_common(1)[0][0]
                        conn.execute(
                            "UPDATE events SET category = ? WHERE id = ?",
                            (majority, event_id),
                        )
                except Exception as exc:
                    logger.warning("Event category update skipped for event %s: %s", event_id, exc)

    finally:
        conn.close()

    logger.info("Classification: %d articles classified", classified)
    return {"classified": classified}
