from django.urls import path

from .views import SmartlingWebhookAPIView

app_name = "django_translations"

urlpatterns = [
    path("webhook/", SmartlingWebhookAPIView.as_view(), name="smartling_webhook"),
]
