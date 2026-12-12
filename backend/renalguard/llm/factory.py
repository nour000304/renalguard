"""LLM provider factory."""
from __future__ import annotations

from functools import lru_cache

from ..config import get_settings
from .base import LLMProvider
from .offline import OfflineProvider
from .openai_provider import OpenAIProvider


@lru_cache
def get_llm() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider == "openai" and settings.openai_api_key:
        return OpenAIProvider(settings.openai_api_key, settings.openai_model)
    return OfflineProvider()
