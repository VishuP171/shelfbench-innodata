# ShelfBench validation report

Dataset: `output` - 30 scenes, 180 tasks. Overall: **PASSED** (27.4 s).

| Check | Result |
|---|---|
| Determinism (same seed, byte-identical images) | 30/30 images, task file identical |
| Pixel audit: `pixels_match_layout` | 30/30 |
| Pixel audit: `occlusion_bound` | 30/30 |
| Pixel audit: `key_facing_count` | 30/30 |
| Pixel audit: `key_out_of_stock` | 30/30 |
| Pixel audit: `key_planogram_compliance` | 30/30 |
| Pixel audit: `key_share_of_shelf` | 30/30 |
| Pixel audit: `key_locate` | 30/30 |
| Pixel audit: `key_price_check` | 30/30 |
| Oracle (gold answer scores 1.0) | 180/180 |
| Nop (empty answer scores 0.0) | 180/180 |
| Answer mutation (wrong answers lose points) | 420/420 killed |
| Parser self-test (fenced / chatty JSON) | pass |

## Fault injection (mutation testing of the pipeline itself)

Each row deliberately breaks one part of the generator or scorer, regenerates data, and re-runs the checks. A fault counts as caught when at least one check fails.

| Injected fault | What it breaks | Caught? | Caught by |
|---|---|---|---|
| `drop_facing_render` | Renderer silently skips drawing one product facing | yes | key_facing_count, key_locate, key_planogram_compliance, key_share_of_shelf, pixels_match_layout |
| `count_off_by_one` | Answer key for facing_count is off by one | yes | key_facing_count |
| `misplace_in_home_row` | Misplaced unit is put back on its own home row (no real violation) | yes | key_out_of_stock, key_planogram_compliance |
| `price_not_applied` | Price-tag error is recorded in the key but not printed on the tag | yes | key_price_check |
| `occluder_unbounded` | Occlusion limit disabled: shelf-talker can hide whole products | yes | occlusion_bound |
| `scorer_always_one` | Scorer returns 1.0 for any answer | yes | nop, answer_mutation |
| `scorer_ignores_price` | price_check scorer ignores the tag price, only checks product names | yes | answer_mutation |
