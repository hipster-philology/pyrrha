from app.models import (
    AllowedMorph, AllowedPOS, Column, ControlLists, Corpus, CorpusCustomDictionary, WordToken
)
from app.utils.forms import read_input_morph
from tests.test_requesting.base import TestBase


MORPHS = "label\treadable\tPOS\nTense=Pres\tpresent\tVER AUX\nGender=Fem\tfeminine\tNOM ADJ\n_\tnone\t\n"


class TestMorphByPOS(TestBase):

    def load(self):
        self.db.session.add(ControlLists(id=1, name="CL"))
        self.db.session.add(Corpus(id=1, name="Corpus", control_lists_id=1))
        self.db.session.flush()
        for heading in ("Lemma", "POS", "Morph"):
            self.db.session.add(Column(heading=heading, corpus_id=1))
        AllowedPOS.add_batch(["VER", "AUX", "NOM", "ADJ"], 1)
        AllowedMorph.add_batch(read_input_morph(MORPHS), 1)
        for order_id, (pos, morph) in enumerate(
            [("VER", "Tense=Pres"), ("NOM", "Tense=Pres"), ("NOM", "Gender=Fem"), ("VER", "_"), ("VER", "nope")], 1
        ):
            self.db.session.add(WordToken(
                corpus=1, order_id=order_id, form="f", lemma="l", POS=pos, morph=morph, label_uniform="l"
            ))
        self.db.session.commit()
        return self.db.session.get(Corpus, 1)

    def test_highlight_and_unallowed_list(self):
        corpus = self.load()
        invalid = corpus.invalid_columns(corpus.get_tokens().all())
        self.assertEqual(list(invalid.values()), [[], ["morph"], [], [], ["morph"]])
        self.assertEqual([t.order_id for t in corpus.get_unallowed("morph")], [2, 5])
        # The custom dictionary lifts the restriction
        self.db.session.add(CorpusCustomDictionary(corpus=1, category="morph", label="Tense=Pres"))
        self.db.session.commit()
        self.assertEqual([t.order_id for t in corpus.get_unallowed("morph")], [5])

    def test_save(self):
        self.load()
        save = lambda **data: self.client.post("/corpus/1/tokens/correct/1", data={"lemma": "l", **data})
        response = save(POS="NOM", morph="Tense=Pres")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json["details"], {"lemma": True, "POS": True, "morph": False})
        self.assertEqual(save(POS="NOM", morph="Gender=Fem").status_code, 200)
        # Bulk: a morphology alone is checked against each token's own POS
        bulk = lambda ids: self.client.post(
            "/corpus/1/tokens/correct/bulk", json={"token_ids": ids, "morph": "Tense=Pres"}
        )
        self.assertEqual(bulk([3, 4]).status_code, 403)
        self.assertEqual(bulk([4]).status_code, 200)

    def test_autocomplete_and_export(self):
        self.load()
        search = lambda pos: [
            item["value"] for item in
            self.client.post("/controls/1/api/morph", json={"form": "e", "pos": pos}).json
        ]
        self.assertCountEqual(search(""), ["Tense=Pres", "Gender=Fem", "_"])
        self.assertCountEqual(search("AUX"), ["Tense=Pres", "_"])
        self.assertCountEqual(search("ADJ"), ["Gender=Fem", "_"])
        self.assertCountEqual(search("AD"), ["_"])

        exported = AllowedMorph.to_input_format(AllowedMorph.query.filter(AllowedMorph.control_list == 1))
        self.assertEqual(exported.replace("\r", ""), MORPHS)
        self.assertIn("Tense=Pres\tpresent\tVER AUX", self.client.get("/controls/1/edit/morph").data.decode())
        self.assertIn("VER AUX", self.client.get("/controls/1/read/morph").data.decode())
