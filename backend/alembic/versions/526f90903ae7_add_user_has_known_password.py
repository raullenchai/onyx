"""add user has_known_password

True for an account whose owner knows its password: the owner registered with
it, or set, changed or reset it. An account that a provider sign-in, a JWT or
SAML created has a random password that nobody holds, so it is false there.
The sign-in lock rules read it to know who can still sign in with a password.

The backfill marks every standard account with no provider link, which is what
the code assumed before this column. An account with a provider link starts
false, because nothing records if its owner also knows a password: that owner
is counted after the next password sign-in or password change.

The new NOT NULL column with a constant default needs a short ACCESS EXCLUSIVE
lock on "user". Every sign-in writes that table. A bounded lock wait keeps the
stall short, and the upgrade commits before the backfill to release the lock.
Old API pods that insert a user get the server default. The next password
sign-in of such a user sets the flag.

Revision ID: 526f90903ae7
Revises: bcace6e80f4e
Create Date: 2026-12-23 16:00:00.000000

"""

from alembic import op
import sqlalchemy as sa

from onyx.db.engine.migration_catalog import column_names
from onyx.db.engine.migration_lock_wait import with_bounded_lock_wait

# revision identifiers, used by Alembic.
revision = "526f90903ae7"
down_revision = "bcace6e80f4e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    # The commit below makes the column permanent, so a retry finds it.
    if "has_known_password" not in column_names(bind, "user"):
        with_bounded_lock_wait(
            bind,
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
    # Release the ALTER TABLE lock before the backfill, so sign-ins do not
    # wait for it. env.py owns the transaction, so Alembic's autocommit_block
    # cannot be used. The backfill only sets true, so a retry is safe.
    bind.commit()
    bind.execute(
        sa.text("""
            UPDATE "user"
            SET has_known_password = true
            WHERE account_type = 'STANDARD'
              AND has_known_password = false
              AND id NOT IN (SELECT user_id FROM oauth_account)
            """)
    )


def downgrade() -> None:
    with_bounded_lock_wait(
        op.get_bind(),
        lambda: op.drop_column("user", "has_known_password"),
        "Dropping user.has_known_password",
    )
