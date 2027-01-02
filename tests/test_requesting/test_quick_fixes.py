from flask import url_for

from app.models import Column, ControlLists, Corpus, CorpusCustomDictionary, CorpusUser, User, WordToken
from app.utils.forms import read_input_POS
from .base import TestBase


class TestQuickFixes(TestBase):

    def setUp(self):
        super().setUp()
        self.db.session.add(ControlLists(id=1, name="CL"))
        corpus = Corpus(id=1, name="C", control_lists_id=1)
        self.db.session.add(corpus)
        self.db.session.flush()
        admin = User.query.filter_by(email=self.app.config["ADMIN_EMAIL"]).first()
        self.db.session.add(CorpusUser(corpus=corpus, user=admin, is_owner=True))
        for heading in ("Lemma", "POS", "Morph"):
            self.db.session.add(Column(heading=heading, corpus_id=1))
        WordToken.add_batch(1, [
            {"form": form, "lemma": lemma, "POS": "NOM", "morph": "_"}
            for form, lemma in (("a", "roiz"), ("b", "Roi"), ("c", "roa"), ("d", "ro"))
        ])
        self.db.session.commit()

    def test_suggestions_are_sorted_with_the_typed_value_first(self):
        def suggest(form):
            query = WordToken.get_like(filter_id=1, form=form, group_by=True, type_like="lemma")
            return [row[0] for row in query]

        self.assertEqual(suggest("ro"), ["ro", "roa", "Roi", "roiz"])
        self.assertEqual(suggest("roi"), ["Roi", "roiz"])

    def test_values_of_lists_are_stripped(self):
        self.assertEqual(read_input_POS(" NOM, VER ,\r\nADJ, "), ["NOM", "VER", "ADJ"])
        self.assertEqual(
            CorpusCustomDictionary.morph_preproc("m1 \t readable ", 1)["label"], "m1"
        )

    def test_switch_control_list_page_keeps_the_corpus_menu(self):
        response = self.client.get(url_for("main.control_list_switch", corpus_id=1))
        self.assertIn('class="corpus-menu"', response.get_data(as_text=True))
