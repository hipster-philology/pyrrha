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
