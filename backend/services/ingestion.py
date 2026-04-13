"""
Ingestion service — fetches articles from RSS feeds, deduplicates, and stores them.
"""
import logging
import time
from datetime import datetime, timezone
from typing import List, Dict, Any

import feedparser
import httpx
from bs4 import BeautifulSoup

from backend.database import get_connection
from backend.utils.text import strip_html, clean_text, url_hash
from backend.utils.config import get_config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Feed fetching
# ---------------------------------------------------------------------------

def _parse_date(entry: Any) -> datetime:
    """Extract published datetime from a feedparser entry."""
    for attr in ("published_parsed", "updated_parsed", "created_parsed"):
        val = getattr(entry, attr, None)
        if val:
            return datetime(*val[:6], tzinfo=timezone.utc)
    return datetime.now(tz=timezone.utc)


def _fetch_feed(url: str, timeout: int = 20) -> List[Dict[str, Any]]:
    """Fetch and parse an RSS/Atom feed. Returns list of raw article dicts."""
    articles = []
    try:
        response = httpx.get(
            url,
            timeout=timeout,
            headers={"User-Agent": "NewsSmartMonitor/1.0 (RSS reader)"},
            follow_redirects=True,
        )
        response.raise_for_status()
        feed = feedparser.parse(response.text)
    except Exception as exc:
        logger.warning("Failed to fetch feed %s: %s", url, exc)
        return []

    source_title = feed.feed.get("title", url)

    for entry in feed.entries:
        link = entry.get("link", "") or entry.get("id", "")
        if not link:
            continue

        title = strip_html(entry.get("title", "")).strip()
        if not title:
            continue

        # Extract content
        content_raw = ""
        for field in ("content", "summary", "description"):
            val = entry.get(field)
            if val:
                if isinstance(val, list):
                    content_raw = val[0].get("value", "") if val else ""
                else:
                    content_raw = val
                break

        articles.append(
            {
                "url": link,
                "url_hash": url_hash(link),
                "title": title,
                "source": source_title,
                "published_at": _parse_date(entry),
                "content_raw": content_raw,
                "content_clean": clean_text(strip_html(content_raw)),
            }
        )

    logger.info("Fetched %d articles from %s", len(articles), url)
    return articles


def _scrape_article(url: str, timeout: int = 15) -> str:
    """Fallback: scrape plain text from an article URL."""
    try:
        response = httpx.get(
            url,
            timeout=timeout,
            headers={"User-Agent": "NewsSmartMonitor/1.0"},
            follow_redirects=True,
        )
        soup = BeautifulSoup(response.text, "lxml")
        for tag in soup(["script", "style", "nav", "header", "footer", "aside"]):
            tag.decompose()
        return " ".join(soup.get_text(separator=" ").split())
    except Exception as exc:
        logger.debug("Scrape failed for %s: %s", url, exc)
        return ""


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------

def _insert_articles(articles: List[Dict[str, Any]], cfg: Dict[str, Any]) -> int:
    """Bulk-insert articles, skipping duplicates. Returns count inserted."""
    if not articles:
        return 0

    conn = get_connection()
    inserted = 0
    try:
        with conn:
            for art in articles:
                try:
                    cur = conn.execute(
                        """INSERT OR IGNORE INTO articles
                               (url, url_hash, title, source, published_at, content_raw, content_clean)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (
                            art.get("url", ""),
                            art.get("url_hash", ""),
                            art.get("title", ""),
                            art.get("source"),
                            art["published_at"].isoformat() if art.get("published_at") else None,
                            art.get("content_raw"),
                            art.get("content_clean"),
                        ),
                    )
                    if cur.rowcount:
                        inserted += 1
                except Exception as exc:
                    logger.debug("Insert skipped: %s", exc)
    finally:
        conn.close()
    return inserted


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_ingestion() -> Dict[str, Any]:
    """
    Fetch all enabled sources and insert new articles.
    Returns a summary dict.
    """
    cfg = get_config()
    sources = cfg.get("sources", [])
    max_per_source = cfg.get("ingestion", {}).get("max_articles_per_source", 100)

    total_fetched = 0
    total_inserted = 0
    errors: List[str] = []

    for source in sources:
        if not source.get("enabled", True):
            continue
        url = source.get("url", "")
        name = source.get("name", url)
        try:
            articles = _fetch_feed(url)
            articles = articles[:max_per_source]
            total_fetched += len(articles)
            inserted = _insert_articles(articles, cfg)
            total_inserted += inserted
            logger.info("[%s] fetched=%d inserted=%d", name, len(articles), inserted)
        except Exception as exc:
            msg = f"Source '{name}' failed: {exc}"
            logger.error(msg)
            errors.append(msg)

    logger.info(
        "Ingestion complete: fetched=%d inserted=%d errors=%d",
        total_fetched,
        total_inserted,
        len(errors),
    )
    return {
        "fetched": total_fetched,
        "inserted": total_inserted,
        "errors": errors,
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
    }
