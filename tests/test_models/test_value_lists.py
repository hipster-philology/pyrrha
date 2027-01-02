from app.models import AllowedLemma, AllowedMorph, ControlLists
from app.utils import PyrrhaError
from app.utils.forms import read_input_morph
from tests.test_models.base import TestModels


class TestValueListInput(TestModels):
    """ What the control list editor accepts """

    def setUp(self):
        super().setUp()
        self.db.session.add(ControlLists(id=1, name="List"))
        self.db.session.commit()
        self.control_list = self.db.session.get(ControlLists, 1)

    def morphs(self):
        return [(m.label, m.readable, m.pos) for m in AllowedMorph.query.order_by(AllowedMorph.id)]

    def save_morphs(self, text):
        self.control_list.update_allowed_values("morph", read_input_morph(text))

    def test_pos_separators_and_header_case(self):
        self.save_morphs("Label\tReadable\tpos\nm1\tone\tNOM, DET,ADJ  PRO\nm2\ttwo\t")
        self.assertEqual(self.morphs(), [("m1", "one", "NOM DET ADJ PRO"), ("m2", "two", None)])

    def test_refused_input_keeps_the_list(self):
        self.save_morphs("label\nm1")
        for text in ("m2\nm3", "m2", "readable\tPOS\nx\tNOM", "label\treadable\n\tno label"):
            with self.subTest(text=text), self.assertRaises(PyrrhaError):
                self.save_morphs(text)
            self.assertEqual(self.morphs(), [("m1", "m1", None)])

    def test_gloss_without_lemma_is_refused(self):
        self.control_list.update_allowed_values("lemma", ["a\tgloss"])
        with self.assertRaises(PyrrhaError):
            self.control_list.update_allowed_values("lemma", ["b", "\torphan"])
        self.assertEqual([(l.label, l.readable) for l in AllowedLemma.query], [("a", "gloss")])
