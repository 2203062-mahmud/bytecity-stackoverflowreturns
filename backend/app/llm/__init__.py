"""Everything that talks to a language model. Nothing else calls one."""

from app.llm.contract import LLMService
from app.llm.fallback import FallbackLLMService


def create_llm_service() -> LLMService:
    """The one place that chooses the service. Return the real one here when it is ready."""
    return FallbackLLMService()
