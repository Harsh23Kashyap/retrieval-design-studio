# Findings

The global multiplicative guard failed its prespecified target. At the **7.139521 ms** reference budget, point selection accepted **22/24** unique test windows with **zero median-p95 budget violations**. The upper rule accepted **6/24**, also with zero median violations. Its coverage fell to **25%**, without an improvement in the primary violation count.

The criterion was fixed before scoring: at least 10 percentage points fewer unconditional violations, at least 80% selection coverage, and at most 2 points of recall loss on jointly accepted windows. The first two conditions failed. Recall was identical on the six jointly accepted windows. No threshold, model, schedule or operating point was retuned after the held-out run.

## Controls at the frozen reference budget

| Policy | Accepted windows | Median-p95 violations | Individual over-budget repeats |
| --- | ---: | ---: | ---: |
| Default BM25 / whole / top 10 / cache off | 24/24 | 3 | 15/72 |
| Fit-selected fixed BM25 / whole / top 10 / LRU 128 | 24/24 | 0 | 1/72 |
| Point selector | 22/24 | 0 | 1/66 |
| Upper selector | 6/24 | 0 | 0/18 |
| Retrospective measured oracle | 24/24 | 0 | 3/72 |

The primary unit is a unique cohort × pattern window, with the median of three measured p95 values. Individual timing repetitions are dependent evidence, not independent trials. Point selection had one over-budget repetition among its 66 accepted repetitions; the upper rule had none among 18. **Zero primary violations does not mean every recorded repeat met the budget.** The oracle uses held-out costs and relevance, so it is a retrospective comparator rather than a deployable selector.

The fit-selected fixed control was chosen using fit data only. It accepted every window at the reference budget, preserving the uncached BM25 ranking quality while reducing the median violation count from 3 to 0 in this authored repeated-query workload. This is a useful application result, not evidence about cache eviction under production traffic: a window has at most 32 distinct query IDs, below the 128-entry capacity.

All 32 fixed random-search seeds, all three budget points and every selected/declined design are retained in [policy-decisions.json](results/policy-decisions.json). The source field `oracle_quality_regret` is a clipped **nonnegative recall shortfall**; it is not an optimality or feasibility certificate for an over-budget selection. Mean recall among accepted windows uses a different set of queries for each policy. The primary recall comparison uses jointly accepted windows.

## Why the multiplier became large

The calibrated factor was **18.328×**: the 23rd of 24 unique-window maxima, each taken over 24 designs and all three timing repetitions. A post-hoc diagnostic identifies its determining case as `calibration-04-recurring`, `tfidf-whole-k5-lru128`, repeat 3: the model forecast 125 ns while measured p95 was 2,291 ns. The largest calibration ratio was 23×, also on a recurring cached path. These records are in [calibration-diagnostics.json](results/calibration-diagnostics.json).

The point model composes fit-median miss estimates and a fit-median cache-hit time, then takes the p95 of that predicted request sequence. It does not model the full latency distribution within identical cache hits. A small absolute error on a nanosecond-scale cached path therefore produced a large relative correction; applying that same multiplier to millisecond-scale fresh searches was too conservative here. This is a diagnostic explanation of the observed failure, not a new selected policy or a claim about Cosine itself.

The hit microprofile passed an already fetched query string, while the timed window includes the query-ID-to-text dictionary lookup inside its timing boundary. That difference and the distinct call sites can matter at nanosecond scale. The findings describe this particular forecast/measurement pipeline; they do not establish a general failure of uncertainty bounds. Aligning those boundaries and estimating a cache-hit tail are concrete prerequisites for a stronger follow-up baseline.

A subsequent study could compare additive residual bounds, hit/miss-specific calibration and a stronger cache-hit tail predictor on a **fresh** held-out collection. No such alternative is counted as an improvement in this study.

## Ranking quality and index size

The quality evaluation covers all 300 official BEIR test queries. These are lexical implementations with lowercase word tokens, title inclusion, no stopword removal or stemming, and document-max chunk scoring. They are not BEIR leaderboard reproductions or end-to-end answer evaluations.

| Index | Units | Serialized MiB | Recall@5 | Recall@10 | nDCG@10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| bm25-whole | 5,183 | 9.48 | 72.59% | 78.76% | 0.6634 |
| bm25-128 | 11,304 | 11.84 | 72.71% | 76.72% | 0.6525 |
| bm25-64 | 19,811 | 14.35 | 68.61% | 76.46% | 0.6357 |
| tfidf-whole | 5,183 | 9.48 | 74.09% | 77.85% | 0.6327 |
| tfidf-128 | 11,304 | 11.84 | 69.37% | 78.60% | 0.6351 |
| tfidf-64 | 19,811 | 14.35 | 69.34% | 78.38% | 0.6315 |

Serialized size is an index-artifact proxy, not process RSS. Cache settings leave ranking quality unchanged; all timed cache results were checked against fresh canonical retrieval. More granular units were not consistently better on this dataset.

Standalone figures: [quality SVG](figures/retrieval-quality.svg), [quality PDF](figures/retrieval-quality.pdf), [prediction SVG](figures/latency-prediction.svg), [prediction PDF](figures/latency-prediction.pdf). Numeric sources and Matplotlib provenance are recorded in [the figure manifest](figures/manifest.json).

## Scope and validation

- The official source has 5,183 documents, 809 training query IDs and 300 test query IDs. Two normalized train/test text duplicates were caught before scoring; only training IDs 871 and 1291 were removed. Derived splits have 500 fit, 307 calibration and 300 test records. The raw release is preserved.
- All 300 test queries receive rankings. The latency schedules use 192 distinct test query IDs across six cohorts, four patterns and three identical-sequence repetitions. They are authored arrival schedules over real queries, not production logs or unseen-domain shifts.
- Relevant-document overlap is 131 for fit/calibration, 124 for fit/test and 99 for calibration/test. Query-ID and normalized-text split isolation passed; document-disjointness is not claimed.
- The generic predictor uses query-ID cache keys; calibration/test texts are unique, so that is equivalent to the actual exact-text LRU for primary evaluation. Internal fit duplicates remain documented in [review notes](REVIEW_NOTES.md).
- Source and implementation validation passed: 8 frozen-file hashes, 4 source members, 565,248 timed requests, 7,018 numeric checks, 24 measured frontiers and 2,664 policy decisions. A separate naive unit-scanning implementation matched both actual audit queries on all six indexes, including all top 10 IDs and scores. The source posting-based implementation was not imported as the independent scorer.
- The 15 unit tests cover hand-calculated scores, chunk collapse, cache equivalence/eviction, p95 ranks, finite-sample bound rank, selection isolation, infeasible abstention, constrained/Pareto rules, Amdahl limits and deterministic schedules. The independent protocol/core review preceded held-out scoring.

## Timing context and application

Capture machine: **Apple M4 Pro**, Python 3.14.7, macOS 26.6 (arm64). Native browser QA, Git/network and document activity continued on the same Mac; cores, frequency and thermal state were not isolated. These are local Python in-process timings, not a hardware-general benchmark. All indexes stayed resident, while each candidate result cache started empty.

The separate forecast batch took a median 269.44 ms for 24 windows, or 11.23 ms amortized per window. Selection alone, after forecasts exist, took a median 1.958 µs and p95 3.500 µs over 480 calls. These costs exclude source/index loading and training and are **outside** the per-request budget. [Overhead scope](results/overhead.json) records the distinction.

Retrieval Design Studio is a concrete application of this measured design space: choose a workload and budget, compare forecast and observation, inspect any of the 24 architectures, replay each request/cache event, and export the selected or declined configuration as JSON. It uses saved results rather than a live search service.

This transfers Cosine’s design-space, constrained-search and cost-conservation ideas to retrieval. It does not reproduce Cosine’s full I/O model, Rust engine, learned concurrency model, cloud prices or speedups. The full central paper, source boundaries and licences are documented in [SOURCE_COVERAGE.md](SOURCE_COVERAGE.md); the unlicensed demo code and source PDFs remain excluded.
