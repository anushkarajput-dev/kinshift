"""Score `sheet.read` on the messy roster and write docs/results/roster-sheet.md.

    uv run python scripts/score_sheet.py

No database and no model: it reads two files and writes one. A test checks
the file against the code, so run this again after changing a word list, a
rule of the reader's or the report's wording.
"""

from pathlib import Path

from kinshift import sheet_scoring

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data"
RESULTS = ROOT / "docs" / "results" / "roster-sheet.md"


def main() -> None:
    RESULTS.write_text(sheet_scoring.from_files(DATA), encoding="utf-8")
    print(f"wrote {RESULTS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
