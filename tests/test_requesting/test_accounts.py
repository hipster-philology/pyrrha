""" Account life cycle, by the users themselves and by administrators """
import unittest
from unittest import mock
from urllib.parse import urlsplit

from flask import url_for

from app.models import Role, User
from .base import TestBase


class AccountTestBase(TestBase):

    def setUp(self):
        super().setUp()
        self.mails = []
        for module in ("app.account.views", "app.admin.views"):
            patcher = mock.patch(f"{module}.send_email_async", lambda **kwargs: self.mails.append(kwargs))
            patcher.start()
            self.addCleanup(patcher.stop)
        self.anonymous = self.app.test_client()

    def add_user(self, email="bob@example.org", password="correct horse", confirmed=True):
        user = User(first_name="Bob", last_name="B", email=email, password=password, confirmed=confirmed)
        self.db.session.add(user)
        self.db.session.commit()
        return user.id

    def user(self, user_id):
        self.db.session.expire_all()
        return self.db.session.get(User, user_id)

    def log_in(self, email="bob@example.org", password="correct horse"):
        client = self.app.test_client()
        client.post(url_for("account.login"), data={"email": email, "password": password})
        return client

    def logged_in(self, client):
        return client.get(url_for("account.manage")).status_code == 200

    def link(self, name):
        """ Path of the link sent in the last email """
        return urlsplit(self.mails[-1][name]).path

    def post(self, client, url, data):
        response = client.post(url, data=data, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)


class TestOwnAccount(AccountTestBase):

    def test_registration_and_confirmation(self):
        page = self.post(self.anonymous, "/account/register", {
            "first_name": "Ann", "last_name": "A", "email": "Ann@Example.org",
            "password": "pw", "password2": "pw"
        })
        self.assertIn("command line", page)
        ann = User.query.filter_by(email="ann@example.org").one()
        self.assertFalse(ann.confirmed)

        client = self.log_in("ann@example.org", "pw")
        self.assertEqual(client.get("/dashboard").location, url_for("account.unconfirmed"))
        self.assertEqual(client.get("/account/unconfirmed").status_code, 200)
        self.assertIn("confirmation link is invalid", client.get(
            "/account/confirm-account/nonsense", follow_redirects=True).get_data(as_text=True))
        client.get("/account/confirm-account")
        client.get(self.link("confirm_link"))
        self.assertTrue(self.user(ann.id).confirmed)

    def test_forgotten_password(self):
        bob = self.add_user()
        self.post(self.anonymous, "/account/reset-password", {"email": "nobody@example.org"})
        self.assertEqual(self.mails, [])
        self.post(self.anonymous, "/account/reset-password", {"email": "BOB@example.org"})
        link = self.link("reset_link")

        data = {"email": "bob@example.org", "new_password": "new one", "new_password2": "new one"}
        self.post(self.anonymous, "/account/reset-password/bad", data)
        self.assertTrue(self.user(bob).verify_password("correct horse"))
        self.assertIn("Unknown email address",
                      self.post(self.anonymous, link, {**data, "email": "nobody@example.org"}))
        self.assertIn("password has been updated", self.post(self.anonymous, link, data))
        self.assertTrue(self.user(bob).verify_password("new one"))
        # A link is only good once
        self.post(self.anonymous, link, {**data, "new_password": "again", "new_password2": "again"})
        self.assertTrue(self.user(bob).verify_password("new one"))

    # Known bug: the page the user lands on does not display "form-error" messages
    @unittest.expectedFailure
    def test_an_expired_reset_link_is_explained(self):
        self.add_user()
        data = {"email": "bob@example.org", "new_password": "x", "new_password2": "x"}
        self.assertIn("invalid or has expired", self.post(self.anonymous, "/account/reset-password/bad", data))

    def test_password_change(self):
        bob = self.add_user()
        client = self.log_in()
        data = {"old_password": "wrong", "new_password": "new one", "new_password2": "new one"}
        self.assertIn("Original password is invalid", self.post(client, "/account/manage/change-password", data))
        data["old_password"] = "correct horse"
        self.post(client, "/account/manage/change-password", data)
        self.assertTrue(self.user(bob).verify_password("new one"))

    def test_email_change(self):
        bob = self.add_user()
        self.add_user("taken@example.org")
        client = self.log_in()
        url = "/account/manage/change-email"
        self.assertIn("already registered",
                      self.post(client, url, {"email": "taken@example.org", "password": "correct horse"}))
        self.assertIn("Invalid email or password",
                      self.post(client, url, {"email": "new@example.org", "password": "wrong"}))
        self.post(client, url, {"email": "new@example.org", "password": "correct horse"})
        self.assertEqual(self.mails[-1]["recipient"], "new@example.org")
        self.assertEqual(self.user(bob).email, "bob@example.org")

        self.assertIn("invalid or has expired", client.get(
            "/account/manage/change-email/bad", follow_redirects=True).get_data(as_text=True))
        client.get(self.link("change_email_link"))
        self.assertEqual(self.user(bob).email, "new@example.org")

    def test_login_and_logout(self):
        self.add_user()
        self.assertFalse(self.logged_in(self.log_in(password="wrong")))
        client = self.log_in()
        self.assertTrue(self.logged_in(client))
        client.get("/account/logout")
        self.assertFalse(self.logged_in(client))

    def test_invitation(self):
        role = Role.query.filter_by(default=True).one()
        self.post(self.client, "/admin/invite-user", {
            "role": str(role.id), "first_name": "Ivy", "last_name": "I", "email": "ivy@example.org"
        })
        ivy = User.query.filter_by(email="ivy@example.org").one().id
        link = self.link("invite_link")

        # A wrong token sends a new invitation
        self.anonymous.get(f"/account/join-from-invite/{ivy}/bad")
        self.assertEqual(len(self.mails), 2)
        self.assertEqual(self.anonymous.get("/account/join-from-invite/999/bad").status_code, 404)
        self.assertIn("already logged in", self.client.get(link, follow_redirects=True).get_data(as_text=True))

        self.assertEqual(self.anonymous.get(link).status_code, 200)
        self.post(self.anonymous, link, {"password": "pw", "password2": "pw"})
        self.assertTrue(self.user(ivy).verify_password("pw"))
        self.assertIn("already joined", self.anonymous.get(link, follow_redirects=True).get_data(as_text=True))


class TestAdministration(AccountTestBase):

    def test_creating_users(self):
        role = Role.query.filter_by(default=True).one()
        data = {"role": str(role.id), "first_name": "Carl", "last_name": "C", "email": "carl@example.org",
                "password": "pw", "password2": "pw"}
        self.assertIn("successfully created", self.post(self.client, "/admin/new-user", data))
        self.assertIn("already registered", self.post(self.client, "/admin/new-user", data))
        self.assertIn("carl@example.org", self.client.get("/admin/users").get_data(as_text=True))

    def test_editing_users(self):
        bob = self.add_user()
        base = f"/admin/user/{bob}"
        for url in (base, base + "/info", base + "/change-email", base + "/change-account-type",
                    base + "/change-account-status", base + "/delete"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

        self.post(self.client, base + "/change-email", {"email": "robert@example.org"})
        self.assertEqual(self.user(bob).email, "robert@example.org")

        administrator = Role.query.filter_by(name="Administrator").one()
        self.post(self.client, base + "/change-account-type", {"role": str(administrator.id)})
        self.assertTrue(self.user(bob).is_admin())

        self.post(self.client, base + "/change-account-status", {})
        self.assertFalse(self.user(bob).confirmed)

        self.assertIn("Successfully deleted", self.post(self.client, base + "/_delete", {}))
        self.assertIsNone(self.user(bob))

    def test_administrators_cannot_demote_or_delete_themselves(self):
        me = User.query.filter_by(email=self.app.config["ADMIN_EMAIL"]).one().id
        self.post(self.client, f"/admin/user/{me}/change-account-type", {})
        self.post(self.client, f"/admin/user/{me}/_delete", {})
        self.assertTrue(self.user(me).is_admin())

    # Known bug: "danger" messages are never displayed
    @unittest.expectedFailure
    def test_administrators_are_told_why_nothing_happened(self):
        me = User.query.filter_by(email=self.app.config["ADMIN_EMAIL"]).one().id
        self.assertIn("cannot delete your own", self.post(self.client, f"/admin/user/{me}/_delete", {}))

    def test_unknown_users(self):
        for url in ("", "/change-email", "/change-account-type", "/change-account-status", "/delete"):
            self.assertEqual(self.client.get(f"/admin/user/999{url}").status_code, 404, url)
        self.assertEqual(self.client.post("/admin/user/999/_delete").status_code, 404)

    def test_errors_in_json(self):
        response = self.client.get("/admin/user/999", headers={"Accept": "application/json"})
        self.assertEqual(response.json, {"error": "Not found"})
        self.add_user()
        response = self.log_in().get("/admin/users", headers={"Accept": "application/json"})
        self.assertEqual((response.status_code, response.json), (403, {"error": "Forbidden"}))
