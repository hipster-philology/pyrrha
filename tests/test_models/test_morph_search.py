import copy

from app.models import Column, ControlLists, Corpus, WordToken
from .base import TestModels


_FIXTURES = [
    ControlLists(id=1, name="CL"),
    Corpus(id=1, name="Corpus", control_lists_id=1),
    Column(heading="Lemma", corpus_id=1),
    Column(heading="POS", corpus_id=1),
    Column(heading="Morph", corpus_id=1),
] + [
    WordToken(corpus=1, order_id=i, form="f{}".format(i), lemma="l", POS="P", morph=morph, label_uniform="l")
    for i, morph in enumerate(
        ["Mood=Sub|Number=Sing", "Mood=Sub|Number=Plur", "Number=Sing", "Person=3"], start=1
    )
]


class TestMorphSearch(TestModels):

    def search(self, morph):
        for obj in _FIXTURES:
            self.db.session.add(copy.deepcopy(obj))
        self.db.session.commit()
        corpus = self.db.session.get(Corpus, 1)
        tokens, *_ = corpus.token_search({"morph": morph})
        return [t.order_id for t in tokens]

    def test_unspaced_pipe_is_literal(self):
        self.assertEqual(self.search("Mood=Sub|Number=Sing"), [1])

    def test_spaced_pipe_is_or(self):
        self.assertEqual(self.search("Mood=Sub|Number=Sing | Person=3"), [1, 4])

    def test_escaped_pipe_is_still_literal(self):
        self.assertEqual(self.search("Mood=Sub\\|Number=Plur"), [2])

    def test_wildcard(self):
        self.assertEqual(self.search("*Number=Sing*"), [1, 3])
