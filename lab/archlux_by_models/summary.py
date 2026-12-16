"""Summarise the benchmark JSONs into ``results/realistic.md`` and ``results/defects.md``."""

import json
import statistics
from collections import Counter
from pathlib import Path

RESULTS = Path(__file__).parent / "results"
MODES = {
    "oracle_67": "labels given, clean PNG",
    "oracle_67_webp50": "labels given, WebP q50",
    "none_67": "no text, clean PNG",
    "none_67_webp50": "no text, WebP q50",
}


def row(name, label):
    cases = json.loads((RESULTS / f"realistic_{name}.json").read_text())
    ok = [c for c in cases if "error" not in c]
    rooms = sum(c["rooms"] for c in ok)
    return (
        f"| {label} | {statistics.mean(c['score'] for c in cases):.2f} "
        f"| {sum(c['found'] for c in ok)}/{rooms} | {statistics.mean(c['mean_iou'] for c in ok):.3f} "
        f"| {sum(c['types_ok'] for c in ok)}/{rooms} | {sum(c['valid'] for c in ok)}/{len(cases)} "
        f"| {sum(c['extra'] for c in ok)} |"
    )


def confusions(name):
    cases = json.loads((RESULTS / f"realistic_{name}.json").read_text())
    wrong = Counter(
        f"{d['room']} -> {d['read_type']}"
        for c in cases
        for d in c.get("detail", [])
        if not d["type_ok"]
    )
    return [f"- {pair}: {n}" for pair, n in wrong.most_common()]


def main():
    lines = [
        "# Realistic builder plans: archlux reading benchmark",
        "",
        "40 plans (8 templates x 5 seeds) from `housegen.py`, drawn by `builder_style.py` at",
        "67 px/m like a French builder's plan. Reproduce with `realistic_bench.py` then this script.",
        "",
        "| Mode | Score /10 | Rooms found | Mean IoU | Types right | Certified | Extra rooms |",
        "|---|--:|--:|--:|--:|--:|--:|",
        *(row(name, label) for name, label in MODES.items()),
        "",
        "## Type confusions without text (clean PNG)",
        "",
        *confusions("none_67"),
    ]
    (RESULTS / "realistic.md").write_text("\n".join(lines) + "\n")
    (RESULTS / "defects.md").write_text("\n".join(defect_lines()) + "\n")


def defect_lines():
    cases = json.loads((RESULTS / "defects.json").read_text())
    kinds = Counter(d for c in cases for d, _ in c["defects"])
    before = sum(len(c["under_min_before"]) for c in cases)
    after = sum(len(c["under_min_after"]) for c in cases)
    hits = [tuple(map(int, c["openings"].split(" ")[0].split("/"))) for c in cases]
    rows = [
        f"| [{c['plan']}](figures/defects/{c['plan']}.svg) | {c['score']:.2f} | {c['rooms']} "
        f"| {c['openings']} | {len(c['under_min_before'])} -> {len(c['under_min_after'])} "
        f"| {'yes' if c['certified'] else 'no'} | {'; '.join(c['corrections']) or '-'} |"
        for c in cases
    ]
    return [
        "# Sixty realistic plans with drafting defects: archlux reads, corrects, redraws",
        "",
        f"{len(cases)} plans from `housegen.py` (8 templates), drawn by `builder_style.py` like a",
        "French builder's plan, with defects from `defects.py`: "
        + ", ".join(f"{k.removeprefix('small_')} too small x{n}" for k, n in kinds.most_common())
        + f"; {sum(not c['defects'] for c in cases)} plans have none injected. Reproduce with",
        "`defect_bench.py` then `summary.py`. Each figure shows the image (left) and archlux's",
        "certified correction redrawn in the same style, doors and windows included (right).",
        "",
        f"- Mean grade: **{statistics.mean(c['score'] for c in cases):.2f} / 10**",
        f"- Rooms under their legal minimum: {before} read, {after} left after archlux",
        f"- Doors and windows read: {sum(h for h, _ in hits)}/{sum(t for _, t in hits)}",
        f"- Certified: {sum(c['certified'] for c in cases)}/{len(cases)}",
        "",
        "| Plan | Grade | Rooms found | Openings | Under minimum | Certified | Corrections (axis m2) |",
        "|---|--:|--:|--:|--:|--:|---|",
        *rows,
    ]


if __name__ == "__main__":
    main()
