from app.framework.aws import create_client


class AWSSNSManager:

    _config = None
    _client = None

    @classmethod
    def initialize(cls, config):
        cls._config = config
        cls._client = None

    @classmethod
    async def send_sms(cls, phone_number, message, message_attributes):
        if not cls._client:
            cls._client = await create_client("sns", cls._config)
        return await cls._client.publish(
            PhoneNumber=phone_number, Message=message, MessageAttributes=message_attributes
        )
