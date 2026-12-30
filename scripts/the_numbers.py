"""The plan's twelve targets, each with its number: gather and write.

    uv run python scripts/the_numbers.py            the two files
    uv run python scripts/the_numbers.py --count    count the tests first (a minute)

Writes `docs/results/numbers.md` for a reader and `src/kinshift/numbers.json`
for the image (it holds no `docs/` and no test data), which `GET
/api/results` returns. Every set is scored again here, by keywords and by
each recording there is; no model is called. The long runs are not made
here: their numbers are read from the JSON file each run writes beside its
report (`run_simulation.py`). A test (`tests/test_results.py`) makes both
files again and fails if either differs (spec 016, check 500).

`--count` collects the backend's tests and runs the web app's unit tests,
and writes the two counts with the date into `docs/results/by-hand.json`,
which also holds the landing page's walkthrough, timed by hand.
"""

import argparse
import asyncio
import json
import re
import subprocess
from datetime import date
from pathlib import Path

from kinshift import results

ROOT = Path(__file__).resolve().parent.parent
BY_HAND = ROOT / "docs" / "results" / "by-hand.json"
EMPTY = {"KINSHIFT_LLM_API_KEY": "", "KINSHIFT_LLM_MODEL": ""}


def count() -> None:
    import os

    env = os.environ | EMPTY
    collected = subprocess.run(
        ["uv", "run", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT, env=env, capture_output=True, text=True).stdout
    backend = int(re.search(r"(\d+) tests? collected", collected).group(1))
    ran = subprocess.run(["npm", "test"], cwd=ROOT / "web", capture_output=True, text=True)
    plain = re.sub(r"\x1b\[[0-9;]*m", "", ran.stdout + ran.stderr)
    web = int(re.search(r"Tests\s+(\d+) passed", plain).group(1))
    kept = json.loads(BY_HAND.read_text()) if BY_HAND.exists() else {"landing": None}
    kept["counted"] = {"backend": backend, "web": web, "date": f"{date.today():%d %b %Y}"}
    BY_HAND.write_text(json.dumps(kept, indent=1, ensure_ascii=False) + "\n")
    print(f"{backend} backend tests collected, {web} web tests passed.")


async def main() -> None:
    made = f"{date.today():%d %b %Y}"
    found = results.gather(await results.collect(ROOT))
    (ROOT / "docs" / "results" / "numbers.md").write_text(results.as_lines(found, made))
    results.NUMBERS.write_text(
        json.dumps(results.as_json(found, made), indent=1, ensure_ascii=False) + "\n")
    for n, result in enumerate(found, start=1):
        print(f"{n:2d}. {result.verdict_words:25s} {result.number or '':42s} {result.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--count", action="store_true",
                        help="count the backend's and the web app's tests first")
    if parser.parse_args().count:
        count()
    asyncio.run(main())
