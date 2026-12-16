"""The frozen preregistrations quote the sample sizes their script computes (PLAN.md 6.0).

``experiments/prereg_power.py`` derives every phase-6 sample size from
``archlux.bench.stats.power``; each file of ``docs/preregistration/`` quotes the line it
prints. A size that drifts from its computation fails here.
"""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "6.1": "6.1-per-room-surrogate.md",
    "6.3": "6.3-surrogate-vs-baselines.md",
    "6.4": "6.4-coverage-under-selection.md",
    "6.6": "6.6-active-learning.md",
}


def test_each_preregistration_quotes_its_computed_sample_size(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(ROOT)
    runpy.run_path(str(ROOT / "experiments" / "prereg_power.py"), run_name="__main__")
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines] == list(FILES)
    for line in lines:
        text = (ROOT / "docs" / "preregistration" / FILES[line.split()[0]]).read_text("utf-8")
        assert line in " ".join(text.split()), line


@pytest.mark.parametrize("name", sorted(FILES.values()))
def test_each_preregistration_is_frozen_and_fills_the_template(name: str) -> None:
    text = (ROOT / "docs" / "preregistration" / name).read_text("utf-8")
    assert "**Frozen on**: 2026-12-16" in text
    for field in ("Hypothesis", "Primary metric", "Statistical test", "Sample size"):
        assert f"**{field}**" in text, field
    for field in ("Seeds and split", "Success criterion", "What a failure", "Script"):
        assert f"**{field}" in text, field
