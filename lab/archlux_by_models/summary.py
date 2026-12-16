"""Summarise the realistic benchmark JSONs into ``results/realistic.md``."""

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
        "30 plans (6 templates x 5 seeds) from `housegen.py`, drawn by `builder_style.py` at",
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


if __name__ == "__main__":
    main()
