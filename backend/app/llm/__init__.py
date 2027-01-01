"""Everything that talks to a language model. Nothing else calls one."""

import logging

from app.config import Settings
from app.llm.contract import LLMService
from app.llm.fallback import FallbackLLMService
from app.llm.gateway import ModelGateway
from app.llm.service import OpenRouterLLMService

logger = logging.getLogger(__name__)


def create_llm_service(settings: Settings) -> LLMService:
    """Called once, when the backend starts. Handlers use it as `services.llm`."""
    key = settings.llm_api_key.get_secret_value()
    models = {
        "fast": settings.llm_model_fast,
        "strong": settings.llm_model_strong,
        "judge": settings.llm_model_judge,
    }
    if not key or not all(models.values()):
        logger.warning("LLM_API_KEY or a model name is missing. Running without language models")
        return FallbackLLMService()
    return OpenRouterLLMService(ModelGateway(settings.llm_base_url, key), **models)
