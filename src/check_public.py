"""Check the public evidence bundle and generated app without downloading raw text."""

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_text())


def close(a, b):
    assert math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9), (a, b)


def quality(ranking, relevant, depth):
    ids = [row[0] for row in ranking[:depth]]
    recalled = len(set(ids) & set(relevant)) / len(relevant)
    discounted = sum(1 / math.log2(i + 2) for i, doc in enumerate(ids) if doc in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(depth, len(relevant))))
    return recalled, discounted / ideal


def main():
    for line in (ROOT / "FROZEN_FILES.sha256").read_text().splitlines():
        digest, name = line.split("  ")
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
    summary = read("results/summary.json")
    assert read("results/validation.json")["passed"]
    points = read("results/window-designs.json")
    windows = {w["window_id"]: w for w in read("results/test-windows.json")}
    outcomes = {r["query_id"]: r for r in map(json.loads, (ROOT / "results/test-query-outcomes.jsonl").read_text().splitlines())}
    assert len(points) == 576 and len(windows) == 24 and len(outcomes) == 300
    traces = defaultdict(list)
    requests = 0
    for row in map(json.loads, (ROOT / "results/test-replays.jsonl").read_text().splitlines()):
        assert set(row) == {"window_id", "design_id", "repeat", "nanoseconds", "hits"}
        assert len(row["nanoseconds"]) == len(row["hits"]) == 128
        assert min(row["nanoseconds"]) > 0
        traces[row["window_id"], row["design_id"]].append(sorted(row["nanoseconds"])[121])
        requests += 128
    assert len(traces) == 576 and requests == 221184
    for point in points:
        assert len(traces[point["window_id"], point["design_id"]]) == 3
        close(point["actual_p95_ns"], statistics.median(traces[point["window_id"], point["design_id"]]))
        ranker, unit, depth, _ = point["design_id"].split("-")
        scores = [quality(outcomes[q]["rankings"][f"{ranker}-{unit}"], outcomes[q]["relevant_document_ids"], int(depth[1:]))[0]
                  for q in windows[point["window_id"]]["query_ids"]]
        close(point["actual_recall"], statistics.mean(scores))
    for row in read("results/test-quality.json"):
        ranker, unit, depth, _ = row["design_id"].split("-")
        scores = [quality(outcome["rankings"][f"{ranker}-{unit}"], outcome["relevant_document_ids"], int(depth[1:])) for outcome in outcomes.values()]
        close(row["recall"], statistics.mean(value[0] for value in scores))
        close(row["ndcg"], statistics.mean(value[1] for value in scores))
    decisions = read("results/policy-decisions.json")
    for policy in ("point", "conservative"):
        rows = [r for r in decisions if r["budget_scale"] == 1 and r["policy"] == policy]
        assert len(rows) == 24
        aggregate = summary["policies"]["1"][policy]
        assert sum(r["accepted"] for r in rows) == aggregate["accepted"]
        assert sum(r["violation"] for r in rows) == aggregate["violations"]
    page = (ROOT / "website/index.html").read_text()
    assert "{{" not in page
    for identifier in ("ui-content", "ui-page-styles", "ui-edit-bar", "ui-editor-modal", "ui-toolbar", "studio-app"):
        assert len(re.findall(rf'id="{identifier}"', page)) == 1, identifier
    assert 'querySelector("head style")' not in page
    for path in re.findall(r'(?:src|href)="([^"]+)"', page):
        if path.startswith(("http", "#", "mailto:")):
            continue
        assert (ROOT / "website" / urlsplit(path).path).is_file(), path
    with tempfile.TemporaryDirectory() as directory:
        blocks = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", page, re.S)
        checked = 0
        for i, block in enumerate(blocks):
            if not block.strip() or block.strip().startswith('{"'):
                continue
            path = Path(directory) / f"inline-{i}.js"
            path.write_text(block)
            subprocess.run(["node", "--check", str(path)], check=True)
            checked += 1
    subprocess.run(["node", "--check", str(ROOT / "website/app.js")], check=True)
    website_data = read("website/data.json")
    assert website_data["points"] == points
    assert len(website_data["designs"]) == 24
    forbidden_keys = {"text", "title", "claim", "abstract", "original_prompt", "email", "token", "password"}
    def scan(value):
        if isinstance(value, dict):
            assert not set(value) & forbidden_keys, set(value) & forbidden_keys
            for child in value.values():
                scan(child)
        elif isinstance(value, list):
            for child in value:
                scan(child)
    scan(website_data)
    for path in (ROOT / "website/traces").glob("*.json"):
        scan(json.loads(path.read_text()))
    print(json.dumps({"public_checks": "passed", "test_queries": 300, "design_windows": 576,
                      "timed_requests": requests, "quality_rows": 24, "inline_scripts_checked": checked,
                      "scope": "Derived public bundle only; raw-source validator is a separate local run."}))


if __name__ == "__main__":
    main()
