"""Independently recompute saved decisions and metrics; never imports study functions."""

from collections import Counter, OrderedDict, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import pickle
import random
import re
import statistics

ROOT = Path(__file__).resolve().parents[1]
CHECKS = Counter()


def read(path):
    return json.loads((ROOT / path).read_text())


def near(actual, expected, tolerance=1e-9):
    assert math.isclose(actual, expected, rel_tol=tolerance, abs_tol=tolerance), (actual, expected)
    CHECKS["numeric_values"] += 1


def percentile(values):
    ordered = sorted(values)
    return ordered[(95 * len(ordered) + 99) // 100 - 1]


def metadata(design_id):
    ranker, unit, depth, cache = design_id.split("-")
    return ranker, unit, int(depth[1:]), cache == "lru128"


def score(ranking, relevant, depth):
    returned = [row[0] for row in ranking[:depth]]
    recalled = len(set(returned) & relevant) / len(relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), depth)))
    ndcg = sum(1 / math.log2(i + 2) for i, doc in enumerate(returned) if doc in relevant) / ideal
    return recalled, ndcg


def select(candidates, budget, multiplier=1, allowed=None):
    feasible = [row for row in candidates if row["predicted_p95_ns"] * multiplier <= budget
                and (allowed is None or row["design_id"] in allowed)]
    if not feasible:
        return None
    quality = max(row["predicted_recall"] for row in feasible)
    tied = [row for row in feasible if row["predicted_recall"] == quality]
    return sorted(tied, key=lambda row: (row["predicted_p95_ns"], row["design_id"]))[0]["design_id"]


def naive_rank(corpus, query, ranker, chunk):
    bags = []
    for doc, row in corpus.items():
        title = re.findall(r"\w+", row["title"].lower())
        abstract = re.findall(r"\w+", row["text"].lower())
        pieces = [abstract] if not chunk else [abstract[i:i + chunk] for i in range(0, len(abstract), chunk)] or [[]]
        bags.extend((doc, Counter(title + piece)) for piece in pieces)
    df = Counter(term for _, bag in bags for term in bag)
    n = len(bags)
    avg = sum(sum(bag.values()) for _, bag in bags) / n
    terms = Counter(re.findall(r"\w+", query.lower()))
    if ranker == "tfidf":
        query_weights = {term: (1 + math.log(count)) * (math.log((n + 1) / (df[term] + 1)) + 1) for term, count in terms.items()}
        query_norm = math.sqrt(sum(value ** 2 for value in query_weights.values())) or 1
    scored = {}
    for doc, bag in bags:
        if ranker == "bm25":
            length = sum(bag.values())
            value = sum(count * math.log(1 + (n - df[term] + .5) / (df[term] + .5)) * 2.2 * bag[term]
                        / (bag[term] + 1.2 * (.25 + .75 * length / avg)) for term, count in terms.items() if term in bag)
        else:
            weights = {term: (1 + math.log(count)) * (math.log((n + 1) / (df[term] + 1)) + 1) for term, count in bag.items()}
            norm = math.sqrt(sum(value ** 2 for value in weights.values())) or 1
            value = sum(query_weights[term] * weights.get(term, 0) for term in query_weights) / (norm * query_norm)
        if value > 0:
            scored[doc] = max(scored.get(doc, 0), value)
    return sorted(scored.items(), key=lambda row: (-row[1], row[0]))[:10]


def forecast(design_id, sequence, queries, indexes, fitted):
    ranker, unit, _, caching = metadata(design_id)
    index = indexes[f"{ranker}-{unit}"]
    weights = fitted["coefficients"][f"{ranker}-{unit}"]
    cache, predictions = OrderedDict(), []
    for q in sequence:
        text = queries[q]
        if caching and text in cache:
            predictions.append(fitted["hit_ns"])
            cache.move_to_end(text)
        else:
            words = re.findall(r"\w+", text.lower())
            lengths = [len(index.postings.get(term, [])) for term in set(words)]
            features = [1, math.log(1 + len(words)), math.log(1 + len(set(words))),
                        math.log(1 + sum(lengths)), math.log(1 + max(lengths, default=0))]
            prediction = math.exp(sum(weights[i] * features[i] for i in range(5)))
            predictions.append(max(1, prediction))
            if caching:
                cache[text] = True
                if len(cache) > 128:
                    cache.popitem(last=False)
    return percentile(predictions)


def main():
    for line in (ROOT / "FROZEN_FILES.sha256").read_text().splitlines():
        expected, path = line.split("  ")
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == expected, path
        CHECKS["frozen_files"] += 1
    manifest = read("results/source-manifest.json")
    assert hashlib.sha256((ROOT / "data/scifact.zip").read_bytes()).hexdigest() == manifest["sha256"]
    for row in manifest["files"]:
        assert hashlib.sha256((ROOT / "data" / row["path"]).read_bytes()).hexdigest() == row["sha256"]
        CHECKS["source_members"] += 1
    queries = {row["_id"]: row["text"] for row in map(json.loads, (ROOT / "data/scifact/queries.jsonl").read_text().splitlines())}
    qrels = defaultdict(set)
    for split in ("train", "test"):
        for row in csv.DictReader((ROOT / f"data/scifact/qrels/{split}.tsv").open(), delimiter="\t"):
            if int(row["score"]) > 0:
                qrels[row["query-id"]].add(row["corpus-id"])
    fitted = read("results/private/fitted.json")
    indexes = pickle.loads((ROOT / "results/private/indexes.pkl").read_bytes())
    freeze = read("results/calibration-freeze.json")
    assert hashlib.sha256((ROOT / "results/private/fitted.json").read_bytes()).hexdigest() == freeze["fitted_sha256"]
    assert read("results/test-start.json")["at"] >= freeze["at"]
    splits = fitted["splits"]
    assert {key: len(ids) for key, ids in splits.items()} == {"fit": 500, "calibration": 307, "test": 300}
    normalized = {s: {" ".join(re.findall(r"\w+", queries[q].lower())) for q in ids} for s, ids in splits.items()}
    for a, b in (("fit", "calibration"), ("fit", "test"), ("calibration", "test")):
        assert not set(splits[a]) & set(splits[b])
        assert not normalized[a] & normalized[b]
    for split in ("calibration", "test"):
        assert len({queries[q] for q in splits[split]}) == len(splits[split])
    all_saved, all_timings = {}, {}
    for split in splits:
        saved = read(f"results/private/{split}-rankings.json")
        stage_windows = read(f"results/private/{split}-windows.json")
        windows = {w["window_id"]: w for w in stage_windows}
        rows = [json.loads(line) for line in (ROOT / f"results/private/{split}-timings.jsonl").read_text().splitlines()]
        assert len(rows) == (40 * 24 if split == "fit" else 24 * 3 * 24)
        assert len({(r["window_id"], r["design_id"], r["repeat"]) for r in rows}) == len(rows)
        for row in rows:
            _, _, _, caching = metadata(row["design_id"])
            expected_hits, cache = [], OrderedDict()
            window = windows[row["window_id"]]
            assert len(row["nanoseconds"]) == len(row["hits"]) == len(window["query_ids"]) == 128
            assert min(row["nanoseconds"]) > 0
            assert row["start"] <= row["end"]
            for q in window["query_ids"]:
                text = queries[q]
                hit = caching and text in cache
                expected_hits.append(bool(hit))
                if caching:
                    cache[text] = True
                    cache.move_to_end(text)
                    if len(cache) > 128:
                        cache.popitem(last=False)
            assert row["hits"] == expected_hits
            assert row["actual_p95_ns"] == percentile(row["nanoseconds"])
            CHECKS["timed_design_repeats"] += 1
            CHECKS["timed_requests"] += 128
        all_saved[split], all_timings[split] = saved, rows
    fit_rankings = all_saved["fit"]
    for design_id, values in fitted["quality"].items():
        ranker, unit, depth, _ = metadata(design_id)
        groups = defaultdict(list)
        for q in splits["fit"]:
            length = len(re.findall(r"\w+", queries[q].lower()))
            b = 0 if length <= 12 else 1 if length <= 24 else 2
            groups[b].append(score(fit_rankings[f"{ranker}-{unit}"][q], qrels[q], depth)[0])
        all_values = [value for group in groups.values() for value in group]
        for b, value in enumerate(values):
            near(value, statistics.mean(groups[b] or all_values))
    reference = statistics.median(r["actual_p95_ns"] for r in all_timings["fit"] if r["design_id"] == "bm25-whole-k10-off")
    near(reference, fitted["reference_budget_ns"])
    fixed_candidates = []
    for design_id in fitted["quality"]:
        ranker, unit, depth, _ = metadata(design_id)
        fixed_candidates.append({"design_id": design_id,
                                 "predicted_p95_ns": statistics.median(r["actual_p95_ns"] for r in all_timings["fit"] if r["design_id"] == design_id),
                                 "predicted_recall": statistics.mean(score(fit_rankings[f"{ranker}-{unit}"][q], qrels[q], depth)[0] for q in splits["fit"])})
    fixed_design = select(fixed_candidates, reference)
    assert len(fitted["calibration_maxima"]) == 24
    calibration_windows = {w["window_id"]: w for w in read("results/private/calibration-windows.json")}
    calibration_predictions = {}
    ratios = defaultdict(list)
    for row in all_timings["calibration"]:
        key = row["window_id"], row["design_id"]
        if key not in calibration_predictions:
            calibration_predictions[key] = forecast(row["design_id"], calibration_windows[row["window_id"]]["query_ids"], queries, indexes, fitted)
        ratios[row["window_id"]].append(row["actual_p95_ns"] / calibration_predictions[key])
    for key, values in ratios.items():
        assert len(values) == 24 * 3
        near(fitted["calibration_maxima"][key], max(values))
    maxima = sorted(fitted["calibration_maxima"].values())
    near(fitted["upper_factor"], max(1, maxima[22]))
    assert fitted["bound_rank"] == 23
    points = read("results/window-designs.json")
    assert len(points) == 576
    test_windows = {w["window_id"]: w for w in read("results/test-windows.json")}
    for point in points:
        ranker, unit, depth, _ = metadata(point["design_id"])
        near(point["predicted_p95_ns"], forecast(point["design_id"], test_windows[point["window_id"]]["query_ids"], queries, indexes, fitted))
        raw = [r["actual_p95_ns"] for r in all_timings["test"] if r["window_id"] == point["window_id"] and r["design_id"] == point["design_id"]]
        near(point["actual_p95_ns"], statistics.median(raw))
        near(point["p95_min_ns"], min(raw))
        near(point["p95_max_ns"], max(raw))
        actual = statistics.mean(score(all_saved["test"][f"{ranker}-{unit}"][q], qrels[q], depth)[0] for q in test_windows[point["window_id"]]["query_ids"])
        near(actual, point["actual_recall"])
    for row in read("results/test-quality.json"):
        ranker, unit, depth, _ = metadata(row["design_id"])
        outcomes = [score(all_saved["test"][f"{ranker}-{unit}"][q], qrels[q], depth) for q in splits["test"]]
        near(row["recall"], statistics.mean(r[0] for r in outcomes))
        near(row["ndcg"], statistics.mean(r[1] for r in outcomes))
    frontiers = read("results/frontiers.json")
    for window_id in test_windows:
        candidates = [p for p in points if p["window_id"] == window_id]
        expected = {p["design_id"] for p in candidates if not any(
            q["actual_p95_ns"] <= p["actual_p95_ns"] and q["actual_recall"] >= p["actual_recall"]
            and (q["actual_p95_ns"] < p["actual_p95_ns"] or q["actual_recall"] > p["actual_recall"])
            for q in candidates)}
        assert set(frontiers[window_id]) == expected
        CHECKS["measured_frontiers"] += 1
    for decision in read("results/policy-decisions.json"):
        candidates = [p for p in points if p["window_id"] == decision["window_id"]]
        selected_id = decision["design_id"]
        policy = decision["policy"]
        if policy in ("point", "conservative"):
            assert selected_id == select(candidates, decision["budget_ns"], fitted["upper_factor"] if policy == "conservative" else 1)
        elif policy.startswith("random-"):
            seed = int(policy.split("-")[1])
            allowed = [p["design_id"] for p in random.Random(seed).sample(candidates, 6)]
            assert selected_id == select(candidates, decision["budget_ns"], allowed=allowed)
        elif policy == "oracle":
            feasible = [p for p in candidates if p["actual_p95_ns"] <= decision["budget_ns"]]
            expected = sorted(feasible, key=lambda p: (-p["actual_recall"], p["actual_p95_ns"], p["design_id"]))[0]["design_id"] if feasible else None
            assert selected_id == expected
        elif policy == "fixed-bm25":
            assert selected_id == "bm25-whole-k10-off"
        elif policy == "fit-fixed":
            assert selected_id == fixed_design
        else:
            raise AssertionError(f"Unknown policy {policy}")
        chosen = next((p for p in candidates if p["design_id"] == selected_id), None)
        assert decision["accepted"] == (chosen is not None)
        assert decision["violation"] == bool(chosen and chosen["actual_p95_ns"] > decision["budget_ns"])
        if chosen:
            near(decision["actual_recall"], chosen["actual_recall"])
            feasible = [p for p in candidates if p["actual_p95_ns"] <= decision["budget_ns"]]
            if feasible:
                near(decision["oracle_quality_regret"], max(0, max(p["actual_recall"] for p in feasible) - chosen["actual_recall"]))
            else:
                assert decision["oracle_quality_regret"] is None
        CHECKS["policy_decisions"] += 1
    corpus = {row["_id"]: row for row in map(json.loads, (ROOT / "data/scifact/corpus.jsonl").read_text().splitlines())}
    for q in splits["test"][:2]:
        for ranker in ("bm25", "tfidf"):
            for chunk in (0, 128, 64):
                independent = naive_rank(corpus, queries[q], ranker, chunk)
                key = f"{ranker}-{'whole' if not chunk else chunk}"
                saved = all_saved["test"][key][q]
                assert [r[0] for r in independent] == [r[0] for r in saved], (q, ranker, chunk)
                for left, right in zip(independent, saved):
                    near(left[1], right[1], 1e-8)
                CHECKS["naive_unit_scan_rankings"] += 1
    result = {"passed": True, "checks": dict(CHECKS), "scope": "Raw hashes, frozen implementation, exact-text split/cache isolation, per-request p95, fit quality, budget/bound, held-out quality/decisions and independent naive scoring for two actual queries on all six indexes."}
    (ROOT / "results/validation.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
