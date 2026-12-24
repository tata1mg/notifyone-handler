from aiobotocore.config import AioConfig
from aiobotocore.session import get_session

TIMEOUT_SECONDS = 10


async def create_client(service: str, config: dict, default_region: str = "ap-south-1"):
    """:param config: the settings block, whose keys are prefixed with the service name, like SQS_REGION"""
    prefix = service.upper()
    options = {"connect_timeout": config.get("connect_timeout") or TIMEOUT_SECONDS,
               "read_timeout": config.get("read_timeout") or TIMEOUT_SECONDS,
               "signature_version": config.get("signature_version") or None}
    if config.get(prefix + "_MAX_CONNECTIONS"):
        options["max_pool_connections"] = config[prefix + "_MAX_CONNECTIONS"]
    return await get_session().create_client(
        service,
        region_name=config.get(prefix + "_REGION", default_region),
        endpoint_url=config.get(prefix + "_ENDPOINT_URL") or None,
        aws_access_key_id=config.get("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=config.get("AWS_SECRET_ACCESS_KEY"),
        config=AioConfig(**options),
    ).__aenter__()
