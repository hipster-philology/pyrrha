"""Playwright tests for the sub-token editor ("de+le" values edited as a list of sub-tokens)."""
import pytest
from playwright.sync_api import expect

from app import db
from app.models import AllowedLemma, Column, ControlLists, WordToken
from tests.test_playwright.base import TokenCorrectHelpers


class TestSubTokens(TokenCorrectHelpers):
    @pytest.fixture(autouse=True)
    def setup(self, page, url_for_port, app):
        self.page = page
        self.url_for = url_for_port
        self.app = app

    def _open(self, separator="+"):
        corpus = self.addCorpus(with_token=True, tokens_up_to=24)
        cl = db.session.get(ControlLists, corpus.control_lists_id)
        cl.sub_separator_lemma = cl.sub_separator_pos = cl.sub_separator_morph = separator
        token = db.session.get(WordToken, 1)
        token.lemma, token.POS, token.morph = "de+le", "PRE+ART", "None+Gend=Masc"
        db.session.commit()
        self.page.goto(self.url_for("main.tokens_correct", corpus_id=corpus.id))
        self.page.wait_for_load_state("networkidle")
        self.page.locator(".at-loading").wait_for(state="hidden", timeout=10000)
        return self.page.locator("#token_1_row"), self.page.locator("#token_2_row")

    def test_compound_opens_as_sub_token_cards(self):
        row, _ = self._open()
        cards = row.locator(".sub-card")
        assert cards.count() == 2
        assert cards.nth(0).locator("[data-field='lemma'] input").input_value() == "de"
        assert cards.nth(1).locator("[data-field='lemma'] input").input_value() == "le"
        assert cards.nth(0).locator("[data-field='POS'] input").input_value() == "PRE"
        assert cards.nth(1).locator("[data-field='morph'] input").input_value() == "Gend=Masc"
        assert row.locator(".sub-split-btn").count() == 0

    def test_add_sub_token_and_save(self):
        row, _ = self._open()
        row.locator(".sub-add-btn").click()
        expect(row.locator(".sub-card")).to_have_count(3)
        third = row.locator(".sub-card").nth(2)
        third.locator("[data-field='lemma'] input").click()
        third.locator("[data-field='lemma'] input").type("bon")
        third.locator("[data-field='POS'] input").click()
        third.locator("[data-field='POS'] input").type("ADJ")
        row.locator("button.save-btn").click()
        row.locator(".save-status.save-ok").wait_for(state="visible", timeout=10000)
        token = db.session.get(WordToken, 1)
        db.session.refresh(token)
        assert token.lemma == "de+le+bon"
        assert token.POS == "PRE+ART+ADJ"
        assert token.morph == "None+Gend=Masc"

    def test_reorder_and_remove(self):
        row, _ = self._open()
        row.locator(".sub-card").nth(0).locator(".sub-btn[title='Move down']").click()
        assert row.locator(".sub-card").nth(0).locator("[data-field='lemma'] input").input_value() == "le"
        row.locator("button.save-btn").click()
        row.locator(".save-status.save-ok").wait_for(state="visible", timeout=10000)
        token = db.session.get(WordToken, 1)
        db.session.refresh(token)
        assert (token.lemma, token.POS, token.morph) == ("le+de", "ART+PRE", "Gend=Masc+None")
        # Removing down to one sub-token collapses to the plain fields
        row.locator(".sub-card").nth(1).locator(".sub-btn--remove").click()
        expect(row.locator(".sub-card")).to_have_count(0)
        assert row.locator("[data-field='lemma'] input").input_value() == "le"

    def test_split_a_plain_token(self):
        _, row = self._open()
        expect(row.locator(".sub-card")).to_have_count(0)
        row.locator(".sub-split-btn").click()
        expect(row.locator(".sub-card")).to_have_count(2)

    def test_disabled_without_separator(self):
        row, row2 = self._open(separator=None)
        expect(row.locator(".sub-card")).to_have_count(0)
        assert row2.locator(".sub-split-btn").count() == 0
        assert row.locator("[data-field='lemma'] input").input_value() == "de+le"

    def test_available_with_only_morph_shown(self):
        corpus = self.addCorpus(with_token=True, tokens_up_to=5)
        for column in Column.query.filter_by(corpus_id=corpus.id):
            column.hidden = column.heading in ("Lemma", "POS", "Similar")
        db.session.get(WordToken, 1).morph = "None+Gend=Masc"
        db.session.commit()
        self.page.goto(self.url_for("main.tokens_correct", corpus_id=corpus.id))
        self.page.wait_for_load_state("networkidle")
        self.page.locator(".at-loading").wait_for(state="hidden", timeout=10000)
        expect(self.page.locator("#token_1_row .sub-card")).to_have_count(2)
        button = self.page.locator("#token_2_row .sub-split-btn")
        assert button.is_visible()
        button.click()
        cards = self.page.locator("#token_2_row .sub-card")
        assert cards.count() == 2
        assert cards.nth(0).locator("[data-field='morph'] input").count() == 1
        assert cards.nth(0).locator("[data-field='lemma']").count() == 0

    def test_column_without_separator_stays_whole(self):
        corpus = self.addCorpus(with_token=True, tokens_up_to=5)
        cl = db.session.get(ControlLists, corpus.control_lists_id)
        cl.sub_separator_lemma = "+"
        cl.sub_separator_pos = "+"
        cl.sub_separator_morph = None
        token = db.session.get(WordToken, 1)
        token.lemma, token.POS, token.morph = "de+le", "PRE+ART", "None+Gend=Masc"
        db.session.commit()
        self.page.goto(self.url_for("main.tokens_correct", corpus_id=corpus.id))
        self.page.wait_for_load_state("networkidle")
        self.page.locator(".at-loading").wait_for(state="hidden", timeout=10000)
        row = self.page.locator("#token_1_row")
        expect(row.locator(".sub-card")).to_have_count(2)
        assert row.locator(".sub-card [data-field='morph']").count() == 0
        morph = row.locator(".sub-whole [data-field='morph'] input")
        assert morph.input_value() == "None+Gend=Masc"
        # Editing the whole-token field and a part saves both
        morph.click()
        morph.fill("")
        morph.type("Gend=Fem")
        morph.press("Tab")
        row.locator(".sub-card").nth(1).locator("[data-field='lemma'] input").click()
        row.locator(".sub-card").nth(1).locator("[data-field='lemma'] input").fill("")
        row.locator(".sub-card").nth(1).locator("[data-field='lemma'] input").type("la")
        row.locator("button.save-btn").click()
        row.locator(".save-status.save-ok").wait_for(state="visible", timeout=10000)
        token = db.session.get(WordToken, 1)
        db.session.refresh(token)
        assert (token.lemma, token.POS, token.morph) == ("de+la", "PRE+ART", "Gend=Fem")

    def test_other_separator_for_one_column(self):
        corpus = self.addCorpus(with_token=True, tokens_up_to=5)
        cl = db.session.get(ControlLists, corpus.control_lists_id)
        cl.sub_separator_morph = "|"
        token = db.session.get(WordToken, 1)
        token.lemma, token.POS, token.morph = "de+le", "PRE+ART", "None|Gend=Masc"
        db.session.commit()
        self.page.goto(self.url_for("main.tokens_correct", corpus_id=corpus.id))
        self.page.wait_for_load_state("networkidle")
        self.page.locator(".at-loading").wait_for(state="hidden", timeout=10000)
        cards = self.page.locator("#token_1_row .sub-card")
        expect(cards).to_have_count(2)
        assert cards.nth(1).locator("[data-field='morph'] input").input_value() == "Gend=Masc"

    def test_exact_annotations_and_single_values_stay_whole(self):
        corpus = self.addCorpus(with_token=True, with_allowed_lemma=True, tokens_up_to=5)
        db.session.add(AllowedLemma(label="c+est", label_uniform="c+est", control_list=corpus.control_lists_id))
        db.session.get(WordToken, 1).lemma = "c+est"      # allowed as a whole: not a compound
        db.session.get(WordToken, 2).lemma = "."          # punctuation: a single value
        db.session.get(WordToken, 3).lemma = "de+le"      # real compound
        db.session.commit()
        self.page.goto(self.url_for("main.tokens_correct", corpus_id=corpus.id))
        self.page.wait_for_load_state("networkidle")
        self.page.locator(".at-loading").wait_for(state="hidden", timeout=10000)
        expect(self.page.locator("#token_3_row .sub-card")).to_have_count(2)
        assert self.page.locator("#token_1_row .sub-card").count() == 0
        assert self.page.locator("#token_2_row .sub-card").count() == 0
        assert self.page.locator("#token_1_row [data-field='lemma'] input").input_value() == "c+est"

    def test_invalid_part_is_flagged_alone(self):
        corpus = self.addCorpus(with_token=True, with_allowed_lemma=True, tokens_up_to=24)
        self.page.goto(self.url_for("main.tokens_correct", corpus_id=corpus.id))
        self.page.wait_for_load_state("networkidle")
        self.page.locator(".at-loading").wait_for(state="hidden", timeout=10000)
        row = self.page.locator("#token_1_row")
        row.locator(".sub-split-btn").click()
        cards = row.locator(".sub-card")
        cards.nth(0).locator("[data-field='lemma'] input").click()
        cards.nth(0).locator("[data-field='lemma'] input").fill("")
        cards.nth(0).locator("[data-field='lemma'] input").type("martin")
        cards.nth(0).locator("[data-field='lemma'] input").press("Tab")  # commits the value, closes the dropdown
        cards.nth(1).locator("[data-field='lemma'] input").click()
        cards.nth(1).locator("[data-field='lemma'] input").type("NOT-A-LEMMA")
        row.locator("button.save-btn").click()
        cards.nth(1).locator(".field-error-popdown").wait_for(state="visible", timeout=10000)
        assert cards.nth(0).locator(".field-error-popdown").count() == 0
        token = db.session.get(WordToken, 1)
        db.session.refresh(token)
        assert "NOT-A-LEMMA" not in (token.lemma or "")


class TestSubSeparatorSetting(TokenCorrectHelpers):
    @pytest.fixture(autouse=True)
    def setup(self, page, url_for_port, app):
        self.page = page
        self.url_for = url_for_port
        self.app = app

    def _open_settings(self):
        corpus = self.addCorpus(with_token=True, tokens_up_to=5)
        self.page.goto(self.url_for("control_lists_bp.ignore_terms_filter", control_list_id=corpus.control_lists_id))
        return corpus

    def test_control_lists_start_with_default_separators(self):
        corpus = self._open_settings()
        assert self.page.locator("#sub_separator_lemma").input_value() == "+"
        assert self.page.locator("#sub_separator_pos").input_value() == "."
        assert self.page.locator("#sub_separator_morph").input_value() == "+"
        db.session.expire_all()
        cl = db.session.get(ControlLists, corpus.control_lists_id)
        assert cl.sub_separators == {"lemma": "+", "POS": ".", "morph": "+"}

    def test_separator_can_be_changed_and_cleared(self):
        corpus = self._open_settings()
        self.page.locator("#sub_separator_morph").fill("|")
        self.page.locator("#sub_separator_pos").fill("")
        self.page.locator("#submit").click()
        self.page.wait_for_load_state("networkidle")
        db.session.expire_all()
        cl = db.session.get(ControlLists, corpus.control_lists_id)
        assert cl.sub_separators == {"lemma": "+", "POS": None, "morph": "|"}
        assert self.page.locator("#sub_separator_morph").input_value() == "|"
        assert self.page.locator("#sub_separator_pos").input_value() == ""
