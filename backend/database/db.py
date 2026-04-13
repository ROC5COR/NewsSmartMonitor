"""
Database initialization and connection management.
Uses SQLite with FTS5 for full-text search.
"""
import sqlite3
import os
from pathlib import Path


_DB_PATH: str = "data/newsmonitor.db"


def set_db_path(path: str) -> None:
    global _DB_PATH
    _DB_PATH = path


def get_connection() -> sqlite3.Connection:
    Path(_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


SCHEMA_SQL = """
-- Core articles table
CREATE TABLE IF NOT EXISTS articles (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    url           TEXT    UNIQUE NOT NULL,
    url_hash      TEXT    UNIQUE NOT NULL,
    title         TEXT    NOT NULL,
    source        TEXT,
    published_at  DATETIME,
    fetched_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    content_raw   TEXT,
    content_clean TEXT,
    category      TEXT    DEFAULT 'General News',
    cluster_id    INTEGER,
    processed     INTEGER DEFAULT 0
);

-- FTS5 index for full-text search over articles
CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5(
    title,
    content_clean,
    source,
    content='articles',
    content_rowid='id'
);

-- Triggers to keep FTS in sync
CREATE TRIGGER IF NOT EXISTS articles_ai AFTER INSERT ON articles BEGIN
    INSERT INTO articles_fts(rowid, title, content_clean, source)
    VALUES (new.id, new.title, new.content_clean, new.source);
END;

CREATE TRIGGER IF NOT EXISTS articles_ad AFTER DELETE ON articles BEGIN
    INSERT INTO articles_fts(articles_fts, rowid, title, content_clean, source)
    VALUES ('delete', old.id, old.title, old.content_clean, old.source);
END;

CREATE TRIGGER IF NOT EXISTS articles_au AFTER UPDATE ON articles BEGIN
    INSERT INTO articles_fts(articles_fts, rowid, title, content_clean, source)
    VALUES ('delete', old.id, old.title, old.content_clean, old.source);
    INSERT INTO articles_fts(rowid, title, content_clean, source)
    VALUES (new.id, new.title, new.content_clean, new.source);
END;

-- Events (clusters of related articles)
CREATE TABLE IF NOT EXISTS events (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    cluster_key   TEXT    UNIQUE NOT NULL,
    title         TEXT,
    summary       TEXT,
    category      TEXT    DEFAULT 'General News',
    article_count INTEGER DEFAULT 0,
    first_seen    DATETIME,
    last_seen     DATETIME,
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    keywords      TEXT    DEFAULT '[]'
);

-- Pivot: which articles belong to which event
CREATE TABLE IF NOT EXISTS event_clusters (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id         INTEGER NOT NULL REFERENCES events(id),
    article_id       INTEGER NOT NULL REFERENCES articles(id),
    similarity_score REAL    DEFAULT 0.0,
    UNIQUE(event_id, article_id)
);

-- Named entities extracted from articles / events
CREATE TABLE IF NOT EXISTS entities (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    entity_type TEXT    NOT NULL,  -- country | organization | person | weapon
    article_id  INTEGER REFERENCES articles(id),
    event_id    INTEGER REFERENCES events(id),
    frequency   INTEGER DEFAULT 1
);

-- Keyword frequency time-series for trend detection
CREATE TABLE IF NOT EXISTS trends (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword      TEXT    NOT NULL,
    period_start DATETIME NOT NULL,
    period_end   DATETIME NOT NULL,
    frequency    INTEGER DEFAULT 0,
    trend_score  REAL    DEFAULT 0.0,
    is_anomaly   INTEGER DEFAULT 0,
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_articles_published  ON articles(published_at);
CREATE INDEX IF NOT EXISTS idx_articles_cluster    ON articles(cluster_id);
CREATE INDEX IF NOT EXISTS idx_articles_category   ON articles(category);
CREATE INDEX IF NOT EXISTS idx_articles_processed  ON articles(processed);
CREATE INDEX IF NOT EXISTS idx_event_clusters_evt  ON event_clusters(event_id);
CREATE INDEX IF NOT EXISTS idx_event_clusters_art  ON event_clusters(article_id);
CREATE INDEX IF NOT EXISTS idx_entities_type       ON entities(entity_type);
CREATE INDEX IF NOT EXISTS idx_trends_keyword      ON trends(keyword);
CREATE INDEX IF NOT EXISTS idx_trends_period       ON trends(period_start);
"""


def init_db(db_path: str | None = None) -> None:
    if db_path:
        set_db_path(db_path)
    conn = get_connection()
    with conn:
        conn.executescript(SCHEMA_SQL)
    conn.close()
