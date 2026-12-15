# LLM Gateway Benchmark Results

- **Generated:** 2026-12-15 16:51:46 UTC
- **Target URL:** `http://127.0.0.1:52304`
- **Mode:** Local Mocked Upstream Providers (Dry Run)
- **Total Requests:** 60
- **Concurrency:** 5

## Per-Model Comparison

| Requested Model | Requests | Success Rate | Avg Latency (ms) | P95 Latency (ms) | Total Tokens | Est. Cost (USD) | Fallbacks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `auto` | 20 | 100.0% | 30.53 | 46.40 | 2120 | $0.000200 | 0 |
| `gemini-1.5-flash` | 20 | 100.0% | 30.67 | 45.10 | 2120 | $0.000000 | 0 |
| `mixtral-8x7b-32768` | 20 | 100.0% | 40.38 | 53.65 | 2120 | $0.000308 | 0 |

## Overall Summary

- **Successful Requests:** 60 / 60 (100.0%)
- **Overall Average Latency:** 33.86 ms
- **Overall P95 Latency:** 47.47 ms
- **Total Tokens Processed:** 6360
- **Total Estimated Cost:** $0.000508

## How to Reproduce

```bash
# Run against a live gateway with real GEMINI_API_KEY and GROQ_API_KEY in .env:
python scripts/benchmark.py --url http://localhost:8000 --api-key YOUR_GATEWAY_KEY --num-requests 60

# Run an offline local dry-run using mocked upstream providers:
python scripts/benchmark.py --mock-server --num-requests 60
```
