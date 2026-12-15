# Development Guide

## Running Locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
python run.py
```

## Running Tests & Quality Checks

All tests run offline using mocked HTTP providers and an in-memory SQLite database:

```bash
pytest --cov=app --cov-report=term-missing --cov-fail-under=80
black --check app tests scripts
ruff check app tests scripts
mypy app
```

## Adding a New LLM Provider

1. **OpenAI-compatible providers (OpenRouter, Together, vLLM, Ollama):**
   No Python code changes are required. Add a new entry under `providers:` in `config/config.yaml` with `type: "openai_compatible"`, its `base_url`, `api_key_env`, supported `models`, and token pricing.
2. **Custom API providers (e.g., Anthropic, Bedrock):**
   - Subclass `LLMProvider` in `app/providers/` and implement `complete()` and `health_check()`.
   - Register the new `type` in `app/api/main.py` inside `lifespan()`.
   - Add unit tests with mocked `httpx` responses in `tests/test_providers.py`.
