"""hold Trackier-format postbacks whose goal is not mapped yet

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'unmapped_postbacks',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('goal', sa.String(100), nullable=False),
        sa.Column('click_id', sa.String(80), nullable=False),
        sa.Column('dedupe_key', sa.String(128), nullable=False),
        sa.Column('value', sa.String(40), nullable=True),
        sa.Column('user_ip', sa.String(64), nullable=True),
        sa.Column('user_agent', sa.String(600), nullable=True),
        sa.UniqueConstraint('goal', 'dedupe_key', name='uq_unmapped_goal_dedupe'),
    )
    op.create_index('ix_unmapped_postbacks_received_at', 'unmapped_postbacks', ['received_at'])
    op.create_index('ix_unmapped_postbacks_goal', 'unmapped_postbacks', ['goal'])


def downgrade() -> None:
    op.drop_table('unmapped_postbacks')
