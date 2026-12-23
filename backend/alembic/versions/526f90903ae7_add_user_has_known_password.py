"""add user has_known_password

True for an account whose owner knows its password: the owner registered with
it, or set, changed or reset it. An account that a provider sign-in, a JWT or
SAML created has a random password that nobody holds, so it is false there.
The sign-in lock rules read it to know who can still sign in with a password.

The backfill marks every standard account with no provider link, which is what
the code assumed before this column. An account with a provider link starts
false, because nothing records if its owner also knows a password: that owner
sets one again to be counted.

The new NOT NULL column with a constant default needs a short ACCESS EXCLUSIVE
lock on "user". Every sign-in writes that table. A bounded lock wait keeps the
stall short. Old API pods that insert a user get the server default.

Revision ID: 526f90903ae7
Revises: bcace6e80f4e
Create Date: 2026-12-23 16:00:00.000000

"""

from alembic import op
import sqlalchemy as sa

from onyx.db.engine.migration_lock_wait import with_bounded_lock_wait

# revision identifiers, used by Alembic.
revision = "526f90903ae7"
down_revision = "bcace6e80f4e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with_bounded_lock_wait(
        op.get_bind(),
        lambda: op.add_column(
            "user",
            sa.Column(
                "has_known_password",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        ),
        "Adding user.has_known_password",
    )
    op.execute(
        sa.text("""
            UPDATE "user"
            SET has_known_password = true
            WHERE account_type = 'STANDARD'
              AND id NOT IN (SELECT user_id FROM oauth_account)
            """)
    )


def downgrade() -> None:
    with_bounded_lock_wait(
        op.get_bind(),
        lambda: op.drop_column("user", "has_known_password"),
        "Dropping user.has_known_password",
    )
