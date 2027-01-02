from flask import url_for

from app.models import (
    AllowedLemma, ControlLists, Corpus, CorpusCustomDictionary, PublicationStatus, User,
)
from app.utils import PyrrhaError
from app.utils.response import format_api_like_reply
from .base import TestBase


class TestSmallIssues(TestBase):

    def setUp(self):
        super().setUp()
        self.db.session.add(ControlLists(id=1, name="CL", public=PublicationStatus.public))
        self.db.session.add(Corpus(id=1, name="C", control_lists_id=1))
        self.db.session.commit()

    def test_custom_dictionary_suggests_pos(self):
        self.db.session.add(CorpusCustomDictionary(**CorpusCustomDictionary.POS_preproc("NOMxyz", 1)))
        self.db.session.commit()
        results = CorpusCustomDictionary.get_like(1, "NOM", True, category="POS")
        self.assertEqual([format_api_like_reply(r, "POS") for r in results], ["NOMxyz"])

    def test_a_public_list_can_be_made_private(self):
        url = url_for("control_lists_bp.go_private", control_list_id=1)
        page = self.client.get(url_for("control_lists_bp.get", control_list_id=1)).get_data(as_text=True)
        self.assertIn(url, page)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.db.session.expire_all()
        self.assertEqual(self.db.session.get(ControlLists, 1).public, PublicationStatus.private)

    def test_duplicated_lemmas_are_added_once_with_a_warning(self):
        url = url_for("control_lists_bp.edit", cl_id=1, allowed_type="lemma")
        page = self.client.post(url, data={"allowed_values": "de\nde\tof\nle"}).get_data(as_text=True)
        self.assertIn("Duplicated lemmas were added only once: de", page)
        self.assertEqual({(x.label, x.readable) for x in AllowedLemma.query}, {("de", "of"), ("le", None)})
        with self.assertRaises(PyrrhaError):
            AllowedLemma.add_batch(["a\tone", "a\ttwo"], 1)

    def test_textfield_limit_is_given_to_the_page(self):
        url = url_for("control_lists_bp.edit", cl_id=1, allowed_type="lemma")
        self.assertNotIn("data-textfield-max", self.client.get(url).get_data(as_text=True))
        self.app.config["TEXTFIELD_MAX_SIZE"] = 2.0
        self.assertIn('data-textfield-max="2.0"', self.client.get(url).get_data(as_text=True))

    def test_news_come_from_the_changelog(self):
        """ #172: readable when logged out, without the notes for operators """
        client = self.app.test_client()
        for url in (url_for("main.news"), url_for("main.index")):
            with self.subTest(url=url):
                page = client.get(url).get_data(as_text=True)
                self.assertIn("Latest changes", page)
                self.assertIn("Correct several lines at once.", page)
                self.assertNotIn("db-upgrade", page)
                self.assertNotIn("add-columns", page)
