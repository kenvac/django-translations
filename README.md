# django-translations

Reusable Django app to manage translatable fields and process Smartling webhooks into a Translation model. Optional integrations for Celery tasks and rate limiting.

## Install
- Python: `pip install django-translations[smartling,celery,ratelimit]`
- Add to `INSTALLED_APPS`:
  ```python
  INSTALLED_APPS = [
      # ...
      "django.contrib.contenttypes",
      "django_translations",
  ]
  ```
- URLs (webhook):
  ```python
  from django.urls import include, path
  urlpatterns = [
      path("translations/", include("django_translations.urls")),
  ]
  ```

## Settings
- `SMARTLING_PROJECTS = {"cms": {"USER_ID": "...", "SECRET": "...", "PROJECT_ID": "..."}}`
- `SMARTLING_TARGET_LANGUAGES = ["de-DE", "fr-FR"]`
- `SMARTLING_FILE_TYPE = "json"` (optional)
- `SMARTLING_CALLBACK_URL = "https://your.domain/translations/webhook/"` (optional)
- `SITE_URL = "https://your.domain"` (used if callback not set)

## Usage
- Mix TranslatableMixin into models and set `_translatable_fields` and `_translation_project_id` (e.g., "cms").
- Submit objects for translation with `django_translations.tasks.submit_object_for_translation.delay(app, model, pk)` (Celery optional; call directly if Celery not installed).
- Smartling webhook calls `translations/webhook/` and updates `Translation` entries.

## Notes
- Smartling/Celery/ratelimit are optional extras.
- Ships with initial migration for `Translation` model.
