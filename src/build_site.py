"""Build the static application from public, validated numeric exports."""

from collections import defaultdict
from dataclasses import asdict
import hashlib
import html
import json
from pathlib import Path
import re

from retrieval import DESIGNS

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / "results" / name).read_text())


def choices(name, options, selected):
    return "".join(f'<label><input type="radio" name="{name}" value="{key}" {"checked" if str(key) == str(selected) else ""}><span>{label}</span></label>' for key, label in options)


def page_css():
    css = (ROOT / "website/styles.css").read_text()
    faces = []
    for family in ("bricolage-grotesque", "manrope"):
        css = re.sub(r'@import url\("fonts/' + family + r'/font-face.css"\);\s*', "", css)
        face = (ROOT / f"website/fonts/{family}/font-face.css").read_text()
        faces.append(face.replace('url("./', f'url("fonts/{family}/'))
    return "\n".join(faces) + "\n" + css


def main():
    summary = read("summary.json")
    primary = summary["primary"]
    point, upper = summary["policies"]["1"]["point"], summary["policies"]["1"]["conservative"]
    payload = {"designs": [{**asdict(design), "id": design.id, "index_id": design.index_id} for design in DESIGNS],
               "points": read("window-designs.json"), "windows": read("test-windows.json"),
               "frontiers": read("frontiers.json"), "quality": read("test-quality.json"),
               "query_features": read("test-query-features.json")}
    data_bytes = (json.dumps(payload, separators=(",", ":")) + "\n").encode()
    (ROOT / "website/data.json").write_bytes(data_bytes)
    version = hashlib.sha256(data_bytes + (ROOT / "results/test-replays.jsonl").read_bytes()).hexdigest()[:12]
    traces = defaultdict(list)
    for line in (ROOT / "results/test-replays.jsonl").read_text().splitlines():
        row = json.loads(line)
        traces[row["window_id"]].append(row)
    trace_dir = ROOT / "website/traces"
    trace_dir.mkdir(exist_ok=True)
    for key, rows in traces.items():
        (trace_dir / f"{key}.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    small_summary = {key: summary[key] for key in ("reference_budget_ns", "upper_factor", "repo", "primary")}
    small_summary["data_version"] = version
    definitions = [
        ("ranker", "Ranker", [("bm25", "BM25"), ("tfidf", "TF-IDF")], "bm25"),
        ("chunk", "Retrieval unit", [(0, "Whole"), (128, "128 tokens"), (64, "64 tokens")], 0),
        ("depth", "Document depth", [(5, "Top 5"), (10, "Top 10")], 10),
        ("cache", "Reuse policy", [(0, "Off"), (128, "LRU 128")], 128),
    ]
    controls = "".join(f'<fieldset><legend>{label}</legend><div class="choices">{choices(name, values, selected)}</div></fieldset>' for name, label, values, selected in definitions)
    delta = primary["joint_recall_delta"]
    criteria = [
        ("At least 10 pp fewer unconditional violations", f'{primary["violation_reduction"] * 100:.1f} pp', "violation_reduction"),
        ("At least 80% selection coverage", f'{upper["coverage"] * 100:.1f}%', "coverage"),
        ("No more than 2 pp recall loss on jointly accepted windows", f'{delta * 100:+.1f} pp' if delta is not None else "Undefined", "joint_recall"),
    ]
    criteria_html = "".join(f'<div class="criterion"><span>{label}</span><span>{value} · {"Met" if primary["criteria"][key] else "Not met"}</span></div>' for label, value, key in criteria)
    outcome_rows = ""
    for key, label, field in [("accepted", "Windows accepted", "coverage"), ("violations", "Over-budget accepted windows", "unconditional_violation_rate")]:
        outcome_rows += '<div class="outcome-row">'
        for metrics, rule, cls in [(point, "Point estimate", "point"), (upper, "Upper estimate", "")]:
            outcome_rows += f'<div><small>{rule} · {label.lower()}</small><strong>{metrics[key]} / 24</strong><div class="bar-track"><div class="bar-fill {cls}" style="--width:{metrics[field] * 100:.3f}%"></div></div></div>'
        outcome_rows += '</div>'
    short = "The conservative rule met its local target." if primary["positive"] else "The conservative rule missed its target."
    context = f'At the frozen 1× budget, point selection accepted {point["accepted"]}/24 windows with {point["violations"]} over-budget choices; the upper rule accepted {upper["accepted"]}/24 with {upper["violations"]}.'
    long = f'The upper rule accepted {upper["accepted"]} of 24 windows and made {upper["violations"]} over-budget choices. ' + ("All three frozen criteria were met in this local study." if primary["positive"] else "It did not meet all three frozen criteria.")
    values = {"CSS": page_css(), "EDITOR": (ROOT / "templates/editor.html").read_text(),
              "REPO": summary["repo"], "SUMMARY": json.dumps(small_summary, separators=(",", ":")).replace("</", "<\\/"),
              "FINDING_SHORT": html.escape(short), "FINDING_CONTEXT": html.escape(context), "FINDING_LONG": html.escape(long),
              "CRITERIA": criteria_html, "OUTCOME_ROWS": outcome_rows, "DESIGN_CONTROLS": controls,
              "PATTERN_OPTIONS": choices("pattern", [("streaming", "Streaming"), ("recurring", "Recurring"), ("rotating", "Rotating"), ("long-tail", "Long tail")], "recurring"),
              "COHORT_OPTIONS": choices("cohort", [(i, str(i)) for i in range(1, 7)], 1),
              "REPEAT_OPTIONS": choices("repeat", [(i, str(i + 1)) for i in range(3)], 0)}
    template = (ROOT / "templates/index.html").read_text()
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    app_version = hashlib.sha256((ROOT / "website/app.js").read_bytes()).hexdigest()[:12]
    template = template.replace('src="app.js"', f'src="app.js?v={app_version}"')
    assert "{{" not in template
    (ROOT / "website/index.html").write_text(template)
    print(json.dumps({"designs": len(payload["designs"]), "windows": len(payload["windows"]),
                      "points": len(payload["points"]), "initial_data_bytes": len(data_bytes), "trace_files": len(traces)}))


if __name__ == "__main__":
    main()
