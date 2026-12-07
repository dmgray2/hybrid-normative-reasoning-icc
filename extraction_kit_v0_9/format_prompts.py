#!/usr/bin/env python3
"""
format_prompts.py — build model-ready extraction prompts and record exactly what was built.

What it does
  1. Reads a prompt TEMPLATE file (any version you like) and fills its placeholders:
       <<NARRATIVE>>           the narrative text (or one part of it)
       <<ANONYMOUS_CASE_ID>>   the case id
       <<EXAMPLE>>             the example file's text, or nothing (--example)
       <<PART_NOTE>>           a note saying "part k of N" when the narrative is split, or nothing
  2. Optionally splits the narrative into N parts at sentence boundaries (--parts N).
  3. Wraps each filled prompt in the chat format of each chosen model:
       - by default with the model's own tokenizer (needs the `transformers` package and the model files),
       - or with built-in approximate formats (--builtin), for previewing on a computer without the models.
     The whole prompt always goes in ONE user message (several of these models reject system messages).
  4. Counts tokens and warns when prompt + planned answer exceeds what the model handles reliably.
  5. Writes everything to a run folder, plus manifest.json recording file hashes, so every run can be traced
     to the exact prompt version, narrative, and model format that produced it.

Examples
  Preview one model, built-in format, print the result:
    python3 format_prompts.py --prompt prompts/extraction_prompt_v0_6.txt --narrative BASE_C_draft_v5.txt \
        --models saullm-7b --builtin --show
  All models, narrative in 4 parts, with the example, using the real tokenizers (on the HPC):
    python3 format_prompts.py --prompt prompts/extraction_prompt_v0_9.txt --narrative BASE_C_v6.txt \
        --models all --parts 4 --example prompts/example_v0_9.txt --run-name c_parts4
  Narratives straight from the cases workbook (the cells the tests draw on), three variants:
    python3 format_prompts.py --prompt prompts/extraction_prompt_v0_9.txt \
        --cases-xlsx cases_pilot_variant_ids_revised_v0_5_3.xlsx --variants BASE_C,BASE_N,BASE_D --models all
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
PLACEHOLDERS = ("<<NARRATIVE>>", "<<ANONYMOUS_CASE_ID>>", "<<EXAMPLE>>", "<<PART_NOTE>>")

# Built-in formats: approximations for previewing only. On the HPC, the tokenizer's own template is used instead.
BUILTIN = {
    "mistral_v1": "<s>[INST] {content} [/INST]",
    "mistral_v3": "<s>[INST] {content}[/INST]",
    "chatml": "<|im_start|>user\n{content}<|im_end|>\n<|im_start|>assistant\n",
    "llama3": ("<|begin_of_text|><|start_header_id|>user<|end_header_id|>\n\n{content}<|eot_id|>"
               "<|start_header_id|>assistant<|end_header_id|>\n\n"),
}


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def split_sentences(text):
    """Split at sentence ends (. ? !) followed by whitespace; paragraph breaks are kept inside sentences."""
    return [s for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s]


def split_into_parts(text, n):
    """Divide the narrative into n parts of roughly equal word count, never cutting a sentence."""
    if n <= 1:
        return [text.strip()]
    sents = split_sentences(text)
    if n > len(sents):
        sys.exit(f"--parts {n} is more than the number of sentences ({len(sents)})")
    total = sum(len(s.split()) for s in sents)
    parts, current, words, target = [], [], 0, total / n
    for s in sents:
        current.append(s)
        words += len(s.split())
        if len(parts) < n - 1 and words >= target * (len(parts) + 1):
            parts.append(" ".join(current))
            current = []
    parts.append(" ".join(current))
    return [p for p in parts if p]


def fill_template(template, narrative, case_id, example_text, part_note):
    missing = [p for p in ("<<NARRATIVE>>", "<<ANONYMOUS_CASE_ID>>") if p not in template]
    if missing:
        sys.exit(f"The prompt template is missing required placeholder(s): {', '.join(missing)}")
    text = (template.replace("<<EXAMPLE>>", example_text)
                    .replace("<<PART_NOTE>>", part_note)
                    .replace("<<ANONYMOUS_CASE_ID>>", case_id)
                    .replace("<<NARRATIVE>>", narrative))
    left = [p for p in PLACEHOLDERS if p in text]
    if left:
        sys.exit(f"Unfilled placeholder(s) remain: {left}")
    return text


def load_tokenizer(spec):
    """Load a model's tokenizer; borrow another model's chat template if this one has none."""
    from transformers import AutoTokenizer  # imported here so --builtin works without transformers
    tok = AutoTokenizer.from_pretrained(spec.get("local_path") or spec["hf_id"])
    source = "own tokenizer template"
    if not getattr(tok, "chat_template", None):
        donor = spec.get("template_from_local_path") or spec.get("template_from")
        if not donor:
            sys.exit(f"{spec['hf_id']} has no chat template and models.json names no template_from")
        tok.chat_template = AutoTokenizer.from_pretrained(donor).chat_template
        source = f"template borrowed from {donor}"
    return tok, source


def render(name, spec, user_text, use_builtin, tok_cache):
    """Return (formatted_text, token_count, token_count_is_estimate, template_source)."""
    if spec.get("api"):
        msgs = json.dumps([{"role": "user", "content": user_text}], ensure_ascii=False, indent=2)
        return msgs, round(len(user_text.split()) * 1.35), True, "API messages (no template)"
    if use_builtin:
        text = BUILTIN[spec["builtin_format"]].format(content=user_text)
        return text, round(len(text.split()) * 1.35), True, f"built-in {spec['builtin_format']} (preview only)"
    if name not in tok_cache:
        tok_cache[name] = load_tokenizer(spec)
    tok, source = tok_cache[name]
    text = tok.apply_chat_template([{"role": "user", "content": user_text}], tokenize=False,
                                   add_generation_prompt=True)
    n_tokens = len(tok(text, add_special_tokens=False)["input_ids"])
    return text, n_tokens, False, source


def load_sources(args):
    """Return [(variant_id, anonymous_case_id, narrative)] from a text file or from the cases workbook."""
    if args.narrative:
        return [("narrative", args.case_id, pathlib.Path(args.narrative).read_text(encoding="utf-8").strip())]
    import openpyxl  # only needed for --cases-xlsx
    ws = openpyxl.load_workbook(args.cases_xlsx, read_only=True)[args.sheet]
    rows = list(ws.iter_rows(values_only=True))
    head = list(rows[0])
    for col in ("variant_id", "anonymous_case_id", "model_input_text"):
        if col not in head:
            sys.exit(f"Column {col!r} not found in sheet {args.sheet!r}")
    vi, ci, ti = head.index("variant_id"), head.index("anonymous_case_id"), head.index("model_input_text")
    table = {r[vi]: (str(r[ci]), (r[ti] or "").strip()) for r in rows[1:] if r[vi]}
    wanted = ([v for v, (_, t) in table.items() if t] if args.variants == "filled"
              else [v.strip() for v in args.variants.split(",")])
    out = []
    for v in wanted:
        if v not in table:
            sys.exit(f"variant_id {v!r} is not in the workbook")
        case_id, text = table[v]
        if not text:
            sys.exit(f"variant_id {v!r} has no narrative in model_input_text yet")
        out.append((v, case_id, text))
    if not out:
        sys.exit("No variants with narrative text were found")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prompt", required=True, help="prompt template file (with <<...>> placeholders)")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--narrative", help="narrative text file")
    src.add_argument("--cases-xlsx", help="cases workbook; narratives are read from its model_input_text cells")
    ap.add_argument("--variants", default="filled", help="with --cases-xlsx: comma-separated variant_ids, or 'filled' for every row with text")
    ap.add_argument("--sheet", default="cases_v2", help="with --cases-xlsx: sheet name (default cases_v2)")
    ap.add_argument("--case-id", default="10001", help="with --narrative: anonymous_case_id to insert (default 10001)")
    ap.add_argument("--models", default="all", help="comma-separated names from models.json, or 'all'")
    ap.add_argument("--models-file", default=str(HERE / "models.json"))
    ap.add_argument("--parts", type=int, default=1, help="split the narrative into this many parts (default 1)")
    ap.add_argument("--example", default=None, help="example file to insert at <<EXAMPLE>> (default: none)")
    ap.add_argument("--max-new-tokens", type=int, default=None,
                    help="planned answer length for the budget check (default: 1,800 per part, 6,000 if whole)")
    ap.add_argument("--builtin", action="store_true", help="use built-in approximate formats (no transformers needed)")
    ap.add_argument("--out-dir", default="formatted_prompts")
    ap.add_argument("--run-name", default=None, help="name of the run folder (default: timestamp)")
    ap.add_argument("--show", action="store_true", help="print the first formatted prompt")
    args = ap.parse_args()

    template = pathlib.Path(args.prompt).read_text(encoding="utf-8")
    sources = load_sources(args)  # list of (variant_id, anonymous_case_id, narrative)
    example_text = pathlib.Path(args.example).read_text(encoding="utf-8") if args.example else ""
    registry = {k: v for k, v in json.loads(pathlib.Path(args.models_file).read_text()).items() if not k.startswith("_")}
    names = list(registry) if args.models == "all" else [m.strip() for m in args.models.split(",")]
    unknown = [m for m in names if m not in registry]
    if unknown:
        sys.exit(f"Unknown model name(s): {unknown}. Known: {list(registry)}")

    max_new = args.max_new_tokens or (1800 if args.parts > 1 else 6000)
    run = args.run_name or datetime.datetime.now().strftime("run_%Y%m%d_%H%M%S")
    out = pathlib.Path(args.out_dir) / run
    out.mkdir(parents=True, exist_ok=True)

    manifest = {"run": run, "created": datetime.datetime.now().isoformat(timespec="seconds"),
                "prompt_file": args.prompt, "prompt_sha256": sha256(template),
                "narrative_source": args.cases_xlsx or args.narrative,
                "example_file": args.example, "example_sha256": sha256(example_text) if args.example else None,
                "parts": args.parts, "max_new_tokens_planned": max_new, "variants": [], "items": []}
    tok_cache, shown, warnings = {}, False, []
    for variant, case_id, narrative in sources:
      parts = split_into_parts(narrative, args.parts)
      manifest["variants"].append({"variant_id": variant, "anonymous_case_id": case_id,
                                   "narrative_sha256": sha256(narrative), "words": len(narrative.split()),
                                   "part_word_counts": [len(p.split()) for p in parts]})
      for name in names:
        spec = registry[name]
        (out / variant / name).mkdir(parents=True, exist_ok=True)
        for k, part in enumerate(parts, start=1):
            note = (f"\nNOTE: The narrative below is part {k} of {len(parts)}. Extract only observations stated in this "
                    f"part, and quote only from this part.\n" if len(parts) > 1 else "")
            user_text = fill_template(template, part, case_id, example_text, note)
            text, n_tok, est, source = render(name, spec, user_text, args.builtin, tok_cache)
            fname = out / variant / name / (f"part_{k}_of_{len(parts)}" + (".json" if spec.get("api") else ".txt"))
            fname.write_text(text, encoding="utf-8")
            budget = spec.get("reliable_tokens")
            over = budget is not None and n_tok + max_new > budget
            if over:
                warnings.append(f"{variant} {name} part {k}: ~{n_tok} prompt + {max_new} answer tokens > reliable {budget}")
            manifest["items"].append({"variant_id": variant, "model": name, "part": k, "file": str(fname), "prompt_tokens": n_tok,
                                      "tokens_estimated": est, "template_source": source,
                                      "over_reliable_budget": over, "part_sha256": sha256(part)})
            print(f"{variant:8s} {name:24s} part {k}/{len(parts)}  {'~' if est else ''}{n_tok:>6} tokens  {source}"
                  + ("   <-- OVER BUDGET" if over else ""))
            if args.show and not shown:
                print("\n" + "=" * 80 + f"\n{fname}\n" + "=" * 80 + f"\n{text}\n" + "=" * 80)
                shown = True
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nWrote {len(manifest['items'])} prompt file(s) and manifest.json to {out}")
    for w in warnings:
        print("WARNING:", w)
    if args.builtin:
        print("NOTE: built-in formats are approximate and token counts are estimates. Use the real tokenizers for runs.")


if __name__ == "__main__":
    main()
