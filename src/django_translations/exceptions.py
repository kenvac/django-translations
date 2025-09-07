class SmartlingException(Exception):
    def __init__(self, message, response=None):
        super().__init__(message)
        self.response = response


class InValidError(SmartlingException):
    pass


class AuthenticationError(SmartlingException):
    pass


class InsufficientFundsError(SmartlingException):
    pass


class AccessDeniedError(SmartlingException):
    pass


class ResourceNotFoundError(SmartlingException):
    pass


class ResourceLockedError(SmartlingException):
    pass


class RateLimitExceededError(SmartlingException):
    pass


class GeneralApiError(SmartlingException):
    pass
