from app.models import Column, ControlLists, Corpus, WordToken
from app.utils.forms import escape_search_string
from .base import TestModels


class TestContextSearch(TestModels):

    def load(self):
        self.db.session.add(ControlLists(id=1, name="CL"))
        self.db.session.add(Corpus(id=1, name="Corpus", control_lists_id=1))
        self.db.session.flush()
        for heading in ("Lemma", "POS", "Morph"):
            self.db.session.add(Column(heading=heading, corpus_id=1))
        words = [("la", "DET"), ("casa", "NOM"), ("la", "PRO"), ("vio", "VER"), ("la", "DET"), ("muy", "ADV"),
                 ("alta", "ADJ"), ("torre", "NOM")]
        for order_id, (form, pos) in enumerate(words, start=1):
            self.db.session.add(WordToken(
                corpus=1, order_id=order_id, form=form, lemma=form, POS=pos, morph="_", label_uniform=form
            ))
        self.db.session.commit()
        return self.db.session.get(Corpus, 1)

    def search(self, corpus, **criteria):
        tokens, *_ = corpus.token_search({"form": "la", **criteria})
        return [token.order_id for token in tokens]

    def test_direction_and_distance(self):
        corpus = self.load()
        self.assertEqual(self.search(corpus), [1, 3, 5])
        self.assertEqual(self.search(corpus, ctx_POS="NOM", ctx_direction="next"), [1])
        self.assertEqual(self.search(corpus, ctx_POS="NOM", ctx_direction="next", ctx_distance="3"), [1, 5])
        self.assertEqual(self.search(corpus, ctx_POS="NOM", ctx_direction="previous"), [3])
        self.assertEqual(self.search(corpus, ctx_POS="NOM"), [1, 3])

    def test_one_neighbour_matches_every_criterion(self):
        corpus = self.load()
        self.assertEqual(self.search(corpus, ctx_form="muy", ctx_POS="NOM", ctx_distance="5"), [])
        self.assertEqual(self.search(corpus, ctx_POS="VER|ADV", ctx_direction="next"), [3, 5])

    def test_invalid_distance_and_empty_criteria(self):
        corpus = self.load()
        self.assertEqual(self.search(corpus, ctx_POS="NOM", ctx_direction="next", ctx_distance="x"), [1])
        self.assertEqual(self.search(corpus, ctx_POS="", ctx_direction="next"), [1, 3, 5])

    def test_escape(self):
        self.assertEqual(escape_search_string("!a*|b"), "\\!a\\*\\|b")
