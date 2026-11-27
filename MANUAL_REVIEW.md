# Actual case review

The first two test query IDs in the frozen hash order were inspected, without selecting them for a favorable result. The source claims/abstracts remain private locally; public IDs and rankings are in `results/test-query-outcomes.jsonl`.

| Query | Annotated relevant document | BM25 whole / 128 / 64 | TF-IDF whole / 128 / 64 |
| --- | --- | --- | --- |
| 1385 | 306006 | Rank 1 / rank 1 / rank 1 | Rank 1 / rank 1 / rank 1 |
| 421 | 11172205 | Absent from top 10 in all three | Absent from top 10 in all three |

Independent naive unit scanning, rather than the source posting-accumulation code, reproduced all top-10 document IDs and numerical scores for both queries across all six indexes. The failure case remains a failure; more granular chunks did not retrieve its annotated reference within the measured depth. These checks use the benchmark's relevance judgments and do not independently verify the scientific truth of a claim.

One actual cohort was also inspected across all four schedules, using `bm25-whole-k10-lru128`. Each repeat starts with an empty result cache and reuses the same query sequence.

| Cohort 1 schedule | Distinct query IDs | Cached requests per repeat | Actual p95 across repeats 1 / 2 / 3 |
| --- | ---: | ---: | --- |
| Streaming | 32 | 96 / 96 / 96 | 2.723125 / 2.766250 / 4.626541 ms |
| Recurring | 4 | 124 / 124 / 124 | 0.500 / 0.375 / 0.875 µs |
| Rotating | 8 | 120 / 120 / 120 | 1.878833 / 1.877917 / 2.475125 ms |
| Long tail | 30 | 98 / 98 / 98 | 3.967792 / 2.685375 / 3.048334 ms |

The separate validator checks the exact-text cache transition and nearest-rank p95 for every recorded request window, not just this spot check. The recurring pattern's four initial misses fall outside its p95 rank; the request trace still shows them. The cache capacity exceeds every window's working set, so eviction pressure is not tested.

The calibration window determining the global multiplier was inspected separately: `calibration-04-recurring`, TF-IDF whole/top 5/LRU, repeat 3. Its 125 ns prediction and 2,291 ns observed p95 yield the frozen 18.328 ratio. This is a post-hoc diagnostic and did not change the selected algorithm, multiplier or primary endpoint.
