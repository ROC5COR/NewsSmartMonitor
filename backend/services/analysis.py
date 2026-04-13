"""
Analysis engine.
Computes keyword frequency, trend scores, spike detection, and co-occurrence.
All rule-based — no LLM required.
"""
import json
import logging
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Any, Tuple

from backend.database import get_connection
from backend.utils.text import tokenize, get_stopwords
from backend.utils.config import get_config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fetch_recent_articles(hours: int) -> List[Dict[str, Any]]:
    cutoff = (datetime.now(tz=timezone.utc) - timedelta(hours=hours)).isoformat()
    conn = get_connection()
    rows = conn.execute(
        """SELECT id, title, content_clean, published_at, category
           FROM articles
           WHERE published_at >= ?
           ORDER BY published_at DESC""",
        (cutoff,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _fetch_historical_frequencies(keyword: str, periods: int = 7,
                                   period_hours: int = 24) -> List[int]:
    """Fetch keyword frequency over the last N periods."""
    conn = get_connection()
    rows = conn.execute(
        """SELECT frequency FROM trends
           WHERE keyword = ?
           ORDER BY period_start DESC
           LIMIT ?""",
        (keyword, periods),
    ).fetchall()
    conn.close()
    return [r["frequency"] for r in rows]


# ---------------------------------------------------------------------------
# Keyword frequency
# ---------------------------------------------------------------------------

def compute_keyword_frequencies(articles: List[Dict[str, Any]],
                                  stopwords: set, min_length: int) -> Counter:
    counter: Counter = Counter()
    for art in articles:
        text = f"{art['title']} {art['content_clean'] or ''}"
        tokens = tokenize(text, min_length=min_length, stopwords=stopwords)
        counter.update(tokens)
    return counter


# ---------------------------------------------------------------------------
# Spike / anomaly detection (Z-score based)
# ---------------------------------------------------------------------------

def detect_spikes(current_freq: Counter, threshold: float,
                   historical_lookup_fn) -> List[Dict[str, Any]]:
    """
    For each keyword, compare current count against historical average.
    Returns list of spike dicts.
    """
    spikes = []
    for keyword, count in current_freq.most_common(200):
        history = historical_lookup_fn(keyword)
        if not history:
            continue
        mean = sum(history) / len(history)
        variance = sum((x - mean) ** 2 for x in history) / len(history)
        std = math.sqrt(variance) if variance > 0 else 0
        if std == 0:
            continue
        z_score = (count - mean) / std
        if z_score >= threshold:
            spikes.append({
                "keyword": keyword,
                "current_count": count,
                "historical_mean": round(mean, 2),
                "z_score": round(z_score, 2),
            })
    return sorted(spikes, key=lambda s: -s["z_score"])


# ---------------------------------------------------------------------------
# Co-occurrence detection
# ---------------------------------------------------------------------------

def compute_cooccurrence(articles: List[Dict[str, Any]], stopwords: set,
                          min_length: int, top_n: int = 30) -> List[Dict[str, Any]]:
    """Find pairs of keywords that frequently appear together."""
    pair_counts: Counter = Counter()
    word_counts: Counter = Counter()

    for art in articles:
        text = f"{art['title']} {art['content_clean'] or ''}"
        tokens = list(set(tokenize(text, min_length=min_length, stopwords=stopwords)))
        word_counts.update(tokens)
        for i in range(len(tokens)):
            for j in range(i + 1, len(tokens)):
                pair = tuple(sorted([tokens[i], tokens[j]]))
                pair_counts[pair] += 1

    results = []
    for (w1, w2), count in pair_counts.most_common(top_n):
        if count < 2:
            break
        results.append({"keyword_a": w1, "keyword_b": w2, "count": count})
    return results


# ---------------------------------------------------------------------------
# Trend persistence
# ---------------------------------------------------------------------------

def _upsert_trends(conn, keyword: str, frequency: int, trend_score: float,
                    is_anomaly: bool, period_start: str, period_end: str) -> None:
    conn.execute(
        """INSERT INTO trends (keyword, period_start, period_end, frequency, trend_score, is_anomaly)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT DO NOTHING""",
        (keyword, period_start, period_end, frequency, trend_score, int(is_anomaly)),
    )


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def run_analysis() -> Dict[str, Any]:
    """
    Full analysis pass:
    1. Compute keyword frequencies for the current window.
    2. Detect spikes vs historical baseline.
    3. Compute co-occurrence pairs.
    4. Persist results to the trends table.
    """
    cfg = get_config()
    analysis_cfg = cfg.get("analysis", {})
    window_hours: int = analysis_cfg.get("trend_window_hours", 24)
    spike_threshold: float = analysis_cfg.get("spike_threshold", 2.5)
    min_length: int = analysis_cfg.get("min_keyword_length", 4)
    extra_sw: List[str] = analysis_cfg.get("stopwords_extra", [])
    stopwords = get_stopwords(extra_sw)

    articles = _fetch_recent_articles(window_hours)
    if not articles:
        logger.info("No recent articles for analysis.")
        return {"keywords": 0, "spikes": 0}

    now = datetime.now(tz=timezone.utc)
    period_start = (now - timedelta(hours=window_hours)).isoformat()
    period_end = now.isoformat()

    # Keyword frequencies
    freq = compute_keyword_frequencies(articles, stopwords, min_length)

    # Spike detection
    spikes = detect_spikes(
        freq,
        spike_threshold,
        lambda kw: _fetch_historical_frequencies(kw, periods=7, period_hours=window_hours),
    )
    spike_keywords = {s["keyword"] for s in spikes}

    # Persist trends
    conn = get_connection()
    try:
        with conn:
            for keyword, count in freq.most_common(500):
                try:
                    trend_score = math.log1p(count)
                    _upsert_trends(
                        conn, keyword, count, trend_score,
                        keyword in spike_keywords,
                        period_start, period_end,
                    )
                except Exception as exc:
                    logger.debug("Trend insert skipped for '%s': %s", keyword, exc)
    finally:
        conn.close()

    # Co-occurrence (in memory only, returned via API)
    cooccurrence = compute_cooccurrence(articles, stopwords, min_length, top_n=20)

    logger.info(
        "Analysis: %d articles, %d keywords, %d spikes",
        len(articles), len(freq), len(spikes),
    )
    return {
        "articles_analyzed": len(articles),
        "keywords": len(freq),
        "spikes": len(spikes),
        "spike_list": spikes[:10],
        "cooccurrence": cooccurrence[:10],
    }


def get_trending_keywords(limit: int = 20, hours: int = 24) -> List[Dict[str, Any]]:
    """Retrieve trending keywords from the trends table."""
    cutoff = (datetime.now(tz=timezone.utc) - timedelta(hours=hours)).isoformat()
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT keyword, SUM(frequency) as total_freq,
                      MAX(trend_score) as max_score,
                      MAX(is_anomaly) as is_anomaly
               FROM trends
               WHERE period_start >= ?
               GROUP BY keyword
               ORDER BY total_freq DESC
               LIMIT ?""",
            (cutoff, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_category_distribution(hours: int = 24) -> List[Dict[str, Any]]:
    """Return article counts per category for the last N hours."""
    cutoff = (datetime.now(tz=timezone.utc) - timedelta(hours=hours)).isoformat()
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT category, COUNT(*) as count
               FROM articles
               WHERE published_at >= ?
               GROUP BY category
               ORDER BY count DESC""",
            (cutoff,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
