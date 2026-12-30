"""How long a person waits for a reply, in real time (spec 016, section 3.3).

Revision ID: 0016
Revises: 0015

Only adds: two columns on a message and one table.

`messages.answers` is the incoming message that was being answered when
this one was queued. The database fills it in by itself, from a value the
transaction sets (`gateway.answering`), the way row-level security reads the
agency a transaction set. So every message queued while a turn is saved says
what caused it, and no caller has to pass an id along. Outside such a
transaction it is empty. An incoming message never has one.

`messages.went_at` is the real time a message went. `sent_at` beside it is
the agency's clock, which runs fast in a sandbox and can be held back.

`reply_times` is a system table like `jobs`: it belongs to no agency and has
no policy, so it outlives the sandboxes its rows were made in. It can do
that because a row names nobody: no text, and no id of a person, a chat, a
message or an agency.
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

UPGRADE = [
    # The column first and its default after: the rows that exist get no value.
    "ALTER TABLE messages ADD COLUMN answers bigint",
    """
    ALTER TABLE messages ALTER COLUMN answers
    SET DEFAULT NULLIF(current_setting('app.answering', true), '')::bigint
    """,
    """
    ALTER TABLE messages ADD CONSTRAINT messages_only_ours_answer
    CHECK (answers IS NULL OR direction = 'out')
    """,
    "ALTER TABLE messages ADD COLUMN went_at timestamptz",
    # "Has a message with this answer gone already?" is asked at every send.
    "CREATE INDEX messages_answers ON messages (answers) WHERE answers IS NOT NULL",
    """
    CREATE TABLE reply_times (
        id bigserial PRIMARY KEY,
        -- Real time, the database's own: the app and the database are two machines.
        at timestamptz NOT NULL DEFAULT now(),
        who text NOT NULL CHECK (who IN ('caregiver', 'family', 'enquirer', 'applicant')),
        channel text NOT NULL CHECK (channel IN ('web', 'sim', 'telegram', 'whatsapp')),
        -- A model worded this reply.
        worded boolean NOT NULL,
        -- The app had a reading model set when the reply went.
        model boolean NOT NULL,
        milliseconds integer NOT NULL CHECK (milliseconds >= 0)
    )
    """,
    "CREATE INDEX reply_times_by_time ON reply_times (at)",
]

DOWNGRADE = [
    "DROP TABLE reply_times",
    "DROP INDEX messages_answers",
    "ALTER TABLE messages DROP COLUMN went_at",
    "ALTER TABLE messages DROP CONSTRAINT messages_only_ours_answer",
    "ALTER TABLE messages DROP COLUMN answers",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
