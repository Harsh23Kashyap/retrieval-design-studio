"""Cost prediction and constrained design selection, separate from measurement."""

from collections import OrderedDict
import math
import statistics
import numpy as np


def p95(values):
    if not values:
        raise ValueError("A percentile requires observations")
    return sorted(values)[math.ceil(.95 * len(values)) - 1]


def amdahl(parallel_fraction, cores):
    if not 0 <= parallel_fraction <= 1 or cores < 1:
        raise ValueError("Invalid Amdahl parameters")
    return 1 / (1 - parallel_fraction * (1 - 1 / cores))


def ridge_fit(features, nanoseconds):
    x, y = np.asarray(features, dtype=float), np.log(np.asarray(nanoseconds, dtype=float))
    penalty = np.eye(x.shape[1])
    penalty[0, 0] = 0
    return np.linalg.solve(x.T @ x + penalty, x.T @ y).tolist()


def predict_miss(coefficients, features):
    return max(1.0, math.exp(sum(a * b for a, b in zip(coefficients, features))))


def predict_window(design, query_ids, query_features, coefficients, hit_ns):
    cache, predictions = OrderedDict(), []
    for query_id in query_ids:
        if design.cache and query_id in cache:
            predictions.append(hit_ns)
            cache.move_to_end(query_id)
        else:
            predictions.append(predict_miss(coefficients, query_features[query_id]))
            if design.cache:
                cache[query_id] = True
                if len(cache) > design.cache:
                    cache.popitem(last=False)
    return p95(predictions)


def upper_factor(grouped_ratios):
    maxima = sorted(max(group) for group in grouped_ratios)
    rank = min(len(maxima), math.ceil((len(maxima) + 1) * .9))
    return max(1, maxima[rank - 1]), rank


def choose(candidates, budget, factor=1):
    feasible = [row for row in candidates if row["predicted_p95_ns"] * factor <= budget]
    if not feasible:
        return None
    return min(feasible, key=lambda row: (-row["predicted_recall"],
                                          row["predicted_p95_ns"] * factor, row["design_id"]))["design_id"]


def pareto(points):
    return [row["design_id"] for row in points if not any(
        other["actual_p95_ns"] <= row["actual_p95_ns"] and other["actual_recall"] >= row["actual_recall"]
        and (other["actual_p95_ns"] < row["actual_p95_ns"] or other["actual_recall"] > row["actual_recall"])
        for other in points)]


def oracle(points, budget):
    feasible = [row for row in points if row["actual_p95_ns"] <= budget]
    return min(feasible, key=lambda row: (-row["actual_recall"], row["actual_p95_ns"], row["design_id"]))["design_id"] if feasible else None


def summarize_repeats(rows):
    return {"actual_p95_ns": statistics.median(row["actual_p95_ns"] for row in rows),
            "p95_min_ns": min(row["actual_p95_ns"] for row in rows),
            "p95_max_ns": max(row["actual_p95_ns"] for row in rows)}
