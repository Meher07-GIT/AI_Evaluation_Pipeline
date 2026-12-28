"""Lightweight stdlib-HTTP adapters for optional AI providers (zero extra SDKs).

Adapters:
- `GroqProvider` (standing free tier — eligible under zero-budget policy)
- `OpenAIProvider` (paid API only — connection/listing only; generation blocked under zero-budget mode)
- `AnthropicProvider` (paid API only — connection/listing only; generation blocked under zero-budget mode)
- `DeepSeekProvider` (paid API only — connection/listing only; generation blocked under zero-budget mode)

Never attempts to use consumer website sessions (ChatGPT / Claude web logins) as API keys.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from config import redact_secrets
from providers.base import (
    AuthError,
    BaseProvider,
    ConnectionTestResult,
    GenerationParams,
    ModelUnavailableError,
    NetworkError,
    ProviderError,
    ProviderResponse,
    ProviderStatus,
    ProviderTimeoutError,
    QuotaExceededError,
    RateLimitError,
)


def _request_json(
    url: str,
    *,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 15.0,
) -> Dict[str, Any]:
    hdrs = {"Accept": "application/json", "User-Agent": "AIEvaluationPipeline/2.2"}
    if headers:
        hdrs.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw.strip() else {}


def _map_http_error(exc: urllib.error.HTTPError, *, provider: str, model_id: str) -> ProviderError:
    body = redact_secrets(exc.read().decode("utf-8", errors="replace")[:320])
    low = body.lower()
    if exc.code in (401, 403):
        return AuthError(
            f"Authentication failed for {provider}. Verify your API key (website subscriptions do not grant API access).",
            provider=provider,
            model_id=model_id,
            status_code=exc.code,
        )
    if exc.code == 404:
        return ModelUnavailableError(
            f"Model '{model_id}' is unavailable on {provider} (404).",
            provider=provider,
            model_id=model_id,
            status_code=404,
        )
    if exc.code == 429:
        if any(tok in low for tok in ("quota", "insufficient", "daily", "billing", "credit")):
            return QuotaExceededError(
                f"Quota or credits exhausted for {provider}: {body}",
                provider=provider,
                model_id=model_id,
                status_code=429,
            )
        return RateLimitError(
            f"Rate limit reached for {provider}: {body}",
            provider=provider,
            model_id=model_id,
            status_code=429,
        )
    return ProviderError(
        f"{provider} HTTP {exc.code}: {body}",
        provider=provider,
        model_id=model_id,
        status_code=exc.code,
        retryable=(exc.code >= 500),
    )


class _OpenAICompatibleAdapter(BaseProvider):
    """Shared lightweight HTTP base for OpenAI-compatible REST endpoints."""

    base_url: str = ""
    free_tier_allowed: bool = False
    paid_policy_note: str = "Paid API credits required. Execution is blocked under zero-budget mode."

    def __init__(self, model_id: str, api_key: Optional[str] = None) -> None:
        super().__init__(model_id=model_id)
        self.api_key = (api_key or "").strip()

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}

    def list_available_models(self) -> List[str]:
        if not self.api_key:
            return []
        try:
            data = _request_json(f"{self.base_url}/models", headers=self._headers(), timeout=10.0)
            items = data.get("data") or []
            ids = sorted({str(m.get("id") or "").strip() for m in items if str(m.get("id") or "").strip()})
            return ids
        except Exception:
            return []

    def test_connection(self) -> ConnectionTestResult:
        if not self.api_key:
            return ConnectionTestResult(
                ok=False,
                provider=self.provider_name,
                model_id=self.model_id,
                latency_ms=0.0,
                message=f"Not connected: API key is missing for {self.provider_name}.",
                error_type=ProviderStatus.AUTH_ERROR,
            )
        t0 = time.perf_counter()
        try:
            data = _request_json(f"{self.base_url}/models", headers=self._headers(), timeout=10.0)
            latency = (time.perf_counter() - t0) * 1000.0
            models = sorted({str(m.get("id") or "").strip() for m in (data.get("data") or []) if m.get("id")})
            note = (
                f"Connected ({len(models)} models listed)."
                if self.free_tier_allowed
                else f"Connected ({len(models)} models listed). Zero-budget guard: execution blocked ({self.paid_policy_note})"
            )
            return ConnectionTestResult(
                ok=True,
                provider=self.provider_name,
                model_id=self.model_id,
                latency_ms=round(latency, 2),
                message=note,
                available_models=models,
            )
        except urllib.error.HTTPError as exc:
            err = _map_http_error(exc, provider=self.provider_name, model_id=self.model_id)
            return ConnectionTestResult(
                ok=False,
                provider=self.provider_name,
                model_id=self.model_id,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                message=err.message,
                error_type=err.error_type,
            )
        except Exception as exc:
            return ConnectionTestResult(
                ok=False,
                provider=self.provider_name,
                model_id=self.model_id,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                message=redact_secrets(f"Connection failed: {exc}"),
                error_type=ProviderStatus.NETWORK_ERROR,
            )

    def _call_api(self, prompt: str, params: GenerationParams) -> ProviderResponse:
        if not self.api_key:
            raise AuthError(
                f"Missing API key for {self.provider_name}.",
                provider=self.provider_name,
                model_id=self.model_id,
            )
        if not self.free_tier_allowed:
            raise QuotaExceededError(
                f"Zero-budget policy: {self.provider_name} execution is disabled. {self.paid_policy_note}",
                provider=self.provider_name,
                model_id=self.model_id,
                status_code=402,
            )

        messages: List[Dict[str, str]] = []
        if params.system_prompt and params.system_prompt.strip():
            messages.append({"role": "system", "content": params.system_prompt.strip()})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model_id,
            "messages": messages,
            "temperature": float(params.temperature),
            "max_tokens": int(params.max_tokens),
        }
        t0 = time.perf_counter()
        try:
            data = _request_json(
                f"{self.base_url}/chat/completions",
                method="POST",
                headers=self._headers(),
                payload=payload,
                timeout=max(5.0, float(params.timeout_seconds)),
            )
        except urllib.error.HTTPError as exc:
            raise _map_http_error(exc, provider=self.provider_name, model_id=self.model_id) from exc
        except TimeoutError as exc:
            raise ProviderTimeoutError(
                f"{self.provider_name} timed out after {params.timeout_seconds}s.",
                provider=self.provider_name,
                model_id=self.model_id,
            ) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise NetworkError(
                f"Network error contacting {self.provider_name}: {redact_secrets(str(exc))}",
                provider=self.provider_name,
                model_id=self.model_id,
            ) from exc

        latency_ms = (time.perf_counter() - t0) * 1000.0
        choices = data.get("choices") or [{}]
        choice0 = choices[0] if choices else {}
        text = str((choice0.get("message") or {}).get("content") or "").strip()
        finish = str(choice0.get("finish_reason") or "").lower()
        usage = data.get("usage") or {}
        in_tok = usage.get("prompt_tokens")
        out_tok = usage.get("completion_tokens")
        tot_tok = usage.get("total_tokens")

        status = ProviderStatus.INCOMPLETE if finish == "length" and not text else ProviderStatus.SUCCESS
        return ProviderResponse(
            provider=self.provider_name,
            model_id=self.model_id,
            response_text=text,
            status=status,
            latency_ms=round(latency_ms, 2),
            input_tokens=int(in_tok) if in_tok is not None else None,
            output_tokens=int(out_tok) if out_tok is not None else None,
            total_tokens=int(tot_tok) if tot_tok is not None else None,
            error_type=ProviderStatus.INCOMPLETE if status == ProviderStatus.INCOMPLETE else None,
            error_message="Reached output token limit before final answer." if status == ProviderStatus.INCOMPLETE else None,
            raw_metadata={"finish_reason": finish or "stop"},
        )


class GroqProvider(_OpenAICompatibleAdapter):
    """Optional Groq adapter (standing free developer tier)."""

    provider_name = "groq"
    base_url = "https://api.groq.com/openai/v1"
    free_tier_allowed = True
    paid_policy_note = "Free-tier rate limits apply (~10 RPM / 100 RPD per model)."


class OpenAIProvider(_OpenAICompatibleAdapter):
    """Optional OpenAI adapter (zero-budget guard blocks paid generation)."""

    provider_name = "openai"
    base_url = "https://api.openai.com/v1"
    free_tier_allowed = False
    paid_policy_note = "No permanent free API tier. ChatGPT web subscriptions are separate from API billing."


class DeepSeekProvider(_OpenAICompatibleAdapter):
    """Optional DeepSeek adapter (zero-budget guard blocks paid generation)."""

    provider_name = "deepseek"
    base_url = "https://api.deepseek.com/v1"
    free_tier_allowed = False
    paid_policy_note = "Prepaid API balance required. Free web chat is separate from the developer API."


class AnthropicProvider(BaseProvider):
    """Optional Anthropic Claude adapter (uses x-api-key; zero-budget guard blocks paid generation)."""

    provider_name = "anthropic"
    base_url = "https://api.anthropic.com/v1"
    free_tier_allowed = False

    def __init__(self, model_id: str, api_key: Optional[str] = None) -> None:
        super().__init__(model_id=model_id)
        self.api_key = (api_key or "").strip()

    def _headers(self) -> Dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }

    def list_available_models(self) -> List[str]:
        if not self.api_key:
            return []
        try:
            data = _request_json(f"{self.base_url}/models", headers=self._headers(), timeout=10.0)
            return sorted({str(m.get("id") or "").strip() for m in (data.get("data") or []) if m.get("id")})
        except Exception:
            return []

    def test_connection(self) -> ConnectionTestResult:
        if not self.api_key:
            return ConnectionTestResult(
                ok=False,
                provider=self.provider_name,
                model_id=self.model_id,
                latency_ms=0.0,
                message="Not connected: ANTHROPIC_API_KEY is missing.",
                error_type=ProviderStatus.AUTH_ERROR,
            )
        t0 = time.perf_counter()
        try:
            data = _request_json(f"{self.base_url}/models", headers=self._headers(), timeout=10.0)
            models = sorted({str(m.get("id") or "").strip() for m in (data.get("data") or []) if m.get("id")})
            return ConnectionTestResult(
                ok=True,
                provider=self.provider_name,
                model_id=self.model_id,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                message=(
                    f"Connected ({len(models)} models listed). Zero-budget guard: execution blocked "
                    "(Claude web subscriptions are separate from paid Anthropic API credits)."
                ),
                available_models=models,
            )
        except urllib.error.HTTPError as exc:
            err = _map_http_error(exc, provider=self.provider_name, model_id=self.model_id)
            return ConnectionTestResult(
                ok=False,
                provider=self.provider_name,
                model_id=self.model_id,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                message=err.message,
                error_type=err.error_type,
            )
        except Exception as exc:
            return ConnectionTestResult(
                ok=False,
                provider=self.provider_name,
                model_id=self.model_id,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                message=redact_secrets(f"Connection failed: {exc}"),
                error_type=ProviderStatus.NETWORK_ERROR,
            )

    def _call_api(self, prompt: str, params: GenerationParams) -> ProviderResponse:
        if not self.api_key:
            raise AuthError("Missing ANTHROPIC_API_KEY.", provider=self.provider_name, model_id=self.model_id)
        raise QuotaExceededError(
            "Zero-budget policy: Anthropic Claude API execution is disabled (no permanent free API tier).",
            provider=self.provider_name,
            model_id=self.model_id,
            status_code=402,
        )
