"""Benchmark script for evaluating LLM Gateway latency, success rate, and cost."""

import argparse
import asyncio
from collections import defaultdict
from datetime import datetime, timezone
import os
from pathlib import Path
import random
import statistics
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

# Diverse prompt corpus covering short, conversational, long, and code workloads
BENCHMARK_PROMPTS: List[Tuple[str, str]] = [
    ("short", "What is the capital of France?"),
    ("short", "Define idempotency in one sentence."),
    ("short", "What HTTP status code indicates rate limiting?"),
    ("conversational", "Explain the difference between TCP and UDP to a junior developer."),
    ("conversational", "Give three tips for writing maintainable FastAPI services."),
    ("code", "Write a Python function to compute Fibonacci numbers with memoization."),
    ("code", "How do I debug an async deadlock in Python httpx?"),
    ("code", "Show a SQLAlchemy query to filter rows from the last 24 hours."),
    (
        "long",
        (
            "Summarize the trade-offs between monolithic and microservice architectures "
            "for a small backend team building an API gateway. Cover latency, deployment "
            "complexity, observability, fault isolation, database ownership, and cost "
            "considerations in clear bullet points. " * 4
        ),
    ),
    (
        "long",
        (
            "Design a fault-tolerant webhook delivery pipeline that handles downstream "
            "timeouts, exponential backoff with jitter, dead-letter queues, and circuit "
            "breaking for unhealthy subscriber endpoints. Include failure modes. " * 4
        ),
    ),
]


def calculate_percentile(values: List[float], percentile: float) -> float:
    """Calculate percentile using linear interpolation."""
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = (percentile / 100.0) * (n - 1)
    lower = int(pos)
    upper = min(lower + 1, n - 1)
    if lower == upper:
        return sorted_vals[lower]
    fraction = pos - lower
    return sorted_vals[lower] + fraction * (sorted_vals[upper] - sorted_vals[lower])


async def send_single_request(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    url: str,
    api_key: str,
    model: str,
    prompt_category: str,
    prompt: str,
) -> Dict[str, Any]:
    """Send one chat completion request and record client-measured metrics."""
    headers = {"X-API-Key": api_key}
    payload = {
        "messages": [{"role": "user", "content": prompt}],
        "model": model,
        "max_tokens": 128,
    }

    async with semaphore:
        start = time.perf_counter()
        try:
            response = await client.post(
                f"{url.rstrip('/')}/v1/chat",
                json=payload,
                headers=headers,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            if response.status_code == 200:
                data = response.json()
                return {
                    "requested_model": model,
                    "category": prompt_category,
                    "success": True,
                    "status_code": response.status_code,
                    "latency_ms": elapsed_ms,
                    "provider": data.get("provider", "unknown"),
                    "model": data.get("model", model),
                    "input_tokens": data.get("input_tokens", 0),
                    "output_tokens": data.get("output_tokens", 0),
                    "cost_usd": data.get("estimated_cost_usd", 0.0),
                    "fallback_used": data.get("fallback_used", False),
                    "error": None,
                }
            return {
                "requested_model": model,
                "category": prompt_category,
                "success": False,
                "status_code": response.status_code,
                "latency_ms": elapsed_ms,
                "provider": "error",
                "model": model,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_usd": 0.0,
                "fallback_used": False,
                "error": response.text[:200],
            }
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return {
                "requested_model": model,
                "category": prompt_category,
                "success": False,
                "status_code": 0,
                "latency_ms": elapsed_ms,
                "provider": "error",
                "model": model,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_usd": 0.0,
                "fallback_used": False,
                "error": str(exc),
            }


def summarize_results(
    results: List[Dict[str, Any]]
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Any]]:
    """Aggregate benchmark results per requested model and overall."""
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for item in results:
        grouped[item["requested_model"]].append(item)

    per_model: Dict[str, Dict[str, Any]] = {}
    for model_name, items in grouped.items():
        total = len(items)
        success_items = [r for r in items if r["success"]]
        latencies = [r["latency_ms"] for r in success_items] or [r["latency_ms"] for r in items]
        total_tokens = sum(r["input_tokens"] + r["output_tokens"] for r in success_items)
        total_cost = sum(r["cost_usd"] for r in success_items)
        fallbacks = sum(1 for r in success_items if r["fallback_used"])

        per_model[model_name] = {
            "requests": total,
            "success_count": len(success_items),
            "success_rate": (len(success_items) / total * 100.0) if total else 0.0,
            "avg_latency_ms": statistics.mean(latencies) if latencies else 0.0,
            "p95_latency_ms": calculate_percentile(latencies, 95.0),
            "total_tokens": total_tokens,
            "total_cost_usd": total_cost,
            "fallback_count": fallbacks,
        }

    total_reqs = len(results)
    total_ok = sum(1 for r in results if r["success"])
    all_latencies = [r["latency_ms"] for r in results]
    overall = {
        "requests": total_reqs,
        "success_count": total_ok,
        "success_rate": (total_ok / total_reqs * 100.0) if total_reqs else 0.0,
        "avg_latency_ms": statistics.mean(all_latencies) if all_latencies else 0.0,
        "p95_latency_ms": calculate_percentile(all_latencies, 95.0),
        "total_tokens": sum(
            r["input_tokens"] + r["output_tokens"] for r in results if r["success"]
        ),
        "total_cost_usd": sum(r["cost_usd"] for r in results if r["success"]),
    }
    return per_model, overall


def format_markdown_report(
    per_model: Dict[str, Dict[str, Any]],
    overall: Dict[str, Any],
    url: str,
    num_requests: int,
    concurrency: int,
    mode_label: str,
) -> str:
    """Format benchmark summary as a Markdown document."""
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# LLM Gateway Benchmark Results",
        "",
        f"- **Generated:** {timestamp}",
        f"- **Target URL:** `{url}`",
        f"- **Mode:** {mode_label}",
        f"- **Total Requests:** {num_requests}",
        f"- **Concurrency:** {concurrency}",
        "",
        "## Per-Model Comparison",
        "",
        "| Requested Model | Requests | Success Rate | Avg Latency (ms) | P95 Latency (ms) | Total Tokens | Est. Cost (USD) | Fallbacks |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for model_name, stats in per_model.items():
        lines.append(
            f"| `{model_name}` | {stats['requests']} | {stats['success_rate']:.1f}% | "
            f"{stats['avg_latency_ms']:.2f} | {stats['p95_latency_ms']:.2f} | "
            f"{stats['total_tokens']} | ${stats['total_cost_usd']:.6f} | {stats['fallback_count']} |"
        )

    lines.extend(
        [
            "",
            "## Overall Summary",
            "",
            f"- **Successful Requests:** {overall['success_count']} / {overall['requests']} ({overall['success_rate']:.1f}%)",
            f"- **Overall Average Latency:** {overall['avg_latency_ms']:.2f} ms",
            f"- **Overall P95 Latency:** {overall['p95_latency_ms']:.2f} ms",
            f"- **Total Tokens Processed:** {overall['total_tokens']}",
            f"- **Total Estimated Cost:** ${overall['total_cost_usd']:.6f}",
            "",
            "## How to Reproduce",
            "",
            "```bash",
            "# Run against a live gateway with real GEMINI_API_KEY and GROQ_API_KEY in .env:",
            "python scripts/benchmark.py --url http://localhost:8000 --api-key YOUR_GATEWAY_KEY --num-requests 60",
            "",
            "# Run an offline local dry-run using mocked upstream providers:",
            "python scripts/benchmark.py --mock-server --num-requests 60",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def _start_local_mock_server() -> Tuple[str, Any]:
    """Start an ephemeral local FastAPI server with mocked providers for offline benchmarking."""
    project_root = Path(__file__).resolve().parent.parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    from contextlib import asynccontextmanager
    import socket
    import uvicorn
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.api.main import app
    from app.api.middleware.auth import AuthService, set_auth_service
    from app.api.middleware.rate_limit import RateLimiter, set_rate_limiter
    from app.api.routes import chat, health
    from app.models.config import ProviderConfig, RoutingRuleConfig
    from app.models.database import Base, DatabaseManager
    import app.models.database as db_module
    from app.providers.base import LLMProvider
    from app.services.circuit_breaker import CircuitBreaker
    from app.services.health import HealthService
    from app.services.logger import RequestLogger
    from app.services.orchestrator import RequestOrchestrator
    from app.services.router import RequestRouter

    class _BenchmarkMockProvider(LLMProvider):
        def __init__(self, name: str, base_latency_s: float, cost_in: float, cost_out: float):
            super().__init__(
                name=name,
                api_key="mock",
                timeout=10,
                max_retries=1,
                cost_per_1k_input=cost_in,
                cost_per_1k_output=cost_out,
            )
            self.base_latency_s = base_latency_s

        async def complete(self, messages, model, max_tokens=None, temperature=0.7):
            await asyncio.sleep(self.base_latency_s + random.uniform(0.002, 0.012))
            prompt_chars = sum(len(m.content) for m in messages)
            in_tok = max(5, prompt_chars // 4)
            out_tok = min(max_tokens or 64, 48)
            return f"Mock response from {self.name}/{model}", in_tok, out_tok

        async def health_check(self) -> bool:
            return True

    manager = DatabaseManager.__new__(DatabaseManager)
    manager.engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    manager.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=manager.engine)
    Base.metadata.create_all(bind=manager.engine)
    db_module.db_manager = manager

    provider_configs = {
        "gemini": ProviderConfig(
            name="gemini",
            type="gemini",
            api_key_env="GEMINI_API_KEY",
            models=["gemini-1.5-flash", "gemini-1.5-pro"],
            cost_per_1k_input=0.0,
            cost_per_1k_output=0.0,
        ),
        "groq": ProviderConfig(
            name="groq",
            type="openai_compatible",
            base_url="https://api.groq.com/openai/v1",
            api_key_env="GROQ_API_KEY",
            models=["mixtral-8x7b-32768", "llama3-70b-8192"],
            cost_per_1k_input=0.0001,
            cost_per_1k_output=0.0002,
        ),
    }
    providers = {
        "gemini": _BenchmarkMockProvider("gemini", 0.015, 0.0, 0.0),
        "groq": _BenchmarkMockProvider("groq", 0.025, 0.0001, 0.0002),
    }
    rules = [
        RoutingRuleConfig(
            priority=1,
            condition={"keywords": ["code", "function", "debug"]},
            provider="groq",
            model="mixtral-8x7b-32768",
        ),
        RoutingRuleConfig(
            priority=2,
            condition={"min_length": 500},
            provider="groq",
            model="mixtral-8x7b-32768",
        ),
        RoutingRuleConfig(
            priority=3,
            condition={},
            provider="gemini",
            model="gemini-1.5-flash",
        ),
    ]

    cb = CircuitBreaker()
    orchestrator = RequestOrchestrator(
        providers=providers,
        router=RequestRouter(rules, provider_configs),
        circuit_breaker=cb,
        logger=RequestLogger(),
        provider_configs=provider_configs,
    )
    chat.set_orchestrator(orchestrator)
    health.set_health_service(HealthService(cb), ["gemini", "groq"])
    set_auth_service(AuthService(valid_keys=["benchmark-mock-key"]))
    set_rate_limiter(RateLimiter(requests_per_minute=1000, enabled=False))

    # Replace lifespan so uvicorn does not overwrite mocked dependencies
    @asynccontextmanager
    async def _noop_lifespan(_app):
        yield

    app.router.lifespan_context = _noop_lifespan

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            if httpx.get(f"{url}/health", timeout=1.0).status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    return url, server


async def run_benchmark(args: argparse.Namespace) -> None:
    """Execute the benchmark suite and save the Markdown report."""
    mock_server = None
    target_url = args.url
    api_key = args.api_key
    mode_label = "Live Gateway"

    if args.mock_server:
        target_url, mock_server = _start_local_mock_server()
        api_key = "benchmark-mock-key"
        mode_label = "Local Mocked Upstream Providers (Dry Run)"

    models = [m.strip() for m in args.models.split(",") if m.strip()]
    tasks_plan: List[Tuple[str, str, str]] = []
    for i in range(args.num_requests):
        model = models[i % len(models)]
        category, prompt = BENCHMARK_PROMPTS[i % len(BENCHMARK_PROMPTS)]
        tasks_plan.append((model, category, prompt))

    print(
        f"Running benchmark: {args.num_requests} requests across models {models} "
        f"(concurrency={args.concurrency}) against {target_url}"
    )

    semaphore = asyncio.Semaphore(args.concurrency)
    results: List[Dict[str, Any]] = []

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            coros = [
                send_single_request(client, semaphore, target_url, api_key, model, cat, prompt)
                for model, cat, prompt in tasks_plan
            ]
            completed = 0
            for coro in asyncio.as_completed(coros):
                res = await coro
                results.append(res)
                completed += 1
                if completed % 10 == 0 or completed == len(coros):
                    print(f"Progress: {completed}/{len(coros)} requests completed")
    finally:
        if mock_server is not None:
            mock_server.should_exit = True

    per_model, overall = summarize_results(results)
    markdown = format_markdown_report(
        per_model=per_model,
        overall=overall,
        url=target_url,
        num_requests=args.num_requests,
        concurrency=args.concurrency,
        mode_label=mode_label,
    )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(markdown, encoding="utf-8")
    print(f"\nBenchmark report saved to {output_path}")
    print(
        f"Overall: {overall['success_count']}/{overall['requests']} succeeded "
        f"({overall['success_rate']:.1f}%), avg={overall['avg_latency_ms']:.2f}ms, "
        f"p95={overall['p95_latency_ms']:.2f}ms, cost=${overall['total_cost_usd']:.6f}"
    )


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="Benchmark the LLM Gateway service.")
    parser.add_argument(
        "--url",
        default="http://localhost:8000",
        help="Gateway base URL (default: http://localhost:8000)",
    )
    parser.add_argument(
        "--api-key",
        default=os.getenv("GATEWAY_API_KEY", "dev_gateway_key_12345"),
        help="Gateway X-API-Key header value",
    )
    parser.add_argument(
        "--num-requests",
        type=int,
        default=60,
        help="Number of requests to send (recommended 50-100, default: 60)",
    )
    parser.add_argument(
        "--models",
        default="auto,gemini-1.5-flash,mixtral-8x7b-32768",
        help="Comma-separated list of models to compare",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=5,
        help="Maximum concurrent in-flight requests (default: 5)",
    )
    parser.add_argument(
        "--output",
        default="docs/benchmark.md",
        help="Output Markdown file path (default: docs/benchmark.md)",
    )
    parser.add_argument(
        "--mock-server",
        action="store_true",
        help="Spin up a local gateway with mocked upstream providers for offline dry-run benchmarking",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    asyncio.run(run_benchmark(parse_args()))
