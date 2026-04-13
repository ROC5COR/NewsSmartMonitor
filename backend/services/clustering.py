"""
Event clustering service.
Phase 1 — sklearn TF-IDF + DBSCAN cosine clustering.
Phase 2 — optional LLM summary/entity enrichment (handled in main pipeline).
"""
import json
import logging
import hashlib
from collections import Counter
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import DBSCAN
from sklearn.metrics.pairwise import cosine_similarity as sklearn_cosine_similarity

from backend.database import get_connection
from backend.utils.text import top_keywords, get_stopwords
from backend.utils.config import get_config

logger = logging.getLogger(__name__)


def _fetch_unprocessed(window_hours: int) -> List[Dict[str, Any]]:
    """Fetch articles that haven't been assigned to a cluster yet."""
    cutoff = (datetime.now(tz=timezone.utc) - timedelta(hours=window_hours)).isoformat()
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT id, title, content_clean, source, published_at, category
        FROM articles
        WHERE cluster_id IS NULL
          AND (published_at IS NULL OR published_at >= ?)
        ORDER BY published_at ASC
        """,
        (cutoff,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _fetch_existing_events(window_hours: int) -> List[Dict[str, Any]]:
    """Fetch recent events for incremental cluster assignment."""
    cutoff = (datetime.now(tz=timezone.utc) - timedelta(hours=window_hours)).isoformat()
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT e.id, e.cluster_key, e.title, e.keywords,
               GROUP_CONCAT(a.content_clean, ' ') AS combined_text
        FROM events e
        JOIN event_clusters ec ON ec.event_id = e.id
        JOIN articles a ON a.id = ec.article_id
        WHERE e.last_seen >= ?
        GROUP BY e.id
        """,
        (cutoff,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _cluster_key(article_ids: List[int]) -> str:
    key = "-".join(str(i) for i in sorted(article_ids))
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def _upsert_event(conn, cluster_key: str, title: str, category: str,
                  keywords: List[str], first_seen: str, last_seen: str,
                  article_ids: List[int], scores: Dict[int, float]) -> int:
    """Insert or update an event; link articles; returns event id."""
    row = conn.execute(
        "SELECT id FROM events WHERE cluster_key = ?", (cluster_key,)
    ).fetchone()

    if row:
        event_id = row[0]  # positional access — immune to row_factory issues
        conn.execute(
            """UPDATE events SET last_seen = ?, keywords = ? WHERE id = ?""",
            (last_seen, json.dumps(keywords), event_id),
        )
    else:
        cur = conn.execute(
            """INSERT INTO events (cluster_key, title, category, keywords, first_seen, last_seen)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (cluster_key, title, category, json.dumps(keywords), first_seen, last_seen),
        )
        event_id = cur.lastrowid

    for art_id in article_ids:
        score = scores.get(art_id, 0.0)
        conn.execute(
            """INSERT OR IGNORE INTO event_clusters (event_id, article_id, similarity_score)
               VALUES (?, ?, ?)""",
            (event_id, art_id, score),
        )
        conn.execute(
            "UPDATE articles SET cluster_id = ? WHERE id = ?", (event_id, art_id)
        )

    conn.execute(
        "UPDATE events SET article_count = (SELECT COUNT(*) FROM event_clusters WHERE event_id = ?) WHERE id = ?",
        (event_id, event_id),
    )
    return event_id


def run_clustering() -> Dict[str, Any]:
    """
    Main clustering pipeline.

    Phase 1 — TF-IDF vectorization (sklearn):
      - TfidfVectorizer with bigrams, log-TF normalization, English stopwords
      - Pairwise cosine similarity matrix
      - DBSCAN on the distance matrix for density-based grouping

    Phase 2 — result persistence:
      - Upsert events and link articles in the DB
    """
    cfg = get_config()
    cluster_cfg = cfg.get("clustering", {})
    threshold: float   = cluster_cfg.get("similarity_threshold", 0.25)
    window_hours: int  = cluster_cfg.get("time_window_hours", 24)
    min_cluster_size: int = cluster_cfg.get("min_cluster_size", 2)
    extra_stopwords: List[str] = cfg.get("analysis", {}).get("stopwords_extra", [])
    stopwords = get_stopwords(extra_stopwords)
    min_kw_len: int = cfg.get("analysis", {}).get("min_keyword_length", 4)

    articles = _fetch_unprocessed(window_hours)
    if not articles:
        logger.info("No unprocessed articles to cluster.")
        return {"events_created": 0, "articles_clustered": 0}

    # -----------------------------------------------------------------------
    # Phase 1a — sklearn TF-IDF vectorization
    # -----------------------------------------------------------------------
    corpus = [
        f"{a.get('title', '')} {a.get('content_clean') or ''}" for a in articles
    ]

    # Build a list of custom stopwords sklearn can use
    sk_stopwords = list(stopwords) if stopwords else "english"

    vectorizer = TfidfVectorizer(
        max_features=8000,
        ngram_range=(1, 2),       # unigrams + bigrams capture phrases
        sublinear_tf=True,         # log(1 + tf) — dampens common terms
        min_df=1,
        stop_words=sk_stopwords,
    )

    try:
        tfidf_matrix = vectorizer.fit_transform(corpus)
    except ValueError as exc:
        logger.warning("TF-IDF vectorization failed (empty vocabulary?): %s", exc)
        return {"events_created": 0, "articles_clustered": 0}

    # -----------------------------------------------------------------------
    # Phase 1b — pairwise cosine similarity → distance matrix
    # -----------------------------------------------------------------------
    sim_matrix = sklearn_cosine_similarity(tfidf_matrix)    # dense n×n matrix
    dist_matrix = 1.0 - sim_matrix
    np.clip(dist_matrix, 0.0, 2.0, out=dist_matrix)         # guard fp rounding

    # -----------------------------------------------------------------------
    # Phase 1c — DBSCAN clustering on the distance matrix
    #   eps = 1 - threshold  (e.g., threshold=0.25 → eps=0.75)
    #   min_samples=1 → every article belongs to some cluster (no noise)
    # -----------------------------------------------------------------------
    eps = max(1.0 - threshold, 0.01)
    db = DBSCAN(eps=eps, min_samples=1, metric="precomputed", n_jobs=1)
    labels = db.fit_predict(dist_matrix)

    # Group article indices by cluster label
    clusters: Dict[int, List[int]] = {}
    for i, label in enumerate(labels):
        clusters.setdefault(int(label), []).append(i)

    logger.info(
        "TF-IDF/DBSCAN: %d articles → %d clusters (threshold=%.2f, eps=%.2f)",
        len(articles), len(clusters), threshold, eps,
    )

    # -----------------------------------------------------------------------
    # Phase 2 — persist clusters as events
    # -----------------------------------------------------------------------
    events_created    = 0
    articles_clustered = 0

    conn = get_connection()
    try:
        with conn:
            for c_idx, member_indices in clusters.items():
                try:
                    art_dicts = [articles[i] for i in member_indices]
                    art_ids   = [a["id"] for a in art_dicts]

                    representative = max(art_dicts, key=lambda a: len(a.get("title") or ""))
                    title    = representative.get("title") or "Untitled Event"
                    cats     = [a.get("category") or "General News" for a in art_dicts]
                    category = Counter(cats).most_common(1)[0][0]

                    combined = " ".join(
                        f"{a.get('title', '')} {a.get('content_clean') or ''}"
                        for a in art_dicts
                    )
                    keywords = top_keywords(
                        combined, n=10, stopwords=stopwords, min_length=min_kw_len
                    )

                    dates      = [a["published_at"] for a in art_dicts if a.get("published_at")]
                    first_seen = min(dates) if dates else datetime.now(tz=timezone.utc).isoformat()
                    last_seen  = max(dates) if dates else first_seen

                    ck = _cluster_key(art_ids)

                    # Per-article similarity score vs. the representative article
                    rep_vec  = tfidf_matrix[member_indices[0]]
                    scores: Dict[int, float] = {}
                    for j, art_id in enumerate(art_ids):
                        s = float(sim_matrix[member_indices[j], member_indices[0]])
                        scores[art_id] = round(s, 4)

                    _upsert_event(
                        conn, ck, title, category, keywords,
                        first_seen, last_seen, art_ids, scores,
                    )

                    if len(art_ids) >= min_cluster_size:
                        events_created += 1
                    articles_clustered += len(art_ids)

                except Exception as exc:
                    logger.warning("Skipping cluster %d: %s", c_idx, exc, exc_info=True)
    finally:
        conn.close()

    logger.info(
        "Clustering done: %d articles → %d clusters (%d multi-article events)",
        articles_clustered, len(clusters), events_created,
    )
    return {
        "events_created":    events_created,
        "articles_clustered": articles_clustered,
        "total_clusters":    len(clusters),
    }
