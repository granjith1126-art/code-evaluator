import logging
from typing import Optional, Tuple
from app.core.config import settings
from app.providers.base import BaseAIProvider
from app.providers.gemini_provider import GeminiAIProvider
from app.providers.openai_provider import OpenAIProvider
from app.providers.mock_provider import MockAIProvider

logger = logging.getLogger(__name__)


class AIProviderFactory:
    def __init__(self):
        self._mock = MockAIProvider()
        self._gemini = GeminiAIProvider(
            api_key=settings.GEMINI_API_KEY,
            model=settings.GEMINI_MODEL,
            timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            max_retries=settings.MAX_AI_RETRIES,
        )
        self._openai = OpenAIProvider(
            api_key=settings.OPENAI_API_KEY,
            model=settings.OPENAI_MODEL,
            timeout_seconds=settings.AI_TIMEOUT_SECONDS,
            max_retries=settings.MAX_AI_RETRIES,
        )

    def resolve_provider(self, provider_name: Optional[str] = None) -> Tuple[BaseAIProvider, str, bool, Optional[str]]:
        """
        Resolve provider transparently.
        Returns: (provider_instance, resolved_name, is_fallback, fallback_reason)
        Never silently swaps providers without recording the fallback!
        """
        requested = (provider_name or settings.DEFAULT_AI_PROVIDER or "mock").lower()

        if requested == "mock":
            return self._mock, "mock", False, None

        if requested == "gemini":
            if self._gemini.is_configured():
                return self._gemini, "gemini", False, None
            logger.warning("Gemini requested but not configured; falling back to deterministic mock.")
            return self._mock, "mock", True, "Gemini API key not configured."

        if requested == "openai":
            if self._openai.is_configured() and not self._openai.is_quota_exhausted():
                return self._openai, "openai", False, None
            reason = (
                "OpenAI account quota exhausted (HTTP 429)."
                if self._openai.is_quota_exhausted()
                else "OpenAI API key not configured."
            )
            if self._gemini.is_configured():
                logger.info("OpenAI unavailable (%s); falling back to Gemini.", reason)
                return self._gemini, "gemini", True, reason
            logger.info("OpenAI unavailable (%s); falling back to deterministic mock.", reason)
            return self._mock, "mock", True, reason

        return self._mock, "mock", requested != "mock", f"Unknown provider '{requested}'."

    def get_provider(self, provider_name: Optional[str] = None) -> BaseAIProvider:
        provider, _, _, _ = self.resolve_provider(provider_name)
        return provider

    def get_provider_status(self):
        default_pref = (settings.DEFAULT_AI_PROVIDER or "mock").lower()
        gemini_ready = self._gemini.is_configured()
        openai_ready = self._openai.is_configured() and not self._openai.is_quota_exhausted()

        effective_default = default_pref
        if default_pref == "gemini" and not gemini_ready:
            effective_default = "mock"
        elif default_pref == "openai" and not openai_ready:
            effective_default = "gemini" if gemini_ready else "mock"

        openai_msg = "Key Missing"
        if self._openai.is_configured():
            openai_msg = "Quota Exhausted (429 Billing Limit)" if self._openai.is_quota_exhausted() else "Configured (Ready)"

        return [
            {
                "provider": "gemini",
                "configured": gemini_ready,
                "default": effective_default == "gemini",
                "model": settings.GEMINI_MODEL,
                "active": gemini_ready,
                "status_message": "Configured & Active" if gemini_ready else "Key Missing",
            },
            {
                "provider": "openai",
                "configured": self._openai.is_configured(),
                "default": effective_default == "openai",
                "model": settings.OPENAI_MODEL,
                "active": openai_ready,
                "status_message": openai_msg,
            },
            {
                "provider": "mock",
                "configured": True,
                "default": effective_default == "mock",
                "model": "mock-evaluator-v1",
                "active": True,
                "status_message": "Always Available (Deterministic Test Double)",
            },
        ]


ai_provider_factory = AIProviderFactory()
