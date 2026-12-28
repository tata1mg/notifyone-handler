"""SMTP sends, and the route that checks a provider's settings."""
import json
import smtplib
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.routes.providers import test as provider_test
from app.services.handlers.email import smtp

SENDER = {"address": "from@example.com", "name": "Sender", "reply_to": "reply@example.com"}
CONFIG = {"SMTP_HOST": "mail", "SMTP_PORT": "587", "SMTP_USERNAME": "u", "SMTP_PASSWORD": "p",
          "SMTP_SECURITY": "starttls"}


class SmtpTest(unittest.IsolatedAsyncioTestCase):

    async def send(self, config=None, failure=None, **kwargs):
        server = MagicMock()
        server.send_message.side_effect = failure
        with patch.object(smtp.smtplib, "SMTP", return_value=server) as plain, \
                patch.object(smtp.smtplib, "SMTP_SSL", return_value=server) as secure:
            response = await smtp.SmtpHandler(dict(CONFIG, **(config or {}))).send_notification(
                "to@example.com", "<p>Hi</p>", subject="Order", sender=SENDER, **kwargs)
        return response, server, plain, secure

    async def test_sends_to_everyone_without_naming_bcc(self):
        response, server, plain, _ = await self.send(cc="cc@example.com", bcc=["bcc@example.com"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(plain.call_args.args, ("mail", 587))
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("u", "p")
        mail = server.send_message.call_args.args[0]
        self.assertEqual(server.send_message.call_args.kwargs["to_addrs"],
                         ["to@example.com", "cc@example.com", "bcc@example.com"])
        self.assertEqual((mail["To"], mail["Cc"], mail["Bcc"]), ("to@example.com", "cc@example.com", None))
        self.assertEqual((mail["From"], mail["Reply-To"]), ("Sender <from@example.com>", "reply@example.com"))
        self.assertEqual((mail.get_content_type(), mail.get_content().strip()), ("text/html", "<p>Hi</p>"))
        self.assertEqual(response.event_id, mail["Message-ID"])

    async def test_security_setting(self):
        _, server, plain, secure = await self.send({"SMTP_SECURITY": "tls", "SMTP_PORT": "465"})
        self.assertEqual((secure.called, plain.called, server.starttls.called), (True, False, False))
        _, server, _, _ = await self.send({"SMTP_SECURITY": "none", "SMTP_USERNAME": ""})
        self.assertEqual((server.starttls.called, server.login.called), (False, False))

    async def test_a_refused_send_is_a_failure(self):
        response, *_ = await self.send(failure=smtplib.SMTPRecipientsRefused({}))
        self.assertEqual(response.status_code, 400)


class ProviderTestRouteTest(unittest.IsolatedAsyncioTestCase):

    async def call(self, payload, providers):
        refresh = AsyncMock()
        with patch.object(provider_test.ChannelPartners, "refresh_cp_configurations", refresh), \
                patch.object(provider_test.EmailHandler, "PROVIDERS", providers):
            response = await provider_test.test_email_provider(SimpleNamespace(json=payload))
        return response.status, json.loads(response.body), refresh

    async def test_reports_the_result(self):
        payload = {"unique_identifier": "mail", "to": "to@example.com", "sender_address": "from@example.com"}
        provider = MagicMock(send_notification=AsyncMock(return_value=SimpleNamespace(status_code=200)))
        status, _, refresh = await self.call(payload, {"mail": provider})
        self.assertEqual((status, refresh.await_count), (200, 1))

        provider.send_notification.return_value = SimpleNamespace(status_code=400, error={"error": "bad login"})
        status, body, _ = await self.call(payload, {"mail": provider})
        self.assertEqual((status, body["error"]["message"]), (400, "bad login"))

        self.assertEqual((await self.call(payload, {}))[0], 400)
        self.assertEqual((await self.call({}, {}))[0], 400)


if __name__ == "__main__":
    unittest.main()
