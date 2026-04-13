"""
LLM enrichment service (Phase 2, optional).

After clustering and classification, this pass:
  1. Generates a structured summary for each unsummarized multi-article event.
  2. Extracts named entities from event text and stores them in the DB.

Completely skipped when LLM is disabled — pipeline always calls this safely.
"""
import json
import logging
from typing import Dict, Any, List

from backend.database import get_connection
from backend.services import llm
from backend.utils.config import get_config

logger = logging.getLogger(__name__)

# Max events to enrich per pipeline run (prevents blocking the scheduler)
_BATCH_SIZE = 10


def _fetch_unenriched_events(batch_size: int) -> List[Dict[str, Any]]:
    """Return events that have no summary yet and have ≥2 articles."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT e.id,
                   GROUP_CONCAT(a.title,         '|||') AS titles,
                   GROUP_CONCAT(a.content_clean,  '|||') AS contents
            FROM events e
            JOIN event_clusters ec ON ec.event_id = e.id
            JOIN articles a        ON a.id = ec.article_id
            WHERE e.summary IS NULL
              AND e.article_count >= 2
            GROUP BY e.id
            LIMIT ?
            """,
            (batch_size,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _save_summary(event_id: int, summary: str) -> None:
    conn = get_connection()
    try:
        with conn:
            conn.execute(
                "UPDATE events SET summary = ? WHERE id = ?",
                (summary, event_id),
            )
    finally:
        conn.close()


def _save_entities(event_id: int, entities: Dict[str, List[str]]) -> None:
    type_map = {
        "countries":     "country",
        "organizations": "organization",
        "people":        "person",
        "weapons":       "weapon",
    }
    conn = get_connection()
    try:
        with conn:
            for key, names in entities.items():
                entity_type = type_map.get(key, key)
                for name in names:
                    name = name.strip()
                    if not name:
                        continue
                    # Upsert: increment frequency if already seen for this event
                    existing = conn.execute(
                        "SELECT id, frequency FROM entities WHERE name = ? AND entity_type = ? AND event_id = ?",
                        (name, entity_type, event_id),
                    ).fetchone()
                    if existing:
                        conn.execute(
                            "UPDATE entities SET frequency = frequency + 1 WHERE id = ?",
                            (existing[0],),
                        )
                    else:
                        conn.execute(
                            "INSERT INTO entities (name, entity_type, event_id, frequency) VALUES (?, ?, ?, 1)",
                            (name, entity_type, event_id),
                        )
    finally:
        conn.close()


def run_llm_enrichment() -> Dict[str, Any]:
    """
    Enrich unsummarized events with LLM summaries and entity extraction.
    No-op when LLM is disabled.
    """
    if not llm.is_enabled():
        return {"enriched": 0, "skipped": "llm_disabled"}

    events = _fetch_unenriched_events(_BATCH_SIZE)
    if not events:
        logger.info("LLM enrichment: no pending events.")
        return {"enriched": 0}

    enriched = 0
    for evt in events:
        event_id = evt["id"]
        try:
            titles   = [t for t in (evt.get("titles") or "").split("|||") if t.strip()]
            contents = [c for c in (evt.get("contents") or "").split("|||") if c.strip()]

            if not titles:
                continue

            # 1. Summarize
            summary = llm.summarize_event(titles, contents)
            if summary:
                _save_summary(event_id, summary)

            # 2. Extract entities from combined title+content text
            combined = " ".join(titles[:5]) + " " + " ".join(c[:200] for c in contents[:3])
            entities = llm.extract_entities(combined)
            _save_entities(event_id, entities)

            enriched += 1
            logger.info("LLM enrichment: event %d enriched.", event_id)

        except Exception as exc:
            logger.warning("LLM enrichment failed for event %d: %s", event_id, exc)

    logger.info("LLM enrichment: %d/%d events enriched.", enriched, len(events))
    return {"enriched": enriched, "attempted": len(events)}
