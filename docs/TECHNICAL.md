# ShelfBench - Technical Explanation

Innodata AI Hackathon, Track 2: Visual Problem & Model Evaluation. Author: Vishaga Selvamani.

## 1. Problem and practical impact

**Image family:** photos of retail shelf units (grocery / FMCG aisles).

**Visual problem:** a *shelf audit*. Brands and retailers pay field teams to check shelves against a
planogram (the agreed layout): which products are out of stock, which units sit on the wrong shelf,
whether price tags match the price list, and what share of shelf a brand gets. Out-of-stocks alone
are widely cited as costing retailers several percent of sales, and stale price tags create billing
disputes and compliance risk. A model that could audit from one phone photo would save hours per
store visit.

**Why a generator, not a photo set:** real shelf photos have no reliable answer keys. Labelling a
crowded shelf by hand is slow and itself error-prone (people miscount facings and misread small tags),
so a score on hand-labelled photos mixes model error with label error. ShelfBench instead *constructs*
each shelf from a symbolic state, so every answer is known exactly, and then proves the photo shows
that state (section 6).

## 2. Architecture

```
          seed
            |
   +--------v---------+     +------------------+     +-----------------+
   | scene.py         |     | render.py        |     | tasks.py        |
   | planogram        +---->+ photo (JPEG)     +---->+ 6 task families |
   | actual stock     |     | pixel mask (PNG) |     | prompt + key    |
   | tags & prices    |     | render metadata  |     +--------+--------+
   +------------------+     +------------------+              |
                                                              v
   +------------------+     +------------------+     +-----------------+
   | report.py        |<----+ evaluate.py      |<----+ validate.py     |
   | findings, charts |     | VLM adapters,    |     | audit, oracle,  |
   | failure gallery  |     | CV baseline      |     | nop, mutation   |
   +------------------+     +------------------+     +-----------------+
```

One command (`python -m shelfbench demo`) runs generate -> validate -> evaluate (offline baseline)
-> report. Everything is seeded: the same seed gives byte-identical images and task files, and the
validation suite checks this on every run.

## 3. Scene model (`scene.py`, `catalog.py`)

* **Catalogue:** 18 invented SKUs across 6 brands and 6 categories (juice, biscuits, soap, tea,
  detergent, noodles), each with a pack shape (box, bottle, can, pouch), body and accent colours,
  height and MRP. Three SKUs are **look-alikes**: same brand, same colours, different pack size
  (Nila Mango 1L / 500ml, Kavi Glucose 200g / 400g, Surya Lemon 1kg / 500g).
* **Planogram:** rows are filled with contiguous blocks of facings (at least 2 per SKU), grouped by
  category like a real aisle. Each SKU has exactly one home block, so "where it belongs" is unambiguous.
* **Actual state:** derived from the planogram by applying realistic faults:
  * *out of stock*: every facing of a SKU removed (its price tag stays, as in real stores);
  * *low stock*: some facings removed, at least one left (a distractor for out-of-stock);
  * *misplaced*: a unit of a SKU placed on a different row, in a gap or replacing another unit;
  * *price errors*: a tag shows a price 10-25% off the list price.
  Every scene has at least one of each fault, so no task has an empty answer key.

## 4. Rendering and difficulty (`render.py`)

The renderer draws the unit, products (with shape, label panel, brand, variant and size text),
shelf boards and shelf-edge tags, and **at the same time** a 16-bit mask in which every product unit
has its own pixel value (`(sku_index+1)*1000 + k`) and each shelf board has `900 + row`. Every later
image operation is applied to the mask too, so the mask stays pixel-aligned with the final photo.

| Knob | easy | medium | hard |
|---|---|---|---|
| Rows x slots | 3 x 7 | 4 x 9 | 4 x 11 |
| Look-alike pack sizes on shelf | no | no | yes (1-2 pairs) |
| Shelf-talker cards (occluders) | 0 | 1 | 2 |
| Glare spots | 0 | 1 | 1-2 |
| Perspective / rotation | none | 3.5% / 1.5 deg | 7% / 3 deg |
| Gaussian blur sigma | 0 | 0.7 | 1.2 |
| Sensor noise sigma | 2 | 4 | 7 |
| JPEG quality | 92 | 75 | 55 |
| Lighting gradient | none | 25% | 40% |

**Fairness constraints (enforced while rendering, re-checked in validation):**
no product unit may be more than 35% hidden by an occluder, and glare over any price tag stays below
30% opacity. Without these, some answers would be unknowable from the photo, and a model would be
penalised for the dataset's fault rather than its own.

## 5. Task families and scoring (`tasks.py`, `scoring.py`)

Every photo yields six tasks. Each family tests a different skill, so variation comes from *what the
model has to do*, not from rewording. Every prompt states the grid conventions (row 1 = top,
slot 1 = leftmost, gaps count as slots) and the exact JSON format to return.

| Family | Answer | Score |
|---|---|---|
| `facing_count` | `{"count": n}` | 1 if exact, else 0 (absolute error also logged) |
| `out_of_stock` | list of product names | F1 between predicted and true set |
| `planogram_compliance` | list of `{product, row}` | F1 over (product, row) pairs |
| `price_check` | list of `{product, tag_price}` | F1 over (product, printed price) pairs |
| `share_of_shelf` | `{"percent": p}` | 1 within 2 points, linear to 0 at 10 points |
| `locate` | `{"row": r, "slot": s}` | 0.5 for the row + 0.5 for the slot (slot only counts if the row is right) |

Target selection is deliberate: in hard scenes the counting target is a look-alike SKU whenever one
is present; elsewhere it is biased towards SKUs affected by a fault (low stock, misplaced units).
`locate` targets are SKUs untouched by any fault, so the answer has a single correct reading.

The parser accepts plain JSON, JSON in a code fence, or JSON inside chatty text; product names are
matched case-insensitively but must include the pack size (so "Nila Mango" does not count as
"Nila Mango 1L"). Replies with no parsable JSON score 0 and are logged as format failures.

## 6. Validity and validation evidence (`audit.py`, `validate.py`, `tests/`)

`python -m shelfbench validate` runs six automatic checks and writes
`validation/validation_report.md`. Results on the submitted sample (30 scenes, 180 tasks):

| Check | What it proves | Result |
|---|---|---|
| Determinism | Same seed gives byte-identical images (SHA-256) and task file | 30/30 images, task file identical |
| Pixel audit (8 checks per scene) | Each answer key is re-derived **from the mask alone**, ignoring the symbolic state, and must match | 240/240 |
| Oracle | The answer key scores 1.0 on every task | 180/180 |
| Nop | An empty answer scores 0.0 on every task | 180/180 |
| Answer mutation | 420 realistic wrong answers (off-by-one counts, a missing or extra item, wrong row, wrong slot, list price instead of tag price, share off by 5 or 15 points) all lose points | 420/420 killed |
| Fault injection | 7 deliberately broken versions of the pipeline are each caught | 7/7 caught |

Determinism is byte-exact within the pinned environment (`requirements.lock.txt`, used by the Dockerfile).
With different OpenCV/Pillow versions the *answer keys and task file stay identical*, but perspective-warped
images can differ by a few pixel values; each dataset's `manifest.json` records the SHA-256 of its own images.

**Pixel audit in detail.** For every scene the audit reads the mask, finds each product unit by its
pixel value, maps its centroid back through the inverse perspective transform to a row and slot,
and recomputes: per-SKU facing counts, the out-of-stock set, the stray units versus the planogram,
brand share, and the leftmost slot of the locate target. It also checks the occlusion bound (every
unit at least 65% visible, and no unit much smaller than its siblings) and that every listed price
error really differs from the catalogue while none is missing.

**Fault injection (mutation testing of the pipeline).** Each fault is switched on, data is
regenerated, and the checks are re-run:

| Injected fault | Caught by |
|---|---|
| Renderer silently skips one product unit | pixel layout check, count / compliance / share / locate keys |
| facing_count answer key off by one | count key audit |
| Misplaced unit put back on its own home row | compliance and out-of-stock audits |
| Price error recorded in the key but not printed on the tag | price audit |
| Occlusion limit disabled | occlusion bound |
| Scorer returns 1.0 for anything | nop check, answer mutation |
| price_check scorer ignores the printed price | answer mutation |

**Tests.** `python -m pytest -q` runs 10 fast tests covering the same properties on a small dataset.

**Manual fixes.** None of the submitted data was edited by hand. Issues found while building, and fixed in code:
glare made some tags unreadable, so a tag-glare limit was added; shelf-talker cards at first never
overlapped products, so their hanging height was randomised; the baseline's board detector picked up
price tags, so it now reads the board's top lip.

## 7. Evaluation harness (`evaluate.py`, `models/`)

* **VLM adapters** (`models/vlm.py`, standard library only): Gemini (`generateContent`), OpenAI Chat
  Completions (plus any OpenAI-compatible server via `OPENAI_BASE_URL`) and Anthropic Messages. Temperature 0
  (dropped automatically for models that reject it), exponential back-off on 429/5xx, token usage logged.
  Each request sends one JPEG and one prompt; no few-shot examples, so results show out-of-the-box ability.
* **Resumable runs:** every prediction is appended to `predictions/<model>.jsonl` as it finishes;
  re-running skips finished tasks and retries API failures.
* **Cost control:** `--per-cell k` samples k tasks from every (task family x difficulty) cell with a
  fixed seed, so every model gets the same stratified subset.
* **Fair comparison:** the report only compares models on tasks that every model answered.
* **Validation agents:** `oracle` and `nop` run through the same harness as real models.

**Classical CV baseline** (`models/cv_baseline.py`): deskew with a Hough transform, find shelf
boards from a low-saturation row profile, segment products by Lab-colour distance to the catalogue
swatches, merge label-split parts into units, keep only units standing on a board (this rejects most
shelf-talker cards), separate look-alike pack sizes by relative height, map units to row/slot, and
read tags with Tesseract OCR. It uses only the prompt, the photo and catalogue swatch colours. That is
realistic, because retailers have pack-shot colours for every SKU. It gives an offline reference point
and shows which tasks plain CV already solves.

## 8. Findings

Generated by `python -m shelfbench report` into `sample_output/report/findings.md`, with charts and a
failure gallery. Two models were run on the same stratified subset of **90 tasks**: 5 per
(task family x difficulty) cell, 15 per task family.

* **gemini-3.5-flash-lite**: Google's Gemini vision-language model, temperature 0, zero-shot, one photo
  plus prompt per task. A larger model, gemini-3.8-flash, was also attempted but was blocked by
  API capacity errors (HTTP 503) on 1-2 Dec 2026. The harness resumes it automatically when re-run.
* **cv_baseline**: the classical computer-vision pipeline from section 7 (no machine learning).

| Task family | Skill | CV baseline | Gemini 3.5 Flash-Lite |
|---|---|---|---|
| facing_count | Recognition + counting | **93** | 67 |
| out_of_stock | Absence detection | **95** | 64 |
| planogram_compliance | Spatial compliance | **74** | 56 |
| price_check | Small-text OCR + comparison | 29 | **84** |
| share_of_shelf | Whole-image aggregation | **91** | 62 |
| locate | Grid localisation | 67 | **90** |
| **overall** | | **75** | 70 |

| Difficulty | CV baseline | Gemini 3.5 Flash-Lite |
|---|---|---|
| easy | 93 | 86 |
| medium | 75 | 67 |
| hard | 56 | 58 |

### What the results show

1. **The two approaches have opposite strengths.** Gemini reads shelf-edge price tags far better
   (84 vs 29) and places products on the grid better (90 vs 67). Classical CV, which is given each
   product's colour, wins every task that needs an exact count of units: counting, out-of-stock,
   share of shelf and compliance. The overall scores (75 vs 70) hide this split, and the per-task
   breakdown is what makes the benchmark useful.
2. **The VLM over-counts.** Every wrong facing count from Gemini was too high (5 of 5; mean absolute
   error 0.47 units versus 0.07 for CV). It tends to include neighbouring units, or the
   other pack size of the same brand, in the count.
3. **The VLM misses absence.** In its failures on out-of-stock and planogram compliance, Gemini
   often returned an **empty list**, reporting that nothing was missing or misplaced when two items were. For an audit
   this is the costly error, because a missed out-of-stock is lost sales.
4. **Aggregation compounds the counting error.** Share of shelf needs every unit counted, so
   Gemini's small per-product errors add up (62 vs 91).
5. **The VLM degrades more gracefully.** From easy to hard, CV loses 37 points and Gemini loses 28, and
   Gemini is slightly ahead on hard scenes (58 vs 56). Perspective, glare and occlusion break CV's
   geometric assumptions, while the VLM's main weakness, counting, is present from the start.
6. **Cost.** Gemini took 5.4 s per task through the API, and CV took 0.3 s locally.

**Practical implication:** a production shelf-audit system should be **hybrid**. Use cheap detection
and counting for stock levels and share of shelf, and a VLM for reading tags and locating products.
ShelfBench shows exactly where to draw that line, under which photo conditions, with answer keys
that are known to be correct.

**Caveats.** Each task family has 15 tasks, so differences of a few points are within noise; the
large gaps (price_check, facing_count, out_of_stock, share_of_shelf) are not. The look-alike split
(Gemini 80% with a look-alike pack size on the shelf versus 60% without) rests on very few tasks and is
not treated as a finding. The CV baseline is given catalogue colours that the VLM is not given.

The full 180-task CV baseline run in the original sample scored 90 / 73 / 58 on easy / medium / hard
(74 overall), consistent with the 90-task subset above.

## 9. Assumptions and limitations

* **Synthetic domain gap.** The renders are stylised, not photographic. ShelfBench measures
  *reasoning and perception skills under controlled conditions*; it does not replace a test on real
  photos. Because answers are exact, it can say precisely which skill fails and under which condition.
* **Invented catalogue.** Brands are fictional, so models cannot rely on memorised packaging.
  That is intentional, and it also makes the test slightly harder than real life.
* **One photo per unit.** Real audits may stitch several photos together; out of scope here.
* **The CV baseline uses catalogue swatch colours**, which a VLM does not get. It is a reference
  point, not a like-for-like competitor.

**Next steps:** a real-photo validation set labelled with the same six task schemas; photo-realistic
pack textures; multi-photo shelf stitching; a fine-tuning split.

## 10. Tools and models declared

* **Built with:** Python 3.12, NumPy, Pillow, OpenCV, Matplotlib, Tesseract OCR (pytesseract), pytest, DejaVu fonts.
* **AI assistance:** Claude (Anthropic) was used as a coding assistant to write and test the pipeline code and documentation.
* **Models evaluated:** classical CV baseline (no ML) and Google Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`)
  through the Gemini API, temperature 0, zero-shot, no fine-tuning. Gemini 3.8 Flash was attempted but blocked by
  API capacity errors.

## 11. Reproducing everything

```bash
pip install -r requirements.txt
python -m shelfbench demo                     # about 90 s, offline
export GEMINI_API_KEY=...                     # and/or OPENAI_API_KEY, ANTHROPIC_API_KEY
bash scripts/run_models.sh output 5           # real VLMs, then rebuild the report
```
