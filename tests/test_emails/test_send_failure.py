from smtplib import SMTPSenderRefused
from unittest import mock

from app.email import _async
from tests.test_requesting.base import TestBase


class TestSendFailure(TestBase):

    def test_a_refusal_or_a_lost_server_is_logged(self):
        message = mock.Mock(subject="Hello")
        for error in (SMTPSenderRefused(550, b"no", "x@example.org"), ConnectionRefusedError()):
            with mock.patch("app.email.mail.send", side_effect=error), self.assertLogs("app.email", "ERROR"):
                _async(self.app, message)
