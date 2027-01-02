""" Upgrading a database which already holds data """
from unittest import TestCase

import flask_migrate
from sqlalchemy import Boolean, DateTime, Enum, Integer, MetaData, SmallInteger, text

from app import create_app, db
from tests.conftest import teardown_db


class TestBookmarkMigration(TestCase):

    def setUp(self):
        self.app = create_app("test")
        with self.app.app_context():
            teardown_db()

    def tearDown(self):
        with self.app.app_context():
            teardown_db()

    def insert(self, metadata, table_name, **values):
        """ Insert a row, filling the required columns this test does not care about """
        table = metadata.tables[table_name]
        for column in table.columns:
            if column.nullable or column.server_default is not None or column.name in values:
                continue
            if isinstance(column.type, Enum):
                values[column.name] = column.type.enums[-1]
            elif isinstance(column.type, DateTime):
                values[column.name] = text("CURRENT_TIMESTAMP")
            elif isinstance(column.type, Boolean):
                values[column.name] = False
            else:
                values[column.name] = 1 if isinstance(column.type, (Integer, SmallInteger)) else "x"
        db.session.execute(table.insert().values(values))

    def test_one_bookmark_is_kept_per_user_and_corpus(self):
        with self.app.app_context():
            flask_migrate.upgrade(revision="06ee9da93d69")
            metadata = MetaData()
            metadata.reflect(db.engine)
            self.insert(metadata, "users", id=1)
            self.insert(metadata, "control_lists", id=1)
            for corpus in (1, 2):
                self.insert(metadata, "corpus", id=corpus, control_lists_id=1, name=f"c{corpus}")
            for token, corpus in ((3, 2), (5, 1), (9, 1)):
                self.insert(metadata, "word_token", id=token, corpus=corpus, order_id=token)
            for corpus, token, page in ((1, 5, 1), (1, 9, 2), (2, 3, 4)):
                self.insert(metadata, "bookmark", corpus_id=corpus, user_id=1, token_id=token, page=page)
            db.session.commit()
            db.session.remove()

            flask_migrate.upgrade()

            rows = db.session.execute(text("SELECT corpus_id, token_id, page FROM bookmark ORDER BY corpus_id"))
            self.assertEqual([tuple(row) for row in rows], [(1, 9, 2), (2, 3, 4)])
