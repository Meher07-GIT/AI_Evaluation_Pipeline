"""Universal provider factory (Gemini & Ollama primary; optional Groq/OpenAI/Anthropic/DeepSeek)."""

from __future__ import annotations

from typing import List, Mapping, Optional, Tuple

from config import FREE_TIER_MODELS, ModelSpec, PROVIDER_POLICY, get_api_key, get_ollama_base_url, is_public_demo_mode
from providers.base import BaseProvider
from providers.gemini_provider import GeminiProvider
from providers.http_adapters import (
    AnthropicProvider,
    DeepSeekProvider,
    GroqProvider,
    OpenAIProvider,
)
from providers.mock_provider import MockProvider
from providers.ollama_provider import OllamaProvider, inspect_ollama_server

PRIMARY_PROVIDERS: Tuple[str, ...] = ("gemini", "ollama")
OPTIONAL_PROVIDERS: Tuple[str, ...] = ("groq", "openai", "anthropic", "deepseek")
ACTIVE_UI_PROVIDERS: Tuple[str, ...] = PRIMARY_PROVIDERS + OPTIONAL_PROVIDERS
FREE_EXECUTION_PROVIDERS: Tuple[str, ...] = ("gemini", "ollama", "groq")
SUPPORTED_PROVIDERS: Tuple[str, ...] = ACTIVE_UI_PROVIDERS + ("mock",)


def get_provider_models(provider_name: str, session_overrides: Optional[Mapping[str, str]] = None) -> List[ModelSpec]:
    name = provider_name.lower()
    if name == "ollama":
        status = inspect_ollama_server(get_ollama_base_url(session_overrides=session_overrides))
        if not status.reachable:
            return []
        return [
            ModelSpec(
                provider="ollama",
                model_id=m.name,
                display_name=m.name,
                is_mock=False,
                is_free_tier=True,
                notes=f"{m.size_gb_label}{' • Loaded' if m.is_loaded else ' • Installed'}",
            )
            for m in status.installed_models
        ]
    return list(FREE_TIER_MODELS.get(name, []))


def is_provider_configured(
    provider_name: str,
    session_overrides: Optional[Mapping[str, str]] = None,
) -> Tuple[bool, str]:
    name = provider_name.lower()
    if name == "ollama":
        url = get_ollama_base_url(session_overrides=session_overrides)
        status = inspect_ollama_server(url, timeout=2.5)
        if not status.reachable:
            return False, f"Ollama server unreachable at {url}"
        if not status.installed_models:
            return False, f"Ollama connected at {url}, but no local models are installed"
        return True, f"Connected at {url} ({len(status.installed_models)} installed model(s))"
    if name in ("gemini", "groq", "openai", "anthropic", "deepseek"):
        policy = PROVIDER_POLICY[name]
        key = get_api_key(name, session_overrides=session_overrides)
        if key:
            if not policy["free_tier_allowed"]:
                return False, f"Key entered — execution blocked under zero-budget mode ({policy['tier_label']})"
            return True, f"{policy['env_var']} configured ({policy['tier_label']})"
        if is_public_demo_mode():
            return False, "Disabled in Public Demo Mode (enter your own key for this session)"
        return False, f"Not Connected ({policy['env_var']} missing)"
    if name == "mock":
        return True, "Internal automated test fixture only"
    return False, f"Unsupported provider: {provider_name}"


def create_provider(
    provider_name: str,
    model_id: str,
    *,
    session_overrides: Optional[Mapping[str, str]] = None,
    simulate_error: Optional[str] = None,
) -> BaseProvider:
    name = provider_name.strip().lower()
    if name == "gemini":
        return GeminiProvider(model_id=model_id, api_key=get_api_key("gemini", session_overrides=session_overrides))
    if name == "ollama":
        return OllamaProvider(model_id=model_id, base_url=get_ollama_base_url(session_overrides=session_overrides))
    if name == "groq":
        return GroqProvider(model_id=model_id, api_key=get_api_key("groq", session_overrides=session_overrides))
    if name == "openai":
        return OpenAIProvider(model_id=model_id, api_key=get_api_key("openai", session_overrides=session_overrides))
    if name == "anthropic":
        return AnthropicProvider(model_id=model_id, api_key=get_api_key("anthropic", session_overrides=session_overrides))
    if name == "deepseek":
        return DeepSeekProvider(model_id=model_id, api_key=get_api_key("deepseek", session_overrides=session_overrides))
    if name == "mock":
        return MockProvider(model_id=model_id, simulate_error=simulate_error)
    raise ValueError(
        f"Unsupported provider '{provider_name}'. Supported: {', '.join(SUPPORTED_PROVIDERS)}."
    )
