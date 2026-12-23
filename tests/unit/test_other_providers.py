"""Email, push and WhatsApp provider replies."""
import unittest
from unittest.mock import AsyncMock, patch

from app.services.handlers.email.sparkpost import SparkPostHandler
from app.services.handlers.push.fcm import FCMHandler
from app.services.handlers.whatsapp.interakt import InteraktHandler
from tests.unit.fakes import FakeHTTPResponse

SENDER = {"address": "from@example.com", "name": "Sender", "reply_to": "reply@example.com"}


async def send(handler, reply, *args, **kwargs):
    mock = AsyncMock(side_effect=[reply])
    with patch.object(handler, "request", mock):
        return await handler.send_notification(*args, **kwargs), mock


class SparkPostTest(unittest.IsolatedAsyncioTestCase):
    async def send(self, reply):
        handler = SparkPostHandler({"API_KEY": "key"})
        return await send(handler, reply, "a@example.com,b@example.com", "body",
                          subject="s", sender=SENDER)

    async def test_success(self):
        response, mock = await self.send(FakeHTTPResponse(200, {"results": {"id": "t1"}}))
        self.assertEqual((response.status_code, response.event_id), (200, "t1"))
        self.assertEqual(len(mock.await_args.kwargs["data"]["recipients"]), 2)

    async def test_error_reply(self):
        response, _ = await self.send(FakeHTTPResponse(400, {"errors": []}))
        self.assertEqual(response.status_code, 400)

    async def test_network_error(self):
        response, _ = await self.send(OSError("down"))
        self.assertEqual(response.status_code, 500)


class FCMTest(unittest.IsolatedAsyncioTestCase):
    async def send(self, reply):
        return await send(FCMHandler({"AUTH_KEY": "k"}), reply, ["device"], "body", title="t")

    async def test_success(self):
        response, mock = await self.send(FakeHTTPResponse(200, {"multicast_id": 5}))
        self.assertEqual((response.status_code, response.event_id), (200, 5))
        self.assertEqual(mock.await_args.args[0], "POST")

    async def test_error_reply(self):
        response, _ = await self.send(FakeHTTPResponse(401, {"error": "auth"}))
        self.assertEqual(response.status_code, 400)

    async def test_network_error(self):
        response, _ = await self.send(OSError("down"))
        self.assertEqual(response.status_code, 500)


class InteraktTest(unittest.IsolatedAsyncioTestCase):
    async def send(self, reply):
        handler = InteraktHandler({"HOST": "http://wa.test", "PATH": "/send"})
        data = {"template": "order:hi", "body_values": ["A1"],
                "files": [{"url": "http://f", "filename": "f.pdf"}]}
        return await send(handler, reply, "99", data)

    async def test_success_builds_template_payload(self):
        response, mock = await self.send(FakeHTTPResponse(201, {"id": "w1"}))
        self.assertEqual((response.status_code, response.event_id), (200, "w1"))
        payload = mock.await_args.kwargs["data"]
        self.assertEqual(payload["fullPhoneNumber"], "+9199")
        self.assertEqual(payload["template"], {
            "name": "order", "languageCode": "hi", "bodyValues": ["A1"],
            "headerValues": ["http://f"], "fileName": "f.pdf"})

    async def test_error_reply(self):
        response, _ = await self.send(FakeHTTPResponse(400, {"message": "bad"}))
        self.assertEqual(response.status_code, 400)

    async def test_network_error(self):
        response, _ = await self.send(OSError("down"))
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
