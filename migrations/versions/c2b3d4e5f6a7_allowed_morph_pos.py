"""Restrict allowed morphology values to some POS

Revision ID: c2b3d4e5f6a7
Revises: b1a2c3d4e5f6
Create Date: 2027-01-01

"""
from alembic import op
import sqlalchemy as sa


revision = 'c2b3d4e5f6a7'
down_revision = 'b1a2c3d4e5f6'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('allowed_morph', sa.Column('pos', sa.String(length=1024), nullable=True))


def downgrade():
    with op.batch_alter_table('allowed_morph') as batch_op:
        batch_op.drop_column('pos')
