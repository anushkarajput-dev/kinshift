"""How long a person waits for a reply, in real seconds (spec 016, section 3.3).

A reply names the message it answers (`messages.answers`). When the send job
sends the first reply to a message, one row goes into `reply_times`: who the
person is, the channel, whether a model worded the reply, whether the app
reads with a model, and the milliseconds. Nothing else. The table belongs to
no agency and outlives the sandboxes its rows were made in, which it may do
because a row can name nobody.

Every time here is the database's own `now()`: the app and the database are
two machines, and the agency's clock runs fast in a sandbox.
"""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

# The plan's target: 95% of replies within fifteen seconds.
LIMIT_MS = 15_000
TARGET_SHARE = 95.0
# Fewer replies than this and a percentage would be a guess.
ENOUGH = 100
DAYS = 30
CHANNELS = {"web": "typed by a visitor", "sim": "from a simulated person"}

# One row for the first reply to a message, and only for a reply: the same
# chat as the message it answers, the product's own words, and an agency
# whose clock runs by itself. A clock set by hand is a test's or a
# simulation's, and real time there means nothing.
_NOTE = text(
    """
    INSERT INTO reply_times (who, channel, worded, model, milliseconds)
    SELECT p.role, c.channel, m.worded, :model,
           (extract(epoch FROM now() - i.created_at) * 1000)::integer
    FROM messages m
    JOIN messages i ON i.id = m.answers AND i.conversation_id = m.conversation_id
                   AND i.direction = 'in'
    JOIN conversations c ON c.id = m.conversation_id
    JOIN people p ON p.id = c.person_id
    JOIN tenants t ON t.id = m.tenant_id
    WHERE m.id = :id AND NOT m.by_owner AND t.clock_mode <> 'manual'
      AND p.role IN ('caregiver', 'family', 'enquirer', 'applicant')
      AND now() >= i.created_at
      AND NOT EXISTS (
          SELECT 1 FROM messages earlier
          WHERE earlier.answers = m.answers AND earlier.conversation_id = m.conversation_id
            AND earlier.id <> m.id AND earlier.went_at IS NOT NULL)
    """
)


async def note(conn: AsyncConnection, message_id: int, *, model: bool) -> None:
    """Called by the send job in the transaction that sends `message_id`,
    after the message is stamped. One person's sends happen one at a time,
    so "has an earlier reply gone?" cannot change under it."""
    await conn.execute(_NOTE, {"id": message_id, "model": model})


@dataclass(frozen=True)
class Summary:
    replies: int
    within: int
    # Per cent, to one decimal place; None with too few replies to say.
    share: float | None
    median: int | None
    p95: int | None

    @property
    def enough(self) -> bool:
        return self.replies >= ENOUGH


def summary(milliseconds: list[int]) -> Summary:
    """What the measure says about these replies. The median and the 95th
    are replies that happened (the nearest rank), never a number in between."""
    times = sorted(milliseconds)
    count = len(times)
    within = sum(1 for time in times if time <= LIMIT_MS)

    def rank(per_cent: int) -> int | None:
        return times[max(0, -(-count * per_cent // 100) - 1)] if times else None

    share = round(100 * within / count, 1) if count >= ENOUGH else None
    return Summary(count, within, share, rank(50), rank(95))


async def measure(conn: AsyncConnection, channel: str, days: int = DAYS) -> Summary:
    """The replies of the last `days` days on one channel, for the whole site."""
    rows = await conn.execute(
        text("SELECT milliseconds FROM reply_times WHERE channel = :channel "
             "AND at > now() - make_interval(days => :days)"),
        {"channel": channel, "days": days})
    return summary([row.milliseconds for row in rows])
