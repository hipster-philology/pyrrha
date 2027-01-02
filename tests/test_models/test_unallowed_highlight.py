import copy

from app.models import (
    AllowedLemma, AllowedPOS, Column, ControlLists, Corpus, CorpusCustomDictionary, WordToken
)
from .base import TestModels


_FIXTURES = [
    ControlLists(id=1, name="CL"),
    Corpus(id=1, name="Corpus", control_lists_id=1),
    Column(heading="Lemma", corpus_id=1),
    Column(heading="POS", corpus_id=1),
    Column(heading="Morph", corpus_id=1),
    AllowedLemma(label="de", control_list=1),
    AllowedLemma(label="le", control_list=1),
    AllowedPOS(label="PRE", control_list=1),
    CorpusCustomDictionary(corpus=1, category="lemma", label="perso", secondary_label="perso"),
] + [
    WordToken(corpus=1, order_id=i, form="f", lemma=lemma, POS=pos, morph="anything", label_uniform=lemma)
    for i, (lemma, pos) in enumerate(
        [("de", "PRE"), ("perso", "PRE"), ("de+le", "PRE"), ("de+la", "NOM"), ("unknown", "")], start=1
    )
]


class TestUnallowedHighlight(TestModels):

    def test_invalid_columns(self):
        for obj in _FIXTURES:
            self.db.session.add(copy.deepcopy(obj))
            self.db.session.flush()
        self.db.session.commit()
        corpus = self.db.session.get(Corpus, 1)
        invalid = corpus.invalid_columns(corpus.get_tokens().all())
        # No morph list: morph is never reported. Empty values are not either.
        self.assertEqual(
            list(invalid.values()),
            [[], [], [], ["lemma", "POS"], ["lemma"]]
        )

    def test_saving_an_empty_pos_is_still_refused(self):
        for obj in _FIXTURES:
            self.db.session.add(copy.deepcopy(obj))
            self.db.session.flush()
        self.db.session.commit()
        with self.assertRaises(WordToken.ValidityError):
            WordToken.update(user_id=1, corpus_id=1, token_id=1, lemma="le", POS="", morph="anything")
        # A POS which is not given at all is left alone
        token, _ = WordToken.update(user_id=1, corpus_id=1, token_id=1, lemma="le")
        self.assertEqual(token.POS, "PRE")
