""" Editing the lemma of a control list one by one """
from app.models import AllowedLemma
from .base import TestBase


class TestLemmaList(TestBase):

    url = "/controls/1/read/lemma"

    def setUp(self):
        super().setUp()
        self.addCorpus("wauchier", with_allowed_lemma=True, partial_allowed_lemma=True)

    def labels(self):
        self.db.session.expire_all()
        return {lemma.label for lemma in AllowedLemma.query.filter_by(control_list=1)}

    def add(self, lemmas):
        return self.client.open(self.url, method="UPDATE", json={"lemmas": lemmas})

    def test_list_is_filtered_by_keyword(self):
        page = self.client.get(self.url + "?kw=saint&limit=999999").get_data(as_text=True)
        self.assertIn("saint", page)
        self.assertNotIn("martin</", page)

    def test_lemmas_are_added_with_their_gloss(self):
        before = self.labels()
        response = self.add("un deux\ntrois\tthree\n")
        self.assertEqual(response.json["message"], "Data saved")
        self.assertEqual(self.labels() - before, {"un", "deux", "trois"})
        self.assertEqual(AllowedLemma.query.filter_by(label="trois").one().readable, "three")

    def test_existing_lemmas_are_skipped_and_counted(self):
        response = self.add("saint nouveau")
        self.assertIn("1 already existing lemma(s) skipped", response.json["message"])

    def test_nothing_to_add(self):
        self.assertEqual(self.add("").status_code, 400)

    def test_a_lemma_is_deleted(self):
        lemma = AllowedLemma.query.filter_by(control_list=1, label="saint").one().id
        self.assertEqual(self.client.delete(f"{self.url}?id={lemma}").status_code, 200)
        self.assertNotIn("saint", self.labels())
        self.assertEqual(self.client.delete(f"{self.url}?id=99999").status_code, 404)

    def test_unknown_category(self):
        page = self.client.get("/controls/1/read/other", follow_redirects=True).get_data(as_text=True)
        self.assertIn("petit coquin", page)
