# ShelfBench findings

90 tasks answered by every model (cv_baseline, gemini:gemini-3.5-flash-lite). Scores are 0-100; see docs/TECHNICAL.md for how each task type is scored.

## Headline findings

**cv_baseline** - overall 75%. Strongest: *out_of_stock* (95%, absence detection vs. reference). Weakest: *price_check* (29%, small-text ocr + comparison). Easy -> hard: 93% -> 56%; the biggest drop is on *price_check* (60 points).
  - Look-alike pack sizes: counting accuracy 80% when a same-brand, same-colour pack size is on the shelf vs 100% otherwise.
  - Counting error: mean absolute error 0.07 units; 0 of 1 wrong counts were over-counts.
**gemini:gemini-3.5-flash-lite** - overall 70%. Strongest: *locate* (90%, grid localisation). Weakest: *planogram_compliance* (56%, spatial compliance vs. layout). Easy -> hard: 86% -> 58%; the biggest drop is on *planogram_compliance* (53 points).
  - Look-alike pack sizes: counting accuracy 80% when a same-brand, same-colour pack size is on the shelf vs 60% otherwise.
  - Counting error: mean absolute error 0.47 units; 5 of 5 wrong counts were over-counts.
- *facing_count*: best is cv_baseline (93%); gemini:gemini-3.5-flash-lite 67%
- *out_of_stock*: best is cv_baseline (95%); gemini:gemini-3.5-flash-lite 64%
- *planogram_compliance*: best is cv_baseline (74%); gemini:gemini-3.5-flash-lite 56%
- *price_check*: best is gemini:gemini-3.5-flash-lite (84%); cv_baseline 29%
- *share_of_shelf*: best is cv_baseline (91%); gemini:gemini-3.5-flash-lite 62%
- *locate*: best is gemini:gemini-3.5-flash-lite (90%); cv_baseline 67%

![Score by task type](fig_by_type.png)

![Score by difficulty](fig_by_difficulty.png)

![Heatmap](fig_heatmap.png)

## Scores by task type

| Task type | Skill tested | cv_baseline | gemini:gemini-3.5-flash-lite |
|---|---|---|---|
| facing_count | Recognition + counting | 93 | 67 |
| out_of_stock | Absence detection vs. reference | 95 | 64 |
| planogram_compliance | Spatial compliance vs. layout | 74 | 56 |
| price_check | Small-text OCR + comparison | 29 | 84 |
| share_of_shelf | Whole-image aggregation | 91 | 62 |
| locate | Grid localisation | 67 | 90 |
| **overall** | | **75** | **70** |

## Scores by difficulty

| Difficulty | cv_baseline | gemini:gemini-3.5-flash-lite |
|---|---|---|
| easy | 93 | 86 |
| medium | 75 | 67 |
| hard | 56 | 58 |

## Cost of a run

| Model | Mean latency per task (s) |
|---|---|
| cv_baseline | 0.32 |
| gemini:gemini-3.5-flash-lite | 5.39 |

## Failure gallery

The lowest-scoring answers per model and task type (open the image to see why).

### cv_baseline
- `h000-facing_count` (hard, score 0.00) - pred 2 vs gold 3 - [image](../images/h000.jpg)
- `h007-out_of_stock` (hard, score 0.50) - pred ['PAV-MAS-70', 'SUR-ULT-1KG'] vs gold ['PAV-ATT-75', 'SUR-ULT-1KG'] - [image](../images/h007.jpg)
- `h006-out_of_stock` (hard, score 0.80) - pred ['KAV-CHO-150', 'PAV-MAS-70', 'SUR-LEM-500'] vs gold ['KAV-CHO-150', 'SUR-LEM-500'] - [image](../images/h006.jpg)
- `h002-planogram_compliance` (hard, score 0.00) - pred ["('KAV-CHO-150', 5)", "('KAV-GLU-200', 5)", "('KAV-GLU-200', 6)", "('MEE-MAS-250', 3)", "('MEE-MAS-250', 4)", "('NIL-GUA-1L', 4)", "('NIL-MAN-1L', 4)", "('PAV-CUP-70', 5)", "('SUR-LEM-1KG', 3)", "('SUR-LEM-500', 3)", "('TAR-SAN-100', 3)", "('TAR-SAN-100', 6)"] vs gold ["('MEE-MAS-250', 1)", "('NIL-MAN-1L', 1)"] - [image](../images/h002.jpg)
- `h004-planogram_compliance` (hard, score 0.00) - pred ["('KAV-GLU-200', 5)", "('KAV-GLU-400', 5)", "('MEE-GRN-100', 4)", "('MEE-PRE-250', 5)", "('NIL-MAN-1L', 3)", "('NIL-MAN-1L', 4)", "('NIL-MAN-500', 4)", "('PAV-ATT-75', 3)", "('PAV-CUP-70', 6)", "('SUR-LEM-1KG', 3)", "('SUR-LEM-1KG', 6)", "('SUR-ULT-1KG', 3)", "('TAR-SAN-100', 6)"] vs gold ["('NIL-MAN-1L', 1)", "('SUR-LEM-1KG', 4)"] - [image](../images/h004.jpg)
- `e004-price_check` (easy, score 0.00) - pred [] vs gold ["('PAV-MAS-70', 18)"] - [image](../images/e004.jpg)
- `e008-price_check` (easy, score 0.00) - pred [] vs gold ["('MEE-GRN-100', 200)"] - [image](../images/e008.jpg)
- `h004-share_of_shelf` (hard, score 0.50) - pred 13 vs gold 19 - [image](../images/h004.jpg)
- `m008-share_of_shelf` (medium, score 0.50) - pred 20 vs gold 14 - [image](../images/m008.jpg)
- `h002-locate` (hard, score 0.00) - pred (None,None) vs gold (4,1) - [image](../images/h002.jpg)
- `h004-locate` (hard, score 0.00) - pred (4,7) vs gold (2,7) - [image](../images/h004.jpg)

### gemini:gemini-3.5-flash-lite
- `e005-facing_count` (easy, score 0.00) - pred 4 vs gold 3 - [image](../images/e005.jpg)
- `h009-facing_count` (hard, score 0.00) - pred 5 vs gold 4 - [image](../images/h009.jpg)
- `h003-out_of_stock` (hard, score 0.00) - pred [] vs gold ['NIL-GUA-1L', 'PAV-CUP-70'] - [image](../images/h003.jpg)
- `h007-out_of_stock` (hard, score 0.00) - pred [] vs gold ['PAV-ATT-75', 'SUR-ULT-1KG'] - [image](../images/h007.jpg)
- `e006-planogram_compliance` (easy, score 0.00) - pred [] vs gold ["('MEE-PRE-250', 1)"] - [image](../images/e006.jpg)
- `h003-planogram_compliance` (hard, score 0.00) - pred [] vs gold ["('KAV-CHO-150', 4)", "('TAR-ROS-100', 2)"] - [image](../images/h003.jpg)
- `h004-price_check` (hard, score 0.00) - pred [] vs gold ["('SUR-ULT-1KG', 155)", "('TAR-SAN-100', 52)"] - [image](../images/h004.jpg)
- `h008-price_check` (hard, score 0.33) - pred ["('KAV-GLU-400', 55)", "('MEE-GRN-100', 160)", "('MEE-PRE-250', 159)", "('SUR-ULT-1KG', 135)"] vs gold ["('MEE-PRE-250', 159)", "('NIL-MAN-500', 63)"] - [image](../images/h008.jpg)
- `e008-share_of_shelf` (easy, score 0.00) - pred 38 vs gold 24 - [image](../images/e008.jpg)
- `m002-share_of_shelf` (medium, score 0.00) - pred 30 vs gold 20 - [image](../images/m002.jpg)
- `h002-locate` (hard, score 0.00) - pred (3,8) vs gold (4,1) - [image](../images/h002.jpg)
- `h004-locate` (hard, score 0.50) - pred (2,8) vs gold (2,7) - [image](../images/h004.jpg)

