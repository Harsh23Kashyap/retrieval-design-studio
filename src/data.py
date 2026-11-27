"""Source IDs and authored request schedules; no retrieval outcomes enter either."""

import csv
import hashlib
import json
from pathlib import Path
import random
import re

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = ("streaming", "recurring", "rotating", "long-tail")


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def load():
    base = ROOT / "data/scifact"
    corpus = {row["_id"]: row for row in jsonl(base / "corpus.jsonl")}
    queries = {row["_id"]: row["text"] for row in jsonl(base / "queries.jsonl")}
    qrels, split_ids = {}, {}
    for split in ("train", "test"):
        ids = set()
        with (base / f"qrels/{split}.tsv").open() as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                q, d = row["query-id"], row["corpus-id"]
                assert q in queries and d in corpus
                if int(row["score"]) > 0:
                    qrels.setdefault(q, set()).add(d)
                    ids.add(q)
        split_ids[split] = ids
    order = lambda ids: sorted(ids, key=lambda q: hashlib.sha256(f"stratos-v1:{q}".encode()).hexdigest())
    # Official training has two text duplicates of held-out queries; retain the test release.
    training = order(split_ids["train"] - {"871", "1291"})
    splits = {"fit": training[:500], "calibration": training[500:], "test": order(split_ids["test"])}
    assert len(splits["test"]) == 300 and len(corpus) == 5183 and len(queries) == 1109
    assert not (split_ids["train"] & split_ids["test"])
    normalized = {split: {" ".join(re.findall(r"\w+", queries[q].lower())) for q in ids}
                  for split, ids in splits.items()}
    for left, right in (("fit", "calibration"), ("fit", "test"), ("calibration", "test")):
        assert not normalized[left] & normalized[right], f"Duplicate query text: {left}/{right}"
    return corpus, queries, qrels, splits


def windows(split, ids):
    count = 10 if split == "fit" else 6
    result = []
    for cohort in range(count):
        pool = ids[cohort::count]
        assert len(pool) >= 32
        seed = int(hashlib.sha256(f"stratos-v1:{split}:{cohort}".encode()).hexdigest()[:16], 16)
        rng = random.Random(seed)
        pool = rng.sample(pool, len(pool))
        for pattern in PATTERNS:
            if pattern == "streaming":
                sequence = sum((rng.sample(pool[:32], 32) for _ in range(4)), [])
            elif pattern == "recurring":
                sequence = pool[:4] * 32
                rng.shuffle(sequence)
            elif pattern == "rotating":
                first, last = pool[:4] * 16, pool[4:8] * 16
                rng.shuffle(first)
                rng.shuffle(last)
                sequence = first + last
            else:
                sequence = [pool[i % 4] for i in range(102)] + pool[4:30]
                rng.shuffle(sequence)
            assert len(sequence) == 128
            result.append({"window_id": f"{split}-{cohort + 1:02d}-{pattern}", "split": split,
                           "cohort": cohort + 1, "pattern": pattern, "query_ids": sequence})
    return result
