from app.models import AllowedLemma
from tests.test_requesting.base import TestBase


class TestLemmaGloss(TestBase):

    def glosses(self):
        self.db.session.expire_all()
        return {
            allowed.label: allowed.readable
            for allowed in AllowedLemma.query.filter(AllowedLemma.control_list == 1)
        }

    def add(self, lemmas):
        return self.client.open(
            "/controls/1/read/lemma", method="UPDATE", json={"lemmas": lemmas}
        )

    def test_add_export_and_autocomplete(self):
        self.addCorpus("wauchier", with_allowed_lemma=False)
        self.assertEqual(self.add("pesar\tsorrow (noun)\npesar2\tto weigh (verb)\nde le").status_code, 200)
        self.assertEqual(
            self.glosses(),
            {"pesar": "sorrow (noun)", "pesar2": "to weigh (verb)", "de": None, "le": None}
        )
        # A new gloss updates an existing lemma; a bare lemma keeps its gloss
        self.assertEqual(self.add("pesar\tgrief\npesar2").status_code, 200)
        self.assertEqual(self.glosses()["pesar"], "grief")
        self.assertEqual(self.glosses()["pesar2"], "to weigh (verb)")

        exported = AllowedLemma.to_input_format(AllowedLemma.query.filter(AllowedLemma.control_list == 1))
        self.assertIn("pesar\tgrief", exported.split("\n"))
        self.assertIn("de", exported.split("\n"))

        self.assertCountEqual(
            self.client.get("/controls/1/api/lemma?form=pes").json,
            [{"value": "pesar", "label": "grief"}, {"value": "pesar2", "label": "to weigh (verb)"}]
        )
        self.assertEqual(self.client.get("/controls/1/api/lemma?form=de").json, ["de"])
        self.assertIn("to weigh (verb)", self.client.get("/controls/1/read/lemma").data.decode())

    def test_edit_whole_list(self):
        self.addCorpus("wauchier", with_allowed_lemma=False)
        self.client.post("/controls/1/edit/lemma", data={"allowed_values": "a\tfirst\r\nb\r\n"})
        self.assertEqual(self.glosses(), {"a": "first", "b": None})
        self.assertIn("a\tfirst", self.client.get("/controls/1/edit/lemma").data.decode())
