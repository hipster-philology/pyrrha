import copy

from app.models import (
    AllowedLemma, AllowedMorph, AllowedPOS, ChangeRecord, Column, ControlLists, Corpus, WordToken
)
from .base import TestModels

Fixtures = [
    ControlLists(id=1, name="CL Fixture"),
    Corpus(id=1, name="Fixtures !", control_lists_id=1),
    Column(heading="Lemma", corpus_id=1),
    Column(heading="POS", corpus_id=1),
    Column(heading="Morph", corpus_id=1),
    WordToken(corpus=1, form="du", lemma="de+le", POS="PRE+ART", morph="None+Gend=Masc", order_id=1,
              left_context="_", right_context="_", label_uniform="de+le"),   # 1 composed, valid with separator
    WordToken(corpus=1, form="au", lemma="a+inconnu", POS="PRE+ART", morph="None+Gend=Masc", order_id=2,
              left_context="_", right_context="_", label_uniform="a+inconnu"),  # 2 one unknown part
    WordToken(corpus=1, form="roi", lemma="roi", POS="NOM", morph="Gend=Masc", order_id=3,
              left_context="_", right_context="_", label_uniform="roi"),  # 3 simple, valid
    WordToken(corpus=1, form="x", lemma=None, POS=None, morph=None, order_id=4,
              left_context="_", right_context="_"),  # 4 empty values
    AllowedLemma(id=1, label="de", label_uniform="de", control_list=1),
    AllowedLemma(id=2, label="le", label_uniform="le", control_list=1),
    AllowedLemma(id=3, label="a", label_uniform="a", control_list=1),
    AllowedLemma(id=4, label="roi", label_uniform="roi", control_list=1),
    AllowedPOS(id=1, label="PRE", control_list=1),
    AllowedPOS(id=2, label="ART", control_list=1),
    AllowedPOS(id=3, label="NOM", control_list=1),
    AllowedMorph(id=1, label="None", readable="None", control_list=1),
    AllowedMorph(id=2, label="Gend=Masc", readable="Masc", control_list=1),
]


class TestSubSeparator(TestModels):
    def load_fixtures(self, separator=None):
        for fixture in Fixtures:
            self.db.session.add(copy.deepcopy(fixture))
            self.db.session.flush()
        self.set_separators(separator, separator, separator)

    def set_separators(self, lemma, POS, morph):
        cl = self.db.session.get(ControlLists, 1)
        cl.sub_separator_lemma, cl.sub_separator_pos, cl.sub_separator_morph = lemma, POS, morph
        self.db.session.commit()

    def valid(self, lemma, POS, morph):
        return WordToken.is_valid(
            lemma=lemma, POS=POS, morph=morph, form="du", corpus=self.db.session.get(Corpus, 1)
        )

    def test_new_control_lists_start_with_defaults(self):
        self.db.session.add(ControlLists(id=7, name="Fresh"))
        self.db.session.commit()
        cl = self.db.session.get(ControlLists, 7)
        self.assertEqual(cl.sub_separators, {"lemma": "+", "POS": ".", "morph": "+"})

    def test_split_value(self):
        self.load_fixtures("+")
        cl = self.db.session.get(ControlLists, 1)
        self.assertEqual(cl.split_value("de+le", "lemma"), ["de", "le"])
        self.assertEqual(cl.split_value(" de + le+ ", "lemma"), ["de", "le"])
        self.assertEqual(cl.split_value("de", "lemma"), ["de"])
        self.set_separators(None, None, None)
        self.assertEqual(cl.split_value("de+le", "lemma"), ["de+le"])

    def test_single_values_are_never_split(self):
        self.load_fixtures("+")
        cl = self.db.session.get(ControlLists, 1)
        self.set_separators("+", ".", "+")
        for value, category in [("+", "lemma"), ("+le", "lemma"), ("de+", "lemma"), (".", "POS"),
                                ("...", "POS"), ("1.2", "POS"), ("12", "lemma"), ("12,5", "lemma")]:
            self.assertEqual(cl.split_value(value, category), [value], value)
        self.assertEqual(cl.split_value("PRE.ART", "POS"), ["PRE", "ART"])

    def test_exact_annotation_is_not_split(self):
        """ A value that is itself in the control list is valid as is, and is not looked at as a compound """
        self.load_fixtures("+")
        self.db.session.add(AllowedLemma(id=11, label="c+est", label_uniform="c+est", control_list=1))
        self.db.session.commit()
        self.assertTrue(self.valid("c+est", "PRE", "None")["lemma"])
        # ... and a punctuation lemma that is allowed whole stays valid even with the separator in it
        self.db.session.add(AllowedLemma(id=12, label="+", label_uniform="+", control_list=1))
        self.db.session.commit()
        self.assertTrue(self.valid("+", "PRE", "None")["lemma"])

    def test_separator_per_category(self):
        self.load_fixtures("+")
        cl = self.db.session.get(ControlLists, 1)
        self.assertEqual(cl.sub_separators, {"lemma": "+", "POS": "+", "morph": "+"})
        self.set_separators("+", None, "|")
        self.assertEqual(cl.sub_separators, {"lemma": "+", "POS": None, "morph": "|"})
        self.assertEqual(cl.split_value("None|Gend=Masc", "morph"), ["None", "Gend=Masc"])
        self.assertEqual(cl.split_value("None+Gend=Masc", "morph"), ["None+Gend=Masc"])
        self.assertEqual(cl.split_value("PRE+ART", "POS"), ["PRE+ART"])

    def test_validation_uses_each_category_separator(self):
        self.load_fixtures("+")
        self.set_separators("+", "+", "|")
        self.assertEqual(self.valid("de+le", "PRE+ART", "None|Gend=Masc"),
                         {"lemma": True, "POS": True, "morph": True})
        self.assertFalse(self.valid("de+le", "PRE+ART", "None+Gend=Masc")["morph"])
        # A category without separator is validated as a whole
        self.set_separators("+", None, None)
        result = self.valid("de+le", "PRE+ART", "None+Gend=Masc")
        self.assertEqual((result["lemma"], result["POS"], result["morph"]), (True, False, False))

    def test_get_unallowed_per_category(self):
        self.load_fixtures(None)
        self.set_separators("+", None, None)   # only lemma is split
        corpus = self.db.session.get(Corpus, 1)
        self.assertEqual([t.id for t in corpus.get_unallowed("lemma")], [2, 4])
        self.assertEqual(sorted(t.id for t in corpus.get_unallowed("POS")), [1, 2, 4])  # PRE+ART not split

    def test_separator_off_keeps_compound_invalid(self):
        self.load_fixtures(None)
        self.assertEqual(self.valid("de+le", "PRE+ART", "None+Gend=Masc"),
                         {"lemma": False, "POS": False, "morph": False})
        self.assertEqual(self.valid("roi", "NOM", "Gend=Masc"), {"lemma": True, "POS": True, "morph": True})

    def test_separator_validates_each_part(self):
        self.load_fixtures("+")
        self.assertEqual(self.valid("de+le", "PRE+ART", "None+Gend=Masc"),
                         {"lemma": True, "POS": True, "morph": True})
        self.assertFalse(self.valid("de+inconnu", "PRE+ART", "None+Gend=Masc")["lemma"])
        self.assertFalse(self.valid("de+le", "PRE+VERB", "None+Gend=Masc")["POS"])
        self.assertFalse(self.valid("de+le", "PRE+ART", "None+Gend=Fem")["morph"])

    def test_whole_value_allowed_still_wins(self):
        self.load_fixtures("+")
        self.db.session.add(AllowedLemma(id=10, label="c+est", label_uniform="c+est", control_list=1))
        self.db.session.commit()
        self.assertTrue(self.valid("c+est", "PRE", "None")["lemma"])

    def test_update_accepts_compound(self):
        self.load_fixtures("+")
        # token 1 already holds de+le: change POS to another compound, no ValidityError
        token, _ = WordToken.update(user_id=1, corpus_id=1, token_id=3, form="roi",
                                    lemma="de+le", POS="PRE+ART", morph="None+Gend=Masc")
        self.assertEqual(token.lemma, "de+le")

    def test_get_unallowed(self):
        corpus_lemmas = lambda: [t.id for t in self.db.session.get(Corpus, 1).get_unallowed("lemma")]
        self.load_fixtures(None)
        self.assertEqual(corpus_lemmas(), [1, 2, 4])
        self.set_separators("+", "+", "+")
        self.assertEqual(corpus_lemmas(), [2, 4])  # compound de+le is explained, a+inconnu and NULL are not

    def test_long_values(self):
        self.load_fixtures("+")
        long_morph = "+".join(["Gend=Masc"] * 400)
        self.assertGreater(len(long_morph), 1024)
        token, record = WordToken.update(user_id=1, corpus_id=1, token_id=3, form="roi",
                                         lemma="roi", POS="NOM", morph=long_morph)
        self.db.session.expire_all()
        self.assertEqual(self.db.session.get(WordToken, 3).morph, long_morph)
        self.assertEqual(self.db.session.get(ChangeRecord, record.id).morph_new, long_morph)


class TestNoSpaceAfter(TestModels):
    def test_import_variants_and_export(self):
        self.db.session.add(ControlLists(id=1, name="CL"))
        self.db.session.add(Corpus(id=1, name="NSA", control_lists_id=1))
        self.db.session.commit()
        for header in ("NoSpaceAfter", "no_space_after", "nospaceafter"):
            WordToken.query.delete()
            WordToken.add_batch(1, [
                {"form": "l'", "lemma": "le", "POS": "ART", "morph": "_", header: "Yes"},
                {"form": "homme", "lemma": "homme", "POS": "NOM", "morph": "_", header: ""},
                {"form": ".", "lemma": ".", "POS": "PON", "morph": "_", header: "1"},
            ])
            self.db.session.commit()
            tokens = WordToken.query.order_by(WordToken.order_id).all()
            self.assertEqual([t.no_space_after for t in tokens], [True, False, True], header)
            self.assertTrue(tokens[0].to_dict()["no_space_after"])
        exported = WordToken.to_input_format(WordToken.query.filter_by(corpus=1))
        self.assertIn("NoSpaceAfter", exported.splitlines()[0])

    def test_absent_column_leaves_export_unchanged(self):
        self.db.session.add(ControlLists(id=1, name="CL"))
        self.db.session.add(Corpus(id=1, name="NSA", control_lists_id=1))
        self.db.session.commit()
        WordToken.add_batch(1, [{"form": "a", "lemma": "a", "POS": "x", "morph": "_"}])
        self.db.session.commit()
        self.assertEqual(WordToken.query.first().no_space_after, False)
        exported = WordToken.to_input_format(WordToken.query.filter_by(corpus=1))
        self.assertNotIn("NoSpaceAfter", exported)
