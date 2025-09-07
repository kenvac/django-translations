import json
import logging
import re
from dataclasses import dataclass
from typing import Optional

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

try:
    from celery import shared_task as task  # optional
except Exception:  # pragma: no cover - optional dependency
    def task(*dargs, **dkwargs):  # type: ignore
        def decorator(func):
            return func
        return decorator

from .client import SmartlingClient
from .exceptions import InValidError
from .models.translation import Translation
from .utils import handle_smartling_api_errors, TranslationStatus, build_absolute_url

logger = logging.getLogger(__name__)


@dataclass
class TranslationKey:
    app: str
    model: str
    pk: int
    field: str

    @classmethod
    def from_key(cls, key: str) -> "TranslationKey":
        pattern = re.compile(r'^(?P<app>.+)_(?P<model>[^_]+)_(?P<pk>\\d+)_(?P<field>[^_]+)$')
        match = pattern.match(key)
        if not match:
            raise ValueError(f"Invalid key format: {key}")
        data = match.groupdict()
        return cls(app=data["app"], model=data["model"], pk=int(data["pk"]), field=data["field"])


@task(queue="translation", ignore_result=True)
def process_smartling_translations(locale: str, file_uri: str):
    obj = SmartlingClient.get_object_by_file_uri(file_uri)
    if obj is None:
        logger.error("Could not resolve object from file URI: %s", file_uri)
        return
    client = SmartlingClient(obj.translation_project_id)
    try:
        resp, status = client.files_api.downloadTranslatedFileSingleLocale(
            localeId=locale,
            fileUri=file_uri,
            retrievalType=TranslationStatus.PUBLISHED.value,
        )
        handle_smartling_api_errors(resp, status)
        data = json.loads(resp.decode("utf-8"))

        for key, translated_text in data.items():
            key_info = TranslationKey.from_key(key)
            content_type = ContentType.objects.get_by_natural_key(key_info.app, key_info.model)
            Translation.objects.update_or_create(
                content_type=content_type,
                object_id=key_info.pk,
                field_name=key_info.field,
                language_code=locale,
                defaults={"translated_text": translated_text},
            )
            logger.info("Translation updated for %s-%s field %s", key_info.model, key_info.pk, key_info.field)
    except InValidError as e:
        logger.warning("Error processing translations for locale '%s' and file URI '%s': %s", locale, file_uri, e)


@task(queue="translation", ignore_result=True)
def submit_object_for_translation(app_label: str, model_name: str, object_id: int, reference: Optional[str] = None, object_url: Optional[str] = None):
    model = ContentType.objects.get(app_label=app_label, model=model_name).model_class()
    item = model.objects.get(pk=object_id)

    project_id = item.translation_project_id
    translatable_fields = item.translatable_fields
    if not translatable_fields:
        logger.warning("No translatable fields found for %s.%s id=%s", app_label, model_name, item.pk)
        return

    client = SmartlingClient(project_id=project_id)

    smartling_file_content = {}
    for field_name in translatable_fields:
        source_text = getattr(item, field_name, None)
        if source_text:
            json_key = f"{app_label}_{model_name}_{item.pk}_{field_name}"
            smartling_file_content[json_key] = source_text

    if not smartling_file_content:
        logger.warning("No content to submit for %s.%s id=%s", app_label, model_name, item.pk)
        return

    smartling_job_name = f"{model_name}_{item.pk}"
    site_url = getattr(settings, "SITE_URL", None)
    callback_url = getattr(settings, "SMARTLING_CALLBACK_URL", None) or build_absolute_url(
        reverse("django_translations:smartling_webhook"), site_url
    )
    description = f"Translation for {app_label}.{model_name} with ID: {item.pk} {object_url or ''}".strip()

    smartling_job_uid, job_creation_response = client.create_translation_job(
        job_name=smartling_job_name,
        target_locale_ids=getattr(settings, "SMARTLING_TARGET_LANGUAGES", []),
        description=description,
        reference_number=reference,
    )
    if not smartling_job_uid:
        logger.error("Failed to create Smartling job for %s.%s id=%s", app_label, model_name, item.pk,
                     extra={'response': job_creation_response})
        return

    smartling_file_uri = client.generate_file_uri(item)
    batch_uid = client.create_batch(file_uris=[smartling_file_uri], translation_job_uid=smartling_job_uid, authorize_batch=True)
    client.upload_file_to_batch(
        batch_uid=batch_uid,
        file_type=client.file_type,
        file_content=json.dumps(smartling_file_content),
        file_uri=smartling_file_uri,
        authorize=True,
        target_locale=getattr(settings, "SMARTLING_TARGET_LANGUAGES", []),
        callback_url=callback_url,
    )
