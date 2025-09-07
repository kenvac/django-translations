import logging

from django.http import JsonResponse
from django.views.generic.base import View

from .tasks import process_smartling_translations
from .utils import TranslationStatus

logger = logging.getLogger(__name__)


def _noop(func):
    return func


try:
    from ratelimit.decorators import ratelimit  # type: ignore
except Exception:  # pragma: no cover
    ratelimit = _noop


class SmartlingWebhookAPIView(View):
    http_method_names = ["get", "post"]

    @ratelimit(key='ip', rate='20/m', block=True)
    def get(self, request, *args, **kwargs):
        file_uri = request.GET.get('fileUri')
        publish_status = request.GET.get('publishStatus', TranslationStatus.PUBLISHED.value)
        locale = request.GET.get('locale')

        if not file_uri or not locale:
            return JsonResponse({"detail": "Missing required params: fileUri and locale"}, status=400)

        if publish_status != TranslationStatus.PUBLISHED.value:
            logger.info("Ignoring Smartling webhook with publishStatus=%s for fileUri=%s", publish_status, file_uri)
            return JsonResponse({"detail": "Ignored"}, status=200)

        process_smartling_translations.delay(locale, file_uri) if hasattr(process_smartling_translations, 'delay') else process_smartling_translations(locale, file_uri)
        return JsonResponse({"detail": "Accepted"}, status=202)
