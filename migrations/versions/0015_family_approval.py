"""A family approves a replacement (spec 014).

Revision ID: 0015
Revises: 0014

Only adds: one table, one more state for a shift and three for an offer, one
more kind of case, and two columns.

A shift that waits for a family is in a state of its own, not "being
searched for" with a flag beside it: every place that acts only on a shift
being searched for then does nothing to one that waits, until it is taught.

`approvals` is one wait: the visit, the offer of the caregiver it is kept
for, the family, the question's message and how it ended. Two rules are kept
by the database itself: a visit has one unsettled wait, and a family has one
question waiting for an answer.
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

POLICY = """
    CREATE POLICY tenant_isolation ON {table}
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
"""

SHIFT_STATES = ("'scheduled', 'open', 'searching', 'confirmed', 'checked_in', "
                "'completed', 'escalated', 'unfilled', 'cancelled'")
OFFER_STATES = ("'sent', 'accepted', 'declined', 'conditional', 'withdrawn', 'expired', "
                "'cancelled'")
CASES = """
    ALTER TABLE cases ADD CONSTRAINT cases_check
    CHECK ((kind = 'uncovered_shift' AND shift_id IS NOT NULL)
        OR (kind = 'condition' AND shift_id IS NOT NULL AND offer_id IS NOT NULL
            AND person_id IS NOT NULL)
        OR (kind = 'chat' AND person_id IS NOT NULL)
        OR (kind = 'care' AND shift_id IS NOT NULL AND person_id IS NOT NULL){more})
"""

UPGRADE = [
    "ALTER TABLE shifts DROP CONSTRAINT shifts_status_check",
    f"""
    ALTER TABLE shifts ADD CONSTRAINT shifts_status_check
    CHECK (status IN ({SHIFT_STATES}, 'awaiting_family'))
    """,
    # A wave fell due while the visit waited for a family. It is sent when the
    # wait ends without a confirmation (section 3.7).
    "ALTER TABLE shifts ADD COLUMN wave_due boolean NOT NULL DEFAULT false",
    "ALTER TABLE offers DROP CONSTRAINT offers_status_check",
    # kept: the visit is kept for this caregiver while the family is asked.
    # in_line: said yes while it was kept for someone else. refused: the
    # family said no to them for this visit. let_go: the owner did.
    f"""
    ALTER TABLE offers ADD CONSTRAINT offers_status_check
    CHECK (status IN ({OFFER_STATES}, 'kept', 'in_line', 'refused', 'let_go'))
    """,
    # The order of the line: when each yes was taken.
    "ALTER TABLE offers ADD COLUMN said_yes_at timestamptz",
    "CREATE UNIQUE INDEX offers_one_kept ON offers (shift_id) WHERE status = 'kept'",
    "ALTER TABLE cases DROP CONSTRAINT cases_kind_check",
    """
    ALTER TABLE cases ADD CONSTRAINT cases_kind_check
    CHECK (kind IN ('uncovered_shift', 'condition', 'chat', 'care', 'approval'))
    """,
    "ALTER TABLE cases DROP CONSTRAINT cases_check",
    CASES.format(more="""
        OR (kind = 'approval' AND shift_id IS NOT NULL AND offer_id IS NOT NULL
            AND person_id IS NOT NULL)"""),
    """
    CREATE TABLE approvals (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        -- Only for listing waits in the order they began.
        seq bigserial NOT NULL,
        tenant_id uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
        shift_id uuid NOT NULL REFERENCES shifts (id) ON DELETE CASCADE,
        offer_id uuid NOT NULL REFERENCES offers (id) ON DELETE CASCADE,
        caregiver_id uuid NOT NULL REFERENCES people (id) ON DELETE CASCADE,
        family_id uuid NOT NULL REFERENCES people (id) ON DELETE CASCADE,
        -- asked: the family has the question and its time is running.
        -- with_owner: a case is open for it. The other six are how a wait
        -- ends: the family's yes or no, the owner's confirm or let go, the
        -- caregiver backing out, the booked caregiver turning up.
        state text NOT NULL CHECK (state IN (
            'asked', 'with_owner', 'approved', 'refused', 'confirmed', 'let_go',
            'withdrawn', 'reclaimed')),
        -- The question, named by its id. None if the family was never asked.
        question_message_id bigint REFERENCES messages (id) ON DELETE SET NULL,
        -- The minutes the family was given, by the rules read at that moment.
        minutes integer,
        began_at timestamptz NOT NULL,
        due_at timestamptz,
        -- Why it went to the owner, in a word (approvals.TO_OWNER).
        why text,
        case_id uuid REFERENCES cases (id) ON DELETE SET NULL,
        answer_message_ids bigint[] NOT NULL DEFAULT '{}',
        ended_at timestamptz,
        CHECK ((state IN ('asked', 'with_owner')) = (ended_at IS NULL)),
        -- A wait that is asked has a time when it is up. Its question is
        -- named a moment after the row is made, in the same transaction.
        CHECK (state <> 'asked' OR due_at IS NOT NULL)
    )
    """,
    # R92, kept by the database: a visit is kept for one caregiver at a time.
    """
    CREATE UNIQUE INDEX approvals_one_open_per_shift ON approvals (shift_id)
    WHERE state IN ('asked', 'with_owner')
    """,
    # R96, kept by the database: a family is asked one question at a time.
    """
    CREATE UNIQUE INDEX approvals_one_question_per_family ON approvals (family_id)
    WHERE state = 'asked'
    """,
    "CREATE INDEX approvals_list ON approvals (tenant_id, seq)",
    "CREATE INDEX approvals_caregiver ON approvals (caregiver_id) WHERE ended_at IS NULL",
    "ALTER TABLE approvals ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE approvals FORCE ROW LEVEL SECURITY",
    POLICY.format(table="approvals"),
]

# Row-level security is forced, so it fences the owner too: it is lifted for
# the statements that touch every agency's rows, as migration 0004 does.
DOWNGRADE = [
    "DROP TABLE approvals",
    "ALTER TABLE cases NO FORCE ROW LEVEL SECURITY",
    "DELETE FROM cases WHERE kind = 'approval'",
    "ALTER TABLE cases FORCE ROW LEVEL SECURITY",
    "ALTER TABLE cases DROP CONSTRAINT cases_check",
    CASES.format(more=""),
    "ALTER TABLE cases DROP CONSTRAINT cases_kind_check",
    """
    ALTER TABLE cases ADD CONSTRAINT cases_kind_check
    CHECK (kind IN ('uncovered_shift', 'condition', 'chat', 'care'))
    """,
    "DROP INDEX offers_one_kept",
    "ALTER TABLE offers DROP COLUMN said_yes_at",
    "ALTER TABLE offers NO FORCE ROW LEVEL SECURITY",
    "UPDATE offers SET status = 'sent' WHERE status IN ('kept', 'in_line')",
    "UPDATE offers SET status = 'declined' WHERE status = 'refused'",
    "UPDATE offers SET status = 'withdrawn' WHERE status = 'let_go'",
    "ALTER TABLE offers FORCE ROW LEVEL SECURITY",
    "ALTER TABLE offers DROP CONSTRAINT offers_status_check",
    f"ALTER TABLE offers ADD CONSTRAINT offers_status_check CHECK (status IN ({OFFER_STATES}))",
    "ALTER TABLE shifts DROP COLUMN wave_due",
    "ALTER TABLE shifts NO FORCE ROW LEVEL SECURITY",
    "UPDATE shifts SET status = 'searching' WHERE status = 'awaiting_family'",
    "ALTER TABLE shifts FORCE ROW LEVEL SECURITY",
    "ALTER TABLE shifts DROP CONSTRAINT shifts_status_check",
    f"ALTER TABLE shifts ADD CONSTRAINT shifts_status_check CHECK (status IN ({SHIFT_STATES}))",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
