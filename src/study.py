"""Run the frozen fit/calibration stage, then a separately invoked held-out stage."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import pickle
import platform
import random
import statistics
import subprocess
import time

from data import ROOT, load, windows
from design import choose, oracle, p95, pareto, predict_window, ridge_fit, upper_factor
from retrieval import DESIGNS, Index, Retriever, ndcg, recall, tokens

PRIVATE = ROOT / "results/private"


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat()


def query_bin(text):
    length = len(tokens(text))
    return 0 if length <= 12 else 1 if length <= 24 else 2


def rankings(indexes, ids, queries):
    return {key: {q: index.search(queries[q], 10) for q in ids} for key, index in indexes.items()}


def profile_fit(indexes, fit_ids, queries):
    observations = defaultdict(lambda: defaultdict(list))
    jobs = [(key, q, repeat) for key in indexes for q in fit_ids for repeat in range(3)]
    random.Random(20261128).shuffle(jobs)
    for key, q, repeat in jobs:
        start = time.perf_counter_ns()
        indexes[key].search(queries[q], 10)
        observations[key][q].append(time.perf_counter_ns() - start)
    coefficients = {}
    for key, index in indexes.items():
        coefficients[key] = ridge_fit([index.features(queries[q]) for q in fit_ids],
                                      [statistics.median(observations[key][q]) for q in fit_ids])
    hit_observations = []
    for index in indexes.values():
        retriever = Retriever(index, 10, 128)
        query = queries[fit_ids[0]]
        retriever.search(query)
        for _ in range(1000):
            start = time.perf_counter_ns()
            retriever.search(query)
            hit_observations.append(time.perf_counter_ns() - start)
    return coefficients, statistics.median(hit_observations), observations


def fit_quality(saved, ids, queries, qrels):
    result = {}
    for design in DESIGNS:
        groups = defaultdict(list)
        all_values = []
        for q in ids:
            value = recall(saved[design.index_id][q][:design.depth], qrels[q])
            groups[query_bin(queries[q])].append(value)
            all_values.append(value)
        result[design.id] = [statistics.mean(groups[b]) if groups[b] else statistics.mean(all_values)
                             for b in range(3)]
    return result


def measure_window(window, repeat, indexes, queries, expected):
    order = list(DESIGNS)
    seed = int(hashlib.sha256(f"20261128:{window['window_id']}:{repeat}".encode()).hexdigest()[:16], 16)
    random.Random(seed).shuffle(order)
    output = []
    for position, design in enumerate(order):
        retriever = Retriever(indexes[design.index_id], design.depth, design.cache)
        timings, hits = [], []
        began = stamp()
        for q in window["query_ids"]:
            start = time.perf_counter_ns()
            result = retriever.search(queries[q])
            timings.append(time.perf_counter_ns() - start)
            hits.append(retriever.last_hit)
            assert result == tuple(expected[design.index_id][q][:design.depth]), (design.id, q)
        output.append({"window_id": window["window_id"], "repeat": repeat, "design_id": design.id,
                       "order": position, "start": began, "end": stamp(), "nanoseconds": timings,
                       "hits": hits, "actual_p95_ns": p95(timings)})
    return output


def measure_stage(name, indexes, queries, ids, expected):
    stage_windows = windows(name, ids)
    repeats = 1 if name == "fit" else 3
    path = PRIVATE / f"{name}-timings.jsonl"
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite measurement evidence: {path}")
    with path.open("w") as stream:
        for window in stage_windows:
            for repeat in range(repeats):
                rows = measure_window(window, repeat, indexes, queries, expected)
                for row in rows:
                    stream.write(json.dumps(row, separators=(",", ":")) + "\n")
                stream.flush()
            print(f"{name}: {window['window_id']} complete", flush=True)
    save(PRIVATE / f"{name}-windows.json", stage_windows)
    return stage_windows, [json.loads(line) for line in path.read_text().splitlines()]


def predict_rows(stage_windows, indexes, queries, fitted):
    features = {key: {q: index.features(queries[q]) for q in queries} for key, index in indexes.items()}
    rows = []
    for window in stage_windows:
        for design in DESIGNS:
            rows.append({"window_id": window["window_id"], "design_id": design.id,
                         "predicted_p95_ns": predict_window(design, window["query_ids"], features[design.index_id],
                                                             fitted["coefficients"][design.index_id], fitted["hit_ns"]),
                         "predicted_recall": statistics.mean(fitted["quality"][design.id][query_bin(queries[q])]
                                                              for q in window["query_ids"])})
    return rows


def calibrate():
    PRIVATE.mkdir(parents=True, exist_ok=True)
    if (PRIVATE / "fitted.json").exists():
        raise FileExistsError("The fitted stage already exists; preserve it instead of retuning")
    corpus, queries, qrels, splits = load()
    indexes, metadata = {}, []
    for ranker in ("bm25", "tfidf"):
        for chunk in (0, 128, 64):
            start = time.perf_counter_ns()
            index = Index(corpus, ranker, chunk)
            elapsed = time.perf_counter_ns() - start
            key = f"{ranker}-{'whole' if not chunk else chunk}"
            indexes[key] = index
            index.search("authored index interpreter warmup", 10)
            metadata.append({"index_id": key, "ranker": ranker, "chunk": chunk,
                             "build_ns": elapsed, "units": index.n,
                             "postings": sum(len(p) for p in index.postings.values()),
                             "artifact_bytes": index.artifact_bytes()})
            print(f"built {key}: {index.n} units", flush=True)
    (PRIVATE / "indexes.pkl").write_bytes(pickle.dumps(indexes, protocol=5))
    coefficients, hit_ns, profile = profile_fit(indexes, splits["fit"], queries)
    save(PRIVATE / "fit-profile.json", profile)
    saved = rankings(indexes, splits["fit"], queries)
    save(PRIVATE / "fit-rankings.json", saved)
    fitted = {"coefficients": coefficients, "hit_ns": hit_ns,
              "quality": fit_quality(saved, splits["fit"], queries, qrels), "indexes": metadata,
              "protocol_sha256": digest(ROOT / "PROTOCOL.md"), "source_sha256": digest(ROOT / "data/scifact.zip"),
              "python": platform.python_version(), "platform": platform.platform(),
              "cpu": subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
              "calibration_started": stamp(), "splits": splits}
    fit_windows, fit_timings = measure_stage("fit", indexes, queries, splits["fit"], saved)
    reference_id = "bm25-whole-k10-off"
    fitted["reference_budget_ns"] = statistics.median(row["actual_p95_ns"] for row in fit_timings
                                                     if row["design_id"] == reference_id)
    calibration_saved = rankings(indexes, splits["calibration"], queries)
    save(PRIVATE / "calibration-rankings.json", calibration_saved)
    calibration_windows, calibration_timings = measure_stage("calibration", indexes, queries,
                                                             splits["calibration"], calibration_saved)
    prediction_rows = predict_rows(calibration_windows, indexes, queries, fitted)
    lookup = {(row["window_id"], row["design_id"]): row for row in prediction_rows}
    ratios = defaultdict(list)
    for row in calibration_timings:
        prediction = lookup[row["window_id"], row["design_id"]]["predicted_p95_ns"]
        ratios[row["window_id"]].append(row["actual_p95_ns"] / prediction)
    fitted["upper_factor"], fitted["bound_rank"] = upper_factor(list(ratios.values()))
    fitted["calibration_maxima"] = {key: max(values) for key, values in ratios.items()}
    fitted["calibration_finished"] = stamp()
    fitted["reference_budget_ms"] = fitted["reference_budget_ns"] / 1e6
    save(PRIVATE / "fitted.json", fitted)
    save(ROOT / "results/calibration-freeze.json", {
        "protocol_sha256": fitted["protocol_sha256"], "source_sha256": fitted["source_sha256"],
        "fitted_sha256": digest(PRIVATE / "fitted.json"), "at": stamp(), "test_started": False,
        "upper_factor": fitted["upper_factor"], "bound_rank": fitted["bound_rank"],
        "calibration_unique_windows": len(ratios), "reference_budget_ns": fitted["reference_budget_ns"],
        "split_counts": {key: len(ids) for key, ids in splits.items()}})
    print("Calibration frozen before any test ranking or timing.", flush=True)


def evaluate():
    frozen = json.loads((ROOT / "results/calibration-freeze.json").read_text())
    assert digest(PRIVATE / "fitted.json") == frozen["fitted_sha256"]
    assert digest(ROOT / "PROTOCOL.md") == frozen["protocol_sha256"]
    fitted = json.loads((PRIVATE / "fitted.json").read_text())
    corpus, queries, qrels, splits = load()
    assert splits == fitted["splits"]
    indexes = pickle.loads((PRIVATE / "indexes.pkl").read_bytes())
    save(ROOT / "results/test-start.json", {"at": stamp(), "fitted_sha256": frozen["fitted_sha256"],
                                          "protocol_sha256": frozen["protocol_sha256"]})
    saved = rankings(indexes, splits["test"], queries)
    save(PRIVATE / "test-rankings.json", saved)
    test_windows, timings = measure_stage("test", indexes, queries, splits["test"], saved)
    predictions = predict_rows(test_windows, indexes, queries, fitted)
    grouped = defaultdict(list)
    for row in timings:
        grouped[row["window_id"], row["design_id"]].append(row["actual_p95_ns"])
    window_map = {window["window_id"]: window for window in test_windows}
    for row in predictions:
        design = next(d for d in DESIGNS if d.id == row["design_id"])
        values = grouped[row["window_id"], row["design_id"]]
        window = window_map[row["window_id"]]
        row.update({"actual_p95_ns": statistics.median(values), "p95_min_ns": min(values),
                    "p95_max_ns": max(values), "pattern": window["pattern"], "cohort": window["cohort"],
                    "actual_recall": statistics.mean(recall(saved[design.index_id][q][:design.depth], qrels[q])
                                                     for q in window["query_ids"])})
    save(ROOT / "results/window-designs.json", predictions)
    quality = []
    for design in DESIGNS:
        quality.append({"design_id": design.id, "recall": statistics.mean(recall(saved[design.index_id][q][:design.depth], qrels[q]) for q in splits["test"]),
                        "ndcg": statistics.mean(ndcg(saved[design.index_id][q][:design.depth], qrels[q], design.depth) for q in splits["test"])})
    save(ROOT / "results/test-quality.json", quality)
    save(ROOT / "results/test-windows.json", test_windows)
    fit_saved = json.loads((PRIVATE / "fit-rankings.json").read_text())
    fit_fixed_candidates = []
    fit_observations = [json.loads(line) for line in (PRIVATE / "fit-timings.jsonl").read_text().splitlines()]
    for design in DESIGNS:
        fit_fixed_candidates.append({"design_id": design.id,
                                     "predicted_p95_ns": statistics.median(row["actual_p95_ns"] for row in fit_observations if row["design_id"] == design.id),
                                     "predicted_recall": statistics.mean(recall(fit_saved[design.index_id][q][:design.depth], qrels[q]) for q in splits["fit"])})
    fixed = choose(fit_fixed_candidates, fitted["reference_budget_ns"])
    policies, frontiers = [], {}
    for window in test_windows:
        points = [row for row in predictions if row["window_id"] == window["window_id"]]
        frontiers[window["window_id"]] = pareto(points)
        for scale in (.5, 1, 2):
            budget = fitted["reference_budget_ns"] * scale
            selections = {"fixed-bm25": "bm25-whole-k10-off", "fit-fixed": fixed,
                          "point": choose(points, budget), "conservative": choose(points, budget, fitted["upper_factor"]),
                          "oracle": oracle(points, budget)}
            for seed in range(32):
                subset = random.Random(seed).sample(points, 6)
                selections[f"random-{seed:02d}"] = choose(subset, budget)
            for policy, selected in selections.items():
                point = next((row for row in points if row["design_id"] == selected), None)
                oracle_id = selections["oracle"]
                best = next((row for row in points if row["design_id"] == oracle_id), None)
                policies.append({"window_id": window["window_id"], "pattern": window["pattern"], "cohort": window["cohort"],
                                 "budget_scale": scale, "budget_ns": budget, "policy": policy, "design_id": selected,
                                 "accepted": selected is not None, "violation": bool(point and point["actual_p95_ns"] > budget),
                                 "actual_recall": point["actual_recall"] if point else None,
                                 "actual_p95_ns": point["actual_p95_ns"] if point else None,
                                 "oracle_quality_regret": max(0, best["actual_recall"] - point["actual_recall"]) if best and point else None})
    save(ROOT / "results/policy-decisions.json", policies)
    save(ROOT / "results/frontiers.json", frontiers)
    print("Held-out evaluation complete; frozen algorithms were not changed.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("calibrate", "test"))
    options = parser.parse_args()
    calibrate() if options.stage == "calibrate" else evaluate()
