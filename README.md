# ShelfBench

**A verifiable benchmark for retail shelf auditing with vision-language models.**
Innodata AI Hackathon - Track 2: Visual Problem & Model Evaluation.

Store staff and field auditors in Indian modern trade and kirana chains spend hours checking shelves
by hand: what is out of stock, what sits on the wrong shelf, which price tag is stale, how much shelf
a brand really gets. Vision-language models (VLMs) promise to do this from a phone photo, but real
shelf photos come without trustworthy answer keys, so nobody can say *where* the models fail.

ShelfBench is a pipeline that **generates realistic shelf photos together with answer keys that are
correct by construction**, produces six different audit tasks per photo, proves the answer keys are
right with an independent pixel audit, and scores any VLM on them.

![Hard scene example](docs/example_hard.jpg)

## Headline result

On 90 tasks, a zero-shot vision-language model (Gemini 3.5 Flash-Lite) and a classical computer-vision baseline
score similarly overall (70 vs 75), but they **fail in opposite places**. Gemini reads price tags (84 vs 29) and
locates products (90 vs 67) far better. CV counts units far better (93 vs 67), and Gemini over-counts and often
misses out-of-stock items. Details: [`docs/TECHNICAL.md`](docs/TECHNICAL.md#8-findings) and
[`sample_output/report/findings.md`](sample_output/report/findings.md).

## What the pipeline does

```
 scene model         renderer                tasks (x6)            validation              evaluation
 planogram +   -->   photo + pixel mask -->  prompt + answer  -->  pixel audit,      -->   VLM adapters,
 stock state         + realistic noise       key per family        oracle/nop, mutation    CV baseline, report
```

| Task family | What the model must do | Skill tested |
|---|---|---|
| `facing_count` | Count units of one exact product (incl. stray units, not other pack sizes) | Recognition + counting |
| `out_of_stock` | Given the planogram list, name products with zero units visible | Absence detection |
| `planogram_compliance` | Given the row-by-row planogram, find units on the wrong row | Spatial compliance |
| `price_check` | Read shelf-edge tags, compare with a price list, report wrong tags + printed price | Small-text OCR + comparison |
| `share_of_shelf` | Percentage of all units that belong to one brand | Whole-image aggregation |
| `locate` | Row and slot position of a product's leftmost unit | Grid localisation |

Three difficulty levels change the *photo conditions*, not the question: more slots per row,
same-colour look-alike pack sizes, perspective, rotation, glare, blur, JPEG compression and
hanging shelf-talker cards that partly cover products.

## Quick start (about 2 minutes, no API key needed)

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m shelfbench demo                                # generate -> validate -> CV baseline -> report
```

Or with Docker:

```bash
docker build -t shelfbench .
docker run --rm -v "$PWD/output:/app/output" shelfbench demo
```

Outputs land in `output/`:

```
output/
  images/*.jpg            the shelf photos (30 scenes by default)
  masks/*.png             16-bit pixel masks: which product instance is where
  scenes/*.json           full scene state: planogram, actual stock, tags, render metadata
  tasks.jsonl             180 tasks: prompt, answer key, answer schema, metadata
  manifest.json           seed, config, SHA-256 of every image (reproducibility)
  validation/             validation_report.md + .json
  predictions/*.jsonl     one file per model: raw reply, parsed answer, score, latency
  report/                 findings.md, results.csv, charts
```

## Evaluate real vision-language models

Set the key for each provider you have, then run (the run resumes if interrupted):

```bash
export GEMINI_API_KEY=...        # Google AI Studio / Vertex key
python -m shelfbench eval --model gemini:gemini-2.5-flash --per-cell 5 --workers 2

export OPENAI_API_KEY=...
python -m shelfbench eval --model openai:gpt-4o-mini --per-cell 5

export ANTHROPIC_API_KEY=...
python -m shelfbench eval --model anthropic:claude-haiku-5-5 --per-cell 5

python -m shelfbench report      # rebuilds output/report/ with every model side by side
```

`--per-cell 5` runs 5 tasks per (task type x difficulty) cell = 90 tasks per model, roughly
200k input tokens. Drop it to run all 180. Any OpenAI-compatible endpoint (OpenRouter, Groq,
vLLM, Ollama) works via `OPENAI_BASE_URL`. Check your provider console for the exact model names.
`scripts/run_models.sh` runs every provider whose key is set.

## Commands

| Command | What it does |
|---|---|
| `python -m shelfbench generate --scenes 10 --seed 7` | 10 scenes per difficulty level, 6 tasks each |
| `python -m shelfbench validate` | determinism, pixel audit, oracle/nop, mutation testing, fault injection |
| `python -m shelfbench eval --model <spec>` | `cv_baseline`, `oracle`, `nop`, `gemini:<m>`, `openai:<m>`, `anthropic:<m>` |
| `python -m shelfbench report` | findings.md, charts and CSV from all predictions |
| `python -m shelfbench show e000-price_check` | print one task's prompt and answer key |
| `python -m pytest -q` | 10 fast tests (about 10 s) |

Add `--data <folder>` before the command to work on another dataset folder.

## Submission map

| Deliverable | Where |
|---|---|
| Runnable source code | `shelfbench/`, `Dockerfile`, this README |
| Sample outputs | `sample_output/` (images, masks, scenes, tasks, predictions, report) |
| Validation evidence | `sample_output/validation/validation_report.md`, `tests/`, `docs/TECHNICAL.md` section 6 |
| Technical explanation | `docs/TECHNICAL.md` |
| Walkthrough demo | `docs/DEMO_SCRIPT.md` (script for the video) |

## Repository layout

```
shelfbench/
  catalog.py        18 invented SKUs (6 brands), incl. 3 look-alike pack-size pairs
  scene.py          planogram + actual stock state (out of stock, low stock, misplaced, price errors)
  render.py         photo + pixel mask rendering, occluders, glare, perspective, blur, JPEG
  tasks.py          six task families -> prompts + answer keys
  scoring.py        per-family scorers and a tolerant JSON parser
  audit.py          independent pixel audit of every answer key
  validate.py       the validation suite (incl. fault injection)
  evaluate.py       resumable, parallel model runner
  report.py         findings, charts, failure gallery
  models/           oracle, nop, cv_baseline (OpenCV + Tesseract), vlm.py (Gemini / OpenAI / Anthropic)
fonts/              bundled DejaVu fonts so renders are identical everywhere
tests/              pytest suite
docs/               TECHNICAL.md, DEMO_SCRIPT.md
```

All brands and products are invented. No real brand marks or photos are used.
