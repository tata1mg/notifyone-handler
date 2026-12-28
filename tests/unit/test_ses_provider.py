"""AWS SES always answers with a Response, so that notify() can fail over."""
import unittest
from unittest.mock import AsyncMock, MagicMock

from app.services.handlers.email.ses import AwsSesHandler

SENDER = {"address": "from@example.com", "name": "Sender", "reply_to": "reply@example.com"}


class SesTest(unittest.IsolatedAsyncioTestCase):
    async def send(self, send_email=None, connect_error=None):
        handler = AwsSesHandler({"AWS_REGION": "eu-west-2"})
        client = MagicMock(send_email=AsyncMock(side_effect=[send_email]))
        handler.session = MagicMock()
        context = handler.session.create_client.return_value
        context.__aenter__ = AsyncMock(return_value=client, side_effect=connect_error)
        context.__aexit__ = AsyncMock(return_value=False)
        self.client = client
        # The arguments are the ones a queued email arrives with.
        return await handler.send_notification("to@example.com", "body", subject="s", sender=SENDER)

    async def test_success_returns_message_id(self):
        response = await self.send({"MessageId": "m1"})
        self.assertEqual((response.status_code, response.event_id), (200, "m1"))
        self.assertEqual(self.client.send_email.await_args.kwargs["ReplyToAddresses"], ["reply@example.com"])

    async def test_send_error_is_a_failure(self):
        response = await self.send(RuntimeError("rejected"))
        self.assertEqual(response.status_code, 400)

    async def test_connection_error_is_a_failure(self):
        response = await self.send(connect_error=RuntimeError("no connection"))
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
