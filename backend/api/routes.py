"""
FastAPI route definitions.
All endpoints return JSON and support filtering by category, date range, and keywords.
"""
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, BackgroundTasks

from backend.database import get_connection
from backend.api.schemas import (
    ArticleOut, EventOut, EventDetailOut, EntityOut,
    TrendsResponse, TrendOut, CategoryDistOut, IngestionResult, StatsOut,
)
from backend.services.analysis import get_trending_keywords, get_category_distribution
from backend.services import llm

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _parse_keywords(text: str, keyword: Optional[str]) -> bool:
    """Check if a keyword filter matches text."""
    if not keyword:
        return True
    return keyword.lower() in (text or "").lower()


# ---------------------------------------------------------------------------
# Articles
# ---------------------------------------------------------------------------

@router.get("/articles", response_model=List[ArticleOut])
def list_articles(
    category: Optional[str] = Query(None, description="Filter by category"),
    start: Optional[str] = Query(None, description="ISO datetime (inclusive)"),
    end: Optional[str] = Query(None, description="ISO datetime (inclusive)"),
    keyword: Optional[str] = Query(None, description="Keyword search in title/content"),
    source: Optional[str] = Query(None, description="Filter by source name"),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
):
    offset = (page - 1) * limit
    conditions = []
    params: list = []

    if category:
        conditions.append("category = ?")
        params.append(category)
    if start:
        conditions.append("published_at >= ?")
        params.append(start)
    if end:
        conditions.append("published_at <= ?")
        params.append(end)
    if source:
        conditions.append("source LIKE ?")
        params.append(f"%{source}%")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    # FTS keyword search
    if keyword:
        conn = get_connection()
        try:
            fts_rows = conn.execute(
                f"""SELECT a.id, a.url, a.title, a.source, a.published_at, a.fetched_at,
                           a.category, a.cluster_id, a.content_clean
                    FROM articles_fts f
                    JOIN articles a ON a.id = f.rowid
                    {where}
                    AND articles_fts MATCH ?
                    ORDER BY rank
                    LIMIT ? OFFSET ?""",
                params + [keyword, limit, offset],
            ).fetchall()
        except Exception:
            # FTS MATCH syntax errors should not crash the endpoint
            fts_rows = []
        finally:
            conn.close()
        return [ArticleOut(**dict(r)) for r in fts_rows]

    conn = get_connection()
    try:
        rows = conn.execute(
            f"""SELECT id, url, title, source, published_at, fetched_at,
                       category, cluster_id, content_clean
                FROM articles
                {where}
                ORDER BY published_at DESC
                LIMIT ? OFFSET ?""",
            params + [limit, offset],
        ).fetchall()
    finally:
        conn.close()
    return [ArticleOut(**dict(r)) for r in rows]


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

@router.get("/events", response_model=List[EventOut])
def list_events(
    category: Optional[str] = Query(None),
    start: Optional[str] = Query(None, description="ISO datetime"),
    end: Optional[str] = Query(None, description="ISO datetime"),
    keyword: Optional[str] = Query(None, description="Search in event title/keywords"),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
):
    offset = (page - 1) * limit
    conditions = []
    params: list = []

    if category:
        conditions.append("category = ?")
        params.append(category)
    if start:
        conditions.append("last_seen >= ?")
        params.append(start)
    if end:
        conditions.append("first_seen <= ?")
        params.append(end)
    if keyword:
        conditions.append("(title LIKE ? OR keywords LIKE ?)")
        params.extend([f"%{keyword}%", f"%{keyword}%"])

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    conn = get_connection()
    try:
        rows = conn.execute(
            f"""SELECT id, cluster_key, title, summary, category,
                       article_count, first_seen, last_seen, keywords
                FROM events
                {where}
                ORDER BY last_seen DESC
                LIMIT ? OFFSET ?""",
            params + [limit, offset],
        ).fetchall()
    finally:
        conn.close()

    results = []
    for r in rows:
        d = dict(r)
        try:
            d["keywords"] = json.loads(d["keywords"] or "[]")
        except (json.JSONDecodeError, TypeError):
            d["keywords"] = []
        results.append(EventOut(**d))
    return results


@router.get("/events/{event_id}", response_model=EventDetailOut)
def get_event(event_id: int):
    conn = get_connection()
    try:
        event_row = conn.execute(
            """SELECT id, cluster_key, title, summary, category,
                      article_count, first_seen, last_seen, keywords
               FROM events WHERE id = ?""",
            (event_id,),
        ).fetchone()

        if not event_row:
            raise HTTPException(status_code=404, detail="Event not found")

        article_rows = conn.execute(
            """SELECT a.id, a.url, a.title, a.source, a.published_at,
                      a.fetched_at, a.category, a.cluster_id, a.content_clean
               FROM articles a
               JOIN event_clusters ec ON ec.article_id = a.id
               WHERE ec.event_id = ?
               ORDER BY a.published_at DESC""",
            (event_id,),
        ).fetchall()
    finally:
        conn.close()

    event_dict = dict(event_row)
    try:
        event_dict["keywords"] = json.loads(event_dict["keywords"] or "[]")
    except (json.JSONDecodeError, TypeError):
        event_dict["keywords"] = []

    articles = [ArticleOut(**dict(r)) for r in article_rows]

    if not event_dict.get("summary") and llm.is_enabled() and articles:
        titles = [a.title for a in articles]
        contents = [a.content_clean or "" for a in articles]
        summary = llm.summarize_event(titles, contents)
        if summary:
            event_dict["summary"] = summary
            _save_event_summary(event_id, summary)

    return EventDetailOut(**event_dict, articles=articles)


def _save_event_summary(event_id: int, summary: str) -> None:
    conn = get_connection()
    try:
        with conn:
            conn.execute("UPDATE events SET summary = ? WHERE id = ?", (summary, event_id))
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Trends
# ---------------------------------------------------------------------------

@router.get("/trends", response_model=TrendsResponse)
def get_trends(hours: int = Query(24, ge=1, le=168)):
    trending = get_trending_keywords(limit=30, hours=hours)
    dist = get_category_distribution(hours=hours)
    narrative = llm.narrate_trends(trending) if llm.is_enabled() else None

    return TrendsResponse(
        trending=[TrendOut(**t) for t in trending],
        category_distribution=[CategoryDistOut(**d) for d in dist],
        narrative=narrative,
    )


# ---------------------------------------------------------------------------
# Entities
# ---------------------------------------------------------------------------

@router.get("/entities", response_model=List[EntityOut])
def list_entities(
    type: Optional[str] = Query(None, description="country | organization | person | weapon"),
    event_id: Optional[int] = Query(None),
    limit: int = Query(50, ge=1, le=200),
):
    conditions = []
    params: list = []

    if type:
        conditions.append("entity_type = ?")
        params.append(type)
    if event_id is not None:
        conditions.append("event_id = ?")
        params.append(event_id)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    conn = get_connection()
    try:
        rows = conn.execute(
            f"""SELECT id, name, entity_type, article_id, event_id, frequency
                FROM entities
                {where}
                ORDER BY frequency DESC
                LIMIT ?""",
            params + [limit],
        ).fetchall()
    finally:
        conn.close()
    return [EntityOut(**dict(r)) for r in rows]


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------

@router.get("/stats", response_model=StatsOut)
def get_stats():
    cutoff_24h = (datetime.now(tz=timezone.utc) - timedelta(hours=24)).isoformat()
    conn = get_connection()
    try:
        total_articles = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        total_events   = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        total_entities = conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
        articles_24h   = conn.execute(
            "SELECT COUNT(*) FROM articles WHERE published_at >= ?", (cutoff_24h,)
        ).fetchone()[0]
        events_24h = conn.execute(
            "SELECT COUNT(*) FROM events WHERE last_seen >= ?", (cutoff_24h,)
        ).fetchone()[0]
    finally:
        conn.close()

    return StatsOut(
        total_articles=total_articles,
        total_events=total_events,
        total_entities=total_entities,
        articles_last_24h=articles_24h,
        events_last_24h=events_24h,
        llm_enabled=llm.is_enabled(),
    )


# ---------------------------------------------------------------------------
# Manual triggers
# ---------------------------------------------------------------------------

@router.post("/ingest", response_model=IngestionResult)
def trigger_ingestion(background_tasks: BackgroundTasks):
    """Manually trigger an ingestion run (runs synchronously for simplicity)."""
    from backend.services.ingestion import run_ingestion
    result = run_ingestion()
    # Queue processing pipeline in background
    background_tasks.add_task(_run_pipeline)
    return IngestionResult(**result)


def _run_pipeline() -> None:
    from backend.services.clustering import run_clustering
    from backend.services.classification import run_classification
    from backend.services.analysis import run_analysis
    from backend.services.llm_enrichment import run_llm_enrichment
    try:
        run_clustering()
        run_classification()
        run_analysis()
        run_llm_enrichment()
    except Exception as exc:
        logger.error("Pipeline error: %s", exc)
