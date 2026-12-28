"""Google Gemini free-tier provider using the official `google-genai` SDK.

Never enables billing, purchases credits, or silently falls back to paid models.
"""

from __future__ import annotations

from typing import List, Optional

from config import FREE_TIER_MODELS, PAID_ONLY_MODEL_MARKERS, get_api_key
from providers.base import (
    AuthError,
    BaseProvider,
    GenerationParams,
    ProviderResponse,
    ProviderStatus,
)


def _is_likely_free_text_model(short_id: str) -> bool:
    """Filter dynamically discovered Gemini models to lightweight/free-eligible text models."""
    low = short_id.lower()
    if not low.startswith("gemini-"):
        return False
    if any(marker in low for marker in PAID_ONLY_MODEL_MARKERS):
        return False
    # Exclude deprecated 1.x / 2.0 / pro-preview / image-only / live-only / omni / preview models
    if any(skip in low for skip in ("-pro", "-image", "-live", "-preview", "omni", "1.0", "1.5", "2.0", "thinking", "learnlm")):
        return False
    return ("flash" in low) or ("hydrogen" in low)


class GeminiProvider(BaseProvider):
    """Gemini API provider constrained to free-tier eligible models."""

    provider_name = "gemini"
    is_mock = False

    def __init__(
        self,
        model_id: str = "gemini-3.5-flash-lite",
        *,
        api_key: Optional[str] = None,
        **kwargs,
    ) -> None:
        super().__init__(model_id=model_id, **kwargs)
        self._api_key = api_key if api_key is not None else get_api_key("gemini")

    def _build_client(self, timeout_seconds: int = 30):
        if not self._api_key:
            raise AuthError(
                "GEMINI_API_KEY is missing. Add your free Google AI Studio key in .env or Settings.",
                provider=self.provider_name,
                model_id=self.model_id,
            )
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise ImportError(
                "The `google-genai` package is not installed. Run `pip install google-genai`."
            ) from exc

        try:
            http_options = types.HttpOptions(timeout=max(5, int(timeout_seconds)) * 1000)
            return genai.Client(api_key=self._api_key, http_options=http_options)
        except TypeError:
            return genai.Client(api_key=self._api_key)

    def list_available_models(self, *, include_catalog_fallback: bool = True) -> List[str]:
        """Dynamically discover free-tier-eligible Gemini text models via the live API.

        Falls back to the curated free-tier catalog only if no key is set or discovery fails.
        """
        fallback = [m.model_id for m in FREE_TIER_MODELS["gemini"]] if include_catalog_fallback else []
        if not self._api_key:
            return fallback
        try:
            client = self._build_client(timeout_seconds=15)
            names: List[str] = []
            for model in client.models.list():
                name = getattr(model, "name", "") or ""
                short = name.removeprefix("models/")
                if short and _is_likely_free_text_model(short):
                    names.append(short)
            return sorted(set(names)) if names else fallback
        except Exception:
            return fallback

    def _call_api(self, prompt: str, params: GenerationParams) -> ProviderResponse:
        from google.genai import types

        client = self._build_client(timeout_seconds=params.timeout_seconds)

        config_kwargs = {
            "temperature": float(params.temperature),
            "max_output_tokens": int(params.max_tokens),
        }
        if params.system_prompt and params.system_prompt.strip():
            config_kwargs["system_instruction"] = params.system_prompt.strip()

        gen_config = types.GenerateContentConfig(**config_kwargs)
        result = client.models.generate_content(
            model=self.model_id,
            contents=prompt,
            config=gen_config,
        )

        text = (getattr(result, "text", None) or "").strip()
        usage = getattr(result, "usage_metadata", None)
        input_tokens = getattr(usage, "prompt_token_count", None) if usage else None
        output_tokens = getattr(usage, "candidates_token_count", None) if usage else None
        total_tokens = getattr(usage, "total_token_count", None) if usage else None

        return ProviderResponse(
            provider=self.provider_name,
            model_id=self.model_id,
            response_text=text,
            status=ProviderStatus.SUCCESS,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            is_mock=False,
        )
