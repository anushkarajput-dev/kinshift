"""An offer names the message that carried it (spec 013, section 7).

Revision ID: 0014
Revises: 0013

Only adds: one column and its index. The limit on offers to one caregiver
counts "an offer whose message went", and two things are tied together by an
id, never by having the same time. An offer made before this migration has no
message named and is not counted: the limit did not exist when it was sent.

Deleting a message leaves the offer and empties the column, so the order rows
are deleted in never matters.
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

UPGRADE = [
    "ALTER TABLE offers ADD COLUMN message_id bigint REFERENCES messages (id) ON DELETE SET NULL",
    # The send job asks "is this message an offer?" for every message it sends.
    "CREATE INDEX offers_message ON offers (message_id) WHERE message_id IS NOT NULL",
]

DOWNGRADE = [
    "DROP INDEX offers_message",
    "ALTER TABLE offers DROP COLUMN message_id",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
