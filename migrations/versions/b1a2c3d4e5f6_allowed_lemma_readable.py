"""Add a gloss (readable) to allowed lemmas

Revision ID: b1a2c3d4e5f6
Revises: a0b1c2d3e4f5
Create Date: 2027-01-01

"""
from alembic import op
import sqlalchemy as sa


revision = 'b1a2c3d4e5f6'
down_revision = 'a0b1c2d3e4f5'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('allowed_lemma', sa.Column('readable', sa.String(length=1024), nullable=True))


def downgrade():
    with op.batch_alter_table('allowed_lemma') as batch_op:
        batch_op.drop_column('readable')
