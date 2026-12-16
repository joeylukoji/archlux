"""The related-work draft and the bibliography of the paper stay in step (OUTLINE item 8).

Every Pandoc citation ``[@key]`` of ``paper/related_work/RELATED_WORK.md`` must resolve in
``paper/references.bib``, and every entry of the bibliography must be cited there: an
uncited entry is either padding or a claim that lost its source. Keys are unique, and an
entry whose field could not be verified says so in the agreed form
(``paper/related_work/PROTOCOL.md`` §5).
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIB = ROOT / "paper" / "references.bib"
DRAFT = ROOT / "paper" / "related_work" / "RELATED_WORK.md"

_ENTRY = re.compile(r"^@(\w+)\{([^,\s]+),", re.MULTILINE)
_CODE = re.compile(r"`[^`]*`")
_CITATION = re.compile(r"\[[^\[\]]*@[^\[\]]*\]")
_KEY = re.compile(r"@([A-Za-z][\w:-]*)")


def _bib_keys() -> list[str]:
    return [key for _, key in _ENTRY.findall(BIB.read_text("utf-8"))]


def _cited_keys() -> set[str]:
    prose = _CODE.sub(" ", DRAFT.read_text("utf-8"))
    return {key for group in _CITATION.findall(prose) for key in _KEY.findall(group)}


def test_bibliography_keys_are_unique() -> None:
    duplicates = sorted(key for key, n in Counter(_bib_keys()).items() if n > 1)
    assert not duplicates, f"duplicate BibTeX keys: {duplicates}"


def test_every_citation_resolves() -> None:
    missing = sorted(_cited_keys() - set(_bib_keys()))
    assert not missing, f"cited in RELATED_WORK.md but absent from references.bib: {missing}"


def test_every_entry_is_cited() -> None:
    uncited = sorted(set(_bib_keys()) - _cited_keys())
    assert not uncited, f"in references.bib but never cited in RELATED_WORK.md: {uncited}"


def test_unverified_fields_are_flagged_in_the_agreed_form() -> None:
    text = BIB.read_text("utf-8")
    loose = [
        line.strip()
        for line in text.splitlines()
        if re.search(r"unverified", line, re.IGNORECASE)
        and "unverified field: " not in line
        and not line.lstrip().startswith("%")
    ]
    assert not loose, f"write 'unverified field: <fields>': {loose}"


def test_the_extractor_sees_citations() -> None:
    """Guard against an extractor that silently finds nothing."""
    sample = "As shown [@a2020x; @b2021y], not `[@code]`."
    found = {k for g in _CITATION.findall(_CODE.sub(" ", sample)) for k in _KEY.findall(g)}
    assert found == {"a2020x", "b2021y"}
    assert len(_bib_keys()) >= 40
