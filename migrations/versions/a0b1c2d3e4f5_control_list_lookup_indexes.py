"""Indexes for the "is this value in the control list" lookups

The unallowed lists (lemma/POS/morph) test every token against allowed_* and corpus_custom_dictionary with
NOT EXISTS. allowed_pos, allowed_morph and corpus_custom_dictionary only had their primary key (the two indexes
declared on CorpusCustomDictionary were never attached to the table), so PostgreSQL rescanned the whole control
list for each token: on a 98k tokens corpus the "unallowed morph" page took 850 ms, 70 ms with these indexes.
allowed_lemma already has (label, control_list).

Revision ID: a0b1c2d3e4f5
Revises: f9a0b1c2d3e4
Create Date: 2026-11-30

"""
from alembic import op

revision = 'a0b1c2d3e4f5'
down_revision = 'f9a0b1c2d3e4'
branch_labels = None
depends_on = None

INDEXES = (
    ('ix_allowed_pos_control_list_label', 'allowed_pos', ['control_list', 'label']),
    ('ix_allowed_morph_control_list_label', 'allowed_morph', ['control_list', 'label']),
    ('ix_corpus_custom_dictionary_lookup', 'corpus_custom_dictionary', ['corpus', 'category', 'label']),
)


def upgrade():
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns, if_not_exists=True)


def downgrade():
    for name, table, _ in reversed(INDEXES):
        op.drop_index(name, table_name=table, if_exists=True)
