# News Smart Monitor

A lightweight, edge-deployable news intelligence system. Ingests articles from RSS feeds, clusters them into events, classifies by category, detects trends and anomalies, and serves everything through a clean web UI — all without any cloud dependency.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     News Smart Monitor                       │
├──────────────┬──────────────┬───────────────┬───────────────┤
│  Ingestion   │  Clustering  │ Classification│   Analysis    │
│  (RSS/HTTP)  │  (TF-IDF +   │  (keywords +  │  (freq, spike │
│              │   cosine)    │   opt. LLM)   │   cooccur)    │
├──────────────┴──────────────┴───────────────┴───────────────┤
│                    SQLite (FTS5)                             │
│          articles · events · entities · trends              │
├─────────────────────────────────────────────────────────────┤
│              FastAPI REST API  (/api/*)                      │
├─────────────────────────────────────────────────────────────┤
│           Vanilla JS SPA (News Feed · Events · Trends)      │
└─────────────────────────────────────────────────────────────┘
```

### Components

| Component | File | Description |
|---|---|---|
| Ingestion | `backend/services/ingestion.py` | RSS fetching, dedup, normalization |
| Clustering | `backend/services/clustering.py` | TF-IDF cosine similarity event grouping |
| Classification | `backend/services/classification.py` | Keyword-based category assignment |
| Analysis | `backend/services/analysis.py` | Trend/spike/co-occurrence detection |
| LLM (optional) | `backend/services/llm.py` | Summarization, entity extraction, narration |
| API | `backend/api/routes.py` | FastAPI REST endpoints |
| Database | `backend/database/db.py` | SQLite schema + FTS5 |
| Frontend | `frontend/` | Single-page app (HTML/CSS/JS) |

---

## Setup

### Prerequisites

- Python 3.11+
- pip

### Install

```bash
cd NewsSmartMonitor
pip install -r requirements.txt
```

### Run

```bash
python main.py
```

Then open **http://localhost:8000** in your browser.

The system will:
1. Initialize the SQLite database at `data/newsmonitor.db`
2. Immediately run a full ingestion + clustering + analysis pass
3. Repeat automatically every 15 minutes (configurable)

---

## Docker

```bash
# Build and run
docker compose up -d

# View logs
docker compose logs -f

# Stop
docker compose down
```

Data persists in the `./data/` directory.

---

## Configuration

Edit `config/config.yaml` before starting:

```yaml
ingestion:
  interval_minutes: 15        # How often to fetch news
  max_articles_per_source: 100

sources:
  - name: "Google News"
    url: "https://news.google.com/rss"
    enabled: true
  - name: "My Custom Feed"
    url: "https://example.com/feed.rss"
    enabled: true

llm:
  enabled: false              # Set true to enable LLM features
  endpoint: "http://localhost:11434/api/generate"
  model: "llama3"
```

### Adding RSS Sources

Add entries under `sources:` in the config file. No restart needed — changes apply on next ingestion cycle.

### Enabling LLM (Optional)

1. Run a local LLM server (e.g., [Ollama](https://ollama.ai)):
   ```bash
   ollama serve
   ollama pull llama3
   ```
2. Set `llm.enabled: true` in `config.yaml`

LLM features enabled when active:
- Event summaries (what happened / why it matters / implications)
- Entity extraction (countries, organizations, people, weapons)
- Trend narration (natural-language trend insights)

The system works fully without LLM — rule-based fallbacks handle all classification and analysis.

---

## API Reference

Base URL: `http://localhost:8000/api`

| Method | Endpoint | Description |
|---|---|---|
| GET | `/articles` | List articles with filters |
| GET | `/events` | List event clusters |
| GET | `/events/{id}` | Event detail + linked articles |
| GET | `/trends` | Trending keywords + category distribution |
| GET | `/entities` | Named entities |
| GET | `/stats` | System statistics |
| POST | `/ingest` | Trigger manual ingestion |

### Query Parameters

**`/articles`** and **`/events`**:
- `category` — filter by category name
- `start` / `end` — ISO datetime range
- `keyword` — full-text search
- `page` / `limit` — pagination

**`/trends`**:
- `hours` — lookback window (default: 24)

**`/entities`**:
- `type` — `country | organization | person | weapon`
- `event_id` — filter by event

Interactive API docs: **http://localhost:8000/docs**

---

## Web Interface

| View | Description |
|---|---|
| **News Feed** | Raw articles, filterable by category/keyword/time |
| **Events** | Clustered events with article count, keywords, category |
| **Trends** | Keyword frequency bars, category distribution, LLM narration |
| **Entities** | Extracted named entities (requires LLM) |

Filters (top bar) apply across all views. Click any event to open a detail modal with all linked articles and LLM summary.

---

## Categories

| Category | Keywords (sample) |
|---|---|
| Geopolitics | war, sanctions, treaty, NATO, diplomacy, coup |
| Defense | military, missile, army, drone, nuclear, airstrike |
| Cybersecurity | hack, ransomware, breach, malware, zero-day |
| Energy & Commodities | oil, gas, OPEC, pipeline, crude, LNG |
| Financial Instability | inflation, recession, bank, debt, crash, IMF |
| General News | (fallback) |

Edit keywords in `config.yaml` under `classification.keywords`.

---

## Project Structure

```
NewsSmartMonitor/
├── main.py                        # App entry point + scheduler
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── config/
│   └── config.yaml                # All configuration
├── backend/
│   ├── database/
│   │   └── db.py                  # Schema, init, connection
│   ├── services/
│   │   ├── ingestion.py           # RSS fetch + store
│   │   ├── clustering.py          # TF-IDF event clustering
│   │   ├── classification.py      # Category classification
│   │   ├── analysis.py            # Trend + spike detection
│   │   └── llm.py                 # Optional LLM integration
│   ├── api/
│   │   ├── routes.py              # FastAPI endpoints
│   │   └── schemas.py             # Pydantic response models
│   └── utils/
│       ├── text.py                # Cleaning, tokenization, TF-IDF
│       └── config.py              # Config loader
├── frontend/
│   ├── index.html                 # SPA entry point
│   └── static/
│       ├── css/style.css
│       └── js/app.js
└── data/
    └── newsmonitor.db             # SQLite database (auto-created)
```

---

## Performance

- **Memory**: ~150–400 MB typical (no GPU needed)
- **Startup**: < 5 seconds
- **Ingestion**: ~2–5s per source
- **Clustering**: scales to thousands of articles in seconds

## Offline Operation

Once articles are ingested, the system operates fully offline:
- All data is stored in local SQLite
- The web UI serves from the local FastAPI server
- Ingestion retries gracefully when connectivity returns
