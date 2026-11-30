"""Per-column sub-element separators on control lists, with defaults

Replaces the single control_lists.sub_separator by one separator per column. Every control list starts with
the defaults (lemma "+", POS ".", morph "+"); an empty value turns splitting off for that column. A
separator already set on sub_separator is kept for the three columns.

Revision ID: e8f9a0b1c2d3
Revises: d7e8f9a0b1c2
Create Date: 2026-11-30

"""
from alembic import op
import sqlalchemy as sa

revision = 'e8f9a0b1c2d3'
down_revision = 'd7e8f9a0b1c2'
branch_labels = None
depends_on = None

DEFAULTS = (('sub_separator_lemma', '+'), ('sub_separator_pos', '.'), ('sub_separator_morph', '+'))


def upgrade():
    for column, default in DEFAULTS:
        op.add_column('control_lists', sa.Column(column, sa.String(length=8), nullable=True, server_default=default))
    # A separator chosen with the single setting wins over the defaults
    op.execute("""
        UPDATE control_lists
        SET sub_separator_lemma = sub_separator, sub_separator_pos = sub_separator, sub_separator_morph = sub_separator
        WHERE sub_separator IS NOT NULL AND sub_separator <> ''
    """)
    op.drop_column('control_lists', 'sub_separator')


def downgrade():
    op.add_column('control_lists', sa.Column('sub_separator', sa.String(length=8), nullable=True))
    op.execute("UPDATE control_lists SET sub_separator = sub_separator_lemma")
    for column, _ in reversed(DEFAULTS):
        op.drop_column('control_lists', column)
