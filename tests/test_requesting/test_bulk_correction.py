from app.models import ChangeRecord, WordToken
from tests.test_requesting.base import TestBase


class TestBulkCorrection(TestBase):

    def post(self, **payload):
        return self.client.post("/corpus/1/tokens/correct/bulk", json=payload)

    def values(self, *ids):
        self.db.session.expire_all()
        return [
            (tok.lemma, tok.POS, tok.morph)
            for tok in (self.db.session.get(WordToken, i) for i in ids)
        ]

    def test_apply_to_selection(self):
        self.addCorpus("wauchier")
        before = self.values(1, 2)
        response = self.post(token_ids=[1, 2], POS="VERcjg", lemma="")
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual([t["id"] for t in response.json["tokens"]], [1, 2])
        # Only the POS changes, and each token gets its own history record
        self.assertEqual(self.values(1, 2), [(lemma, "VERcjg", morph) for lemma, _, morph in before])
        self.assertEqual(ChangeRecord.query.count(), 2)

    def test_one_invalid_value_changes_nothing(self):
        self.addCorpus("wauchier", with_allowed_pos=True, partial_allowed_pos=True)
        before = self.values(1, 2)
        response = self.post(token_ids=[1, 2], POS="nope", lemma="martin")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json["details"], {"lemma": True, "POS": False, "morph": True})
        self.assertEqual(self.values(1, 2), before)

    def test_nothing_to_change(self):
        self.addCorpus("wauchier")
        self.assertEqual(self.post(token_ids=[1], lemma="").status_code, 400)

    def test_malformed(self):
        self.addCorpus("wauchier")
        for payload in ({}, {"token_ids": []}, {"token_ids": "1"}, {"token_ids": [1], "lemma": 3}):
            self.assertEqual(self.post(**payload).status_code, 400, payload)
