""" Getting a corpus and its history out of the application """
import csv
from io import StringIO

from lxml import etree

from app.models import Column, WordToken
from app.utils.tsv import TSV_CONFIG
from .base import TestBase


TEI = "{http://www.tei-c.org/ns/1.0}"


class TestExports(TestBase):

    def setUp(self):
        super().setUp()
        self.addCorpus("wauchier")
        self.total = WordToken.query.count()
        token = self.db.session.get(WordToken, 1)
        token.gloss = "from & <of>"
        token.no_space_after = True
        token.token_reference = "ref-1"
        # The fixture predates glosses: show their column
        self.db.session.add(Column(corpus_id=1, heading="Gloss", hidden=False))
        self.db.session.commit()
        response = self.client.post("/corpus/1/tokens/correct/3",
                                    data={"lemma": "=martinus", "POS": "NOMpro", "morph": "None"})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))

    def download(self, url, filename):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Disposition"], f'attachment; filename="{filename}"')
        return response.get_data(as_text=True)

    def rows(self, text):
        return list(csv.DictReader(StringIO(text), **TSV_CONFIG))

    def test_export_page(self):
        self.assertIn("format=tsv", self.client.get("/corpus/1/tokens").get_data(as_text=True))

    def test_tsv(self):
        rows = self.rows(self.download("/corpus/1/tokens?format=tsv", "wauchier.tsv"))
        self.assertEqual(len(rows), self.total)
        self.assertEqual(
            {k: rows[0][k] for k in ("token_reference", "form", "lemma", "gloss", "NoSpaceAfter")},
            {"token_reference": "ref-1", "form": "De", "lemma": "de", "gloss": "from & <of>", "NoSpaceAfter": "1"}
        )
        self.assertEqual((rows[2]["lemma"], rows[2]["NoSpaceAfter"]), ("=martinus", "0"))

    def test_tei_formats_are_well_formed_and_complete(self):
        for name, filename in (("tei-msd", "wauchier.xml"), ("tei-geste", "wauchier.xml"),
                               ("standoff-tei", "wauchier-standoff.xml")):
            with self.subTest(name):
                text = self.download(f"/corpus/1/tokens?format={name}", filename)
                root = etree.fromstring(text.encode())
                self.assertTrue(root.tag.startswith(TEI), root.tag)
                words = root.findall(f".//{TEI}w")
                self.assertEqual(len(words), self.total)
                self.assertIn("martinus", text)

    def test_history_and_its_download(self):
        page = self.client.get("/corpus/1/tokens/history?page=x&limit=5000").get_data(as_text=True)
        self.assertIn("martinus", page)
        self.assertEqual(self.client.get("/corpus/get/1/history").status_code, 301)

        rows = self.rows(self.download("/corpus/1/tokens/history/download", "wauchier-history.tsv"))
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["user"], rows[0]["lemma_old"]), ("a.admin", "martin"))
        # Spreadsheets would run a value starting with "=" as a formula
        self.assertEqual(rows[0]["lemma_new"], "'=martinus")
        self.assertIn("Martin", rows[0]["context"])
