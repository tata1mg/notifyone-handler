from app.constants import Channels
from app.framework import http
from app.framework.context import request_headers
from app.framework.exceptions import UpstreamError
from app.framework.settings import CONFIG


class NotifyOneCoreClient:
    """
    notifyone-core service client
    """

    ns_config = CONFIG['NOTIFYONE_CORE']
    _host = ns_config['HOST']
    _timeout = ns_config['TIMEOUT']

    @classmethod
    def _headers(cls) -> dict:
        headers = request_headers()
        headers["X-SERVICE-NAME"] = CONFIG.get("NAME", "Unknown")
        headers["X-SERVICE-VERSION"] = CONFIG.get("HTTP_VERSION", "Unknown")
        headers["Content-Type"] = "application/json"
        return headers

    @classmethod
    async def get_channel_partners_configurations(cls, channels: list[Channels]):
        """
        Use this routine to fetch the channel partners configurations.
        It returns configurations of all active channel partners of the provided channels.
        It returns default priority, custom priority and gateways for given channels
        """
        path = "/channel_partners/configurations"
        params = {
            "channels": ",".join([ch for ch in channels])
        }
        _, body = await http.request(
            "GET", cls._host + path, headers=cls._headers(), query_params=params, timeout=cls._timeout
        )
        if not body["is_success"]:
            raise UpstreamError(body["error"], body["status_code"], body.get("meta"))
        return body["data"]
