---
title: StartupLens
emoji: 🔎
colorFrom: gray
colorTo: indigo
sdk: docker
app_port: 8000
pinned: false
---

<div align="center">

# StartupLens — Autonomous AI Co-Pilot for Market Validation

**Venture Intelligence & Autonomous Market Validation Engineering Specification**

[![Live Demo](https://img.shields.io/badge/Live_Demo-Vercel-black?style=flat-square&logo=vercel)](https://startup-lens-ten.vercel.app)
[![Demo Video](https://img.shields.io/badge/Demo_Video-Google_Drive-4285F4?style=flat-square&logo=googledrive&logoColor=white)](https://drive.google.com/drive/u/0/folders/1Fiobl0-W6ajw6asrBZznjJ7qF0629BAj)
[![Stack](https://img.shields.io/badge/Stack-FastAPI_%7C_LangGraph_%7C_Qdrant_%7C_Phoenix_%7C_React-009688?style=flat-square)](https://github.com/sumithshetty2005/StartupLens)
[![RAG Engine](https://img.shields.io/badge/RAG_Engine-Hybrid_Dense_%2B_BM25_%2B_Cross--Encoder_CRAG-6366F1?style=flat-square)](https://github.com/sumithshetty2005/StartupLens)

<br/>

[![01 UI Showcase](https://img.shields.io/badge/01_UI_Showcase-1E293B?style=flat-square)](#product-interface-showcase)
[![02 System HLD](https://img.shields.io/badge/02_System_HLD-1E293B?style=flat-square)](#high-level-design-hld)
[![03 System LLD](https://img.shields.io/badge/03_System_LLD-1E293B?style=flat-square)](#low-level-design-lld)
[![04 Capabilities](https://img.shields.io/badge/04_Capabilities-1E293B?style=flat-square)](#core-capabilities-and-multi-agent-architecture)
[![05 Math Models](https://img.shields.io/badge/05_Math_Models-1E293B?style=flat-square)](#mathematical-formulation-and-scoring-logic)
[![06 Setup & Deploy](https://img.shields.io/badge/06_Setup_%26_Deploy-1E293B?style=flat-square)](#local-installation-and-setup)

<br/>
<br/>

StartupLens is an autonomous venture intelligence and market validation co-pilot engineered to transform raw startup hypotheses into rigorous, data-grounded investment memos in seconds. By orchestrating multi-agent reasoning, real-time web grounding, and corrective retrieval over historical startup post-mortems, the platform enables founders and venture evaluators to de-risk capital allocation before building.

</div>

---

## Product Interface Showcase

<div align="center">
  <img src="docs/screenshots/landing-hero.png" width="100%" alt="StartupLens Landing Interface & 3D Autonomous Simulation"/>
  <br/>
  <sub><b>Figure 1:</b> Interactive Landing Interface with 3D Autonomous Simulation Scene and Direct Market Diagnostic Entry</sub>
</div>

<br/>

<img align="left" width="55%" src="docs/screenshots/dashboard-input.png" alt="Startup Hypothesis & Market Targeting Configuration"/>

### Hypothesis Formulation & Territorial Market Scoping
- **Structured Parameter Ingestion:** Ingests raw startup thesis narratives, multi-sector industry classifications (`Fintech`, `Health Care`, `Retail Trade`, `EdTech`), and targeted geographic territory bounds (`Global`, `US`, `India`, `EU`).
- **Flexible Guest & Authenticated Profiles:** Operates with zero friction in guest mode or connects to Supabase Auth to persist historical analyses, pin findings, and audit investment intelligence runs.
- **Pre-Flight Input Normalization:** Sanitizes prompt vectors, executes regex boundary sanitization, and prepares dual concurrent payload dispatches to the FastAPI gateway.

<br clear="both"/>

---

<img align="right" width="55%" src="docs/screenshots/realtime-agent-execution.png" alt="Real-Time Proactive Agent Execution & Vector Retrieval Monitor"/>

### Real-Time Autonomous Agent Execution & Retrieval Monitor
- **Live Grounding Telemetry:** Streams real-time sub-agent execution progress as the Web Researcher activates Google Search grounding tools to gather active competitor metrics and market shifts.
- **Hybrid Vector Matching:** Uses Qdrant named dense and sparse vectors with reciprocal-rank fusion over curated failure post-mortems.
- **Transparent Audit Trail:** Provides complete visibility into active API key rotation sequences, query variation generation, and cross-encoder relevance reranking milestones.

<br clear="both"/>

---

<img align="left" width="55%" src="docs/screenshots/validation-report.png" alt="Synthesized Venture Intelligence Report & Market Sizing"/>

### Synthesized Venture Intelligence & Viability Scoring
- **Composite Viability Metric:** Computes an algorithmic 0–100 viability score synthesized across market density, entry barriers, capital intensity, and timing factors.
- **Whitespace Opportunity Discovery:** Pinpoints defensible market gaps and unserved buyer segments overlooked by dominant incumbents.
- **Algorithmic Market Sizing:** Calculates empirical TAM, SAM, and SOM financial metrics with multi-currency conversion (`USD`, `INR`, `EUR`, `GBP`) and methodological confidence ratings.

<br clear="both"/>

---

## High-Level Design (HLD)

StartupLens serves a FastAPI application on port `8000`. The RAG endpoint uses a SHA-256 keyed Redis cache, an async LangGraph CRAG graph, hybrid Qdrant retrieval, confidence-based correction, and grounded synthesis. `/analyze` executes the existing synchronous agent interface in a worker thread.

```mermaid
flowchart LR
    subgraph ClientTier["Client Tier (Vercel Edge SPA)"]
        UI["React 18 + Vite SPA<br/>(Tailwind CSS • Lucide Icons)"]
        Canvas["Interactive Visual Canvas<br/>& Radar Engine"]
        Auth["Supabase Authentication<br/>& Session Store"]
        UI <--> Canvas
        UI <--> Auth
    end

    subgraph GatewayTier["API Tier (FastAPI :8000)"]
        Gateway["FastAPI<br/>/analyze • /api/failed-startups • /health"]
        Cache[("Async Redis / FakeRedis<br/>SHA-256 normalized query key • 86400s TTL")]
        Gateway -->|RAG request| Cache
        Cache -->|cache miss| Router
        Cache -->|cache hit| Gateway
    end

    subgraph AgentTier["/analyze Agent Path"]
        Agent["src/agents/agent.py<br/>synchronous agent call in asyncio.to_thread"]
    end

    subgraph RAGTier["Corrective RAG (CRAG) Tier"]
        Router["Query normalization & routing<br/>single structured Groq call"]
        Analytics["Read-only SQL analytics<br/>SQLite startups table"]
        VectorDB[("Qdrant named vectors<br/>dense: 768d Cosine • sparse: BM25")]
        RRF["Dense + sparse prefetch<br/>RRF k=60 • top 20"]
        Rerank["Cross-Encoder Reranker<br/>ms-marco-MiniLM-L-6-v2"]
        Gate{"Confidence tier<br/>HIGH ≥0.65 • MEDIUM ≥0.40 • LOW <0.40"}
        Fallback["Google Search grounding<br/>DuckDuckGo fallback"]
        Synthesis["Grounded JSON synthesis<br/>Groq key rotation via GROQ_API_KEYS"]

        Router -->|sql_analytics| Analytics
        Router -->|hybrid_rag| VectorDB
        VectorDB --> RRF
        RRF --> Rerank
        Rerank --> Gate
        Gate -- "MEDIUM / LOW" --> Fallback
        Gate -- "HIGH" --> Synthesis
        Fallback --> Synthesis
        Analytics --> Synthesis
    end

    subgraph FoundationTier["Foundation Model Inference Tier"]
        Gemini["Google Gemini 2.5 Flash<br/>(Native Search Grounding & Reasoning)"]
        Groq["Groq Cloud<br/>router + generator models"]
    end

    UI -->|"Concurrent POST /analyze"| Gateway
    UI -->|"Concurrent POST /api/failed-startups"| Gateway
    Gateway --> Agent
    Router <--> Groq
    Analytics <--> Groq
    Agent <--> Gemini
    Fallback <--> Gemini
    Synthesis --> Groq
    Synthesis --> Gateway
    Synthesis -. "OpenTelemetry spans" .-> Phoenix["Arize Phoenix"]
```

### Architectural Decision Records (ADRs)

- **ADR-001: Corrective RAG (CRAG) Confidence-Tier Web Fallback**
  - *Context:* Historical startup failure datasets cannot cover emerging micro-niches or hyper-recent market events. Relying purely on local vector retrieval produces sparse or hallucinated context for novel business models.
  - *Decision:* Dense and sparse Qdrant prefetches are fused using RRF; cross-encoder sigmoid scores produce weighted top-three confidence. The configured `0.65`/`0.40` thresholds determine confidence tiers. Medium/low confidence or explicit current-events routing activates Google Search grounding with DuckDuckGo fallback.
  - *Consequences:* Adds live web evidence when the historical corpus has low reranker confidence or the query explicitly requests current events.

- **ADR-002: Groq API Key Rotation**
  - *Context:* High-concurrency analysis workloads encounter strict per-minute quota limits on free-tier foundation model APIs (`429 Too Many Requests`).
  - *Decision:* Google credentials are selected by the agent integration; Groq credentials are parsed from comma-separated `GROQ_API_KEYS` in `src/rag/config.py` and rotated by `src/rag/groq.py` on 401/429 responses, including one delayed full-pool retry after all keys receive 429.
  - *Consequences:* RAG calls can continue with another configured Groq key when a key is invalid or rate-limited.

- **ADR-003: SHA-256 Query Cache with 24-Hour TTL**
  - *Context:* Re-running identical market validation queries generates redundant LLM grounding calls, increasing external latency and API costs.
  - *Decision:* `src/cache.py::AsyncCacheManager` uses `startuplens:v2:rag:{sha256_normalized_query}` and an 86400-second TTL, falling back to `fakeredis.aioredis` if Redis is unavailable.
  - *Consequences:* Serves cached RAG responses until the 24-hour TTL expires and keeps the API available when Redis is unreachable.

---

## Low-Level Design (LLD)

### 1. Corrective RAG & Multi-Agent Execution State Machine

The following state machine illustrates the exact execution transitions implemented across `src/agents/agent.py`, `src/rag/retriever.py`, and `src/server.py`:

```mermaid
stateDiagram-v2
    [*] --> Request
    Request --> Analyze: POST /analyze
    Analyze --> [*]: Gemini agent via worker thread
    Request --> CacheLookup: POST /api/failed-startups
    CacheLookup --> ReturnCached: SHA-256 key hit
    ReturnCached --> [*]
    CacheLookup --> Preprocess: Cache miss
    Preprocess --> Route
    Route --> Analytics: sql_analytics
    Route --> HybridSearch: hybrid_rag
    Route --> WebFallback: web_fallback
    HybridSearch --> Rerank: Qdrant dense + BM25 sparse with RRF
    Rerank --> ConfidenceGate: CrossEncoder confidence
    ConfidenceGate --> LocalSynthesis: Confidence >= 0.65 (HIGH)
    ConfidenceGate --> WebFallback: Confidence < 0.65 (MEDIUM / LOW)
    WebFallback --> GroundWeb: Google Search grounding
    GroundWeb --> DuckDuckGo: Google grounding unavailable
    Analytics --> Synthesis
    LocalSynthesis --> Synthesis
    DuckDuckGo --> Synthesis
    Synthesis --> Groq: GROQ_API_KEYS rotation
    Groq --> CacheWrite: Successful response
    CacheWrite --> [*]
```

### 2. Analytical Data & Vector Schema Model

The implemented data layer normalizes the CSV and JSON sources into `StartupRecord` values, then writes vector points to Qdrant, an analytics table to SQLite, and successful RAG responses to Redis:

```mermaid
erDiagram
    STARTUP_RECORD {
        string point_id PK "Deterministic UUID5"
        string content_hash "SHA-256 of normalized record"
        string name "Startup Name"
        string sector "Dataset sector"
        int start_year "Parsed start year"
        int end_year "Parsed end year"
        float funding_usd "Normalized funding"
        string what_they_did "Product description"
        string why_they_failed "Failure explanation"
        string takeaway "Founder takeaway"
        string failure_reasons "Failure category list"
        boolean is_thin_record "Thin record flag"
    }

    QDRANT_POINT {
        string point_id PK "UUID5"
        float768 dense "Named vector: BGE base, Cosine"
        sparse_vector sparse "Named vector: BM25, IDF"
        json payload "Serialized record and metadata"
    }

    SQLITE_STARTUPS {
        string name "Startup name"
        string sector "Dataset sector"
        int start_year "Start year"
        int end_year "End year"
        float lifespan_years "Years of operation"
        float funding_usd "Normalized funding"
        string what_they_did "Product description"
        string why_they_failed "Failure explanation"
        string takeaway "Founder takeaway"
        string failure_reasons "JSON/list text"
        boolean is_thin_record "Thin record flag"
    }

    REDIS_ENTRY {
        string key PK "startuplens:v2:rag:{sha256}"
        json value "Dashboard response"
        int ttl_seconds "86400"
    }

    STARTUP_RECORD ||--|| QDRANT_POINT : "indexed as"
    STARTUP_RECORD ||--|| SQLITE_STARTUPS : "loaded for analytics"
```

### 3. Component & REST API Contract Matrix

| Component / Route | Implementation File | Input Parameters & Signature | Output Structure & Contract | SLA / Resiliency Policy |
| :--- | :--- | :--- | :--- | :--- |
| **`POST /analyze`** | `src/server.py` | `{idea, industry, geographic_market, custom_api_key}` | Structured JSON: `research` and `strategy`. | Calls the synchronous `src/agents/agent.py` interface through `asyncio.to_thread`; this route does not use the RAG Redis cache. |
| **`POST /api/failed-startups`** | `src/server.py` | `{query, bypass_cache?, custom_api_key?}` | Dashboard-compatible RAG JSON with `startups`, `summary`, `confidence_level`, `risk_graph`, `synthesis`, and references. | Async LangGraph; web fallback on medium/low confidence or explicit current-events route. |
| **`GET /health`** | `src/server.py` | None | Qdrant collection/vector count, Redis/FakeRedis backend, Phoenix status. | Live dependency checks. |
| **`GET /`** | `src/server.py` | None | `{"status": "StartupLens FastAPI is running"}` | Liveness endpoint. |
| **`create_agent_graph()`** | `src/agents/agent.py` | `(target_model_name, target_api_key)` | `NativeAgentWrapper(client, model_name, config)` with Google Search Grounding tool enabled. | Enforces `gemini-2.5-flash` with zero-temperature structured JSON generation. |
| **`aget_failed_startups_info()`** | `src/rag/retriever.py` | `(query: str, groq_api_key: str | None = None, include_eval_meta: bool = False)` | Dashboard-compatible response dictionary; optional `_eval_meta.route` for evaluation. | Awaits the module-level compiled LangGraph CRAG graph; retrieval uses a process-wide, lock-protected Qdrant client singleton. |
| **`get_failed_startups_info()`** | `src/rag/retriever.py` | `(query: str, groq_api_key: str | None = None)` | Same response dictionary as the async entrypoint. | Synchronous compatibility wrapper over the compiled graph; shares the process-wide Qdrant client singleton. |
| **`CrossEncoderReranker.rerank()`**| `src/rag/reranker.py` | `(query: str, documents: list, top_k=5)` | Up to five `(sigmoid_score, doc)` tuples sorted by cross-encoder relevance. | Local batch prediction over `[query, doc.page_content]` pairs; weighted top-three confidence is calculated from the full scored list. |
| **`lost_in_the_middle_reorder()`** | `src/rag/reranker.py` | `(docs: list)` | Reordered final document list for context assembly. | Applied to the final five reranked documents before synthesis. |
| **`load_and_normalize_records()`** | `src/rag/ingestion.py` | None (reads seven CSVs and `data/startup_knowledge_base.json`) | Normalized `StartupRecord` records, including funding, years, failure flags, source, and content hash. | Offline ingestion incrementally upserts deterministic UUID5 records with named dense and sparse vectors into Qdrant. |

### 4. End-to-End Multi-Agent & Vector Retrieval Sequence

<details>
<summary><b>View Detailed Multi-Agent & Vector Retrieval Flow</b></summary>
<br/>

```mermaid
sequenceDiagram
    autonumber
    actor Founder as Venture Evaluator / Founder
    participant UI as React / TypeScript Client
    participant GW as FastAPI Gateway & Cache Manager
    participant AG as Google GenAI Agent Wrapper
    participant GEM as Gemini 2.5 Flash (Search Grounded)
    participant CRAG as Corrective RAG (CRAG) Engine
    participant VEC as Qdrant dense + sparse vectors
    participant RERANK as Cross-Encoder Reranker (ms-marco)
    participant GROQ as Groq (GROQ_API_KEYS rotation)

    Founder->>UI: Submit Startup Thesis, Industry Sector & Target Market
    UI->>GW: POST /analyze and POST /api/failed-startups

    par /analyze agent path (no RAG Redis cache)
        GW->>AG: Run synchronous agent in asyncio.to_thread
        AG->>GEM: Agent reasoning and Google Search grounding
        GEM-->>AG: Structured research and strategy JSON
        AG-->>GW: Analysis response
    and /api/failed-startups CRAG path
        GW->>GW: Check SHA-256 query key in Redis (86400s TTL)
        alt Cache Hit
            GW-->>UI: Return cached RAG response
        else Cache Miss
            GW->>CRAG: Invoke async LangGraph CRAG graph
        CRAG->>CRAG: Normalize, route, and make up to 4 deduplicated query variants
        CRAG->>VEC: Named dense + BM25 sparse prefetch; RRF k=60 (Top-20 candidates)
        VEC-->>RERANK: Candidate failure records
        RERANK->>RERANK: ms-marco CrossEncoder weighted top-3 confidence: HIGH >= 0.65; MEDIUM >= 0.40
        alt Confidence >= 0.65 (HIGH)
            RERANK->>GROQ: Forward verified local post-mortem cases
        else Confidence < 0.65 (MEDIUM / LOW) or explicit web_fallback route
            RERANK->>CRAG: Try Google Search grounding, then DuckDuckGo fallback
            CRAG->>GROQ: Forward fused local & web-grounded post-mortems
        end
        GROQ-->>CRAG: Grounded synthesis and response fields
            CRAG-->>GW: Dashboard-compatible RAG JSON
            GW->>GW: Cache successful response in Redis
        end
    end

    GW-->>UI: Return route-specific JSON response
    UI->>Founder: Render Interactive KPI Visualizations, Radar Charts & PDF Memo
```

</details>

---

## Core Capabilities and Multi-Agent Architecture

StartupLens decomposes market validation into specialized agentic roles and retrieval subsystems, producing structured, auditable outputs:

| Agent / System Module | Core Responsibility | Structured Output |
| :--- | :--- | :--- |
| **Master Analyst & Orchestrator** | Deconstructs the business hypothesis, governs execution sequence, evaluates risk criteria, and synthesizes key metrics into a unified viability score. | Composite Viability Score (0–100), Strategic Roadmap (3-phase execution), Risk Analysis, and Executive Summary Memo. |
| **Web Researcher Agent** | Leverages Google Search grounding within the LLM context to evaluate real-time competitor density, active market shares, and emergent macroeconomic shifts. | Competitor Breakdown (Top 3 with Market Share %, Target Audience, Marketing Strategy), Whitespace Opportunity, and Market Dynamics. |
| **Corrective RAG (CRAG) Engine** | Performs multi-query hybrid retrieval over real-world startup failure post-mortems using dense vector indexing, BM25 lexical search, and cross-encoder reranking with automated web fallback. | Matched Post-Mortems (Startup Name, Sector, Cash Burned, Operational Lifespan, Root Cause of Failure, Key Takeaways). |
| **Risk Clustering & Graph Synthesizer** | Aggregates failure patterns into taxonomic risk clusters (Funding/Burn, Product-Market Fit, Execution, Saturation) and computes structural failure weightings. | Taxonomic Failure Distribution Percentages, Risk Graph Node Structure, and Categorical Mortality Insights. |
| **Adversarial Investment Boardroom** | Simulates an adversarial debate between a high-conviction Bull Agent and a skeptical Bear Agent, adjudicated by an impartial Venture Judge. | 3 Bull Conviction Drivers, 3 Bear Structural Vulnerabilities, and Final Judge Verdict (*Invest*, *Avoid*, or *Invest with Conditions*) with Confidence % (0–100). |
| **Unit Economics & Financial Projections** | Computes baseline unit economics, capital requirement thresholds, growth vectors, and break-even horizons modeled for the specific geographic market. | Revenue per User, Minimum Capital Expenditure Breakdown (Dev, Marketing, Ops), Break-Even Horizon (months), and Projected MoM Growth. |
| **Market Sizing & Demographic Profiler** | Calculates market size tiers for the target geographic territory and maps generational audience distribution cohorts. | TAM, SAM, SOM Financial Estimates with Confidence % and Calculation Rationale; Age Cohort Distribution (18–24, 25–34, 35–44, 45+). |
| **Contrarian Reality Synthesizer** | Audits mainstream consensus assumptions against empirical post-mortem evidence to uncover non-obvious operational landmines. | Contrarian Intelligence Pair: *Mainstream Consensus* vs. *Empirical Reality*. |
| **Resilience & Key Rotation** | Uses comma-separated `GROQ_API_KEYS` with explicit-key rotation on 401/429; the helper retries the full pool once after an 8-second delay if every key is rate-limited. | RAG requests can continue with another configured key; successful RAG responses are cached in Redis. |
| **Interactive Canvas & Export Engine** | Renders dynamic radar/bar/pie analytics and graph nodes with high-contrast presentation and client-side PDF memo export. | Interactive Visual Canvas, Live SVG/Canvas Visualizations, and Print-Optimized Executive Investment Memos. |

---

## Mathematical Formulation and Scoring Logic

### Composite Viability Score

The platform quantifies startup feasibility via a normalized composite index scored between $0$ and $100$. The score weights structural market barriers, unit dynamics, and timing factors:

$$
\text{Viability Score} = 0.20 \cdot \text{Market Density} + 0.15 \cdot \text{Entry Barrier} + 0.15 \cdot \text{Capital Intensity} + 0.20 \cdot \text{Timing and Trends} + 0.15 \cdot \text{Operational Complexity} + 0.15 \cdot \text{Scalability}
$$

*Each parameter is scored on a normalized scale ($0 \le S_i \le 100$) by the Master Analyst Agent based on grounded competitive density, regulatory overhead, and capital requirements.*

### Retrieval confidence and corrective fallback

Qdrant fuses dense and sparse prefetch results with reciprocal-rank fusion (`Rrf(k=60)`). `CrossEncoderReranker` sigmoid-normalizes reranker logits and calculates the top-three confidence as `0.5*s1 + 0.3*s2 + 0.2*s3`. `src/rag/config.py` sets HIGH at `0.65` and MEDIUM at `0.40`; lower confidence or the explicit `web_fallback` route triggers web grounding. These tiers are distinct from the Qdrant RRF ranking score.

---

## Technology Stack

| Layer | Technology / Framework | Specification & Architectural Role |
| :--- | :--- | :--- |
| **Frontend & UI** | React 18, Vite, TypeScript | Component-driven Single Page Application (SPA) with strict type safety. |
| **Styling & Icons** | Tailwind CSS, Lucide React | High-contrast executive theme design with responsive layout systems. |
| **Data Visualization** | Recharts, Mermaid.js | Interactive pie, bar, radar charts, and dynamic topological architecture graphs. |
| **State & Authentication** | Supabase Auth, React Hooks | User session management, guest mode switching, and cloud analysis persistence. |
| **Backend & Routing** | FastAPI, Uvicorn, Python 3.10+ | Async REST endpoints (`/analyze`, `/api/failed-startups`, `/health`) with permissive CORS. |
| **Caching Layer** | `redis.asyncio`, `fakeredis.aioredis` | SHA-256 normalized RAG query keys, 86400-second TTL, safe in-memory fallback. |
| **Agent Orchestration** | LangGraph CRAG, Google GenAI SDK, LangChain Groq | LangGraph routes RAG nodes; `/analyze` uses `NativeAgentWrapper`; LangChain `ChatGroq` handles query routing, analytics, and synthesis. |
| **Primary Reasoning LLM** | Google Gemini 2.5 Flash | Structured reasoning, parameter extraction, and real-time Google Search grounding. |
| **Secondary & Fallback LLMs** | Groq / Qwen 2.5/3.8, GPT-OSS-120B | High-throughput post-mortem synthesis, contrarian extraction, and quota failover. |
| **Vector Database** | Qdrant | Named dense and BM25 sparse vectors, reciprocal-rank fusion, payload filters. |
| **Dense / Sparse Embeddings** | FastEmbed `BAAI/bge-base-en-v1.5`, `Qdrant/bm25` | Qdrant named vectors `dense` (768 dimensions, Cosine) and `sparse` (BM25 sparse vector with IDF modifier). |
| **Reranking Engine** | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Sentence-transformers cross-encoder for deep query-document relevance scoring. |
| **Lexical Search** | Qdrant sparse BM25 | Sparse prefetch fused with dense retrieval using RRF. |
| **Tracing** | Arize Phoenix, OpenTelemetry, OpenInference | Optional graph/node spans; collector failure does not block startup. |
| **Containerization** | Docker Compose | API (8000), Qdrant (6333), Redis (6379), Phoenix (6006/4317). |
| **Frontend Hosting** | Vercel | React SPA deployment; backend deployment target is environment-specific. |

---

## Project Structure

<details>
<summary><b>View Repository Directory Layout</b></summary>
<br/>

```
StartupLens/
├── data/                                 # Datasets & vector storage
│   ├── CSV/                              # Seven raw sector and consolidated CSV files
│   ├── qdrant/                           # Local Qdrant vector collection and lock files
│   ├── startup_knowledge_base.json       # Structured enrichment knowledge base
│   ├── eval_benchmark.json               # Fixed 20-case smoke benchmark
│   └── golden_eval_dataset.json          # Labeled 180-query evaluation dataset
├── docs/                                 # Documentation & media assets
│   ├── images/                           # System and workflow diagrams
│   └── screenshots/                      # Framed UI screenshots (landing, input, execution, report)
├── frontend/                             # React SPA client application
│   ├── public/                           # Static favicon, logos, and icons
│   ├── src/                              # TypeScript application logic
│   │   ├── assets/                       # UI SVG assets
│   │   ├── components/                   # Dashboard, LandingPage, Canvas, MermaidChart, ThreeScene
│   │   ├── lib/                          # Supabase client and auth configurations
│   │   ├── App.tsx                       # Root view state and session router
│   │   └── main.tsx                      # Vite React entrypoint
│   ├── package.json                      # Node dependencies and scripts
│   ├── tailwind.config.js                # Custom palette and typography configuration
│   └── vite.config.ts                    # Vite build configuration
├── src/                                  # Backend Python application
│   ├── agents/                           # Multi-agent orchestrator modules
│   │   ├── agent.py                      # Gemini Native client, search grounding, prompt graphs
│   │   └── __init__.py
│   ├── rag/                              # Corrective RAG pipeline components
│   │   ├── config.py                     # Model configurations, weights, and thresholds
│   │   ├── embeddings.py                 # Dense vector embedding model loader
│   │   ├── enrichment.py                 # Grounded context enrichment functions
│   │   ├── schemas.py                    # StartupRecord, QueryIntelligence, response schemas
│   │   ├── ingestion.py                  # CSV/JSON preprocessing and vector collection builder
│   │   ├── query_processor.py             # Query normalization, structured routing, metadata filters
│   │   ├── analytics_tool.py              # Read-only SQL analytics over normalized startup records
│   │   ├── reranker.py                   # Local Cross-Encoder reranking pipeline
│   │   ├── retriever.py                  # Hybrid search (Dense + BM25 + Cross-Encoder) & CRAG logic
│   │   ├── groq.py                       # Shared explicit-key Groq rotation and retries
│   │   ├── generate_golden_dataset.py     # Generate the labeled 180-query evaluation dataset
│   │   └── __init__.py
│   ├── cache.py                          # Async Redis cache with FakeRedis fallback
│   ├── observability.py                  # Guarded Arize Phoenix OpenTelemetry tracing
│   ├── main.py                           # CLI analysis runner and terminal interface
│   ├── server.py                         # Async FastAPI gateway, Redis cache, lifespan warmup
│   └── __init__.py
├── docker-compose.yml                    # API, Qdrant, Redis, and Phoenix services
├── eval_ragas.py                         # Smoke, full, and retrieval-only RAG evaluation
├── .env.example                          # Environment configuration template
├── API_DOCS.md                           # Interactive Swagger & API contract specification
├── Dockerfile                            # Production container build specification
├── requirements.txt                      # Python backend dependencies
└── README.md                             # Project specification and engineering manual
```

</details>

---

## Local Installation and Setup

### Prerequisites
- **Node.js**: `v18.0.0` or higher
- **Python**: `v3.10` or higher
- **Google Gemini API Key(s)**: At least one active key (supports comma-delimited rotation)
- **Groq API Key**: (Optional, recommended) For failure analysis RAG speedups and secondary failover

### Environment Configuration
Clone the repository and initialize your local environment configuration:

```bash
git clone https://github.com/sumithshetty2005/StartupLens.git
cd StartupLens
cp .env.example .env
```

Configure `.env` with your API credentials:

```env
# Separate multiple Gemini keys with commas for automated rotation
GOOGLE_API_KEYS=AIzaSyYourFirstKey...,AIzaSyYourSecondKey...
GOOGLE_API_KEY=AIzaSyYourFirstKey...
GROQ_API_KEYS=gsk_your_first_groq_api_key_here,gsk_your_second_groq_api_key_here
PORT=8000
```

### Vector Database Ingestion
Initialize the local vector database with historical startup post-mortem records:

```bash
# Create and activate Python virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install backend dependencies
pip install -r requirements.txt

# Normalize startup failure corpora and upsert into Qdrant
python -m src.rag.ingestion

# Evaluate retrieval against the 120 labeled golden startup pitches
python eval_ragas.py --mode full --retrieval-only
```

### Backend Service Startup
Launch the API gateway:

```bash
python -m src.main
# Or: uvicorn src.server:app --host 0.0.0.0 --port 8000 --reload
```
*The interactive API documentation is accessible at `http://localhost:8000/docs` (or root health check at `http://localhost:8000/`).*

### Frontend Development Server
In a separate terminal session, initialize and start the React client:

```bash
cd frontend
npm install
npm run dev
```
*The client application launches at `http://localhost:5173`.*

### Docker Deployment
Build and run the containerized backend locally:

```bash
docker-compose up --build
```

On the first deployment, populate the Compose Qdrant service from another terminal after the stack is up:

```bash
docker-compose exec api python -m src.rag.ingestion
```

### RAG Evaluation

The CI smoke mode runs the fixed 20-case benchmark without external LLM judging. Cases execute sequentially with a configurable inter-query delay (`--delay`; defaults to 4 seconds for smoke and 5 seconds for full mode). Generate the full labeled corpus once with Groq (pitch generation is semaphore-limited and request-paced), then choose full end-to-end evaluation or retrieval-only ranking metrics:

```bash
python -m src.rag.generate_golden_dataset
python eval_ragas.py --mode smoke
python eval_ragas.py --mode full
python eval_ragas.py --mode full --retrieval-only
```

The full dataset is `data/golden_eval_dataset.json`; retrieval-only evaluates its 120 labeled pitches without invoking the query router or answer generator. Reports are written to `ragas_eval_results.json`.

#### Verified retrieval benchmark (120 pitches)

| Category | Cases | Recall@5 | MRR@5 | NDCG@5 |
| :--- | ---: | ---: | ---: | ---: |
| Sector-Specific Pitches | 90 | 97.8% | 0.944 | 0.952 |
| Metaphorical Pitches | 30 | 96.7% | 0.867 | 0.893 |
| Overall | 120 | 97.5% | 0.924 | 0.937 |

This is a stratified, six-sector, zero-leakage retrieval evaluation run with `python eval_ragas.py --mode full --retrieval-only`.

---

## Deployment and Troubleshooting

<details>
<summary><b>View Deployment & Troubleshooting Runbook</b></summary>
<br/>

### Production Deployment

#### Hugging Face Spaces (Backend Container)
1. Configure the deployment to expose the FastAPI container on port `8000` (the Dockerfile and Compose configuration use port 8000).
2. Connect the GitHub repository or push directly to the HF Space remote repository.
3. Configure Repository Secrets:
   - `GOOGLE_API_KEYS`: Comma-delimited list of Google Gemini API keys.
   - `GROQ_API_KEYS`: Comma-separated Groq Cloud keys for router, synthesis, and automatic 401/429 rotation (a single key is also accepted).
   - `PORT`: Set to `8000` when deploying the current Docker image.
4. The deployment builds the Docker image, installs requirements, pre-stages embedding/reranker models, and exposes the REST API on port `8000`.

#### Vercel Edge Deployment (Frontend Client)
1. Import the `frontend/` directory into Vercel.
2. Set Framework Preset to **Vite**.
3. Configure Environment Variables:
   - `VITE_API_BASE_URL`: URL of the deployed backend container (e.g., `https://<hf-space-id>.hf.space`).
   - `VITE_SUPABASE_URL`: (Optional) Supabase project URL for authentication.
   - `VITE_SUPABASE_ANON_KEY`: (Optional) Supabase anonymous public key.
   - Backend: set `SUPABASE_URL` (or `SUPABASE_JWKS_URL`) to verify signed-in API requests. Set server-only `SUPABASE_JWT_SECRET` only when the project still uses HS256 signing; asymmetric signing uses Supabase JWKS. Guest API calls remain available without a token.
4. Deploy the production edge build (`npm run build`).

### Operational Troubleshooting

| Issue / Symptom | Root Cause | Resolution Protocol |
| :--- | :--- | :--- |
| `API_QUOTA_EXHAUSTED` (HTTP 429) | Primary Gemini API key exhausted daily request or token quota. | Add multiple Gemini keys separated by commas in `GOOGLE_API_KEYS`; configure comma-separated Groq keys in `GROQ_API_KEYS` for RAG calls. Groq rotates on 401/429 and retries the full pool once after an 8-second wait when every key is rate-limited. |
| `Qdrant Local Lock Error` | Another process may still own the local Qdrant directory lock. | Stop the process using `data/qdrant/.lock` and restart the service; the retriever shares one process-wide client and closes it at interpreter exit. |
| Cold-Start Timeout on Initial Request | Cloud container spun down on free-tier hosting. | Allow 30–50 seconds for the container to reload model weights (`bge-base-en-v1.5` and `ms-marco-MiniLM-L-6-v2`) into memory. All subsequent requests respond immediately. |
| Missing Groq key in RAG endpoint | `/api/failed-startups` uses Groq for query routing, analytics, and grounded synthesis. | Set `GROQ_API_KEYS` in `.env` or provide a temporary key via the Dashboard Key Override modal. |
| CORS Header Block | Frontend origin rejected by backend. | `src/server.py` configures FastAPI `CORSMiddleware`; ensure requests use the deployed API host and protocol (`https://`). |

</details>

---

## Project Links

- **Demo Video Link:** [Video Presentation](https://drive.google.com/drive/u/0/folders/1Fiobl0-W6ajw6asrBZznjJ7qF0629BAj)
- **Live Deployed Application:** [https://startup-lens-ten.vercel.app](https://startup-lens-ten.vercel.app)
