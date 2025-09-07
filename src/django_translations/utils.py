import logging
import time
from enum import Enum
from functools import wraps

from .exceptions import (
    AccessDeniedError,
    AuthenticationError,
    GeneralApiError,
    InValidError,
    InsufficientFundsError,
    RateLimitExceededError,
    ResourceLockedError,
    ResourceNotFoundError,
)

logger = logging.getLogger(__name__)


class TranslationStatus(Enum):
    PUBLISHED = "published"
    PSEUDO = "pseudo"


def handle_smartling_api_errors(response, status_code):
    if 200 <= int(status_code) < 300:
        return
    try:
        data = getattr(response, 'data', None) or {}
        message = data.get('message') or getattr(response, 'message', str(response))
    except Exception:
        message = str(response)

    if status_code == 400:
        raise InValidError(message, response)
    if status_code == 401:
        raise AuthenticationError(message, response)
    if status_code == 402:
        raise InsufficientFundsError(message, response)
    if status_code == 403:
        raise AccessDeniedError(message, response)
    if status_code == 404:
        raise ResourceNotFoundError(message, response)
    if status_code == 409:
        raise ResourceLockedError(message, response)
    if status_code == 429:
        raise RateLimitExceededError(message, response)
    raise GeneralApiError(message, response)


def retry_on_ratelimit(max_retries=3, delay=1, backoff=2):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            _delay = delay
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except RateLimitExceededError:
                    if attempt == max_retries - 1:
                        raise
                    logger.warning("Rate limited; retrying in %ss", _delay)
                    time.sleep(_delay)
                    _delay *= backoff
        return wrapper
    return decorator


def build_absolute_url(path: str, site_url: str | None = None) -> str:
    if site_url:
        return site_url.rstrip("/") + path
    return path
