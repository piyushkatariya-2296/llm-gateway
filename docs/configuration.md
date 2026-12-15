# Configuration Guide

LLM Gateway separates **secrets** (loaded from environment variables / `.env`) from **routing and policy settings** (loaded from `config/config.yaml`).

## Environment Variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | At least 1 provider | — | Google Gemini API key |
| `GROQ_API_KEY` | Optional | — | Groq (or OpenAI-compatible) API key |
| `GATEWAY_API_KEY` | Recommended | Disabled if unset | Comma-separated client keys accepted in `X-API-Key` |
| `DATABASE_URL` | No | `sqlite:///./gateway.db` | SQLAlchemy DB URL (SQLite or PostgreSQL) |
| `CONFIG_PATH` | No | `config/config.yaml` | Path to YAML configuration file |
| `LOG_LEVEL` | No | `INFO` | Override logging level |

## YAML Configuration (`config/config.yaml`)

### `providers`

List of upstream LLM providers:

- `name`: Unique identifier (e.g., `"gemini"`, `"groq"`).
- `type`: `"gemini"` or `"openai_compatible"`.
- `base_url`: Required for `openai_compatible` (e.g., `"https://api.groq.com/openai/v1"` or `"https://openrouter.ai/api/v1"`).
- `api_key_env`: Name of the environment variable holding the provider key.
- `models`: List of supported model IDs for explicit routing.
- `timeout`: Request timeout in seconds (`>= 1`).
- `max_retries`: Max retry attempts with exponential backoff + jitter (`>= 0`).
- `cost_per_1k_input` / `cost_per_1k_output`: Token pricing in USD per 1,000 tokens.

### `routing_rules`

Evaluated in ascending `priority` order when `model` is `"auto"`. Supported `condition` keys:

- `keywords`: List of case-insensitive substrings matched against the last user message.
- `min_length` / `max_length`: Character length bounds on the last user message.
- `min_complexity` / `max_complexity`: Prompt complexity score thresholds (derived from character count, conversation turns, code fences, and technical keywords).
- `{}`: Empty dict matches all requests (recommended as priority `999` default rule).

### `circuit_breaker`

- `failure_threshold`: Consecutive failures before transitioning `CLOSED -> OPEN` (default `5`).
- `cooldown_seconds`: Seconds before an `OPEN` circuit transitions to `HALF_OPEN` (default `60`).
- `success_threshold`: Consecutive successes in `HALF_OPEN` required to return to `CLOSED` (default `2`).

### `rate_limit`

- `enabled`: Enable or disable per-key token-bucket rate limiting (default `true`).
- `requests_per_minute`: Burst capacity and per-minute refill rate per API key (default `60`).
