"""store user emails in lower case

Registration and login now lower-case emails, so existing rows are
lower-cased too or their owners could no longer log in. If two existing rows
differ only in case, the unique index on users.email makes this fail: merge
those accounts by hand first.

Revision ID: e5f1a3b7c2d8
Revises: d4e8f2a6b1c3
Create Date: 2026-12-07 15:00:00

"""
from typing import Sequence, Union

from alembic import op


revision: str = 'e5f1a3b7c2d8'
down_revision: Union[str, Sequence[str], None] = 'd4e8f2a6b1c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE users SET email = lower(email) WHERE email <> lower(email)")


def downgrade() -> None:
    # The original spelling is not kept, so there is nothing to restore.
    pass
