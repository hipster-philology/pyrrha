import os

import pytest

from app import db
from app.models import CorpusCustomDictionary, WordToken
from tests.test_playwright.base import TokenCorrect2CorporaHelpers


class TestAnnotationTableFeatures(TokenCorrect2CorporaHelpers):
    CORPUS = "wauchier"
    CORPUS_ID = "1"

    @pytest.fixture(autouse=True)
    def setup(self, page, url_for_port, app):
        self.page = page
        self.url_for = url_for_port
        self.app = app

    def shot(self, name):
        """ Screenshots are only written when SCREENSHOT_DIR is set """
        if os.environ.get("SCREENSHOT_DIR"):
            self.page.screenshot(path=os.path.join(os.environ["SCREENSHOT_DIR"], name + ".png"))

    def open(self, endpoint="main.tokens_correct", **kwargs):
        self.page.goto(self.url_for(endpoint, corpus_id=1, **kwargs))
        self.page.wait_for_load_state("networkidle")
        self.page.locator("#annotation-table .at-row").first.wait_for()

    def token(self, token_id):
        db.session.expire_all()
        return db.session.get(WordToken, token_id)

    def test_unallowed_value_is_highlighted_and_added_in_place(self):
        # Only the first three lemmas (de, saint, martin) are allowed
        self.addCorpus(with_allowed_lemma=True, partial_allowed_lemma=True)
        self.open()
        known = self.page.locator("#token_1_row .anno-field[data-field='lemma']")
        unknown = self.page.locator("#token_4_row .anno-field[data-field='lemma']")
        assert known.locator(".anno-dict-add").count() == 0
        value = self.token(4).lemma
        assert "invalid" in unknown.locator("input").get_attribute("class")
        self.shot("highlight")
        dialog = unknown.get_by_role("dialog")

        # "+" only asks: cancelling, with the button or Escape, adds nothing
        unknown.locator(".anno-dict-add").click()
        self.shot("confirm")
        dialog.get_by_role("button", name="Cancel").click()
        dialog.wait_for(state="detached")
        unknown.locator(".anno-dict-add").click()
        self.page.keyboard.press("Escape")
        dialog.wait_for(state="detached")
        db.session.expire_all()
        assert CorpusCustomDictionary.query.count() == 0

        unknown.locator(".anno-dict-add").click()
        dialog.get_by_role("button", name="Add to dictionary").click()
        unknown.locator(".anno-dict-add").wait_for(state="detached")
        assert "invalid" not in unknown.locator("input").get_attribute("class")
        db.session.expire_all()
        assert [word.label for word in CorpusCustomDictionary.query.all()] == [value]

    def test_bulk_correction_of_a_range(self):
        self.addCorpus()
        untouched = self.token(5).POS
        self.open()
        self.page.locator("#token_2_row .at-select").click()
        self.page.locator("#token_4_row .at-select").click(modifiers=["Shift"])
        assert self.page.locator(".at-bulk-count").text_content().strip() == "3 selected"

        # Something typed in a row which is not selected survives the bulk correction
        other = self.page.locator("#token_6_row .anno-field[data-field='POS'] input")
        other.click()
        other.fill("unsaved")
        field = self.page.locator(".at-bulk .anno-field[data-field='POS'] input")
        field.click()
        field.fill("VERcjg")
        self.shot("bulk")
        self.page.locator(".at-bulk-apply").click()
        self.page.locator(".at-bulk-status--ok").wait_for()

        for token_id in (2, 3, 4):
            assert self.token(token_id).POS == "VERcjg"
            row = self.page.locator(f"#token_{token_id}_row .anno-field[data-field='POS'] input")
            assert row.input_value() == "VERcjg"
        assert self.token(5).POS == untouched
        assert other.input_value() == "unsaved"

    def test_lemma_hint_leads_to_lemma_correction(self):
        self.addCorpus()
        lemma = self.token(2).lemma
        self.open()
        field = self.page.locator("#token_2_row .anno-field[data-field='lemma'] input")
        field.click()
        field.fill("newlemma")
        field.press("Tab")
        self.page.locator("#token_2_row .save-btn").click()
        hint = self.page.locator("#token_2_lemma_hint")
        hint.wait_for()
        self.shot("lemma-hint")
        hint.click()
        self.page.wait_for_load_state("networkidle")
        self.page.locator("#annotation-table .at-row").first.wait_for()
        self.page.get_by_text("Select all").click()
        self.shot("lemma-scope")
        self.page.locator(".srt-apply-btn").click()
        self.page.locator(".srt-status--ok").wait_for()
        db.session.expire_all()
        assert WordToken.query.filter_by(corpus=1, lemma=lemma).count() == 0

    def test_search_by_context(self):
        self.addCorpus()
        first, second = self.token(1), self.token(2)
        form, following = first.form, second.form
        self.page.goto(self.url_for("main.tokens_search_through_fields", corpus_id=1))
        self.page.locator("#form").fill(form)
        self.page.locator("#ctx_direction").select_option("next")
        self.page.locator("#ctx_form").fill(following)
        self.page.locator("#submit_search").click()
        self.page.wait_for_load_state("networkidle")
        self.page.locator("#annotation-table .at-row").first.wait_for()
        self.shot("context")
        assert self.page.locator("#token_1_row").count() == 1
        assert self.page.locator("#ctx_form").input_value() == following
        assert self.page.locator("#ctx_direction").input_value() == "next"

        self.open("main.tokens_similar_to_token", token_id=1)
        self.page.locator("a.context-search").click()
        assert self.page.locator("#form").input_value() == form

    def test_tab_key_in_value_lists(self):
        """ Tab types a tabulation in lists of values, and can still be used to leave the field """
        self.addCorpus(with_allowed_lemma=True, cl=True)
        self.page.goto(self.url_for("control_lists_bp.edit", cl_id=1, allowed_type="lemma"))
        field = self.page.locator("#allowed_values")
        field.fill("de")
        field.press("End")
        field.press("Tab")
        field.press_sequentially("of")
        assert field.input_value() == "de\tof"
        field.press("Escape")
        field.press("Tab")
        assert field.input_value() == "de\tof"
        assert not field.evaluate("el => el === document.activeElement")

    def test_radio_buttons_open_their_form_on_corpus_creation(self):
        self.page.goto(self.url_for("main.corpus_new"))
        self.page.locator("#checkbox_create").check()
        self.page.locator("#write_your_own").wait_for(state="visible")
        self.page.locator("#checkbox_reuse").check()
        self.page.locator("#write_your_own").wait_for(state="hidden")

    def test_too_large_text_is_not_sent(self):
        self.addCorpus(cl=True)
        self.app.config["TEXTFIELD_MAX_SIZE"] = 0.001
        self.page.goto(self.url_for("control_lists_bp.edit", cl_id=1, allowed_type="lemma"))
        messages = []
        self.page.on("dialog", lambda dialog: (messages.append(dialog.message), dialog.accept()))
        self.page.locator("#allowed_values").fill("a" * 2000)
        self.page.locator("#submit").click()
        self.page.wait_for_timeout(500)
        assert len(messages) == 1
        assert self.page.locator("#allowed_values").input_value() == "a" * 2000

    def test_lemmatizer_status_is_shown(self):
        answers = {"status": 400}
        # The test configuration has one service, which is not running: its answers are faked
        self.page.route(
            lambda url: url.startswith("http://localhost:4567/"),
            lambda route: route.fulfill(status=answers["status"], headers={"Access-Control-Allow-Origin": "*"})
        )
        self.page.goto(self.url_for("main.corpus_new"))
        select, status = self.page.locator("#language-model"), self.page.locator("#service-status")
        select.select_option(index=1)
        self.page.locator("#service-status.text-success").wait_for()
        answers["status"] = 503
        select.select_option(value="disabled")
        select.select_option(index=1)
        self.page.locator("#service-status.text-danger").wait_for()
        assert status.inner_text()
