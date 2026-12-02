---
title: StartupLens
emoji: 🔎
colorFrom: gray
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

<div align="center">

# StartupLens — Autonomous AI Co-Pilot for Market Validation

**Venture Intelligence & Autonomous Market Validation Engineering Specification**

[![Live Demo](https://img.shields.io/badge/Live_Demo-Vercel-black?style=flat-square&logo=vercel)](https://startup-lens-ten.vercel.app)
[![Demo Video](https://img.shields.io/badge/Demo_Video-Google_Drive-4285F4?style=flat-square&logo=googledrive&logoColor=white)](https://drive.google.com/drive/u/0/folders/1Fiobl0-W6ajw6asrBZznjJ7qF0629BAj)
[![Stack](https://img.shields.io/badge/Stack-FastAPI_%7C_LangGraph_%7C_ChromaDB_%26_Qdrant_%7C_Gemini_2.5_%7C_React-009688?style=flat-square)](https://github.com/sumithshetty2005/StartupLens)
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
- **Dual Vector Space Matching:** Concurrently executes dense semantic similarity scans across Qdrant and ChromaDB vector collections populated with curated failure post-mortems.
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

StartupLens decouples interactive presentation, gateway routing, multi-agent reasoning, and corrective hybrid vector retrieval into distinct, resilient architectural tiers:

```mermaid
flowchart LR
    subgraph ClientTier["Client Tier (Vercel Edge SPA)"]
        UI["React 18 + Vite SPA<br/>(Tailwind CSS • Lucide Icons)"]
        Canvas["Interactive Visual Canvas<br/>& Radar Engine"]
        Auth["Supabase Authentication<br/>& Session Store"]
        UI <--> Canvas
        UI <--> Auth
    end

    subgraph GatewayTier["Gateway & Caching Tier (Hugging Face Spaces :7860)"]
        Gateway["FastAPI Gateway Controller<br/>(/analyze • /api/failed-startups)"]
        Cache[("Redis / FakeRedis Cache<br/>(MD5 Hash-Keyed • 24h TTL)")]
        Rotator["Multi-Key Shifter Engine<br/>(Round-Robin Gemini Rotation)"]
        Gateway <--> Cache
        Gateway --> Rotator
    end

    subgraph AgentTier["Multi-Agent Orchestration Tier (LangGraph)"]
        MasterNode["Master Analyst & Orchestrator Node<br/>(Thesis Deconstruction & Metric Synthesis)"]
        WebNode["Web Researcher Agent<br/>(Live Google Search Grounding)"]
        DebateNode["Adversarial Investment Boardroom<br/>(Bull Agent • Bear Agent • Judge Agent)"]
        EconNode["Unit Economics & Market Sizing Node<br/>(TAM / SAM / SOM Calculation)"]
        MasterNode --> WebNode
        MasterNode --> DebateNode
        MasterNode --> EconNode
    end

    subgraph RAGTier["Corrective RAG (CRAG) Tier"]
        QueryExp["Query Expansion Node<br/>(Tri-Variation Generator)"]
        VectorDB[("ChromaDB & Qdrant Collections<br/>BAAI/bge-base-en-v1.5 (768d)")]
        BM25["BM25 Lexical Keyword Engine<br/>(Sparse TF-IDF Post-Mortem Index)"]
        Rerank["Cross-Encoder Reranker<br/>ms-marco-MiniLM-L-6-v2"]
        Gate{"Confidence Evaluator<br/>Score_hybrid >= 0.35?"}
        Fallback["Agentic Web Fallback<br/>(DuckDuckGo Live Search)"]
        RiskClust["Risk Taxonomy Synthesizer<br/>(Cluster Distribution Engine)"]

        QueryExp --> VectorDB
        QueryExp --> BM25
        VectorDB --> Rerank
        BM25 --> Rerank
        Rerank --> Gate
        Gate -- "Low (< 0.35)" --> Fallback
        Gate -- "High (>= 0.35)" --> RiskClust
        Fallback --> RiskClust
    end

    subgraph FoundationTier["Foundation Model Inference Tier"]
        Gemini["Google Gemini 2.5 Flash<br/>(Native Search Grounding & Reasoning)"]
        Groq["Groq Cloud / Qwen 3.8 & GPT-OSS-120B<br/>(High-Throughput Post-Mortem Synthesis)"]
    end

    UI -->|"Concurrent POST /analyze"| Gateway
    UI -->|"Concurrent POST /api/failed-startups"| Gateway
    Rotator --> MasterNode
    Gateway --> QueryExp
    WebNode <-->|"Grounding Calls"| Gemini
    DebateNode <--> Gemini
    EconNode <--> Gemini
    RiskClust --> Groq
    Groq --> Gateway
    Gemini --> Gateway
```

### Architectural Decision Records (ADRs)

- **ADR-001: Corrective RAG (CRAG) Confidence-Gated Web Fallback (`Score_hybrid < 0.35`)**
  - *Context:* Historical startup failure datasets cannot cover emerging micro-niches or hyper-recent market events. Relying purely on local vector retrieval produces sparse or hallucinated context for novel business models.
  - *Decision:* Implemented a tri-part hybrid scoring algorithm ($0.30 \cdot S_{\text{vector}} + 0.20 \cdot S_{\text{BM25}} + 0.50 \cdot S_{\text{cross-encoder}}$). When composite confidence falls below `0.35`, the engine flags the retrieval as **Low Confidence** and activates `DuckDuckGo` web fallback search, dynamically fusing web crawler signals with local records prior to LLM synthesis.
  - *Consequences:* Eliminates dead-end failure queries for novel business models while protecting vector cache integrity for established industry sectors.

- **ADR-002: Multi-Tenant API Key Rotation & Cross-Vendor LLM Failover**
  - *Context:* High-concurrency analysis workloads encounter strict per-minute quota limits on free-tier foundation model APIs (`429 Too Many Requests`).
  - *Decision:* Developed an automatic round-robin key shifter in `src/server.py` supporting comma-separated `GOOGLE_API_KEYS`. If all Gemini keys encounter exhaustion or service unavailability (`503`), the gateway automatically fails over to Groq (`qwen/qwen3.8-27b`) or `openai/gpt-oss-120b`.
  - *Consequences:* Provides enterprise-grade resilience, prevents request drops during traffic spikes, and ensures uninterrupted demo usability.

- **ADR-003: MD5-Keyed Semantic Memo Caching with 24-Hour TTL**
  - *Context:* Re-running identical market validation queries generates redundant LLM grounding calls, increasing external latency and API costs.
  - *Decision:* Deployed `RedisCacheManager` with deterministic MD5 hashing over normalized tuples (`idea:industry:geo_market`). In offline or fallback modes, it automatically routes through an in-memory `fakeredis` dict cache without requiring architectural changes.
  - *Consequences:* Delivers sub-millisecond memo retrieval for cached analyses and guarantees consistent 24-hour cache invalidation.

---

## Low-Level Design (LLD)

### 1. Corrective RAG & Multi-Agent Execution State Machine

The following state machine illustrates the exact execution transitions implemented across `src/agents/agent.py`, `src/rag/retriever.py`, and `src/server.py`:

```mermaid
stateDiagram-v2
    [*] --> Idle: Awaiting Request
    Idle --> Ingestion: POST /analyze & POST /api/failed-startups
    
    state Ingestion {
        [*] --> CheckCache
        CheckCache --> CacheHit: MD5 Key Exists in Redis
        CheckCache --> ParallelFork: Cache Miss
    }
    
    CacheHit --> [*]: Return 200 OK (Sub-Millisecond)
    
    state ParallelFork {
        [*] --> LangGraphPipeline: Branch A (/analyze)
        [*] --> CRAGPipeline: Branch B (/api/failed-startups)
        
        state LangGraphPipeline {
            [*] --> DeconstructThesis: Master Analyst
            DeconstructThesis --> LiveWebGrounding: Web Researcher (Gemini 2.5)
            LiveWebGrounding --> AdversarialDebate: Bull vs Bear Agent
            AdversarialDebate --> AdjudicateVerdict: Venture Judge Agent (Verdict & Confidence)
            AdjudicateVerdict --> FinancialProjections: TAM/SAM/SOM & Unit Economics
            FinancialProjections --> [*]
        }
        
        state CRAGPipeline {
            [*] --> QueryUnderstanding: Extract Canonical Concept
            QueryUnderstanding --> QueryExpansion: Generate 3 Semantic Variations
            QueryExpansion --> HybridSearch: Dense Qdrant + Sparse BM25
            HybridSearch --> CrossEncoderRerank: ms-marco-MiniLM-L-6-v2 (Top-5)
            CrossEncoderRerank --> ConfidenceGate: Compute Score_hybrid
            
            state ConfidenceGate <<choice>>
            ConfidenceGate --> LocalSynthesis: Score_hybrid >= 0.35 (High/Med)
            ConfidenceGate --> WebFallback: Score_hybrid < 0.35 (Low)
            
            WebFallback --> LiveSearchScrape: DuckDuckGo DDGS Execution
            LiveSearchScrape --> ContextEnrichment: Merge Web Signals + Local Corpus
            ContextEnrichment --> PostMortemSynthesis: Groq / Qwen 3.8 LLM
            LocalSynthesis --> PostMortemSynthesis: Groq / Qwen 3.8 LLM
            
            PostMortemSynthesis --> RiskTaxonomyClustering: Cluster Failure Modes
            RiskTaxonomyClustering --> ContrarianSynthesis: Consensus vs Reality Take
            ContrarianSynthesis --> [*]
        }
    }
    
    ParallelFork --> Aggregation: Both Branches Completed
    
    state Aggregation {
        [*] --> ValidateSchema: Pydantic & JSON Sanitize
        ValidateSchema --> AutoHealJSON: Repair Missing Brackets / Control Chars
        AutoHealJSON --> PopulateCache: Write to Redis (TTL 86400s)
        PopulateCache --> [*]
    }
    
    Aggregation --> Idle: Dispatch Unified JSON Payload to Client
```

### 2. Analytical Data & Vector Schema Model

The data layer models relationships between raw post-mortem datasets (`data/CSV`), enriched structured records (`data/startup_knowledge_base.json`), dense vector payloads (`data/qdrant`), and synthesized investment memos:

```mermaid
erDiagram
    STARTUP_RECORD {
        string name PK "Startup Name"
        string sector "Industry Classification"
        string years_of_operation "Operational Timeline"
        string what_they_did "Product & Value Proposition"
        string cash_burned "Capital Raised / Burned"
        string failure_analysis "Root Cause of Mortality"
        string learnings "Key Takeaway for Founders"
        string source "Origin Dataset File"
    }

    VECTOR_PAYLOAD {
        string point_id PK "UUID"
        float768 vector "BAAI/bge-base-en-v1.5 Embedding"
        string page_content "Narrative Dense Document"
        json metadata "Enriched Metadata Dictionary"
    }

    ANALYSIS_MEMO {
        string memo_id PK "MD5 Hash (idea:industry:geo)"
        string idea "Startup Thesis Text"
        string industry "Target Sector"
        string geographic_market "Target Market"
        int viability_score "Composite Viability (0-100)"
        datetime created_at "Generation Timestamp"
        int cache_ttl "Expiration (86400s)"
    }

    RESEARCH_DATA {
        string memo_id FK "Foreign Key to Memo"
        json competitors "Top 3 Competitor Landscape"
        string opportunity "Whitespace Discovery"
        json market_trends "Key Industry Trends"
        json market_sizing "TAM, SAM, SOM Financial Projections"
    }

    STRATEGY_DATA {
        string memo_id FK "Foreign Key to Memo"
        json roadmap "3-Phase Execution Strategy"
        json business_models "Monetization Frameworks"
        json user_acquisition "Go-To-Market Channels"
        json financials "Unit Economics & Break-Even"
        json swot "SWOT Strategic Matrix"
        json investment_debate "Bull, Bear & Judge Verdict"
    }

    RISK_GRAPH {
        string memo_id FK "Foreign Key to Memo"
        int cluster_funding "Funding & Cash Burn %"
        int cluster_pmf "Product-Market Fit %"
        int cluster_competition "Competitor Saturation %"
        int cluster_scaling "Premature Scaling %"
        int cluster_regulation "Legal & Compliance %"
    }

    STARTUP_RECORD ||--|| VECTOR_PAYLOAD : "ingested into"
    ANALYSIS_MEMO ||--|| RESEARCH_DATA : "contains"
    ANALYSIS_MEMO ||--|| STRATEGY_DATA : "generates"
    ANALYSIS_MEMO ||--|| RISK_GRAPH : "synthesizes"
```

### 3. Component & REST API Contract Matrix

| Component / Route | Implementation File | Input Parameters & Signature | Output Structure & Contract | SLA / Resiliency Policy |
| :--- | :--- | :--- | :--- | :--- |
| **`POST /analyze`** | `src/server.py` | `{idea, industry, geographic_market, custom_api_key}` | Structured JSON: `research` (Competitors, TAM/SAM/SOM), `strategy` (Viability Score, Roadmap, Boardroom Debate). | Sub-millisecond on Redis cache hit; 20–35s on cold LLM generation with multi-key round-robin failover. |
| **`POST /api/failed-startups`** | `src/server.py` | `{query, custom_api_key}` | Structured JSON: `startups` (Top 3 failed peers), `summary`, `confidence_level`, `risk_graph`, `synthesis` (Contrarian take). | 15–25s SLA; automated fallback to DuckDuckGo search if hybrid confidence score < 0.35. |
| **`GET /`** | `src/server.py` | None | `{"status": "StartupLens Flask API is running"}` | Immediate health-check ping for Docker and Hugging Face container probes. |
| **`create_agent_graph()`** | `src/agents/agent.py` | `(target_model_name, target_api_key)` | `NativeAgentWrapper(client, model_name, config)` with Google Search Grounding tool enabled. | Enforces `gemini-2.5-flash` with zero-temperature structured JSON generation. |
| **`get_failed_startups_info()`** | `src/rag/retriever.py` | `(query: str, groq_api_key: str)` | Enriched failure dictionary matching `FailedStartupResponse` Pydantic model. | Automated defensive resource management with mandatory `finally: local_client.close()`. |
| **`CrossEncoderReranker.rerank()`**| `src/rag/reranker.py` | `(query: str, documents: list, top_k=5)` | List of tuples `(sigmoid_score, doc)` sorted descending by cross-encoder relevance. | CPU-optimized local inference with batch prediction over `[query, doc.page_content]` pairs. |
| **`load_documents_from_csvs()`** | `src/rag/ingestion.py` | None (reads `data/CSV/` & `data/startup_knowledge_base.json`) | Enriched LangChain `Document` list with standardized schema and deduplicated startup keys. | Executed during offline index builds; outputs dense vector payloads to Qdrant storage. |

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
    participant LG as LangGraph Multi-Agent Orchestrator
    participant GEM as Gemini 2.5 Flash (Search Grounded)
    participant CRAG as Corrective RAG (CRAG) Engine
    participant VEC as ChromaDB / Qdrant & BM25 Store
    participant RERANK as Cross-Encoder Reranker (ms-marco)
    participant GROQ as Groq / Qwen Post-Mortem Synthesizer

    Founder->>UI: Submit Startup Thesis, Industry Sector & Target Market
    UI->>GW: Concurrent POST /analyze and POST /api/failed-startups
    
    rect rgb(245, 247, 250)
        note over GW: Evaluate Redis Cache (MD5 Hash Key)
        alt Cache Hit
            GW-->>UI: Immediate 200 OK (Cached Intelligence Memo)
        else Cache Miss
            GW->>LG: Dispatch Thesis to Master Analyst
            GW->>CRAG: Dispatch Query to Vector Retrieval Pipeline
        end
    end

    par LangGraph Execution
        LG->>GEM: Master Analyst extracts parameters & thesis constraints
        LG->>GEM: Web Researcher invokes Google Search Grounding for live competitors & whitespace
        LG->>GEM: Bull & Bear Agents simulate adversarial investment boardroom
        GEM-->>LG: Structured JSON: Competitors, Trends, Market Sizing & Judge Verdict
    and Corrective RAG (CRAG) Execution
        CRAG->>CRAG: Generate 3 semantic search variations
        CRAG->>VEC: Parallel Vector Search + BM25 Lexical Scan (Top-20 candidates)
        VEC-->>RERANK: Candidate failure records
        RERANK->>RERANK: Score candidate relevance via ms-marco Cross-Encoder (Top-5)
        alt Hybrid Confidence Score >= 0.35
            RERANK->>GROQ: Forward verified local post-mortem cases
        else Hybrid Confidence Score < 0.35
            RERANK->>CRAG: Trigger Agentic Web Fallback (DuckDuckGo Live Search)
            CRAG->>GROQ: Forward fused local & web-grounded post-mortems
        end
        GROQ-->>CRAG: Synthesize Post-Mortems, Risk Graph Clusters & Contrarian Take
    end

    LG->>GW: Deliver Viability Index (0-100), Roadmap & Financial Projections
    CRAG->>GW: Deliver Failure Intelligence, Risk Graph & Case Studies
    GW->>GW: Sanitize JSON Schema, Validate Types & Populate Redis Cache
    GW-->>UI: Return Comprehensive Venture Intelligence JSON Payload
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
| **Resilience & Key Rotation Gateway** | Dispatches requests across multiple Gemini API keys to bypass rate limits, falls back to Groq / Qwen / GPT-OSS-120B on exhaustion, and caches analyses in Redis. | Zero-Downtime Multi-Key Round-Robin Routing, Automatic Secondary Model Failover, and Sub-Millisecond Cache Hits. |
| **Interactive Canvas & Export Engine** | Renders dynamic radar/bar/pie analytics and graph nodes with high-contrast presentation and client-side PDF memo export. | Interactive Visual Canvas, Live SVG/Canvas Visualizations, and Print-Optimized Executive Investment Memos. |

---

## Mathematical Formulation and Scoring Logic

### Composite Viability Score

The platform quantifies startup feasibility via a normalized composite index scored between $0$ and $100$. The score weights structural market barriers, unit dynamics, and timing factors:

$$
\text{Viability Score} = 0.20 \cdot \text{Market Density} + 0.15 \cdot \text{Entry Barrier} + 0.15 \cdot \text{Capital Intensity} + 0.20 \cdot \text{Timing and Trends} + 0.15 \cdot \text{Operational Complexity} + 0.15 \cdot \text{Scalability}
$$

*Each parameter is scored on a normalized scale ($0 \le S_i \le 100$) by the Master Analyst Agent based on grounded competitive density, regulatory overhead, and capital requirements.*

### Hybrid Retrieval Confidence Score

To ensure that historical post-mortems accurately represent the founder's space, the Corrective RAG (CRAG) pipeline evaluates candidate failure cases using a three-tier hybrid scoring formulation:

$$
\text{Score}_{\text{hybrid}} = 0.30 \cdot S_{\text{vector}} + 0.20 \cdot S_{\text{BM25}} + 0.50 \cdot S_{\text{cross-encoder}}
$$

Where:
- $S_{\text{vector}} \in [0, 1]$ represents normalized cosine similarity generated by `BAAI/bge-base-en-v1.5` embeddings.
- $S_{\text{BM25}} \in [0, 1]$ represents min-max normalized term frequency-inverse document frequency over post-mortem corpora.
- $S_{\text{cross-encoder}} \in [0, 1]$ represents the softmax logit output of the `ms-marco-MiniLM-L-6-v2` cross-encoder reranker.

If $\text{Score}_{\text{hybrid}} < 0.35$ (the configured `CONFIDENCE_THRESHOLD`), the retrieval engine tags the confidence as **Low** and activates the **Agentic Web Fallback** (`duckduckgo-search`), fusing live search signals with the local corpus before final LLM synthesis.

---

## Technology Stack

| Layer | Technology / Framework | Specification & Architectural Role |
| :--- | :--- | :--- |
| **Frontend & UI** | React 18, Vite, TypeScript | Component-driven Single Page Application (SPA) with strict type safety. |
| **Styling & Icons** | Tailwind CSS, Lucide React | High-contrast executive theme design with responsive layout systems. |
| **Data Visualization** | Recharts, Mermaid.js | Interactive pie, bar, radar charts, and dynamic topological architecture graphs. |
| **State & Authentication** | Supabase Auth, React Hooks | User session management, guest mode switching, and cloud analysis persistence. |
| **Backend & Routing** | FastAPI / Flask, Python 3.10 | REST API endpoints (`/analyze`, `/api/failed-startups`), CORS governance, JSON sanitization. |
| **Caching Layer** | Redis, FakeRedis | MD5-hashed query keying with 24-hour TTL caching for sub-millisecond memo retrieval. |
| **Agent Orchestration** | LangGraph, LangChain, Google GenAI SDK | Multi-agent coordination, prompt routing, and search grounding tool integration. |
| **Primary Reasoning LLM** | Google Gemini 2.5 Flash | Structured reasoning, parameter extraction, and real-time Google Search grounding. |
| **Secondary & Fallback LLMs** | Groq / Qwen 2.5/3.8, GPT-OSS-120B | High-throughput post-mortem synthesis, contrarian extraction, and quota failover. |
| **Vector Database** | ChromaDB, Qdrant | Dense vector storage and similarity search for startup post-mortem records. |
| **Dense Embeddings** | `BAAI/bge-base-en-v1.5` (HuggingFace) | 768-dimensional local dense embeddings optimized for semantic search. |
| **Reranking Engine** | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Sentence-transformers cross-encoder for deep query-document relevance scoring. |
| **Lexical Search** | Custom BM25 | In-memory TF-IDF/BM25 engine for exact keyword and terminology matching. |
| **Containerization** | Docker, Dockerfile | Containerized multi-stage Python 3.10 production image. |
| **Cloud Hosting** | Hugging Face Spaces, Vercel | Containerized backend hosting (port 7860) and edge-deployed frontend SPA. |

---

## Project Structure

<details>
<summary><b>View Repository Directory Layout</b></summary>
<br/>

```
StartupLens/
├── data/                                 # Datasets & vector storage
│   ├── CSV/                              # Raw sector post-mortems (Healthcare, Retail, Finance, etc.)
│   ├── qdrant/                           # Local Qdrant vector collection and lock files
│   └── startup_knowledge_base.json       # Structured knowledge base records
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
│   │   ├── ingestion.py                  # CSV/JSON preprocessing and vector collection builder
│   │   ├── reranker.py                   # Local Cross-Encoder reranking pipeline
│   │   ├── retriever.py                  # Hybrid search (Dense + BM25 + Cross-Encoder) & CRAG logic
│   │   └── __init__.py
│   ├── main.py                           # CLI analysis runner and terminal interface
│   ├── server.py                         # FastAPI/Flask production gateway, Redis cache, key rotators
│   └── __init__.py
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

# Ingest startup failure corpora into Qdrant/ChromaDB
python -m src.rag.ingestion
```

### Backend Service Startup
Launch the API gateway:

```bash
python src/server.py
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
docker build -t startuplens-backend .
docker run -p 7860:7860 --env-file .env startuplens-backend
```

---

## Deployment and Troubleshooting

<details>
<summary><b>View Deployment & Troubleshooting Runbook</b></summary>
<br/>

### Production Deployment

#### Hugging Face Spaces (Backend Container)
1. Initialize a new Docker Space on Hugging Face configured for port `7860`.
2. Connect the GitHub repository or push directly to the HF Space remote repository.
3. Configure Repository Secrets:
   - `GOOGLE_API_KEYS`: Comma-delimited list of Google Gemini API keys.
   - `GROQ_API_KEY`: Groq Cloud API key for fast failure synthesis and fallback.
   - `PORT`: Set to `7860`.
4. Hugging Face automatically executes `Dockerfile`, installs dependencies, pre-stages the Python environment, and exposes the REST API on port `7860`.

#### Vercel Edge Deployment (Frontend Client)
1. Import the `frontend/` directory into Vercel.
2. Set Framework Preset to **Vite**.
3. Configure Environment Variables:
   - `VITE_API_BASE_URL`: URL of the deployed backend container (e.g., `https://<hf-space-id>.hf.space`).
   - `VITE_SUPABASE_URL`: (Optional) Supabase project URL for authentication.
   - `VITE_SUPABASE_ANON_KEY`: (Optional) Supabase anonymous public key.
4. Deploy the production edge build (`npm run build`).

### Operational Troubleshooting

| Issue / Symptom | Root Cause | Resolution Protocol |
| :--- | :--- | :--- |
| `API_QUOTA_EXHAUSTED` (HTTP 429) | Primary Gemini API key exhausted daily request or token quota. | Add multiple Gemini keys separated by commas in `GOOGLE_API_KEYS`. For secondary failover, configure `GROQ_API_KEYS` as comma-separated keys; each is tried in order. `GROQ_API_KEY` remains supported as a legacy/single-key setting. |
| `Qdrant Local Lock Error` | Previous process retained the directory lock on `data/qdrant/.lock`. | Terminate orphan Python processes or manually remove the lockfile: `rm data/qdrant/.lock`. The retriever includes defensive `finally` lock release logic. |
| Cold-Start Timeout on Initial Request | Cloud container spun down on free-tier hosting. | Allow 30–50 seconds for the container to reload model weights (`bge-base-en-v1.5` and `ms-marco-MiniLM-L-6-v2`) into memory. All subsequent requests respond immediately. |
| Missing `GROQ_API_KEY` in RAG endpoint | `/api/failed-startups` requires Groq for fast failure summarization. | Verify `GROQ_API_KEY` is present in `.env` or input a temporary key via the frontend Key Override modal in the Dashboard. |
| CORS Header Block | Frontend origin rejected by backend. | `server.py` enables `CORS(app, resources={r"/*": {"origins": "*"}})`. Ensure API requests hit the exact backend domain and protocol (`https://`). |

</details>

---

## Project Links

- **Demo Video Link:** [Video Presentation](https://drive.google.com/drive/u/0/folders/1Fiobl0-W6ajw6asrBZznjJ7qF0629BAj)
- **Live Deployed Application:** [https://startup-lens-ten.vercel.app](https://startup-lens-ten.vercel.app)
