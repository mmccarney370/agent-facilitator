"""Keeps the incident reports and discoveries complete and listed."""

import re
from pathlib import Path

import pytest

DOCS = Path(__file__).parents[1] / "docs"
HEADINGS = {
    "incidents": ["Problem", "Root cause", "Fix", "Verification", "Lesson"],
    "discoveries": ["Summary", "Evidence", "Why it matters", "What we changed", "Limits"],
}


@pytest.mark.parametrize("section", HEADINGS)
def test_reports_are_complete_and_listed(section: str) -> None:
    index = (DOCS / section / "README.md").read_text()
    reports = [path for path in (DOCS / section).glob("*.md") if path.name != "README.md"]
    assert set(re.findall(r"^\| \[[^]]+\]\(([^)]+)\)", index, re.M)) == {r.name for r in reports}
    for report in reports:
        found = re.findall(r"^## (.+)$", report.read_text(), re.M)
        assert [heading for heading in found if heading in HEADINGS[section]] == HEADINGS[section]


def test_links_between_our_own_files_work() -> None:
    root = DOCS.parent
    pages = [
        *root.glob("*.md"),
        *(p for d in ("docs", "experiments", "data") for p in (root / d).rglob("*.md")),
    ]
    broken = [
        f"{page.relative_to(root)}: {link}"
        for page in pages
        for link in re.findall(r"\]\(([^)#\s]+)[^)]*\)", page.read_text())
        if "://" not in link and not (page.parent / link).exists()
    ]
    assert broken == []
