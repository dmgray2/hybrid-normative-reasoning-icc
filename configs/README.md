# configs/

API model settings read by `scripts/pipeline_v1_7/run_api_extraction.py` (`--config`). They hold no keys: keys are
read only from environment variables (`OPENAI_API_KEY`, `GEMINI_API_KEY`), for example from a git-ignored `.env`.

| File | Model keys | Settings |
|---|---|---|
| `api_models_gpt54.json` | `gpt54` | `gpt-5.4-2026-03-05`, reasoning effort not set, JSON mode off |
| `api_models_gpt54_medium.json` | `gpt54med` | the same model, reasoning effort medium; nothing else differs |
| `api_models_gpt62.json` | `sol`, `astra` | `gpt-6.2-sol` and `gpt-6.2-astra`, reasoning effort medium, JSON mode on |

All have `max_output_tokens` 25,000 and no temperature or seed set.

**Gemini.** The Gemini runs were made by a co-author with configs not yet in this repository (model key `gemini`,
thinking level medium, `maxOutputTokens` 25,000 for extraction). `scripts/run_api_calls.sh` expects them as
`api_models_gemini.json`, `api_models_gemini38med.json`, `api_models_gemini4neonmed.json`,
`api_models_gemini4argonmed.json` and `api_models_gemini4hydrogenmed.json`, and skips those models until the
files exist.

## AI assistance

This README was drafted with the use of AI (Claude, Anthropic) and checked by hand.
