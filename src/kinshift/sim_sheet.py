"""A simulated owner saves a roster sheet in the middle of a run (spec 015,
checks 492 and 493).

Like the simulated owner of the rules, this one changes no row itself. It
takes the roster's own sheet out, edits it the way an office would, looks at
the plan and saves it, all with the product's own code (`sheet.caregivers_csv`,
`sheet.look`, `sheet.apply`). Whom it changes is decided by dice keyed on
phone numbers, so a seed gives the same sheet every time.

Two kinds, by the setting `sim_sheet`:

- `"same"`: the roster's own sheet, saved again. Nobody may change, and the
  run's timeline must be the same event for event apart from the one step of
  the save.
- `"changes"`: one caregiver's shift types changed, another's name and
  gender, and four caregivers added. Every rule checked after the run must
  still hold: an offer made before the sheet is judged by who its caregiver
  was then.
"""

import csv
import io
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncConnection

from kinshift import jobs, sheet, tenants
from kinshift.db import Database
from kinshift.jobs import Job
from kinshift.sim import roll

KIND = "sim_sheet"
# A run starts at 5:30 in the morning in India: noon of the first day.
NOON = 6.5 * 3600

# Four people nobody has: invented, with numbers no seed gives anyone. One of
# each shift type and one man, so that each is somebody a wave could ask.
NEW = (
    ("Zarina T.", "00000 70001", "Sector 45", "female", "day", "hindi",
     "elder care, dementia care"),
    ("Bimla R.", "00000 70002", "Palam Vihar", "female", "night", "hinglish", "bedridden care"),
    ("Hemlata S.", "00000 70003", "Sector 14", "female", "day/night", "hinglish",
     "infant care, elder care"),
    ("Devendra M.", "00000 70004", "Sohna Road", "male", "day/night", "english",
     "post-surgery care"),
)
OTHER_SHIFTS = {"day": "night", "night": "day/night", "day/night": "day"}
OTHER_GENDER = {"female": "male", "male": "female"}
NAME, PHONE, _AREA, GENDER, SHIFT = range(5)


async def add(conn: AsyncConnection, tenant_id: UUID) -> None:
    await jobs.enqueue(conn, tenant_id, KIND, {}, delay_seconds=NOON)


def chosen(seed: int, rows: list[list[str]]) -> tuple[int, int]:
    """Which two rows this owner changes: the first by shift types, the
    second by name and gender. Keyed on the number in the row."""
    order = sorted(range(len(rows)),
                   key=lambda n: roll(seed, sheet.ten_digits(rows[n][PHONE]), "sheet"))
    return order[0], order[1]


def edited(seed: int, now: str) -> str:
    """The roster's own sheet with two rows changed and four added."""
    heading, *rows = list(csv.reader(io.StringIO(now, newline="")))
    shifts, name = chosen(seed, rows)
    rows[shifts][SHIFT] = OTHER_SHIFTS[rows[shifts][SHIFT]]
    rows[name][NAME] += " Rao"
    rows[name][GENDER] = OTHER_GENDER[rows[name][GENDER]]
    out = io.StringIO(newline="")
    csv.writer(out, lineterminator="\n").writerows([heading, *rows, *NEW])
    return out.getvalue()


async def act(db: Database, job: Job) -> None:
    """Take the sheet out, edit it, look, save. Each is a transaction of the
    product's own; this job holds none of its own while they run."""
    async with db.transaction(job.tenant_id) as conn:
        settings = await tenants.settings(conn, job.tenant_id)
    words = await sheet.caregivers_csv(db, job.tenant_id)
    if settings.get("sim_sheet") != "same":
        words = edited(settings.get("sim_seed", 0), words)
    made = await sheet.look(db, job.tenant_id, words)
    await sheet.apply(db, job.tenant_id, words, made.fingerprint)
