# Fresh-format test of the coalesced TM: results

Pre-registration: `docs/FRESH_FORMAT_STUDY.md`, frozen in commit 2347344.

## Gate G0 and comparator selection (recorded before any TM task)

Records: `results/fresh/g1_counters.jsonl` (216 tasks, not tracked), SHA-256
`fd26f96c73a2c8aa97d93e72c99e23c969187fbaf8ef9e9ba2a088b87cba2e80`.

Both formats are eligible. Note: on json_small, dev fold A, `logreg` selects C = 10, the edge of
its registered grid; the grid is not changed.

### Comparator selection (per format and dev fold)

| format | dev fold | scorer | config | dev log-loss |
|---|---|---|---|---|
| json_small | A | modal | alpha0.1 | 1.5841 |
| json_small | A | wb_counter | default | 1.0804 |
| json_small | A | logreg (best) | C10 | 0.6429 |
| json_small | B | modal | alpha0.1 | 1.5508 |
| json_small | B | wb_counter | default | 1.0705 |
| json_small | B | logreg (best) | C1 | 0.6301 |
| tinyc | A | modal | alpha0.1 | 2.8414 |
| tinyc | A | wb_counter | default | 1.8834 |
| tinyc | A | logreg (best) | C1 | 1.0938 |
| tinyc | B | modal | alpha0.1 | 2.6439 |
| tinyc | B | wb_counter | default | 1.6497 |
| tinyc | B | logreg (best) | C1 | 1.0856 |

### G0: context gain (best context comparator minus modal, test log-loss)

| format | context comparator (A, B) | difference [95% CI] | eligible |
|---|---|---|---|
| json_small | logreg, logreg | -0.882 [-1.020, -0.749] n=98 | yes |
| tinyc | logreg, logreg | -1.619 [-1.723, -1.514] n=98 | yes |
