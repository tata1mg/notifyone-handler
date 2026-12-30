"""The plumbing Handler used to get from shared libraries: queues, SNS, errors and responses."""
import json
import logging
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.constants import Channels
from app.exceptions.exceptions import HTTPRequestException
from app.framework.context import request_headers, set_request_headers
from app.framework.errors import JSONErrorHandler
from app.framework.exceptions import UpstreamError
from app.framework.logs import JSONFormatter
from app.framework.responses import send_response
from app.framework.sqs import SQSQueue
from app.service_clients.aws_sns_manager import AWSSNSManager


def queue_with(*bodies):
    queue = SQSQueue({})
    queue._queue_url = "http://queue/q"
    queue._client = MagicMock()
    queue._client.receive_message = AsyncMock(return_value={
        "Messages": [{"Body": body, "ReceiptHandle": "handle-" + body} for body in bodies]})
    queue._client.delete_message = AsyncMock()
    queue._client.send_message = AsyncMock()
    return queue


class ConsumeTest(unittest.IsolatedAsyncioTestCase):

    async def test_only_handled_messages_are_deleted(self):
        queue = queue_with("good", "bad", "also-good")

        class Handler:
            @staticmethod
            async def handle_event(body):
                if body == "bad":
                    raise ValueError(body)

        with patch("app.framework.sqs.logger"):
            await queue.handle_messages(Handler(), 3)

        deleted = [call.kwargs["ReceiptHandle"] for call in queue._client.delete_message.await_args_list]
        self.assertEqual(deleted, ["handle-good", "handle-also-good"])
        received = queue._client.receive_message.await_args.kwargs
        self.assertEqual((received["MaxNumberOfMessages"], received["WaitTimeSeconds"]), (3, 5))

    async def test_publishing_is_tried_three_times(self):
        queue = queue_with()
        queue._client.send_message = AsyncMock(side_effect=ConnectionError("unreachable"))
        with patch("app.framework.sqs.logger"):
            self.assertFalse(await queue.send("{}"))
        self.assertEqual(queue._client.send_message.await_count, 3)


class SNSTest(unittest.IsolatedAsyncioTestCase):

    async def test_one_client_is_created_and_reused(self):
        client = MagicMock(publish=AsyncMock(return_value={"MessageId": "1"}))
        AWSSNSManager.initialize({"SNS_REGION": "eu-west-2"})
        with patch("app.service_clients.aws_sns_manager.create_client", AsyncMock(return_value=client)) as create:
            await AWSSNSManager.send_sms("+919999999999", "a", {})
            await AWSSNSManager.send_sms("+919999999999", "b", {})
        create.assert_awaited_once_with("sns", {"SNS_REGION": "eu-west-2"})
        self.assertEqual(client.publish.await_count, 2)


class ErrorsAndResponsesTest(unittest.TestCase):

    def answer(self, exception):
        capture = MagicMock()
        with patch("app.framework.errors.logger"):
            response = JSONErrorHandler(capture).default(SimpleNamespace(path="/x"), exception)
        return response.status, json.loads(response.body), capture.called

    def test_provider_that_cannot_be_reached(self):
        error = HTTPRequestException(OSError("refused"), 500, "could not connect")
        # Status updates carry this string.
        self.assertEqual(str(error), "(OSError('refused'), 500, 'could not connect')")
        self.assertTrue(error.quiet)
        status, body, reported = self.answer(error)
        self.assertEqual((status, body["error"]["message"], reported), (500, "Something went wrong", True))

    def test_only_failures_of_core_are_reported(self):
        self.assertTrue(self.answer(UpstreamError({"message": "x"}, 500))[2])
        self.assertFalse(self.answer(UpstreamError({"message": "x"}, 404))[2])

    def test_provider_status_is_mapped(self):
        response = send_response(data={}, status_code=404)
        self.assertEqual(response.status, 400)
        self.assertEqual(json.loads(response.body), {"data": {}, "is_success": True, "status_code": 400})

    def test_channel_values(self):
        self.assertEqual(Channels.get_all_values(), ["email", "sms", "push", "whatsapp", "slack"])


class LogsTest(unittest.TestCase):

    def test_one_json_object_per_line_with_the_request_id(self):
        set_request_headers(SimpleNamespace(headers={"X-REQUEST-ID": "rid-1"}))
        self.assertEqual(request_headers()["X-REQUEST-ID"], "rid-1")
        record = logging.LogRecord("sanic.root", logging.INFO, __file__, 1, "x" * 2500, None, None)

        line = json.loads(JSONFormatter("handler").format(record))

        self.assertEqual((line["request_id"], line["service_name"], line["logtype"]), ("rid-1", "handler", "custom"))
        self.assertEqual(line["message"], "x" * 2000 + ".....")


if __name__ == "__main__":
    unittest.main()
