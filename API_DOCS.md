# StartupLens API

Async REST API implemented with FastAPI in `src/server.py`. OpenAPI and Swagger UI are available at `/openapi.json` and `/docs`.

## Runtime architecture

```mermaid
flowchart LR
  UI[React Dashboard] --> API[FastAPI / Uvicorn]
  API --> Cache[Async Redis / FakeRedis fallback]
  API --> Graph[LangGraph CRAG]
  Graph --> Q[Qdrant dense + sparse vectors]
  Graph --> Embed[FastEmbed]
  Graph --> Rank[Sentence Transformers CrossEncoder]
  Graph --> Router[Groq query router / SQLite analytics]
  Graph --> Web[Gemini Search grounding / DuckDuckGo fallback]
  Graph --> Phoenix[Arize Phoenix OpenTelemetry]
  API --> Agent[Gemini analysis via asyncio.to_thread]
```

## Endpoints

### `POST /api/failed-startups`

Runs the asynchronous LangGraph Corrective RAG pipeline. Successful non-error responses are cached for 24 hours under a normalized SHA-256 key. `bypass_cache` skips cache reads; `custom_api_key` remains supported.

Request:

```json
{
  "query": "What can a meal-kit startup learn from failed companies?",
  "bypass_cache": false,
  "custom_api_key": "optional comma-separated Groq key(s)"
}
```

The successful response preserves the `startups`, `summary`, `is_fallback`, `confidence_level`, `hybrid_score`, `risk_graph`, `synthesis`, and `local_references` fields consumed by the dashboard. Missing query returns HTTP 400; missing Groq credentials returns HTTP 401; exhausted keys return HTTP 502.

### `POST /analyze`

Runs the existing synchronous agent API in a worker thread, keeping the event loop available to concurrent requests. Request fields: `idea` and `industry` (required), `geographic_market` (defaults to `Global`), `custom_api_key` and `extra_context` (optional).

Successful response retains the existing `{ "idea": ..., "industry": ..., "research": {...}, "strategy": {...} }` structure. `research` includes `competitors`, `opportunity`, `market_trends`, `market_share_insight`, and `market_sizing`; `strategy` includes `viability_score`, `risk_analysis`, `roadmap`, `summary`, `business_models`, `user_acquisition`, `target_users`, `financials`, `demographics`, `swot`, and `investment_debate`.

### `GET /health`

Returns `status` (`ok`/`degraded`), `qdrant` (`connected`, `collection_name`, `vectors_count`), `redis` (`connected`, `backend`: `redis` or `fakeredis_fallback`), and `phoenix.enabled`.

### `GET /`

Returns basic service liveness.

## Local setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate ; macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m src.rag.ingestion
python -m src.main
```

Configure `GOOGLE_API_KEY` (or `GOOGLE_API_KEYS`) for `/analyze` and `GROQ_API_KEY` (or `GROQ_API_KEYS`) for RAG. RAG settings, including `QDRANT_URL`, `REDIS_URL`, and Phoenix tracing, are loaded from `.env` by `src/rag/config.py`.

## Container stack

```bash
docker-compose up --build
```

Compose starts FastAPI/Uvicorn on port 8000, Qdrant on 6333, Redis on 6379, and Phoenix on 6006/4317. The API uses `QDRANT_URL=http://qdrant:6333`, `REDIS_URL=redis://redis:6379/0`, and `PHOENIX_ENDPOINT=http://phoenix:6006/v1/traces`.

On the first deployment, populate the Compose Qdrant service from the API container after startup:

```bash
docker-compose exec api python -m src.rag.ingestion
```

## Evaluation

```bash
python eval_ragas.py --mode smoke
```

For the full labeled evaluation:

```bash
python -m src.rag.generate_golden_dataset
python eval_ragas.py --mode full
python eval_ragas.py --mode full --retrieval-only
```

The full golden set contains 180 cases. Retrieval-only mode runs its 120 labeled pitches without router or answer-generator LLM calls. Results include per-category summaries and are saved to `ragas_eval_results.json`.
