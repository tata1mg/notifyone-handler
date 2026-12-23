"""How each SMS provider's replies are turned into a Response."""
import unittest
from unittest.mock import AsyncMock, patch

from app.services.handlers.sms.plivo_manager import PlivoHandler
from app.services.handlers.sms.sms_country_manager import SMSCountryHandler
from app.services.handlers.sms.sns_manager import AWSSNSManager, SnsHandler
from tests.unit.fakes import FakeHTTPResponse

SMS_COUNTRY = {
    "SMS_COUNTRY_URL": "http://sms.test",
    "SMS_COUNTRY_USERNAME": "txn-user",
    "SMS_COUNTRY_OTP_USERNAME": "otp-user",
}
PLIVO = {
    "PLIVO_SMS_URL": "http://plivo.test/{auth_id}",
    "PLIVO_AUTH_ID": "id",
    "PLIVO_AUTH_TOKEN": "token",
    "PLIVO_CALLBACK_URL": "http://callback.test",
    "PLIVO_SENDER_ID": "sender",
}


class SMSCountryTest(unittest.IsolatedAsyncioTestCase):
    async def send(self, reply, **kwargs):
        handler = SMSCountryHandler(SMS_COUNTRY)
        mock = AsyncMock(side_effect=[reply])
        with patch.object(handler, "request", mock):
            return await handler.send_notification("99", "hi", **kwargs), mock

    async def test_success_returns_job_id(self):
        response, mock = await self.send(FakeHTTPResponse(200, "OK:123"))
        self.assertEqual((response.status_code, response.event_id), (200, "123"))
        self.assertEqual(mock.await_args.kwargs["data"]["User"], "txn-user")

    async def test_otp_uses_otp_account(self):
        _, mock = await self.send(FakeHTTPResponse(200, "OK:123"), channel="otp")
        self.assertEqual(mock.await_args.kwargs["data"]["User"], "otp-user")

    async def test_rejected_body_is_a_failure(self):
        response, _ = await self.send(FakeHTTPResponse(200, "ERROR: bad number"))
        self.assertEqual(response.status_code, 400)

    async def test_http_error_is_a_failure(self):
        response, _ = await self.send(FakeHTTPResponse(500, "OK:123"))
        self.assertEqual(response.status_code, 400)

    async def test_network_error_is_a_failure(self):
        response, _ = await self.send(OSError("down"))
        self.assertEqual(response.status_code, 400)


class PlivoTest(unittest.IsolatedAsyncioTestCase):
    async def send(self, reply):
        handler = PlivoHandler(PLIVO)
        mock = AsyncMock(side_effect=[reply])
        with patch.object(handler, "request", mock):
            return await handler.send_notification("99", "hi"), mock

    async def test_success_returns_message_uuid(self):
        response, mock = await self.send(FakeHTTPResponse(202, {"message_uuid": ["u1"]}))
        self.assertEqual((response.status_code, response.event_id), (200, "u1"))
        self.assertEqual(mock.await_args.kwargs["path"], "http://plivo.test/id")
        self.assertEqual(mock.await_args.kwargs["data"]["dst"], "+9199")

    async def test_error_reply_is_a_failure(self):
        response, _ = await self.send(FakeHTTPResponse(401, {"error": "auth"}))
        self.assertEqual(response.status_code, 400)

    async def test_network_error_is_a_failure(self):
        response, _ = await self.send(OSError("down"))
        self.assertEqual(response.status_code, 400)


class SnsTest(unittest.IsolatedAsyncioTestCase):
    async def send(self, reply):
        with patch.object(AWSSNSManager, "initialize"):
            handler = SnsHandler({"MESSAGE_ATTRIBUTES": {"sender_id": "s"}})
        mock = AsyncMock(side_effect=[reply])
        with patch.object(AWSSNSManager, "send_sms", mock):
            return await handler.send_notification("99", "hi"), mock

    async def test_success_returns_message_id(self):
        reply = {"ResponseMetadata": {"HTTPStatusCode": 200}, "MessageId": "m1"}
        response, mock = await self.send(reply)
        self.assertEqual((response.status_code, response.event_id), (200, "m1"))
        self.assertEqual(mock.await_args.kwargs["phone_number"], "+9199")

    async def test_reply_without_message_id_is_a_failure(self):
        response, _ = await self.send({"ResponseMetadata": {"HTTPStatusCode": 200}})
        self.assertEqual(response.status_code, 400)

    async def test_empty_reply_is_a_failure(self):
        response, _ = await self.send(None)
        self.assertEqual(response.status_code, 400)

    async def test_exception_is_a_failure(self):
        response, _ = await self.send(RuntimeError("down"))
        self.assertEqual(response.status_code, 400)

    async def test_non_200_reply_is_a_failure(self):
        response, _ = await self.send({"ResponseMetadata": {"HTTPStatusCode": 500}})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
