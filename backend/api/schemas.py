"""
Pydantic response schemas for the API layer.
"""
from __future__ import annotations
from datetime import datetime
from typing import List, Optional, Any
from pydantic import BaseModel


class ArticleOut(BaseModel):
    id: int
    url: str
    title: str
    source: Optional[str] = None
    published_at: Optional[str] = None
    fetched_at: Optional[str] = None
    category: Optional[str] = None
    cluster_id: Optional[int] = None
    content_clean: Optional[str] = None


class EventOut(BaseModel):
    id: int
    cluster_key: str
    title: Optional[str] = None
    summary: Optional[str] = None
    category: Optional[str] = None
    article_count: int = 0
    first_seen: Optional[str] = None
    last_seen: Optional[str] = None
    keywords: Optional[Any] = None


class EventDetailOut(EventOut):
    articles: List[ArticleOut] = []


class EntityOut(BaseModel):
    id: int
    name: str
    entity_type: str
    article_id: Optional[int] = None
    event_id: Optional[int] = None
    frequency: int = 1


class TrendOut(BaseModel):
    keyword: str
    total_freq: int
    max_score: float
    is_anomaly: int


class CategoryDistOut(BaseModel):
    category: str
    count: int


class TrendsResponse(BaseModel):
    trending: List[TrendOut]
    category_distribution: List[CategoryDistOut]
    narrative: Optional[str] = None


class IngestionResult(BaseModel):
    fetched: int
    inserted: int
    errors: List[str]
    timestamp: str


class StatsOut(BaseModel):
    total_articles: int
    total_events: int
    total_entities: int
    articles_last_24h: int
    events_last_24h: int
    llm_enabled: bool
