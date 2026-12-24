class HTTPRequestException(Exception):
    """A provider could not be reached."""

    # Sentry's Sanic integration skips quiet errors.
    quiet = True

    def __init__(self, error, status_code, message):
        # str() of this is the tuple of the three arguments, which ends up in status updates.
        self.error = error
        self.status_code = status_code
        self.message = message
