"""Server setup, logging and the calls that leave the service."""
import json
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import web
from aiohttp.test_utils import TestServer

from app.framework import aws, server

# Runs in its own process, as logging set up here would outlive the test.
LOG_SCRIPT = """
import logging
from sanic import Sanic
from app.framework.logs import use_json_logs

Sanic("logs")
use_json_logs("handler")
logging.getLogger("sanic.root").info("from sanic")
logging.getLogger("sanic.error").error("sanic error")
logging.getLogger().info("not written")
logging.getLogger().warning("from the app")
logging.getLogger("access").info("request")
"""


class LogSetupTest(unittest.TestCase):

    def test_each_line_is_written_once(self):
        result = subprocess.run([sys.executable, "-W", "ignore", "-c", LOG_SCRIPT],
                                capture_output=True, text=True, check=True)
        lines = [json.loads(line) for line in (result.stdout + result.stderr).splitlines()]
        self.assertEqual(sorted(line["message"] for line in lines),
                         ["from sanic", "from the app", "request", "sanic error"])


class APMTest(unittest.TestCase):

    def apm_is_started(self, config):
        with patch.object(server, "Client"), patch.object(server, "ElasticAPM") as elastic_apm:
            server.create_app(dict(config, NAME="apm_%s" % id(config)), [], [])
        return elastic_apm.called

    def test_on_unless_the_config_turns_it_off(self):
        self.assertTrue(self.apm_is_started({"APM": {"ENABLED": True}}))
        self.assertTrue(self.apm_is_started({"APM": {"SERVER_URL": "http://apm"}}))
        self.assertFalse(self.apm_is_started({"APM": {"ENABLED": False}}))
        self.assertFalse(self.apm_is_started({}))


class AWSClientTest(unittest.IsolatedAsyncioTestCase):

    async def test_settings_are_read_by_service_prefix(self):
        session = MagicMock()
        session.create_client.return_value.__aenter__ = AsyncMock(return_value="client")
        with patch.object(aws, "get_session", return_value=session):
            client = await aws.create_client("sns", {"SNS_REGION": "eu-west-2", "SNS_ENDPOINT_URL": ""})
        self.assertEqual(client, "client")
        options = session.create_client.call_args.kwargs
        self.assertEqual((options["region_name"], options["endpoint_url"]), ("eu-west-2", None))


class CoreClientTest(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        config = {"NAME": "handler", "NOTIFYONE_CORE": {"HOST": "", "TIMEOUT": 5}}
        # The settings module reads config.json when imported, which tests should not need.
        modules = patch.dict(sys.modules, {"app.framework.settings": SimpleNamespace(CONFIG=config)})
        modules.start()
        self.addCleanup(modules.stop)
        from app.framework import http
        # Other tests may have imported it already, with the settings from config.json.
        sys.modules.pop("app.service_clients.notifyone_core", None)
        from app.service_clients.notifyone_core import NotifyOneCoreClient
        self.client = NotifyOneCoreClient

        async def configurations(request):
            channels = request.query["channels"]
            if channels == "sms":
                body = {"is_success": True, "status_code": 200, "data": {"sms": request.headers["X-SERVICE-NAME"]}}
            else:
                body = {"is_success": False, "status_code": 400, "error": {"message": "no"}}
            # Core's answer is read as JSON whatever content type it is sent with.
            return web.Response(text=json.dumps(body), content_type="text/plain")

        app = web.Application()
        app.router.add_get("/channel_partners/configurations", configurations)
        stub = TestServer(app)
        await stub.start_server()
        self.addAsyncCleanup(stub.close)
        session = patch.object(http, "_session", None)
        session.start()
        self.addCleanup(session.stop)
        self.addAsyncCleanup(lambda: http._session.close())
        host = patch.object(self.client, "_host", str(stub.make_url("")).rstrip("/"))
        host.start()
        self.addCleanup(host.stop)

    async def test_data_is_returned(self):
        self.assertEqual(await self.client.get_channel_partners_configurations(["sms"]), {"sms": "handler"})

    async def test_an_unsuccessful_answer_is_raised(self):
        from app.framework.exceptions import UpstreamError
        with self.assertRaises(UpstreamError) as raised:
            await self.client.get_channel_partners_configurations(["email"])
        self.assertEqual((raised.exception.status_code, raised.exception.error), (400, {"message": "no"}))


if __name__ == "__main__":
    unittest.main()
