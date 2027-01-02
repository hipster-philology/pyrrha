""" Pages and endpoints of a corpus: preferences, dictionary, bookmark, statistics, autocompletion """
from unittest import mock

from flask import url_for

from app.models import Bookmark, Corpus, CorpusCustomDictionary, Favorite, WordToken
from app.utils import PreferencesUpdateError
from .base import TestBase


class TestCorpusPages(TestBase):

    def setUp(self):
        super().setUp()
        self.addCorpus("wauchier", with_allowed_lemma=True, with_allowed_pos=True)

    def corpus(self):
        self.db.session.expire_all()
        return self.db.session.get(Corpus, 1)

    def page(self, response):
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def correct(self, token_id, **values):
        token = self.db.session.get(WordToken, token_id)
        data = {"lemma": token.lemma, "POS": token.POS, "morph": token.morph, **values}
        return self.client.post(f"/corpus/1/tokens/correct/{token_id}", data=data)

    # Custom dictionary

    def test_custom_dictionary_is_saved_and_shown(self):
        page = self.page(self.client.post("/corpus/1/custom-dict", data={
            "lemma": "Éloi\nremi\n", "POS": "NOMpro, VERinf", "morph": "m1\tFirst\nm2"
        }))
        self.assertIn("Updated custom dictionary", page)
        corpus = self.corpus()
        self.assertEqual(sorted(corpus.get_custom_dictionary("lemma", formatted=True).split("\n")), ["remi", "Éloi"])
        self.assertEqual(sorted(corpus.get_custom_dictionary("POS", formatted=True).split(",")), ["NOMpro", "VERinf"])
        self.assertEqual(sorted(corpus.get_custom_dictionary("morph", formatted=True).split("\n")), ["m1\tFirst", "m2\t"])
        self.assertIn("VERinf", self.page(self.client.get("/corpus/1/custom-dict")))

        # Lemmas are found without their accents
        found = self.client.get("/corpus/1/api/custom-dictionary/lemma?form=elo").json
        self.assertEqual(found, ["Éloi"])
        self.assertEqual(self.client.get("/corpus/1/api/custom-dictionary/lemma?form=%20").json, [])

    def test_one_value_is_added_to_the_dictionary(self):
        response = self.client.patch("/corpus/1/custom-dict", data={"category": "lemma", "value": "remi"})
        self.assertTrue(response.json["status"])
        self.assertTrue(self.corpus().has_custom_dictionary_value("lemma", "remi"))
        for data in ({"value": "remi"}, {"category": "lemma"}):
            response = self.client.patch("/corpus/1/custom-dict", data=data)
            self.assertEqual((response.status_code, response.json["status"]), (403, False), data)
        self.assertEqual(CorpusCustomDictionary.query.count(), 1)

    # Autocompletion

    def test_values_found_in_the_corpus(self):
        self.assertEqual(self.client.get("/corpus/1/api/lemma?form=mart").json, ["martin"])
        self.assertEqual(self.client.post("/corpus/1/api/POS", json={"form": "NOMp"}).json, ["NOMpro"])
        self.assertEqual(self.client.get("/corpus/1/api/lemma").json, [])

    def test_glosses_found_in_the_corpus(self):
        for token_id, gloss in ((1, "from"), (2, "holy")):
            self.db.session.get(WordToken, token_id).gloss = gloss
        self.db.session.commit()
        self.assertEqual(self.client.get("/corpus/1/api/gloss").json, ["from", "holy"])
        self.assertEqual(self.client.get("/corpus/1/api/gloss?form=HOL").json, ["holy"])

    # Preferences

    def test_preferences_change_contexts_and_columns(self):
        page = self.page(self.client.post("/corpus/1/preferences", data={
            "context_left": "1", "context_right": "1", "sep_token": "", "morphColumn": "on"
        }))
        self.assertIn("Updated preferences", page)
        corpus = self.corpus()
        self.assertEqual((corpus.context_left, corpus.context_right), (1, 1))
        token = self.db.session.get(WordToken, 3)
        self.assertEqual((token.left_context, token.right_context), ("seint", "mout"))
        self.assertNotIn("morph", corpus.displayed_columns_by_name)
        self.assertIn("lemma", corpus.displayed_columns_by_name)

    def test_one_annotation_column_stays(self):
        page = self.page(self.client.post("/corpus/1/preferences", data={
            "sep_token": "", "lemmaColumn": "on", "posColumn": "on", "morphColumn": "on"
        }))
        self.assertIn("Keep at least one", page)

    def test_refused_preferences_are_explained(self):
        with mock.patch.object(Corpus, "update_contexts", side_effect=PreferencesUpdateError("no way")):
            page = self.page(self.client.post("/corpus/1/preferences", data={
                "context_left": "1", "context_right": "1", "sep_token": ""
            }))
        self.assertIn("Failed to update preferences: no way", page)

    # Bookmark

    def test_bookmark_is_kept_and_followed(self):
        page = self.page(self.client.get("/corpus/1/bookmark", follow_redirects=True))
        self.assertIn("No bookmark found", page)

        expected = url_for("main.tokens_correct", corpus_id=1, page="1") + "#token_5_row"
        self.assertEqual(self.client.get("/corpus/1/bookmark?token_id=5&page=1").location, expected)
        self.assertEqual(Bookmark.query.one().token_id, 5)
        self.assertEqual(self.client.get("/corpus/1/bookmark").location, expected)

    # Statistics

    def test_statistics_count_the_corrections(self):
        self.assertEqual(self.correct(3, lemma="saint").status_code, 200)
        page = self.page(self.client.get("/corpus/1/info?limit=abc"))
        self.assertIn("saint", page)
        self.page(self.client.get("/corpus/get/1?limit=500"))

    # Deletion

    def test_deletion_asks_for_the_name(self):
        self.page(self.client.get("/corpus/1/delete"))
        page = self.page(self.client.post("/corpus/1/delete", data={"delete-name": "Wrong"}))
        self.assertIn("is not the one expected", page)
        self.assertIsNotNone(self.corpus())
        response = self.client.post("/corpus/1/delete", data={"delete-name": "Wauchier"})
        self.assertEqual(response.location, url_for("main.index"))
        self.assertIsNone(self.corpus())
        self.assertEqual(WordToken.query.count(), 0)

    # Favourites and token edition

    def test_favourite_is_toggled(self):
        for expected in (True, False):
            self.client.get("/corpus/favorite/1")
            self.db.session.expire_all()
            self.assertEqual(Favorite.query.filter_by(corpus_id=1).count() == 1, expected)

    def test_a_form_is_edited_inserted_and_removed(self):
        total = WordToken.query.count()
        for url in ("edit", "insert", "remove"):
            self.page(self.client.get(f"/corpus/1/tokens/{url}/3"))

        self.client.post("/corpus/1/tokens/edit/3", data={"form": "Martinz"})
        self.db.session.expire_all()
        self.assertEqual(self.db.session.get(WordToken, 3).form, "Martinz")

        self.client.post("/corpus/1/tokens/insert/3", data={"form": "nouvel"})
        self.assertEqual(WordToken.query.count(), total + 1)
        inserted = WordToken.query.filter_by(form="nouvel").one()

        page = self.page(self.client.post(f"/corpus/1/tokens/remove/{inserted.id}", data={"form": "no"},
                                          follow_redirects=True))
        self.assertIn("The form was not matched", page)
        self.client.post(f"/corpus/1/tokens/remove/{inserted.id}", data={"form": "nouvel"})
        self.assertEqual(WordToken.query.count(), total)
        self.page(self.client.get("/corpus/1/tokens/modifications_history"))

    def test_unknown_token(self):
        for url in ("edit", "insert", "remove"):
            self.assertEqual(self.client.get(f"/corpus/1/tokens/{url}/99999").status_code, 404, url)
