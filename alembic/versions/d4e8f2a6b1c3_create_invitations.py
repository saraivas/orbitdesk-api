"""create invitations (ADR 0009)

Revision ID: d4e8f2a6b1c3
Revises: c3d9e5f1a2b4
Create Date: 2026-12-07 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'd4e8f2a6b1c3'
down_revision: Union[str, Sequence[str], None] = 'c3d9e5f1a2b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# membershiprole already exists (memberships.role); only the new enum is created.
membership_role = postgresql.ENUM('owner', 'admin', 'member', name='membershiprole', create_type=False)
invitation_status = postgresql.ENUM('pending', 'accepted', name='invitationstatus')


def upgrade() -> None:
    op.create_table(
        'invitations',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('organization_id', sa.UUID(), nullable=False),
        sa.Column('email', sa.String(), nullable=False),
        sa.Column('role', membership_role, nullable=False),
        sa.Column('invited_by', sa.UUID(), nullable=False),
        sa.Column('status', invitation_status, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id']),
        sa.ForeignKeyConstraint(['invited_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'uq_pending_invitation', 'invitations', ['organization_id', 'email'],
        unique=True, postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index('uq_pending_invitation', table_name='invitations')
    op.drop_table('invitations')
    invitation_status.drop(op.get_bind())
