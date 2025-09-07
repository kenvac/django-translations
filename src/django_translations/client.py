import abc
import logging
from typing import Any, Dict, List, Optional, Tuple

from django.conf import settings
from django.contrib.contenttypes.models import ContentType

try:
    from smartlingApiSdk.api.FilesApi import FilesApi
    from smartlingApiSdk.api.JobsApi import JobsApi
    from smartlingApiSdk.api.JobBatchesV2Api import JobBatchesV2Api
    from smartlingApiSdk.ApiResponse import ApiResponse
except Exception:  # pragma: no cover - optional dependency
    FilesApi = JobsApi = JobBatchesV2Api = ApiResponse = None

from .exceptions import InValidError
from .models.translation import Translation
from .utils import retry_on_ratelimit, handle_smartling_api_errors

logger = logging.getLogger(__name__)


class BaseTranslationClient(abc.ABC):
    def __init__(self, client_name: str, **kwargs):
        self.client_name = client_name
        self.file_type = getattr(settings, 'SMARTLING_FILE_TYPE', 'json')
        logger.info("Initialising base for %s client.", self.client_name)

    @abc.abstractmethod
    def generate_file_uri(self, instance: Any, field_name: Optional[str] = None) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def retrieve_translated_content(
        self,
        instance: Any,
        field_name: str,
        target_locale_code: str,
        **kwargs: Any
    ) -> Optional[str]:
        raise NotImplementedError

    def create_translation_job(
        self,
        job_name: str,
        target_locale_ids: List[str],
        source_locale_id: Optional[str] = None,
        due_date: Optional[str] = None,
        description: Optional[str] = None,
        **kwargs: Any
    ) -> Dict[str, Any]:
        logger.warning("create_translation_job not implemented for %s", self.client_name)
        raise NotImplementedError

    def add_content_to_job(
        self,
        job_id: str,
        instance: Any,
        field_name: str,
        file_uri: str,
        target_locale_ids: List[str],
        **kwargs: Any
    ) -> Dict[str, Any]:
        logger.warning("add_content_to_job not implemented for %s", self.client_name)
        raise NotImplementedError

    def get_job_status(self, job_id: str, **kwargs: Any) -> Dict[str, Any]:
        logger.warning("get_job_status not implemented for %s", self.client_name)
        raise NotImplementedError


class SmartlingClient(BaseTranslationClient):
    def __init__(self, project_id):
        super().__init__(client_name="Smartling")
        if not all([FilesApi, JobsApi, JobBatchesV2Api]):
            raise ImportError("SmartlingApiSdk is not installed. Install with [smartling] extra.")

        self.project_id = project_id
        project_config = settings.SMARTLING_PROJECTS.get(project_id, {})
        self.user_id = project_config.get('USER_ID')
        self.user_secret = project_config.get('SECRET')
        self.file_type = getattr(settings, 'SMARTLING_FILE_TYPE', self.file_type)

        if not all([self.user_id, self.user_secret, self.project_id]):
            msg = "Smartling API credentials are not fully configured in Django settings."
            logger.error(msg)
            raise ValueError(msg)

        self.files_api = self._initialize_api_client(FilesApi)
        self.jobs_api = self._initialize_api_client(JobsApi)
        self.batch_api = self._initialize_api_client(JobBatchesV2Api)

    def _initialize_api_client(self, api_class, ignore_errors=True):
        try:
            api_client = api_class(self.user_id, self.user_secret, self.project_id)
            api_client.authClient.httpClient.ignore_errors = ignore_errors
            api_client.httpClient.ignore_errors = ignore_errors
            return api_client
        except Exception:
            logger.exception("Failed to initialize Smartling client", extra={'API Class': api_class.__name__})
            raise

    def generate_file_uri(self, instance: Any, field_name: Optional[str] = None) -> str:
        app_label = instance._meta.app_label
        model_name = instance._meta.model_name
        return f"{app_label}_{model_name}_{instance.pk}.json"

    @classmethod
    def get_object_by_file_uri(cls, file_uri: str):
        file_name = file_uri.split('.')[0]
        parts = file_name.split('_')
        if len(parts) < 3:
            logger.error("Smartling: Invalid file_uri format", extra={'file_uri': file_uri})
            return None
        app_label, model_name, pk = "_".join(parts[:-2]), parts[-2], parts[-1]
        try:
            content_type = ContentType.objects.get(app_label=app_label, model=model_name)
            model_class = content_type.model_class()
            instance = model_class.objects.get(pk=pk)
            return instance
        except ContentType.DoesNotExist:
            logger.error("Could not find model '%s' in app '%s' for file_uri: %s", model_name, app_label, file_uri)
            return None

    @retry_on_ratelimit()
    def upload_file_to_batch(self, batch_uid: str, file_content: str, file_uri: str, file_type: str,
                             target_locale: List[str], authorize: bool = False, callback_url: Optional[str] = None) -> ApiResponse:  # type: ignore[name-defined]
        if not self.batch_api:
            msg = "Smartling Job Batches V2 API client is not initialized. Cannot upload file to batch."
            logger.error(msg)
            raise ConnectionError(msg)

        logger.info("Uploading file to Smartling batch: %s, URI: %s", batch_uid, file_uri)
        response, status = self.batch_api.uploadFileToJobBatchV2(
            batchUid=batch_uid,
            file=file_content,
            fileUri=file_uri,
            fileType=file_type,
            authorize=authorize,
            localeIdsToAuthorize=target_locale,
            callbackUrl=callback_url,
        )
        handle_smartling_api_errors(response, status)
        logger.info("Successfully uploaded file to batch. Response: %s", response)
        return response

    @retry_on_ratelimit()
    def retrieve_translated_content(self, instance: Any, field_name: str, target_locale_code: str, **kwargs: Any) -> Optional[str]:
        file_uri = self.generate_file_uri(instance, field_name)
        retrieval_type = kwargs.get('retrieval_type', 'published')
        translated_file_content, response_info = self.files_api.getTranslatedFile(
            fileUri=file_uri,
            locale=target_locale_code,
            retrievalType=retrieval_type
        )
        handle_smartling_api_errors(translated_file_content, response_info.code)
        return translated_file_content

    @retry_on_ratelimit()
    def create_translation_job(self, job_name: str, target_locale_ids: List[str], source_locale_id: Optional[str] = None,
                               due_date: Optional[str] = None, description: Optional[str] = None, **kwargs: Any) -> Tuple[str, ApiResponse]:  # type: ignore[name-defined]
        if not self.jobs_api:
            msg = "Smartling Jobs API client is not initialised. Cannot create job."
            logger.error(msg)
            raise ConnectionError(msg)
        response, status = self.jobs_api.addJob(
            jobName=job_name,
            targetLocaleIds=target_locale_ids,
            description=description,
        )
        handle_smartling_api_errors(response, status)
        job_uid = getattr(response, 'data', {}).get('jobUid') if hasattr(response, 'data') else None
        return job_uid, response

    @retry_on_ratelimit()
    def create_batch(self, file_uris: list[str], translation_job_uid: str, authorize_batch: bool = True):
        response, status = self.batch_api.createJobBatchV2(
            translationJobUid=translation_job_uid,
            fileUris=file_uris,
            authorize=authorize_batch,
        )
        handle_smartling_api_errors(response, status)
        return getattr(response, 'data', {}).get('batchUid')
