"""Measure the frozen offline forecast/selection code after request timing ends."""

from datetime import datetime, timezone
import json
from pathlib import Path
import pickle
import statistics
import time

from data import load
from design import choose
from study import predict_rows

ROOT = Path(__file__).resolve().parents[1]


def main():
    fitted = json.loads((ROOT / "results/private/fitted.json").read_text())
    indexes = pickle.loads((ROOT / "results/private/indexes.pkl").read_bytes())
    _, queries, _, _ = load()
    windows = json.loads((ROOT / "results/test-windows.json").read_text())
    elapsed = []
    for _ in range(3):
        start = time.perf_counter_ns()
        rows = predict_rows(windows, indexes, queries, fitted)
        elapsed.append(time.perf_counter_ns() - start)
    expected = {(row["window_id"], row["policy"]): row["design_id"] for row in
                json.loads((ROOT / "results/policy-decisions.json").read_text()) if row["budget_scale"] == 1}
    selection = []
    for _ in range(10):
        for window in windows:
            candidates = [row for row in rows if row["window_id"] == window["window_id"]]
            for policy, factor in (("point", 1), ("conservative", fitted["upper_factor"])):
                start = time.perf_counter_ns()
                result = choose(candidates, fitted["reference_budget_ns"], factor)
                selection.append(time.perf_counter_ns() - start)
                assert result == expected[window["window_id"], policy]
    output = {"at": datetime.now(timezone.utc).isoformat(), "forecast_batch_repeats": 3,
              "forecast_batch_unique_windows": 24, "forecast_batch_ns": elapsed,
              "forecast_amortized_per_window_ns": statistics.median(elapsed) / 24,
              "selection_only_calls": len(selection), "selection_only_median_ns": statistics.median(selection),
              "selection_only_p95_ns": sorted(selection)[(95 * len(selection) + 99) // 100 - 1],
              "scope": "Auxiliary post-request timing of the same frozen forecast and selection functions. Forecast batch includes feature extraction for the released query dictionary and quality predictions, but excludes source/index loading, training and retrieval. Selection-only cost assumes forecasts already exist. Neither cost is inside the per-request latency budget. Shared Mac background activity remains uncontrolled."}
    (ROOT / "results/overhead.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
