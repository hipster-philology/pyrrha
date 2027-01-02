""" Creating a corpus the way the form does it: a shell first, then the tokens in chunks """
import unittest

from flask import url_for

from app.models import AllowedLemma, Corpus, CorpusUser, User, WordToken
from .base import TestBase


TOKENS = [
    {"form": "De", "lemma": "de", "POS": "PRE", "morph": "_"},
    {"form": "seint", "lemma": "saint", "POS": "ADJ", "morph": "_"},
    {"form": "Martin", "lemma": "martin", "POS": "NOM", "morph": "_"},
]


class TestChunkedUpload(TestBase):

    def init(self, **data):
        payload = {"name": "Chunked", "context_left": 2, "context_right": 2, **data}
        return self.client.post(url_for("main.corpus_new_init"), json=payload)

    def upload(self, corpus_id, tokens, offset=0, client=None):
        return (client or self.client).post(
            f"/corpus/{corpus_id}/tokens/upload", json={"tokens": tokens, "token_offset": offset}
        )

    def finalize(self, corpus_id, client=None):
        return (client or self.client).post(f"/corpus/{corpus_id}/tokens/finalize")

    def get(self, corpus_id):
        self.db.session.expire_all()
        return self.db.session.get(Corpus, corpus_id)

    def test_chunks_make_one_ordered_corpus(self):
        response = self.init(allowed_lemma="de\nsaint\nmartin", allowed_POS="PRE,ADJ,NOM")
        self.assertEqual(response.status_code, 200, response.json)
        corpus_id = response.json["corpus_id"]
        self.assertEqual(self.get(corpus_id).status, "pending")

        self.assertEqual(self.upload(corpus_id, TOKENS[:2]).json, {"tokens_received": 2})
        self.assertEqual(self.upload(corpus_id, TOKENS[2:], offset=2).json, {"tokens_received": 1})
        self.assertEqual(self.upload(corpus_id, []).json, {"tokens_received": 0})
        response = self.finalize(corpus_id)

        self.assertEqual(response.json, {"redirect": url_for("main.corpus_get", corpus_id=corpus_id)})
        corpus = self.get(corpus_id)
        self.assertEqual(corpus.status, "active")
        tokens = corpus.get_tokens().all()
        self.assertEqual([(t.order_id, t.form) for t in tokens], [(1, "De"), (2, "seint"), (3, "Martin")])
        self.assertEqual(AllowedLemma.query.filter_by(control_list=corpus.control_lists_id).count(), 3)

    def test_an_active_corpus_takes_no_more_tokens(self):
        corpus_id = self.init().json["corpus_id"]
        self.upload(corpus_id, TOKENS)
        self.finalize(corpus_id)
        self.assertEqual(self.upload(corpus_id, TOKENS).status_code, 403)
        self.assertEqual(self.finalize(corpus_id).status_code, 403)
        self.assertEqual(WordToken.query.filter_by(corpus=corpus_id).count(), 3)

    def test_only_the_owner_uploads(self):
        corpus_id = self.init().json["corpus_id"]
        self.db.session.add(User(first_name="Bob", last_name="B", email="bob@example.org",
                                 password="correct horse", confirmed=True))
        self.db.session.commit()
        bob = self.app.test_client()
        bob.post(url_for("account.login"), data={"email": "bob@example.org", "password": "correct horse"})
        self.assertEqual(self.upload(corpus_id, TOKENS, client=bob).status_code, 403)
        self.assertEqual(self.finalize(corpus_id, client=bob).status_code, 403)

    def test_a_line_without_a_form_is_reported(self):
        corpus_id = self.init().json["corpus_id"]
        response = self.upload(corpus_id, [TOKENS[0], {"lemma": "x"}])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(WordToken.query.filter_by(corpus=corpus_id).count(), 0)

    # Known bug: the contexts of earlier tokens are built before the missing form is noticed
    @unittest.expectedFailure
    def test_the_line_without_a_form_is_named(self):
        corpus_id = self.init().json["corpus_id"]
        response = self.upload(corpus_id, [TOKENS[0], {"lemma": "x"}])
        self.assertIn("Check line 2", response.json["error"])

    def test_finalizing_without_tokens_removes_the_shell(self):
        corpus_id = self.init().json["corpus_id"]
        response = self.finalize(corpus_id)
        self.assertEqual((response.status_code, response.json["error"]), (400, "You did not input any text."))
        self.assertIsNone(self.get(corpus_id))

    def test_a_new_attempt_replaces_the_unfinished_one(self):
        self.init()
        self.assertEqual(self.init().status_code, 200)
        self.assertEqual(Corpus.query.filter_by(name="Chunked").count(), 1)
        self.assertEqual(CorpusUser.query.count(), 1)

    def test_refused_shells(self):
        for data, message in (
            ({"name": "  "}, "forgot to give a name"),
            ({"lemmaColumn": True, "posColumn": True, "morphColumn": True}, "Keep at least one"),
            ({"control_list": "reuse", "control_list_select": 999}, "does not exist"),
            ({"allowed_morph": "wrong header\nvalue"}, ""),
        ):
            response = self.init(**data)
            self.assertEqual(response.status_code, 400, data)
            self.assertIn(message, response.json["error"], data)
        self.assertEqual(Corpus.query.count(), 0)
