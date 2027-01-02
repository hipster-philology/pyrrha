"""Index corrections by date, for the usage statistics

Revision ID: d3e4f5a6b7c8
Revises: c2b3d4e5f6a7
Create Date: 2027-01-02
"""
from alembic import op

revision = 'd3e4f5a6b7c8'
down_revision = 'c2b3d4e5f6a7'
branch_labels = None
depends_on = None


def upgrade():
    op.create_index('ix_change_record_created_on', 'change_record', ['created_on'])


def downgrade():
    op.drop_index('ix_change_record_created_on', table_name='change_record')
