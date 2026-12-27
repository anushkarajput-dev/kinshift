"""The mark a running worker leaves, so a stop can be told from time passing
(spec 012).

Revision ID: 0013
Revises: 0012

Only adds: one table with one row. It is a system table like `tenants` and
`jobs`: it belongs to no agency and has no policy.
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

UPGRADE = [
    # One row, and the check keeps it one. `seen_at` is the database's own
    # clock both when it is written and when it is read: the app's machine and
    # the database's machine are two computers, and their clocks need not agree.
    """
    CREATE TABLE worker_heartbeat (
        only_row boolean PRIMARY KEY DEFAULT true CHECK (only_row),
        seen_at timestamptz NOT NULL DEFAULT now()
    )
    """,
    "INSERT INTO worker_heartbeat DEFAULT VALUES",
]

DOWNGRADE = [
    "DROP TABLE worker_heartbeat",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
