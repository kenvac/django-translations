from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils.functional import classproperty


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Translation(TimeStampedModel):
    """
    Stores the translation of object fields.
    """

    translated_text = models.TextField(blank=True)
    language_code = models.CharField(max_length=8, db_index=True, help_text="Translated text locale code (e.g., es-ES)")
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField(db_index=True)
    content_object = GenericForeignKey("content_type", "object_id")
    field_name = models.CharField(blank=False, null=False, max_length=255)

    class Meta:
        verbose_name = "Translation"
        verbose_name_plural = "Translations"
        unique_together = [("content_type", "object_id", "field_name", "language_code")]


class TranslatableMixin:
    """
    Mixin for Django models to declare translatable fields and metadata.
    """

    _translation_field = "translations"
    _translatable_fields = ["name"]
    _translation_project_id = None  # e.g., a key from settings.SMARTLING_PROJECTS
    _translation_reference = "name"

    def get_translations(self, language_code=None):
        translations = getattr(self, self._translation_field)
        return translations.filter(language_code=language_code) if language_code else translations.all()

    def get_translatable_json(self):
        smartling_file_content = {}
        app_label = self._meta.app_label
        model_name = self._meta.model_name
        for field_name in self._translatable_fields:
            source_text = getattr(self, field_name, None)
            if source_text:
                json_key = f"{app_label}_{model_name}_{self.pk}_{field_name}"
                smartling_file_content[json_key] = source_text
        return smartling_file_content

    @property
    def translation_reference(self):
        reference = getattr(self, self._translation_reference, "")
        return reference[:100] if isinstance(reference, str) else reference

    @classproperty
    def translation_field(cls):  # noqa: N805
        return cls._translation_field

    @classproperty
    def translation_project_id(cls):  # noqa: N805
        return cls._translation_project_id

    @classproperty
    def translatable_fields(cls):  # noqa: N805
        return cls._translatable_fields
