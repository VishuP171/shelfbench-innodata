# ShelfBench findings

180 tasks answered by every model (cv_baseline). Scores are 0-100; see docs/TECHNICAL.md for how each task type is scored.

## Headline findings

**cv_baseline** - overall 74%. Strongest: *share_of_shelf* (95%, whole-image aggregation). Weakest: *price_check* (22%, small-text ocr + comparison). Easy -> hard: 90% -> 58%; the biggest drop is on *locate* (55 points).
  - Look-alike pack sizes: counting accuracy 80% when a same-brand, same-colour pack size is on the shelf vs 90% otherwise.
  - Counting error: mean absolute error 0.20 units; 2 of 4 wrong counts were over-counts.

![Score by task type](fig_by_type.png)

![Score by difficulty](fig_by_difficulty.png)

![Heatmap](fig_heatmap.png)

## Scores by task type

| Task type | Skill tested | cv_baseline |
|---|---|---|
| facing_count | Recognition + counting | 87 |
| out_of_stock | Absence detection vs. reference | 90 |
| planogram_compliance | Spatial compliance vs. layout | 75 |
| price_check | Small-text OCR + comparison | 22 |
| share_of_shelf | Whole-image aggregation | 95 |
| locate | Grid localisation | 73 |
| **overall** | | **74** |

## Scores by difficulty

| Difficulty | cv_baseline |
|---|---|
| easy | 90 |
| medium | 73 |
| hard | 58 |

## Cost of a run

| Model | Mean latency per task (s) |
|---|---|
| cv_baseline | 0.33 |

## Failure gallery

The lowest-scoring answers per model and task type (open the image to see why).

### cv_baseline
- `h000-facing_count` (hard, score 0.00) - pred 2 vs gold 3 - [image](../images/h000.jpg)
- `h001-facing_count` (hard, score 0.00) - pred 1 vs gold 3 - [image](../images/h001.jpg)
- `m001-out_of_stock` (medium, score 0.00) - pred [] vs gold ['KAV-GLU-200'] - [image](../images/m001.jpg)
- `h007-out_of_stock` (hard, score 0.50) - pred ['PAV-MAS-70', 'SUR-ULT-1KG'] vs gold ['PAV-ATT-75', 'SUR-ULT-1KG'] - [image](../images/h007.jpg)
- `h002-planogram_compliance` (hard, score 0.00) - pred ["('KAV-CHO-150', 5)", "('KAV-GLU-200', 5)", "('KAV-GLU-200', 6)", "('MEE-MAS-250', 3)", "('MEE-MAS-250', 4)", "('NIL-GUA-1L', 4)", "('NIL-MAN-1L', 4)", "('PAV-CUP-70', 5)", "('SUR-LEM-1KG', 3)", "('SUR-LEM-500', 3)", "('TAR-SAN-100', 3)", "('TAR-SAN-100', 6)"] vs gold ["('MEE-MAS-250', 1)", "('NIL-MAN-1L', 1)"] - [image](../images/h002.jpg)
- `h004-planogram_compliance` (hard, score 0.00) - pred ["('KAV-GLU-200', 5)", "('KAV-GLU-400', 5)", "('MEE-GRN-100', 4)", "('MEE-PRE-250', 5)", "('NIL-MAN-1L', 3)", "('NIL-MAN-1L', 4)", "('NIL-MAN-500', 4)", "('PAV-ATT-75', 3)", "('PAV-CUP-70', 6)", "('SUR-LEM-1KG', 3)", "('SUR-LEM-1KG', 6)", "('SUR-ULT-1KG', 3)", "('TAR-SAN-100', 6)"] vs gold ["('NIL-MAN-1L', 1)", "('SUR-LEM-1KG', 4)"] - [image](../images/h004.jpg)
- `e000-price_check` (easy, score 0.00) - pred ["('PAV-ATT-75', 11)"] vs gold ["('KAV-CHO-150', 50)"] - [image](../images/e000.jpg)
- `e003-price_check` (easy, score 0.00) - pred ["('KAV-CHO-150', 70)"] vs gold ["('SUR-LEM-1KG', 132)"] - [image](../images/e003.jpg)
- `h004-share_of_shelf` (hard, score 0.50) - pred 13 vs gold 19 - [image](../images/h004.jpg)
- `m008-share_of_shelf` (medium, score 0.50) - pred 20 vs gold 14 - [image](../images/m008.jpg)
- `h000-locate` (hard, score 0.00) - pred (4,6) vs gold (2,6) - [image](../images/h000.jpg)
- `h002-locate` (hard, score 0.00) - pred (None,None) vs gold (4,1) - [image](../images/h002.jpg)

