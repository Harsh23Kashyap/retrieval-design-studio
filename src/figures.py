"""Standalone scientific figures from the frozen numeric results."""

import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]


def main():
    output = ROOT / "figures"
    output.mkdir(exist_ok=True)
    font_file = ROOT / "source/manrope.ttf"
    if not font_file.exists():
        font = TTFont(ROOT / "website/fonts/manrope/manrope-normal-200-800-latin.woff2")
        font.flavor = None
        font.save(font_file)
    font_manager.fontManager.addfont(font_file)
    plt.rcParams.update({"font.family": "Manrope", "font.size": 11, "svg.fonttype": "path",
                         "svg.hashsalt": "stratos-retrieval-design-v1", "axes.spines.top": False,
                         "axes.spines.right": False, "axes.labelcolor": "#362a30", "text.color": "#362a30",
                         "xtick.color": "#706269", "ytick.color": "#706269", "axes.edgecolor": "#93818a",
                         "figure.facecolor": "#fbf9fa", "axes.facecolor": "#fbf9fa"})
    rows = json.loads((ROOT / "results/test-quality.json").read_text())
    order = [f"{ranker}-{unit}" for ranker in ("bm25", "tfidf") for unit in ("whole", "128", "64")]
    figure, axis = plt.subplots(figsize=(9.8, 5.8))
    figure.subplots_adjust(left=.24, right=.91, bottom=.22, top=.78)
    for i, key in enumerate(order):
        five = next(row["recall"] for row in rows if row["design_id"] == f"{key}-k5-off") * 100
        ten = next(row["recall"] for row in rows if row["design_id"] == f"{key}-k10-off") * 100
        color = "#84243d" if key.startswith("bm25") else "#706269"
        axis.plot([five, ten], [5 - i, 5 - i], color=color, linewidth=2)
        axis.scatter([five], [5 - i], s=55, facecolors="#fbf9fa", edgecolors=color, linewidths=1.8, zorder=3)
        axis.scatter([ten], [5 - i], s=55, color=color, zorder=3)
        axis.text(ten + 1.3, 5 - i, f"{ten:.1f}%", va="center", fontsize=10, color=color)
    axis.set_yticks(list(range(5, -1, -1)), [key.replace("bm25", "BM25").replace("tfidf", "TF-IDF").replace("-whole", " / whole document").replace("-128", " / 128-token units").replace("-64", " / 64-token units") for key in order])
    axis.set_xlim(0, 106)
    axis.set_ylim(-.6, 5.6)
    axis.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    axis.set_xlabel("Recall of relevant documents across all 300 official test queries", labelpad=12)
    axis.grid(axis="x", color="#d6cbd0", linewidth=.7)
    axis.set_axisbelow(True)
    axis.spines["left"].set_visible(False)
    axis.tick_params(axis="y", length=0, pad=12)
    figure.text(.07, .94, "Granularity changes what is found", fontsize=20, fontweight="semibold")
    figure.text(.07, .87, "Open circles: top 5 documents. Filled circles: top 10. Cache does not change ranking quality.", fontsize=11)
    figure.text(.07, .055, "Independent SciFact retrieval study · no stemming or stopword removal · document-max chunk scoring", fontsize=9, color="#706269")
    write_figure(figure, output / "retrieval-quality")
    plt.close(figure)

    points = json.loads((ROOT / "results/window-designs.json").read_text())
    figure, axis = plt.subplots(figsize=(8.8, 6.2))
    figure.subplots_adjust(left=.14, right=.92, bottom=.23, top=.78)
    x = [row["predicted_p95_ns"] / 1e6 for row in points]
    y = [row["actual_p95_ns"] / 1e6 for row in points]
    axis.scatter(x, y, s=18, color="#84243d", alpha=.4, linewidths=0)
    low, high = min(x + y) / 2, max(x + y) * 2
    axis.plot([low, high], [low, high], color="#706269", linewidth=1.2, linestyle="--")
    axis.set_xscale("log")
    axis.set_yscale("log")
    axis.set_xlim(low, high)
    axis.set_ylim(low, high)
    axis.set_xlabel("Point-forecast p95 (ms, log scale)", labelpad=12)
    axis.set_ylabel("Measured p95 (ms, log scale)", labelpad=12)
    axis.grid(which="major", color="#d6cbd0", linewidth=.7)
    axis.set_axisbelow(True)
    figure.text(.08, .94, "Where the point estimate misses", fontsize=20, fontweight="semibold")
    figure.text(.08, .87, "576 design/window pairs; actual p95 is the median of three repeated measurements.", fontsize=11)
    figure.text(.08, .055, "Above the dashed identity line: underprediction. Repeated windows share query cohorts; no significance claim.", fontsize=9, color="#706269")
    write_figure(figure, output / "latency-prediction")
    plt.close(figure)
    manifest = {"matplotlib": matplotlib.__version__, "source_sha256": {
        name: hashlib.sha256((ROOT / "results" / name).read_bytes()).hexdigest()
        for name in ("test-quality.json", "window-designs.json")},
        "figures": [path.name for path in sorted(output.iterdir()) if path.suffix in {".svg", ".pdf", ".png"}]}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


def write_figure(figure, destination):
    figure.savefig(destination.with_suffix(".svg"), format="svg", metadata={"Date": None})
    figure.savefig(destination.with_suffix(".pdf"), format="pdf", metadata={"CreationDate": None, "ModDate": None})
    figure.savefig(destination.with_suffix(".png"), format="png", dpi=150)
    svg = destination.with_suffix(".svg")
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines()) + "\n")


if __name__ == "__main__":
    main()
