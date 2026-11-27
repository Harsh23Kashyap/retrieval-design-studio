"""Summarize frozen measurements without selecting a new operating point."""

from collections import defaultdict
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / "results" / name).read_text())


def aggregate(rows):
    accepted = [row for row in rows if row["accepted"]]
    violations = sum(row["violation"] for row in rows)
    return {"windows": len(rows), "accepted": len(accepted), "violations": violations,
            "coverage": len(accepted) / len(rows), "unconditional_violation_rate": violations / len(rows),
            "accepted_violation_rate": violations / len(accepted) if accepted else None,
            "accepted_recall": statistics.mean(row["actual_recall"] for row in accepted) if accepted else None,
            "nonnegative_recall_shortfall": statistics.mean(row["oracle_quality_regret"] for row in accepted
                                                          if row["oracle_quality_regret"] is not None) if any(row["oracle_quality_regret"] is not None for row in accepted) else None}


def main():
    decisions = read("policy-decisions.json")
    points = read("window-designs.json")
    test_windows = read("test-windows.json")
    fitted = read("private/fitted.json")
    summaries = {}
    for scale in (.5, 1, 2):
        summaries[f"{scale:g}"] = {policy: aggregate([row for row in decisions if row["policy"] == policy and row["budget_scale"] == scale])
                                   for policy in sorted({row["policy"] for row in decisions})}
    main_rows = [row for row in decisions if row["budget_scale"] == 1]
    point = {row["window_id"]: row for row in main_rows if row["policy"] == "point"}
    upper = {row["window_id"]: row for row in main_rows if row["policy"] == "conservative"}
    joint = [key for key in point if point[key]["accepted"] and upper[key]["accepted"]]
    delta = statistics.mean(upper[key]["actual_recall"] - point[key]["actual_recall"] for key in joint) if joint else None
    p, u = summaries["1"]["point"], summaries["1"]["conservative"]
    reduction = p["unconditional_violation_rate"] - u["unconditional_violation_rate"]
    criteria = {"violation_reduction": reduction >= .1, "coverage": u["coverage"] >= .8,
                "joint_recall": delta is not None and delta >= -.02}
    relative_errors = [(row["predicted_p95_ns"] - row["actual_p95_ns"]) / row["actual_p95_ns"] for row in points]
    repeats = defaultdict(list)
    for row in map(json.loads, (ROOT / "results/test-replays.jsonl").read_text().splitlines()):
        repeats[row["window_id"], row["design_id"]].append(sorted(row["nanoseconds"])[121])
    repeat_sensitivity = {}
    for policy in ("fixed-bm25", "fit-fixed", "point", "conservative", "oracle"):
        accepted = [row for row in main_rows if row["policy"] == policy and row["accepted"]]
        repeat_sensitivity[policy] = {
            "accepted_repetitions": len(accepted) * 3,
            "over_budget_repetitions": sum(value > row["budget_ns"] for row in accepted for value in repeats[row["window_id"], row["design_id"]]),
            "unique_windows_with_any_over_budget_repeat": sum(any(value > row["budget_ns"] for value in repeats[row["window_id"], row["design_id"]]) for row in accepted)}
    split_qrels = {}
    import csv
    qrels = defaultdict(set)
    for split in ("train", "test"):
        for row in csv.DictReader((ROOT / f"data/scifact/qrels/{split}.tsv").open(), delimiter="\t"):
            if int(row["score"]) > 0:
                qrels[row["query-id"]].add(row["corpus-id"])
    for split, ids in fitted["splits"].items():
        split_qrels[split] = set().union(*(qrels[q] for q in ids))
    overlaps = {f"{a}/{b}": len(split_qrels[a] & split_qrels[b])
                for a, b in (("fit", "calibration"), ("fit", "test"), ("calibration", "test"))}
    summary = {"repo": "https://github.com/Harsh23Kashyap/retrieval-design-studio",
               "site": "https://harsh23kashyap.github.io/retrieval-design-studio/",
               "designs": 24, "indexes": fitted["indexes"], "test_queries": 300, "test_unique_windows": 24,
               "test_repetitions": 72, "requests_per_window": 128, "test_timed_requests": 24 * 72 * 128,
               "test_timed_unique_queries": len({q for window in test_windows for q in window["query_ids"]}),
               "reference_budget_ns": fitted["reference_budget_ns"], "upper_factor": fitted["upper_factor"],
               "bound_rank": fitted["bound_rank"], "split_counts": {k: len(v) for k, v in fitted["splits"].items()},
               "shared_relevant_documents": overlaps, "policies": summaries,
               "dependent_repeat_sensitivity_at_reference_budget": repeat_sensitivity,
               "primary": {"positive": all(criteria.values()), "criteria": criteria, "violation_reduction": reduction,
                           "joint_windows": len(joint), "joint_recall_delta": delta},
               "prediction_error": {"median_signed_relative": statistics.median(relative_errors),
                                    "median_absolute_relative": statistics.median(abs(value) for value in relative_errors),
                                    "underpredicted_design_windows": sum(value < 0 for value in relative_errors),
                                    "upper_exceeded_design_windows": sum(row["actual_p95_ns"] > row["predicted_p95_ns"] * fitted["upper_factor"] for row in points)},
               "machine": {**{key: fitted[key] for key in ("python", "platform", "cpu")},
                           "background_workload": "Concurrent native browser QA, Git/network and document activity on the same Mac; no dedicated-core, thermal or frequency isolation. These are local instrumented timings, not an isolated or hardware-general benchmark."}}
    (ROOT / "results/summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"primary": summary["primary"], "point": p, "upper": u,
                      "budget_ms": fitted["reference_budget_ns"] / 1e6, "multiplier": fitted["upper_factor"]}, indent=2))


if __name__ == "__main__":
    main()
