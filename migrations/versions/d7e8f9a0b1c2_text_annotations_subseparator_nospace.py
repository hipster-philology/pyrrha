"""Annotation columns to Text, control list sub_separator, word_token.no_space_after

Revision ID: d7e8f9a0b1c2
Revises: c1d2e3f4a5b6
Create Date: 2026-11-30

"""
from alembic import op
import sqlalchemy as sa

revision = 'd7e8f9a0b1c2'
down_revision = 'c1d2e3f4a5b6'
branch_labels = None
depends_on = None

# (table, column, previous length)
TEXT_COLUMNS = [
    ('word_token', 'lemma', 128),
    ('word_token', 'label_uniform', 128),
    ('word_token', 'POS', 128),
    ('word_token', 'morph', 1024),
    ('change_record', 'lemma', 128),
    ('change_record', 'POS', 128),
    ('change_record', 'morph', 1024),
    ('change_record', 'lemma_new', 128),
    ('change_record', 'POS_new', 128),
    ('change_record', 'morph_new', 1024),
    ('token_history', 'new', 1024),
    ('token_history', 'old', 1024),
]


def _alter(to_text: bool):
    # SQLite does not enforce VARCHAR lengths, so the type change is cosmetic there. Skipping it avoids
    # batch mode rebuilding (DROP TABLE) tables that other tables reference.
    if op.get_bind().dialect.name == 'sqlite':
        return
    for table, column, length in TEXT_COLUMNS:
        if to_text:
            op.alter_column(table, column, existing_type=sa.String(length), type_=sa.Text(),
                            existing_nullable=True)
        else:
            op.alter_column(table, column, existing_type=sa.Text(), type_=sa.String(length),
                            existing_nullable=True)


def upgrade():
    _alter(to_text=True)
    op.add_column('control_lists', sa.Column('sub_separator', sa.String(length=8), nullable=True))
    op.add_column('word_token', sa.Column('no_space_after', sa.Boolean(), nullable=False, server_default='0'))


def downgrade():
    op.drop_column('word_token', 'no_space_after')
    op.drop_column('control_lists', 'sub_separator')
    _alter(to_text=False)
