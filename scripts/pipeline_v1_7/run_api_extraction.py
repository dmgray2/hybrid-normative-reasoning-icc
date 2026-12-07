#!/usr/bin/env python3
"""
run_api_extraction.py  (v1.1, 2026-11-16)

Send prompts built by format_prompts.py (extraction kit v0.8) to frontier models through their
APIs (OpenAI, Anthropic, Google Gemini) and save every raw answer with full metadata.

The runner does not know or care what the prompt says. It reads the run folder that
format_prompts.py wrote (manifest.json + one messages file per variant and part), so a new prompt
version means rerunning format_prompts.py, not changing this script.

API keys
  Read ONLY from environment variables: OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY.
  They are never written to any file or printed. Put them in a local .env file that git ignores
  and load it in your shell (for example: set -a; source .env; set +a).

Model versions
  api_models.json names each model. Its "model" field must be the exact version string from the
  provider's documentation (for example a dated snapshot). It is left null on purpose: the script
  refuses to run a model whose version is not set, so a run can never silently use "whatever the
  latest model is today". The version the provider reports back is also saved.

Output and reasoning settings (v1.1; all off unless set in api_models.json)
  json_mode         true = ask the API for syntactically valid JSON (OpenAI: response_format
                    json_object; Gemini: responseMimeType application/json). This is NOT schema
                    enforcement: the extraction schema has open attribute objects, which the providers'
                    strict schema modes cannot represent (Claude would be forced to return {} for them).
                    Anthropic has no JSON-only mode without a schema, so json_mode is ignored for Claude
                    (a warning is printed); the prompt and validate_extractions.py do that job.
  reasoning_effort  OpenAI reasoning models, e.g. "low" (sent as reasoning_effort).
  thinking          Anthropic, e.g. {"type": "enabled", "budget_tokens": 8000} (check the current form for
                    your model in Anthropic's documentation). Thinking comes back in
                    separate blocks, which the runner does not save as the answer. Anthropic may reject
                    a temperature with thinking on; set temperature to null then.
  thinking_config   Gemini, e.g. {"thinkingLevel": "low"} (sent as generationConfig.thinkingConfig).
                    Thought parts are never saved as the answer.
  Reasoning tokens count against max_output_tokens for all three providers; a reply cut off during
  reasoning comes back empty and is flagged truncated. OpenAI recommends reserving at least 25,000.
  extra_body is merged into the request last (nested objects are merged, not replaced).

Usage
  1. Build the prompts (any API entry in models.json works; the text is identical):
       python3 format_prompts.py --prompt prompts/extraction_prompt_v0_8.txt \
           --cases-xlsx cases_pilot_variant_ids_revised_v0_5_4.xlsx --variants filled \
           --models gpt-api --run-name v0_8_all
  2. Check what would be sent, without calling anything:
       python3 -I run_api_extraction.py --formatted-run formatted_prompts/v0_8_all \
           --config api_models.json --models gpt,claude,gemini --out-dir runs_api/v0_8_all --dry-run
  3. Run (resumable: files that already exist are skipped, never overwritten):
       python3 -I run_api_extraction.py ... --replicates 3

Outputs, per call, in <out-dir>/<variant>/<model>/
  part_K_of_N.rep_R.txt            the model's text answer, exactly as returned
  part_K_of_N.rep_R.response.json  the full API response body
  part_K_of_N.rep_R.metadata.json  provider, requested and reported model, settings, prompt file and
                                   SHA-256, variant, part, replicate, times, finish reason, truncation,
                                   token usage, HTTP status
  part_K_of_N.rep_R.failed_<time>.*  a failed call (error body and metadata); a rerun tries it again.
                                   A truncated answer is NOT a failure: it is saved, and flagged
                                   truncated in the metadata and the log.
  run_log.csv                      one line per call (appended)
"""
import argparse
import csv
import datetime
import hashlib
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

VERSION = "1.1"
KEY_VARS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}
DEFAULT_ENDPOINTS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "anthropic": "https://api.anthropic.com/v1/messages",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
}
RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- provider request/response shapes
def deep_merge(base, extra):
    """Merge extra into base; nested dicts are merged key by key instead of replaced."""
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            deep_merge(base[k], v)
        else:
            base[k] = v
    return base


def build_request(provider, cfg, prompt_text, key):
    """Return (url, headers, body) for one single-user-message request."""
    endpoint = cfg.get("endpoint") or DEFAULT_ENDPOINTS[provider]
    max_out, temp = cfg.get("max_output_tokens"), cfg.get("temperature")
    if provider == "openai":
        body = {"model": cfg["model"], "messages": [{"role": "user", "content": prompt_text}]}
        if max_out:
            body["max_completion_tokens"] = max_out
        if temp is not None:
            body["temperature"] = temp
        if cfg.get("seed") is not None:
            body["seed"] = cfg["seed"]
        if cfg.get("json_mode"):
            body["response_format"] = {"type": "json_object"}
        if cfg.get("reasoning_effort"):
            body["reasoning_effort"] = cfg["reasoning_effort"]
        headers = {"Authorization": f"Bearer {key}"}
        url = endpoint
    elif provider == "anthropic":
        body = {"model": cfg["model"], "max_tokens": max_out or 16000,
                "messages": [{"role": "user", "content": prompt_text}]}
        if temp is not None:
            body["temperature"] = temp
        if cfg.get("thinking"):
            body["thinking"] = cfg["thinking"]
        headers = {"x-api-key": key, "anthropic-version": cfg.get("anthropic_version", "2023-06-01")}
        url = endpoint
    elif provider == "gemini":
        gen = {}
        if max_out:
            gen["maxOutputTokens"] = max_out
        if temp is not None:
            gen["temperature"] = temp
        if cfg.get("json_mode"):
            gen["responseMimeType"] = "application/json"
        if cfg.get("thinking_config"):
            gen["thinkingConfig"] = cfg["thinking_config"]
        body = {"contents": [{"role": "user", "parts": [{"text": prompt_text}]}]}
        if gen:
            body["generationConfig"] = gen
        headers = {"x-goog-api-key": key}
        url = endpoint.format(model=cfg["model"])
    else:
        sys.exit(f"Unknown provider {provider!r}")
    deep_merge(body, cfg.get("extra_body") or {})  # provider-specific options, recorded in metadata
    headers["Content-Type"] = "application/json"
    return url, headers, body


def parse_response(provider, data):
    """Return dict(text, finish_reason, truncated, reported_model, usage)."""
    if provider == "openai":
        choice = (data.get("choices") or [{}])[0]
        text = (choice.get("message") or {}).get("content") or ""
        finish = choice.get("finish_reason")
        return {"text": text, "finish_reason": finish, "truncated": finish == "length",
                "reported_model": data.get("model"), "usage": data.get("usage"),
                "system_fingerprint": data.get("system_fingerprint")}
    if provider == "anthropic":
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        finish = data.get("stop_reason")
        return {"text": text, "finish_reason": finish, "truncated": finish == "max_tokens",
                "reported_model": data.get("model"), "usage": data.get("usage")}
    if provider == "gemini":
        cand = (data.get("candidates") or [{}])[0]
        parts = (cand.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        finish = cand.get("finishReason")
        return {"text": text, "finish_reason": finish, "truncated": finish == "MAX_TOKENS",
                "reported_model": data.get("modelVersion"), "usage": data.get("usageMetadata")}
    raise ValueError(provider)


def post(url, headers, body, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def call_with_retries(url, headers, body, timeout, max_tries):
    delay, last = 5, None
    for attempt in range(1, max_tries + 1):
        try:
            status, text = post(url, headers, body, timeout)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            status, text = None, f"{type(e).__name__}: {e}"
        last = (status, text, attempt)
        if status == 200 or (status is not None and status not in RETRY_STATUS):
            return last
        if attempt < max_tries:
            time.sleep(delay)
            delay = min(delay * 2, 120)
    return last


# ---------------------------------------------------------------- run folder
def load_items(run_dir, source_model):
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.exists():
        sys.exit(f"{manifest_path} not found; point --formatted-run at a format_prompts.py run folder")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = [i for i in manifest["items"] if str(i["file"]).endswith(".json")]
    models = sorted({i["model"] for i in items})
    if not items:
        sys.exit("The run folder has no API message files; build it with an API entry such as --models gpt-api")
    if source_model is None:
        source_model = models[0]
    if source_model not in models:
        sys.exit(f"--source-model {source_model!r} not in this run (has {models})")
    chosen = []
    for i in items:
        if i["model"] != source_model:
            continue
        # The manifest stores paths relative to where format_prompts.py was run; fall back to the run folder.
        p = pathlib.Path(i["file"])
        if not p.exists():
            p = run_dir / i["variant_id"] / source_model / pathlib.Path(i["file"]).name
        if not p.exists():
            sys.exit(f"Message file for {i['variant_id']} part {i['part']} not found: {i['file']}")
        messages = json.loads(p.read_text(encoding="utf-8"))
        if len(messages) != 1 or messages[0].get("role") != "user":
            sys.exit(f"{p}: expected exactly one user message")
        chosen.append({**i, "messages_file": str(p), "prompt_text": messages[0]["content"]})
    n_parts = {}
    for i in chosen:
        n_parts[i["variant_id"]] = max(n_parts.get(i["variant_id"], 0), i["part"])
    for i in chosen:
        i["n_parts"] = n_parts[i["variant_id"]]
    return manifest, chosen


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--formatted-run", required=True, help="folder written by format_prompts.py")
    ap.add_argument("--source-model", default=None, help="which API entry of that run to read (default: first)")
    ap.add_argument("--config", required=True, help="api_models.json")
    ap.add_argument("--models", required=True, help="comma-separated names from the config")
    ap.add_argument("--variants", default="all", help="comma-separated variant IDs, or 'all'")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--replicates", type=int, default=1)
    ap.add_argument("--limit", type=int, default=None, help="stop after this many new calls (for a trial)")
    ap.add_argument("--timeout", type=int, default=600, help="seconds per HTTP request")
    ap.add_argument("--max-tries", type=int, default=5)
    ap.add_argument("--pause", type=float, default=1.0, help="seconds to wait between calls")
    ap.add_argument("--dry-run", action="store_true", help="list the calls and write request previews; send nothing")
    args = ap.parse_args()

    run_dir = pathlib.Path(args.formatted_run)
    manifest, items = load_items(run_dir, args.source_model)
    if args.variants != "all":
        wanted = {v.strip() for v in args.variants.split(",")}
        missing = wanted - {i["variant_id"] for i in items}
        if missing:
            sys.exit(f"Variant(s) not in the run: {sorted(missing)}")
        items = [i for i in items if i["variant_id"] in wanted]
    config = {k: v for k, v in json.loads(pathlib.Path(args.config).read_text(encoding="utf-8")).items()
              if not k.startswith("_")}
    names = [m.strip() for m in args.models.split(",")]
    for m in names:
        if m not in config:
            sys.exit(f"Model {m!r} not in {args.config} (has {list(config)})")
        cfg = config[m]
        if cfg.get("provider") not in KEY_VARS:
            sys.exit(f"{m}: provider must be one of {list(KEY_VARS)}")
        if cfg.get("json_mode") and cfg.get("provider") == "anthropic":
            print(f"WARNING: {m}: json_mode is ignored for Anthropic (no JSON-only mode without a schema).")
        if not cfg.get("model") and not args.dry_run:
            sys.exit(f"{m}: set the exact model version in {args.config} before running")
        if not args.dry_run and not os.environ.get(KEY_VARS[cfg["provider"]]):
            sys.exit(f"{m}: environment variable {KEY_VARS[cfg['provider']]} is not set")

    out_root = pathlib.Path(args.out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    log_path = out_root / "run_log.csv"
    log_fields = ["time", "variant_id", "model", "part", "replicate", "status", "http_status", "finish_reason",
                  "truncated", "elapsed_s", "output_file"]
    new_log = not log_path.exists()
    calls, done = 0, 0
    for item in items:
        for m in names:
            cfg = config[m]
            for rep in range(1, args.replicates + 1):
                folder = out_root / item["variant_id"] / m
                stem = f"part_{item['part']}_of_{item['n_parts']}.rep_{rep}"
                out_txt, out_meta = folder / f"{stem}.txt", folder / f"{stem}.metadata.json"
                if out_meta.exists():
                    done += 1
                    continue
                if args.limit is not None and calls >= args.limit:
                    continue
                key = os.environ.get(KEY_VARS[cfg["provider"]], "")
                url, headers, body = build_request(cfg["provider"], {**cfg, "model": cfg.get("model") or "MODEL_NOT_SET"},
                                                   item["prompt_text"], key)
                meta = {"runner": f"run_api_extraction.py v{VERSION}", "model_name": m, "provider": cfg["provider"],
                        "requested_model": cfg.get("model"), "url": url,
                        "settings": {k: v for k, v in body.items() if k not in ("messages", "contents")},
                        "variant_id": item["variant_id"], "anonymous_case_id": next(
                            (v["anonymous_case_id"] for v in manifest["variants"] if v["variant_id"] == item["variant_id"]), None),
                        "part": item["part"], "n_parts": item["n_parts"], "replicate": rep,
                        "formatted_run": str(run_dir), "messages_file": item["messages_file"],
                        "prompt_template_file": manifest.get("prompt_file"),
                        "prompt_template_sha256": manifest.get("prompt_sha256"),
                        "prompt_text_sha256": sha256_text(item["prompt_text"]),
                        "narrative_part_sha256": item.get("part_sha256")}
                if args.dry_run:
                    print(f"DRY RUN  {item['variant_id']:10s} {m:8s} part {item['part']}/{item['n_parts']} rep {rep} "
                          f"-> {url}  ({len(item['prompt_text'])} chars)")
                    calls += 1
                    continue
                folder.mkdir(parents=True, exist_ok=True)
                meta["started"] = now()
                t0 = time.time()
                status, raw, attempts = call_with_retries(url, headers, body, args.timeout, args.max_tries)
                meta.update({"finished": now(), "elapsed_s": round(time.time() - t0, 2), "http_status": status,
                             "attempts": attempts})
                result = {"text": "", "finish_reason": None, "truncated": None, "reported_model": None, "usage": None}
                if status == 200:
                    try:
                        data = json.loads(raw)
                        result = parse_response(cfg["provider"], data)
                        meta["error"] = None
                    except (ValueError, KeyError, TypeError) as e:
                        meta["error"] = f"could not parse response: {e}"
                else:
                    meta["error"] = (raw or "")[:2000]
                meta.update({k: v for k, v in result.items() if k != "text"})
                if status == 200 and meta["error"] is None:
                    (folder / f"{stem}.response.json").write_text(raw or "", encoding="utf-8")
                    out_txt.write_text(result["text"], encoding="utf-8")
                    meta["output_file"] = str(out_txt)
                    meta["output_sha256"] = sha256_text(result["text"])
                    out_meta.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
                else:
                    # A failed call is kept for the record under its own name, so a rerun tries again.
                    meta["output_file"] = None
                    tag = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                    (folder / f"{stem}.failed_{tag}.response.txt").write_text(raw or "", encoding="utf-8")
                    (folder / f"{stem}.failed_{tag}.metadata.json").write_text(
                        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
                with open(log_path, "a", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=log_fields)
                    if new_log:
                        w.writeheader()
                        new_log = False
                    w.writerow({"time": meta["finished"], "variant_id": item["variant_id"], "model": m,
                                "part": item["part"], "replicate": rep,
                                "status": "ok" if meta["output_file"] else "failed", "http_status": status,
                                "finish_reason": meta.get("finish_reason"), "truncated": meta.get("truncated"),
                                "elapsed_s": meta["elapsed_s"], "output_file": meta["output_file"] or ""})
                flag = "TRUNCATED" if meta.get("truncated") else ("ok" if meta["output_file"] else "FAILED")
                print(f"{item['variant_id']:10s} {m:8s} part {item['part']}/{item['n_parts']} rep {rep}: {flag} "
                      f"(HTTP {status}, {meta['elapsed_s']} s)")
                calls += 1
                time.sleep(args.pause)
    print(f"{calls} call(s) {'listed' if args.dry_run else 'made'}; {done} already done and skipped.")
    if args.limit is not None and calls >= args.limit:
        print("Stopped at --limit; run the same command again to continue.")


if __name__ == "__main__":
    main()
