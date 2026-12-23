"""One small exception type for every error we want to send back as JSON."""


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status    # HTTP status code, e.g. 403
        self.code = code        # short machine-readable name, e.g. "voting_closed"
        self.message = message  # sentence for humans
