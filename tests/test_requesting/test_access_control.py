""" What an ordinary account must not be able to do to the data of others """
from flask import current_app, url_for
from werkzeug.test import Client

from app.models import (
    AllowedLemma, Column, ControlLists, ControlListsUser, Corpus, CorpusUser, PublicationStatus, User
)
from app.markdown_ext import render_markdown
from .base import TestBase


class TestAccessControl(TestBase):

    def setUp(self):
        super().setUp()
        self.alice = self.add_user("alice")
        self.mallory = self.add_user("mallory")
        self.private = self.add_list("private", owner=self.alice)
        self.db.session.add(AllowedLemma(label="secretlemma", label_uniform="secretlemma",
                                         control_list=self.private))
        self.db.session.commit()
        self.private_corpus = self.add_corpus_for("alice corpus", self.private, self.alice)
        self.own = self.add_list("mallory list", owner=self.mallory)
        self.own_corpus = self.add_corpus_for("mallory corpus", self.own, self.mallory)
        self.as_mallory = self.log_in("mallory")

    # Helpers

    def add_user(self, name):
        user = User(first_name=name, last_name=name, email=f"{name}@example.org",
                    password="correct horse", confirmed=True)
        self.db.session.add(user)
        self.db.session.commit()
        return user.id

    def add_list(self, name, owner, public=PublicationStatus.private):
        control_list = ControlLists(name=name, public=public)
        self.db.session.add(control_list)
        self.db.session.flush()
        self.db.session.add(ControlListsUser(control_lists_id=control_list.id, user_id=owner, is_owner=True))
        self.db.session.commit()
        return control_list.id

    def add_member(self, corpus_id, user_id, is_owner=False):
        self.db.session.add(CorpusUser(
            corpus=self.db.session.get(Corpus, corpus_id), user=self.db.session.get(User, user_id),
            is_owner=is_owner
        ))
        self.db.session.commit()

    def add_corpus_for(self, name, control_list_id, owner):
        corpus = Corpus(name=name, control_lists_id=control_list_id,
                        columns=[Column(heading="Lemma"), Column(heading="POS"), Column(heading="Morph")])
        self.db.session.add(corpus)
        self.db.session.commit()
        self.add_member(corpus.id, owner, is_owner=True)
        return corpus.id

    def log_in(self, name) -> Client:
        client = self.app.test_client()
        client.post(url_for("account.login"), data={"email": f"{name}@example.org", "password": "correct horse"})
        return client

    def members(self, control_list_id):
        self.db.session.expire_all()
        return {link.user_id: bool(link.is_owner)
                for link in ControlListsUser.query.filter_by(control_lists_id=control_list_id)}

    def list_of(self, corpus_id):
        self.db.session.expire_all()
        return self.db.session.get(Corpus, corpus_id).control_lists_id

    def save_corpus_users(self, client, corpus_id, users, owners):
        return client.post(f"/dashboard/manage-corpus-users/{corpus_id}",
                           data={"user_id": [str(u) for u in users], "ownership": [str(u) for u in owners]})

    # Tests

    def test_values_of_a_private_list_are_not_readable(self):
        url = f"/controls/{self.private}/api/lemma?form=secret"
        self.assertEqual(self.as_mallory.get(url).status_code, 403)
        self.assertEqual(self.log_in("alice").get(url).json, ["secretlemma"])

    def test_corpus_users_keep_suggestions_without_a_link_to_the_list(self):
        self.add_member(self.private_corpus, self.mallory)
        response = self.as_mallory.get(f"/controls/{self.private}/api/lemma?form=secret")
        self.assertEqual(response.json, ["secretlemma"])

    def test_a_private_list_cannot_be_attached_by_its_id(self):
        self.as_mallory.post(f"/corpus/{self.own_corpus}/switch_cl",
                             data={"control_list_select": str(self.private)})
        self.assertEqual(self.list_of(self.own_corpus), self.own)

        response = self.as_mallory.post("/corpus/new/init", json={
            "name": "stolen", "control_list": "reuse", "control_list_select": self.private,
            "lemmaColumn": False, "posColumn": False, "morphColumn": False
        })
        self.assertEqual(response.status_code, 400, response.json)

        self.as_mallory.post("/corpus/new", data={
            "name": "stolen too", "tsv": "form\tlemma\tPOS\tmorph\na\ta\tX\t_\n", "control_list": "reuse",
            "control_list_select": str(self.private), "context_left": "3", "context_right": "3",
            "lemmaColumn": "y", "POSColumn": "y", "morphColumn": "y"
        })
        self.assertEqual(Corpus.query.filter(Corpus.name.like("stolen%")).count(), 0)
        self.assertEqual(self.members(self.private), {self.alice: True})

    def test_switching_lists_needs_a_post(self):
        public = self.add_list("public", owner=self.alice, public=PublicationStatus.public)
        self.as_mallory.get(f"/corpus/{self.own_corpus}/switch_cl?control_list_select={public}")
        self.assertEqual(self.list_of(self.own_corpus), self.own)
        self.as_mallory.post(f"/corpus/{self.own_corpus}/switch_cl", data={"control_list_select": str(public)})
        self.assertEqual(self.list_of(self.own_corpus), public)

    def test_reusing_a_list_does_not_change_its_filters(self):
        public = self.add_list("public", owner=self.alice, public=PublicationStatus.public)
        response = self.as_mallory.post("/corpus/new/init", json={
            "name": "reuse", "control_list": "reuse", "control_list_select": public, "punct": "punct",
            "lemmaColumn": False, "posColumn": False, "morphColumn": False
        })
        self.assertEqual(response.status_code, 200, response.json)
        self.db.session.expire_all()
        self.assertFalse(self.db.session.get(ControlLists, public).filter_punct)

    def test_corpus_users_page_leaves_the_other_users_of_the_list(self):
        public = self.add_list("public", owner=self.alice, public=PublicationStatus.public)
        corpus = self.add_corpus_for("on public", public, self.mallory)
        self.save_corpus_users(self.as_mallory, corpus, users=[self.mallory], owners=[self.mallory])
        self.assertEqual(self.members(public), {self.alice: True, self.mallory: False})

    def test_corpus_users_follow_into_the_list_of_its_owner(self):
        self.save_corpus_users(self.as_mallory, self.own_corpus,
                               users=[self.mallory, self.alice], owners=[self.mallory])
        self.assertEqual(self.members(self.own), {self.mallory: True, self.alice: False})
        self.save_corpus_users(self.as_mallory, self.own_corpus, users=[self.mallory], owners=[self.mallory])
        self.assertEqual(self.members(self.own), {self.mallory: True})

    def test_publishing_a_list_needs_a_post(self):
        self.assertEqual(self.client.get(f"/controls/{self.private}/go_public").status_code, 405)
        self.client.post(f"/controls/{self.private}/go_public")
        self.db.session.expire_all()
        self.assertEqual(self.db.session.get(ControlLists, self.private).public, PublicationStatus.public)

    def test_unknown_host_names_are_refused(self):
        self.app.config["TRUSTED_HOSTS"] = ["pyrrha.example"]
        client = self.app.test_client()
        url = "/account/reset-password"
        self.assertEqual(client.get(url, base_url="https://evil.example").status_code, 400)
        self.assertEqual(client.get(url, base_url="https://pyrrha.example").status_code, 200)


class TestMarkdown(TestBase):

    def test_scripts_and_unsafe_links_are_removed(self):
        html = render_markdown(
            '<script>alert(1)</script>\n\n<img src="x" onerror="alert(1)">\n\n[a](javascript:alert(1))'
        )
        for unwanted in ("<script", "onerror", "javascript:", "alert(1)</"):
            self.assertNotIn(unwanted, html)

    def test_formatting_is_kept(self):
        html = render_markdown("# Title\n\n- **bold** [site](https://example.org)")
        for expected in ("<h1>Title</h1>", "<li>", "<strong>bold</strong>", 'href="https://example.org"'):
            self.assertIn(expected, html)
        self.assertEqual(render_markdown(None), "")


class TestDefaultAdministrator(TestBase):

    def test_password_comes_from_the_configuration(self):
        User.query.delete()
        current_app.config["ADMIN_PASSWORD"] = "from the environment"
        User.add_default_users()
        admin = User.query.filter_by(email=self.app.config["ADMIN_EMAIL"]).one()
        self.assertTrue(admin.verify_password("from the environment"))
        self.assertFalse(admin.verify_password("admin"))

    def test_a_password_is_generated_when_none_is_set(self):
        User.query.delete()
        current_app.config["ADMIN_PASSWORD"] = None
        User.add_default_users()
        admin = User.query.filter_by(email=self.app.config["ADMIN_EMAIL"]).one()
        self.assertFalse(admin.verify_password("admin"))
