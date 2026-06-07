# Architecture — Ardent BioClaw

## Purpose

Ardent BioClaw is a rare disease intelligence API service. It accepts natural-language queries from authenticated callers, routes them through a Gemini-powered reasoning agent, and returns structured answers synthesised from authoritative medical databases. The system is designed to run as a single isolated Docker stack — safe to deploy alongside other services on the same host without interference.

---

## System Diagram

```
                         ┌─────────────────────────────────────────────┐
                         │              Docker host                     │
                         │                                              │
  Client (curl /         │  ┌──────────────────────────────────────┐   │
  web app / Ardent)      │  │          bioclaw_net (bridge)        │   │
        │                │  │          172.31.200.0/24             │   │
        │  HTTPS :8443   │  │                                      │   │
        │  HTTP  :8080   │  │  ┌─────────────┐   HTTP   ┌───────┐ │   │
        └───────────────────►  │   nginx     ├─────────►│       │ │   │
                         │  │  │  (TLS term) │  :8000   │  app  │ │   │
                         │  │  │  rate limit │          │       │ │   │
                         │  │  │  sec headers│◄─────────┤       │ │   │
                         │  │  └─────────────┘          │       │ │   │
                         │  │                           └───┬───┘ │   │
                         │  │                               │     │   │
                         │  └───────────────────────────────┼─────┘   │
                         │                                  │ outbound │
                         └──────────────────────────────────┼──────────┘
                                                            │ HTTPS to:
                                              ┌─────────────▼──────────────┐
                                              │   External medical APIs     │
                                              │  Gemini API (Google)        │
                                              │  PubMed / NCBI Entrez       │
                                              │  ClinicalTrials.gov         │
                                              │  Orphanet / OMIM / GARD     │
                                              │  OpenFDA / NIH RePORTER     │
                                              │  bioRxiv / medRxiv          │
                                              └────────────────────────────┘
```

---

## Components

### 1. nginx (TLS Proxy)

**Container:** `bioclaw_nginx` — `nginx:1.27-alpine`

nginx is the only container with ports exposed to the host. It handles everything network-facing:

- **TLS termination** — HTTPS on port `8443`, TLS 1.2 / 1.3 only, strong cipher suite. The FastAPI app itself speaks plain HTTP internally, never exposed outside the Docker network.
- **HTTP redirect** — port `8080` issues a 301 permanent redirect to HTTPS.
- **Rate limiting** — `limit_req_zone` enforces a per-IP request rate (default 10 req/s, burst 20). Nginx returns HTTP 429 before the request reaches the application.
- **Security headers** — `Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options`, `Content-Security-Policy`, and others are set at the nginx layer on every response.
- **Reverse proxy** — forwards authenticated requests to `bioclaw_app:8000` over the isolated Docker bridge network.

**Key config:** [docker/nginx/nginx.conf](../docker/nginx/nginx.conf)

---

### 2. FastAPI Application

**Container:** `bioclaw_app` — multi-stage Python 3.11 slim image

The application layer handles authentication, input validation, agent orchestration, and response shaping.

#### Startup sequence (lifespan)

```
1. Settings validated from .env (Pydantic-settings)
2. Structured logging initialised (structlog)
3. SkillRegistry instantiated with disabled_skill_set
4. src.skills.medical package auto-discovered → skills registered
5. Registry stored on app.state.registry
6. Server ready — nginx health check passes
```

#### Middleware stack (inner to outer)

```
Request
  └── TrustedHostMiddleware
       └── Security headers middleware
            └── Route handler
                 └── require_api_key dependency (Bearer token)
                      └── Business logic
```

#### Routes

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | None | Liveness probe — returns model name and skill count |
| `POST` | `/execute` | Bearer | Main agent endpoint — runs a query through Gemini + skills |
| `GET` | `/skills` | Bearer | Lists all registered skills with schemas |
| `POST` | `/skills/register` | Bearer | Hot-loads a new skill from a mounted Python file |
| `GET` | `/docs` | None | OpenAPI interactive docs (Swagger UI) |
| `GET` | `/redoc` | None | OpenAPI docs (ReDoc) |

**Key files:** [src/api/](../src/api/)

---

### 3. Authentication

**File:** [src/api/auth.py](../src/api/auth.py)

Every protected endpoint declares `Depends(require_api_key)`. The dependency:

1. Extracts the `Authorization: Bearer <token>` header via FastAPI's `HTTPBearer`.
2. Compares the token to `SERVICE_API_KEY` using `hmac.compare_digest` — constant-time comparison that prevents timing-based enumeration attacks.
3. Returns HTTP 401 with a `WWW-Authenticate: Bearer` header on failure.

The API key is a UUID v4 generated at setup time. It lives only in `.env` (gitignored) and is never present in the Docker image layers.

---

### 4. Gemini Agent

**File:** [src/agent/gemini_agent.py](../src/agent/gemini_agent.py)

The agent is a stateless async function — one invocation per HTTP request — that implements a function-calling reasoning loop:

```
run_agent(query, registry, context, skill_hints)
    │
    ├─ Build Gemini tools list from registry (FunctionDeclaration per skill)
    ├─ Construct initial user message (+ optional context + skill hints)
    ├─ Start Gemini chat session
    │
    └─ Loop (max 8 turns):
          │
          ├─ Send message to Gemini
          ├─ Gemini responds with text → DONE, return answer
          └─ Gemini responds with function_call(s):
                ├─ Execute all calls concurrently (asyncio.Semaphore, max 4)
                ├─ Collect skill results + source references
                └─ Feed results back to Gemini as function_response parts
```

**Turn limit:** 8 turns maximum. If the agent has not produced a final text answer by turn 8, whatever partial text exists is returned with a warning log entry (`agent.max_turns_reached`).

**Concurrency:** Skill calls within a single turn are parallelised with `asyncio.gather` bounded by a semaphore (`MAX_CONCURRENT_SKILLS`, default 4). This means a Gemini response that requests 6 skills simultaneously will execute 4 immediately and queue the remaining 2.

**System prompt:** [src/agent/prompt.py](../src/agent/prompt.py) — instructs the agent to: always call skills before answering, cite sources inline, speak in plain language, be compassionate, and end every answer with a "What you can do next" section.

---

### 5. Skill Registry

**File:** [src/skills/registry.py](../src/skills/registry.py)

The registry is the bridge between the agent and the skill implementations. It is created once at startup and stored on `app.state.registry`.

#### Auto-discovery

```python
registry.discover_package("src.skills.medical")
```

On startup, `pkgutil.walk_packages` walks the `src/skills/medical/` package, imports every module, inspects all classes, and registers every concrete (non-abstract) `Skill` subclass it finds. No manual registration list needed — adding a new file with a `Skill` subclass is sufficient.

#### Dynamic hot-load

```
POST /skills/register
{"file_path": "/app/custom_skills/my_skill.py"}
```

The registry loads the file via `importlib.util.spec_from_file_location`, executes the module, finds `Skill` subclasses, instantiates and registers them. The custom skills file must be mounted into the container as a Docker volume (see `docker-compose.yml` comments).

#### Disabled skills

Skills listed in `DISABLED_SKILLS` (`.env`) are silently skipped during `register()`. This allows operational suppression of a skill without code changes (e.g., if an external API is down or an API key is not available).

---

### 6. Skill Contract

**Base class:** [src/skills/base.py](../src/skills/base.py)

Every skill is a concrete subclass of `Skill`:

```python
class Skill(ABC):
    name: str           # unique slug used as the Gemini function name
    description: str    # what Gemini reads to decide whether to invoke this skill
    input_schema: dict  # JSON Schema (Gemini FunctionDeclaration parameters format)

    async def execute(self, **kwargs) -> dict:
        # must return a dict with at least {"data": ...}
        # optionally include {"sources": [{"name": "...", "url": "..."}]}
```

`__init_subclass__` enforces at class-definition time that `name`, `description`, and `input_schema` are all set — a missing attribute raises `TypeError` immediately on import, not at runtime.

**Source propagation:** If a skill returns a `"sources"` key, the agent strips it from the skill result before returning it to Gemini (to avoid bloating the context) and accumulates it in a separate list that is returned alongside the final answer in the API response.

---

## Built-in Medical Skills

All 16 built-in skills live in [src/skills/medical/](../src/skills/medical/). They share a common async HTTP client ([_http.py](../src/skills/medical/_http.py)) that applies the configured proxy settings and a descriptive `User-Agent` header for API courtesy.

### Disease Understanding

| Skill slug | Data source | What it retrieves |
|---|---|---|
| `orphanet_lookup` | Orphanet / Orphadata REST API | Disease classification, ORPHA number, prevalence, inheritance pattern, age of onset, ICD-10 / OMIM cross-references |
| `omim_lookup` | OMIM API *(key required)* | Gene-disease relationships, phenotype descriptions, inheritance modes, allelic variant details |
| `gene_summary` | NCBI Gene (Entrez) | Gene function, chromosomal location, plain-language summary |
| `clinvar_variants` | ClinVar (Entrez) | Known pathogenic / likely-pathogenic variants for a gene or disease |

### Treatment & Clinical Options

| Skill slug | Data source | What it retrieves |
|---|---|---|
| `clinical_trials` | ClinicalTrials.gov v2 API | Recruiting studies, phase, eligibility summary, location, contact details |
| `drug_research` | OpenFDA | FDA-approved drugs, orphan drug designations, label indications |
| `compassionate_use` | ClinicalTrials.gov (Expanded Access type) | Expanded access / compassionate use programmes; how to apply |
| `drug_pipeline` | ClinicalTrials.gov | All Phase 1/2/3 active trials bucketed by phase; pipeline overview |

### Research Frontier

| Skill slug | Data source | What it retrieves |
|---|---|---|
| `pubmed_search` | PubMed (Entrez E-utilities) | Peer-reviewed articles, filterable by type and recency |
| `preprint_search` | bioRxiv / medRxiv API | Pre-publication findings; clearly labelled as not peer-reviewed |
| `nih_reporter` | NIH RePORTER v2 API | Active federally-funded research projects |
| `gene_therapy_tracker` | ClinicalTrials.gov | Gene therapy, CRISPR, ASO, RNA therapy, and cell therapy trials |

### Patient & Caretaker Support

| Skill slug | Data source | What it retrieves |
|---|---|---|
| `patient_orgs` | NIH GARD API + curated static data | Disease-specific advocacy organisations; universal rare disease resources |
| `patient_registries` | ClinicalTrials.gov (Observational type) | Recruiting patient registries; why to join one |
| `financial_assistance` | Curated static data (NORD, NeedyMeds, PAF, HealthWell) | Co-pay assistance, free drug programmes, insurance navigation tips |
| `specialist_finder` | NIH GARD API + curated static data | NIH Clinical Center, UDN sites, NORD physician guide, ERNs |

---

## Request Flow (end-to-end)

```
Client
  │
  │  POST /execute  HTTPS  Authorization: Bearer <uuid>
  │  {"query": "What trials exist for Batten disease?", "context": {"age": 8}}
  ▼
nginx (8443)
  ├── Rate limit check (10 req/s per IP)
  ├── TLS termination
  ├── Security headers appended to response
  └── Proxy to bioclaw_app:8000 /execute
        │
        ▼
FastAPI /execute
  ├── require_api_key: hmac.compare_digest(token, SERVICE_API_KEY) → pass
  ├── Pydantic validates ExecuteRequest body
  └── Calls run_agent(query, registry, context)
        │
        ▼
Gemini Agent (turn 1)
  ├── Builds FunctionDeclaration list (16 skills → 16 Gemini tools)
  ├── Sends query + context to Gemini
  └── Gemini responds: function_call(clinical_trials, disease="Batten disease")
                        function_call(orphanet_lookup, disease_name="Batten disease")
        │
        ▼
Concurrent skill execution (turn 1 results)
  ├── clinical_trials.execute(disease="Batten disease")
  │     └── GET clinicaltrials.gov/api/v2/studies → 8 recruiting trials
  └── orphanet_lookup.execute(disease_name="Batten disease")
        └── GET api.orphacode.org/EN/ClinicalEntity/Name/Batten disease → ORPHA:228366
        │
        ▼
Results fed back to Gemini (turn 2)
  ├── Gemini may call more skills (e.g. pubmed_search, gene_therapy_tracker)
  └── Eventually produces text response
        │
        ▼
ExecuteResponse
  {
    "answer": "## Batten Disease (CLN) — Clinical Trials\n\n...",
    "skills_used": ["orphanet_lookup", "clinical_trials", "gene_therapy_tracker"],
    "sources": [
      {"name": "Orphanet", "url": "https://www.orpha.net/en/disease/detail/228366"},
      {"name": "ClinicalTrials.gov", "url": "https://clinicaltrials.gov/search?cond=Batten+disease"}
    ],
    "model": "gemini-2.0-flash"
  }
```

---

## Security Model

Security is applied in layers — compromise of any single layer does not expose the system.

| Layer | Control | Implementation |
|---|---|---|
| Transport | TLS 1.2/1.3 only; strong ciphers | nginx `ssl_protocols`, `ssl_ciphers` |
| Authentication | UUID bearer token, constant-time compare | `src/api/auth.py` → `hmac.compare_digest` |
| Rate limiting | 10 req/s per IP, burst 20 | nginx `limit_req_zone` |
| Response headers | HSTS, CSP, X-Frame-Options, etc. | nginx + FastAPI middleware |
| Container isolation | Non-root UID 1001; `--cap-drop ALL` | Dockerfile `useradd`, compose `cap_drop` |
| Filesystem | Read-only root FS; `/tmp` tmpfs only | compose `read_only: true`, `tmpfs` |
| Network | App container unexposed to host; bridge-only | compose `expose` vs `ports` separation |
| Resource limits | 2 CPU / 1 GB RAM cap on app; 0.5 CPU / 128 MB on nginx | compose `deploy.resources.limits` |
| Secrets | No secrets in image; `.env` gitignored; certs read-only bind mount | `.gitignore`, `docker-compose.yml` |
| Input validation | Pydantic models with min/max length constraints | `src/api/models.py` |

---

## Adding a New Skill

1. Create a new file in `src/skills/medical/` (or any package you configure).
2. Subclass `Skill`, set `name`, `description`, `input_schema`, implement `async def execute`.
3. Restart the service — the registry auto-discovers it.

Alternatively, mount the file and call `POST /skills/register` to hot-load without a restart.

**Minimal example:**

```python
# src/skills/medical/my_new_skill.py
from src.skills.base import Skill

class MyNewSkill(Skill):
    name = "my_new_skill"
    description = "One sentence: what this skill does and when Gemini should use it."
    input_schema = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The search term"},
        },
        "required": ["query"],
    }

    async def execute(self, query: str, **_) -> dict:
        # call an external API, do computation, etc.
        return {
            "data": {"result": "..."},
            "sources": [{"name": "My Source", "url": "https://example.com"}],
        }
```

The `description` field is critical — Gemini reads it verbatim when deciding which skills to invoke. Make it specific about the conditions under which this skill should be preferred over others.

---

## Configuration Loading

Settings are loaded once at application startup using `pydantic-settings` and cached via `@lru_cache(maxsize=1)`. The load order is:

1. `.env` file (project root, or working directory at startup)
2. Environment variables (override `.env` values)

The `Settings` class validates all values on load. If `GEMINI_API_KEY` or `SERVICE_API_KEY` are missing or blank, the application refuses to start with a clear error message.

---

## File Layout

```
ardent-bioclaw/
│
├── src/
│   ├── config.py               Settings (pydantic-settings, .env → typed attrs)
│   ├── logging_config.py       structlog setup (console or JSON)
│   │
│   ├── agent/
│   │   ├── gemini_agent.py     run_agent() — the function-calling loop
│   │   └── prompt.py           SYSTEM_PROMPT — rare disease persona + instructions
│   │
│   ├── api/
│   │   ├── main.py             FastAPI app factory, lifespan, middleware
│   │   ├── auth.py             require_api_key dependency
│   │   ├── models.py           Pydantic request/response models
│   │   └── routes/
│   │       ├── health.py       GET /health
│   │       ├── execute.py      POST /execute
│   │       └── skills.py       GET/POST /skills
│   │
│   └── skills/
│       ├── base.py             Skill ABC
│       ├── registry.py         SkillRegistry (discover, register, invoke)
│       └── medical/
│           ├── _http.py        Shared async HTTP client (httpx)
│           ├── orphanet.py     → orphanet_lookup
│           ├── omim.py         → omim_lookup
│           ├── gene_summary.py → gene_summary
│           ├── clinvar.py      → clinvar_variants
│           ├── clinical_trials.py → clinical_trials
│           ├── drugs.py        → drug_research
│           ├── compassionate_use.py → compassionate_use
│           ├── drug_pipeline.py → drug_pipeline
│           ├── pubmed.py       → pubmed_search
│           ├── preprint_search.py → preprint_search
│           ├── nih_reporter.py → nih_reporter
│           ├── gene_therapy_tracker.py → gene_therapy_tracker
│           ├── patient_orgs.py → patient_orgs
│           ├── patient_registries.py → patient_registries
│           ├── financial_assistance.py → financial_assistance
│           └── specialist_finder.py → specialist_finder
│
├── docker/
│   ├── Dockerfile              Multi-stage build (builder + runtime)
│   ├── docker-compose.yml      Service definitions, security hardening, networking
│   └── nginx/
│       └── nginx.conf          TLS, rate limiting, security headers, proxy config
│
├── scripts/
│   ├── gen_api_key.py          UUID key generation → .env
│   ├── gen_certs.sh            Self-signed cert (Linux/Mac)
│   └── gen_certs.ps1           Self-signed cert (Windows PowerShell)
│
├── tests/
│   └── test_registry.py        Unit tests for skill registry
│
├── docs/
│   ├── architecture.md         This document
│   └── config_setup.md         Configuration and setup guide
│
├── certs/                      TLS certs (gitignored — generated locally)
├── logs/                       Log output (gitignored — Docker volume)
├── .env                        Runtime secrets (gitignored)
├── .env.example                Template for .env
├── .gitignore
├── .dockerignore
├── pyproject.toml              Python project metadata and dependencies
└── Makefile                    One-command lifecycle targets
```

---

## Technology Choices

| Choice | Rationale |
|---|---|
| **FastAPI** | Async-native, automatic OpenAPI docs, Pydantic validation built in |
| **Gemini (google-generativeai)** | Native function-calling API maps cleanly to the skill registry; model version is runtime-configurable |
| **structlog** | Structured key-value logging that renders as human-readable console output in dev and JSON in production without code changes |
| **httpx** | Async HTTP client; supports proxy configuration centrally; connection pooling via `AsyncClient` |
| **pydantic-settings** | Typed, validated settings from `.env` with zero boilerplate |
| **nginx** | Separates TLS/rate-limiting concerns from the application; well-understood security surface; alpine image is minimal |
| **Multi-stage Docker build** | Build tools (gcc) are not present in the runtime image; reduces attack surface and image size |
| **Non-root container** | UID 1001 with no capabilities — a container escape gives the attacker a user with no privileges on the host |
