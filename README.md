# Retrieval Design Studio

[Interactive review](https://harsh23kashyap.github.io/retrieval-design-studio/upgraded/)

[Interactive studio](https://harsh23kashyap.github.io/retrieval-design-studio/) · [Findings](FINDINGS.md) · [Frozen protocol](PROTOCOL.md) · [Source coverage](SOURCE_COVERAGE.md)

A measured retrieval-design application based on Cosine's design-space and constrained-search ideas. It compares 24 combinations of lexical ranker, retrieval unit, depth and result caching on SciFact, then replays configuration choices under a latency budget. The extension tests an empirical upper-cost forecast against the same point selector.

**The extension missed its target.** At the frozen 7.139521 ms budget, point selection accepted 22/24 test windows and upper selection accepted 6/24; both had zero **median-of-three p95** violations. Individual-repeat sensitivity was 1/66 versus 0/18 over-budget accepted repetitions. A fit-selected fixed cached BM25 control accepted all 24 windows, with zero median violations and one over-budget repetition. The complete results retain the declined windows and all controls.

The studio includes a measured frontier, an original animated retrieval stack, native composition/budget controls, three-repeat request traces, a global quality chart, accessible data tables and configuration JSON export. It uses saved measurements. It is not a live query service or a full Cosine cloud-engine reproduction.

## Inspect the evidence

- [Window/design measurements](results/window-designs.json), [all policy decisions](results/policy-decisions.json), and [all 300 test-query rankings](results/test-query-outcomes.jsonl).
- [Per-request test timings](results/test-replays.jsonl), [calibration diagnostics](results/calibration-diagnostics.json), [model/features](results/model.json), and [source checksums](results/source-manifest.json).
- [Independent validation](results/validation.json), [manual case review](MANUAL_REVIEW.md), [protocol amendments](AMENDMENTS.md), and [independent core-review notes](REVIEW_NOTES.md).
- Standalone [quality SVG](figures/retrieval-quality.svg), [quality PDF](figures/retrieval-quality.pdf), [forecast SVG](figures/latency-prediction.svg) and [forecast PDF](figures/latency-prediction.pdf).

Quality covers all 300 official test queries. Timed windows use 192 distinct query IDs across six cohorts and four authored arrival patterns. These are saved public queries with synthetic request schedules, not production traffic. All indexes remain resident; only each candidate's result cache starts empty. Cores, thermal state and background browser/Git/document activity were not isolated, so the local timings do not establish performance on other hardware.

## Run the published application and checks

Python 3.14, Node 24 and NumPy 2.4.4 were used. The public bundle checks do not download raw corpus text or repeat the expensive measurements.


For the commands below, first use the isolated research checkout described in the [reproduction guide](presentation/REPRODUCING.md). This branch also contains maintained website and publishing changes.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python src/build_site.py
python src/check_public.py
python -m http.server 8783 --directory website
```

Open `http://localhost:8783`. The GitHub Pages workflow runs the same unit/public-bundle checks and publishes the static website. It does not claim to rerun the raw-source study validator in CI.

## Capture a new experiment

Use a fresh checkout and preserve the shipped results before capturing new timings. The runner refuses to overwrite existing private fit/timing evidence. The original hardware metadata capture uses macOS `sysctl`; adapt that metadata query before a capture on another OS. The public unit checks and static build also run on Linux CI.

```sh
python src/acquire.py
python src/study.py calibrate
python src/study.py test
python src/overhead.py
python src/validate.py
python src/export_results.py
python src/report.py
python -m pip install -r requirements-figures.txt
python src/figures.py
python src/build_site.py
python src/check_public.py
```

Acquisition checks the official BEIR release checksum and extracts only the four declared members. Calibration and held-out evaluation are separate commands. The calibration freeze's `test_started: false` records its state at the freeze; the later `test-start.json` and validation prove the subsequent evaluation. A fresh capture will produce different local timing values.

Original protocol/implementation hashes remain in `FROZEN_FILES.sha256`, with the initial freeze at commit `11a3dc5`. Website/report/validation changes do not change the primary experiment. The two raw training/text duplicate exclusions were documented before scoring.

Our code is MIT licensed. Self-hosted fonts retain their OFL files. [NOTICE.md](NOTICE.md) separates SciFact's claims, abstract and code licenses and credits the Cosine/BEIR sources. Full claim/abstract text, source PDFs, the unlicensed demo code, raw private rows, personal application material and outreach drafts are excluded.
