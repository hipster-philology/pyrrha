"""Indexes for case-insensitive search on form and lemma, and for the needs-review list

Found by benchmarking the reading and search pages on the largest corpus (354k tokens in a 15.6M tokens table):
- search matches and orders on lower(form) / lower(lemma): without an expression index every search sorts or
  filters the whole corpus (exact lemma search 135 ms -> 1 ms, exact form 69 ms -> 10 ms)
- "needs review" had no index and scanned the whole word_token table (544 ms -> 0.5 ms); the partial index is tiny

On PostgreSQL the indexes are built CONCURRENTLY so writes are not blocked on the big table.

Revision ID: f9a0b1c2d3e4
Revises: e8f9a0b1c2d3
Create Date: 2026-11-30

"""
from alembic import op
import sqlalchemy as sa

revision = 'f9a0b1c2d3e4'
down_revision = 'e8f9a0b1c2d3'
branch_labels = None
depends_on = None

INDEXES = (
    ('ix_word_token_corpus_lower_form', ['corpus', sa.text('lower(form)')], None),
    ('ix_word_token_corpus_lower_lemma', ['corpus', sa.text('lower(lemma)')], None),
    ('ix_word_token_corpus_review', ['corpus', 'order_id'], sa.text('needs_review')),
)


def upgrade():
    postgresql = op.get_context().dialect.name == 'postgresql'
    for name, columns, where in INDEXES:
        kwargs = {'postgresql_where': where, 'sqlite_where': where}
        if postgresql:
            # CREATE INDEX CONCURRENTLY cannot run inside a transaction
            with op.get_context().autocommit_block():
                op.create_index(name, 'word_token', columns, postgresql_concurrently=True, if_not_exists=True, **kwargs)
        else:
            op.create_index(name, 'word_token', columns, if_not_exists=True, **kwargs)


def downgrade():
    postgresql = op.get_context().dialect.name == 'postgresql'
    for name, _, _ in reversed(INDEXES):
        if postgresql:
            with op.get_context().autocommit_block():
                op.drop_index(name, table_name='word_token', postgresql_concurrently=True, if_exists=True)
        else:
            op.drop_index(name, table_name='word_token', if_exists=True)
