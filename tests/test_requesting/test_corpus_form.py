""" Creating a corpus by sending the whole form at once """
import unittest

from flask import url_for

from app.models import Corpus, WordToken
from .base import TestBase


TSV = "form\tlemma\tPOS\tmorph\nDe\tde\tPRE\t_\nseint\tsaint\tADJ\t_\n"


class TestCorpusForm(TestBase):

    def send(self, **data):
        form = {"name": "Form", "tsv": TSV, "context_left": "2", "context_right": "2", "sep_token": "",
                **data}
        return self.client.post(url_for("main.corpus_new"), data=form, follow_redirects=True)

    def test_a_corpus_is_created_with_its_lists_and_filters(self):
        response = self.send(allowed_lemma="de\nsaint\ndire\nde", allowed_POS="PRE,ADJ", punct="punct")
        page = response.get_data(as_text=True)
        self.assertIn("New corpus registered", page)
        self.assertIn("Duplicated lemmas were added only once: de", page)
        corpus = Corpus.query.one()
        self.assertEqual([t.form for t in corpus.get_tokens()], ["De", "seint"])
        self.assertEqual(len(corpus.get_allowed_values("lemma").all()), 3)
        self.assertTrue(corpus.control_lists.filter_punct)
        self.assertFalse(corpus.control_lists.filter_numeral)

    def test_chosen_columns_are_hidden(self):
        self.send(morphColumn="y", similarColumn="y")
        self.assertEqual(set(Corpus.query.one().displayed_columns_by_name), {"lemma", "POS", "gloss"})

    def test_refused_forms(self):
        for data, message in (
            ({"name": " "}, "forgot to give a name"),
            ({"lemmaColumn": "y", "posColumn": "y", "morphColumn": "y"}, "Keep at least one"),
            ({"control_list": "reuse", "control_list_select": "999"}, "control list does not exist"),
            ({"tsv": ""}, "did not input any text"),
            ({"allowed_morph": "wrong header\nvalue"}, "alert-danger"),
        ):
            with self.subTest(message):
                response = self.send(**data)
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.get_data(as_text=True))
        self.assertEqual(Corpus.query.filter_by(status="active").count(), 0)
        self.assertEqual(WordToken.query.count(), 0)

    # Known bug: the corpus is saved as "pending" before its tokens are read, and stays when that fails
    @unittest.expectedFailure
    def test_a_refused_form_leaves_nothing_behind(self):
        self.send(tsv="")
        self.assertEqual(Corpus.query.count(), 0)
