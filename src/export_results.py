"""Export derived numeric evidence; full claim/abstract text stays local."""

import json
import pickle
from pathlib import Path

from retrieval import tokens

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_text())


def write(path, value):
    (ROOT / path).write_text(json.dumps(value, separators=(",", ":")) + "\n")


def main():
    assert read("results/validation.json")["passed"]
    fitted = read("results/private/fitted.json")
    indexes = pickle.loads((ROOT / "results/private/indexes.pkl").read_bytes())
    queries = {row["_id"]: row["text"] for row in map(json.loads, (ROOT / "data/scifact/queries.jsonl").read_text().splitlines())}
    model = {key: fitted[key] for key in ("coefficients", "hit_ns", "quality", "upper_factor", "bound_rank", "reference_budget_ns", "calibration_maxima", "indexes")}
    write("results/model.json", model)
    for split in ("calibration", "test"):
        records = []
        for line in (ROOT / f"results/private/{split}-timings.jsonl").read_text().splitlines():
            row = json.loads(line)
            records.append({key: row[key] for key in ("window_id", "design_id", "repeat", "nanoseconds", "hits")})
        with (ROOT / f"results/{split}-replays.jsonl").open("w") as stream:
            for row in records:
                stream.write(json.dumps(row, separators=(",", ":")) + "\n")
        if split == "calibration":
            write("results/calibration-windows.json", read("results/private/calibration-windows.json"))
    ids = fitted["splits"]["calibration"] + fitted["splits"]["test"]
    write("results/prediction-inputs.json", {key: {q: index.features(queries[q]) for q in ids} for key, index in indexes.items()})
    write("results/test-query-features.json", {q: {"tokens": len(tokens(queries[q]))} for q in fitted["splits"]["test"]})
    import csv
    from collections import defaultdict
    judgments = defaultdict(list)
    for row in csv.DictReader((ROOT / "data/scifact/qrels/test.tsv").open(), delimiter="\t"):
        if int(row["score"]) > 0:
            judgments[row["query-id"]].append(row["corpus-id"])
    rankings = read("results/private/test-rankings.json")
    with (ROOT / "results/test-query-outcomes.jsonl").open("w") as stream:
        for q in fitted["splits"]["test"]:
            stream.write(json.dumps({"query_id": q, "relevant_document_ids": sorted(judgments[q]),
                                     "rankings": {key: rows[q] for key, rows in rankings.items()}}, separators=(",", ":")) + "\n")
    print("Exported derived features, IDs, rankings and timings. Claim/abstract text excluded.")


if __name__ == "__main__":
    main()
