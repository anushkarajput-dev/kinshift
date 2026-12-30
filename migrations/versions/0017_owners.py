"""Sign-in for owners (spec 017).

Revision ID: 0017
Revises: 0016

Only adds: three system tables. Like `tenants` they have no policy, because
each is read before anybody knows which agency a request is for.

`owners` is the one place an email address is kept. `signin_links` and
`owner_sessions` hold the SHA-256 of a token and never the token. Every
time in them is the database's real `now()`: a link's fifteen minutes and a
session's thirty days are real time whatever an agency's clock says.
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

UPGRADE = [
    """
    CREATE TABLE owners (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        -- Trimmed and in lower case, as it is compared.
        email text NOT NULL UNIQUE CHECK (email = lower(btrim(email)) AND email <> ''),
        -- The agency that is kept for them; made at their first sign-in.
        tenant_id uuid UNIQUE REFERENCES tenants (id) ON DELETE SET NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE signin_links (
        id bigserial PRIMARY KEY,
        owner_id uuid NOT NULL REFERENCES owners (id) ON DELETE CASCADE,
        token_hash text NOT NULL UNIQUE,
        created_at timestamptz NOT NULL DEFAULT now(),
        expires_at timestamptz NOT NULL,
        used_at timestamptz,
        -- A newer link was asked for.
        ended_at timestamptz
    )
    """,
    "CREATE INDEX signin_links_by_owner ON signin_links (owner_id)",
    """
    CREATE TABLE owner_sessions (
        id bigserial PRIMARY KEY,
        owner_id uuid NOT NULL REFERENCES owners (id) ON DELETE CASCADE,
        token_hash text NOT NULL UNIQUE,
        created_at timestamptz NOT NULL DEFAULT now(),
        seen_at timestamptz NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX owner_sessions_by_owner ON owner_sessions (owner_id)",
]

DOWNGRADE = [
    "DROP TABLE owner_sessions",
    "DROP TABLE signin_links",
    "DROP TABLE owners",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
