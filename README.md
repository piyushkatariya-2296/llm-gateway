# LLM Gateway

[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-blue)](#ci--testing)
[![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org/downloads/release/python-3110/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109-009688.svg)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A lightweight, production-structured **LLM Gateway** built with **FastAPI**, **httpx**, and **SQLAlchemy**. It sits between client applications and multiple LLM providers (Google Gemini and OpenAI-compatible APIs such as Groq or OpenRouter), providing YAML-driven prompt routing, exponential-backoff retries, automatic provider fallback, circuit breaking, per-key rate limiting, and latency/cost analytics.

Built as a lightweight, self-hosted alternative to LiteLLM and a Cloud/Backend Engineering portfolio project.

---

## Features

- **Unified Chat Endpoint (`POST /v1/chat`)**: Single API contract across Google Gemini and OpenAI-compatible providers, returning reply text alongside `provider`, `model`, `latency_ms`, `input_tokens`, `output_tokens`, `estimated_cost_usd`, and `fallback_used`.
- **Config-Driven Smart Routing (`"auto"` mode)**: Routes short/simple prompts to fast, zero-cost Gemini Flash and code-heavy or long prompts to Groq Mixtral using priority-ordered rules in [`config/config.yaml`](config/config.yaml) — or honors an explicit `model` override.
- **Reliability & Fault Tolerance**:
  - Async timeouts and retries with **exponential backoff + jitter** for transient errors (`5xx`, `429`, timeouts, network errors), failing fast on `4xx` client/auth errors.
  - **Automatic fallback** to healthy secondary providers when the primary fails.
  - **Per-provider Circuit Breaker** (`CLOSED` → `OPEN` → `HALF_OPEN`) that skips failing providers during a configurable cooldown period.
- **Observability (`GET /v1/stats`, `GET /health`)**:
  - Logs every provider attempt (timestamp, SHA-256 hashed API key, provider, model, tokens, latency, cost, status, error message, fallback flag) to SQLite (or PostgreSQL via `DATABASE_URL`).
  - Computes per-model average latency, **p95 latency** (linear interpolation), error rate, token totals, and estimated USD cost.
- **Security & Traffic Control**: `X-API-Key` authentication (supporting multiple comma-separated client keys) and per-key **Token Bucket rate limiting** returning `429 Too Many Requests` with `Retry-After`.
- **Containerized & CI-Ready**: Multi-stage non-root `Dockerfile`, `docker-compose.yml` (with optional PostgreSQL), GitHub Actions CI, benchmark suite, and AWS deployment guide.

---

## Architecture

```mermaid
flowchart LR
    Client["Client App"] -->|"POST /v1/chat\nGET /v1/stats\n(X-API-Key)"| FastAPI["FastAPI App\n(app/api/main.py)"]
    Client -->|"GET /health"| Health["Health Service"]

    FastAPI --> Auth["Auth Middleware\n(X-API-Key)"]
    Auth --> RateLimit["Token Bucket\nRate Limiter"]
    RateLimit --> Orchestrator["Request Orchestrator"]

    Orchestrator --> Router["Request Router\n(config/config.yaml)"]
    Orchestrator --> CB["Circuit Breaker\n(CLOSED / OPEN / HALF_OPEN)"]
    Orchestrator --> Retry["Async Retry\n(Exponential Backoff + Jitter)"]

    Retry --> Gemini["Gemini Provider\n(Google Gemini API)"]
    Retry --> Groq["OpenAI-Compatible Provider\n(Groq / OpenRouter)"]

    Orchestrator --> Logger["Request Logger\n(SHA-256 Key Hash)"]
    Logger --> DB[("SQLite / PostgreSQL\nrequest_logs")]
    Stats["Analytics Service\n(/v1/stats)"] --> DB
    Health --> CB
    Health --> DB
```

---

## Project Structure

```text
.
├── app/
│   ├── api/
│   │   ├── middleware/        # X-API-Key auth & token-bucket rate limiting
│   │   ├── routes/            # /v1/chat, /v1/stats, /health endpoints
│   │   └── main.py            # FastAPI app & lifespan initialization
│   ├── config/                # YAML + .env configuration loader
│   ├── models/                # Pydantic schemas/config & SQLAlchemy RequestLog
│   ├── providers/             # LLMProvider ABC, Gemini & OpenAI-compatible clients
│   └── services/              # Router, orchestrator, retry, circuit breaker, analytics, health
├── config/
│   ├── config.yaml            # Production routing, circuit breaker & rate-limit rules
│   └── config.test.yaml       # Isolated test configuration
├── docs/
│   ├── api.md                 # Detailed endpoint & schema reference
│   ├── benchmark.md           # Recorded benchmark output
│   ├── configuration.md       # Configuration & environment variable guide
│   └── deploy-aws.md          # AWS EC2 & Lambda deployment guide
├── scripts/
│   └── benchmark.py           # Async load & comparison benchmark script
├── tests/                     # Unit, Hypothesis property-based, and integration tests
├── .github/workflows/ci.yml   # pytest, coverage, Black, Ruff, mypy & Docker build
├── Dockerfile                 # Multi-stage slim image with non-root user
├── docker-compose.yml         # Gateway + PostgreSQL 15 services
├── pyproject.toml             # Poetry & tool configuration
└── requirements.txt           # Pinned dependencies
```

---

## Quick Start

### 1. Local Python Setup (Python 3.11+)

```bash
git clone https://github.com/YOUR_USERNAME/llm-gateway.git
cd llm-gateway

# Create virtual environment and install dependencies
python -m venv .venv
source .venv/bin/activate        # On Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Edit .env with your GEMINI_API_KEY, GROQ_API_KEY, and GATEWAY_API_KEY

# Run the development server
python run.py
```

The server starts at `http://localhost:8000` with interactive Swagger docs at `http://localhost:8000/docs`.

### 2. Docker & Docker Compose

```bash
cp .env.example .env
# Add your API keys to .env

# Build and start the gateway + PostgreSQL
docker compose up -d --build

# Or build and run the standalone container (uses SQLite by default)
docker build -t llm-gateway .
docker run -p 8000:8000 --env-file .env llm-gateway
```

---

## Example Requests

### Health Check

```bash
curl http://localhost:8000/health
```

```json
{
  "status": "healthy",
  "providers": {
    "gemini": {"status": "healthy", "circuit_state": "closed", "last_error": null},
    "groq": {"status": "healthy", "circuit_state": "closed", "last_error": null}
  },
  "database": "connected"
}
```

### Chat Completion (`auto` routing)

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev_gateway_key_12345" \
  -d '{
    "messages": [{"role": "user", "content": "Explain idempotency in one sentence."}],
    "model": "auto",
    "max_tokens": 128
  }'
```

```json
{
  "reply": "Idempotency means an operation produces the same outcome whether applied once or multiple times.",
  "provider": "gemini",
  "model": "gemini-1.5-flash",
  "latency_ms": 245.18,
  "input_tokens": 10,
  "output_tokens": 18,
  "estimated_cost_usd": 0.0,
  "fallback_used": false
}
```

### Usage & Latency Stats

```bash
curl "http://localhost:8000/v1/stats?hours=24" \
  -H "X-API-Key: dev_gateway_key_12345"
```

---

## Configuration

All routing rules, provider pricing, timeouts, circuit breaker thresholds, and rate limits live in [`config/config.yaml`](config/config.yaml), while secrets are read from `.env` (never hardcoded). See [`docs/configuration.md`](docs/configuration.md) for the full reference.

---

## Benchmark

[`scripts/benchmark.py`](scripts/benchmark.py) sends configurable batches (e.g., 50–100 prompts across short, conversational, code, and long categories) through `POST /v1/chat` and writes a Markdown report to [`docs/benchmark.md`](docs/benchmark.md).

```bash
# Live benchmark against your running gateway (requires real provider API keys in .env):
python scripts/benchmark.py --url http://localhost:8000 --api-key YOUR_GATEWAY_KEY --num-requests 60

# Offline dry-run benchmark using local mocked upstream providers:
python scripts/benchmark.py --mock-server --num-requests 60
```

Latest recorded local dry-run results (60 requests, concurrency 5, mocked upstream providers — see [`docs/benchmark.md`](docs/benchmark.md)):

| Requested Model | Requests | Success Rate | Avg Latency (ms) | P95 Latency (ms) | Total Tokens | Est. Cost (USD) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `auto` | 20 | 100.0% | 30.53 | 46.40 | 2120 | $0.000200 |
| `gemini-1.5-flash` | 20 | 100.0% | 30.67 | 45.10 | 2120 | $0.000000 |
| `mixtral-8x7b-32768` | 20 | 100.0% | 40.38 | 53.65 | 2120 | $0.000308 |

---

## CI & Testing

All unit, Hypothesis property-based, and integration tests run with mocked HTTP providers and an in-memory SQLite database (no external API keys required):

```bash
# Run full test suite with coverage
pytest

# Code formatting, linting, and static type checks
black --check app tests scripts
ruff check app tests scripts
mypy app
```

The GitHub Actions workflow in [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs these checks and builds the Docker image on every push and pull request to `main`.

---

## AWS Deployment

See [`docs/deploy-aws.md`](docs/deploy-aws.md) for step-by-step commands to deploy the gateway on **AWS EC2 (Docker + Docker Compose)** or **AWS Lambda + HTTP API Gateway**.

---

## Future Improvements

- **Distributed Rate Limiting & Circuit State**: Back the token bucket and circuit breaker with Redis so multiple gateway replicas share state.
- **Streaming Responses (SSE)**: Support `stream: true` pass-through for low-latency token streaming.
- **Semantic Caching**: Cache responses for identical or semantically similar prompts to cut latency and provider spend.
- **Prometheus & OpenTelemetry**: Export `/metrics` for Prometheus scraping and distributed traces for each provider call.
- **Additional Providers**: Plug in Anthropic Claude, AWS Bedrock, or local Ollama models via `LLMProvider`.

---

## License

This project is released under the [MIT License](https://opensource.org/licenses/MIT).
