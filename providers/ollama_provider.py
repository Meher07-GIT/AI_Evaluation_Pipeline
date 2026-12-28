"""Dynamic local Ollama provider with thinking-model separation and Incomplete Generation handling.

Uses:
- `GET /api/tags` to discover installed local models and their reported capabilities dynamically.
- `GET /api/ps` to inspect models currently loaded in memory.
- `GET /api/version` to confirm whether `think: false` is supported by the running server.
- `POST /api/chat` with separated `message.thinking` vs `message.content` extraction.
- At most 1 bounded retry on `done_reason == "length"` / empty final answer after thinking.
- `POST /api/generate` (`keep_alive: 0`) strictly to release models that *this app* loaded.

Never hardcodes installed models, never starts a duplicate server, and never auto-downloads models.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from config import DEFAULT_OLLAMA_BASE_URL
from providers.base import (
    BaseProvider,
    ConnectionTestResult,
    GenerationParams,
    ModelUnavailableError,
    NetworkError,
    ProviderError,
    ProviderResponse,
    ProviderStatus,
    ProviderTimeoutError,
)

_THINK_TAG_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_THINK_OPEN_RE = re.compile(r"<think>.*$", re.DOTALL | re.IGNORECASE)
_THINKING_NAME_MARKERS = ("thinking", "qwen3", "deepseek-r1", "-r1", "qwq", "reasoning")
_SIMPLE_FACTUAL_RE = re.compile(
    r"^\s*(?:what\s+is|who\s+is|capital\s+of|calculate|compute|full\s+form\s+of|\d[\d\s\+\-\*/×÷\^\(\)\.%]+)?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class OllamaModelInfo:
    name: str
    size_bytes: int = 0
    parameter_size: str = ""
    quantization: str = ""
    context_length: Optional[int] = None
    modified_at: str = ""
    is_loaded: bool = False
    size_vram_bytes: int = 0
    capabilities: Tuple[str, ...] = ()

    @property
    def size_gb_label(self) -> str:
        if self.size_bytes <= 0:
            return "Size unknown"
        return f"{self.size_bytes / (1024 ** 3):.2f} GB"

    @property
    def is_thinking_model(self) -> bool:
        if any(str(c).lower() == "thinking" for c in self.capabilities):
            return True
        low = self.name.lower()
        return any(m in low for m in _THINKING_NAME_MARKERS)


@dataclass
class OllamaServerStatus:
    base_url: str
    reachable: bool
    installed_models: List[OllamaModelInfo] = field(default_factory=list)
    loaded_model_names: Set[str] = field(default_factory=set)
    server_version: str = ""
    error_message: str = ""


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 5.0,
) -> Dict[str, Any]:
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw.strip() else {}


def _supports_think_flag(version_str: str) -> bool:
    """Ollama 0.9+ officially supports the boolean `think` request option."""
    m = re.match(r"(\d+)\.(\d+)", str(version_str or "").strip())
    if not m:
        return False
    major, minor = int(m.group(1)), int(m.group(2))
    return (major, minor) >= (0, 9)


def _is_simple_prompt(prompt: str) -> bool:
    txt = str(prompt or "").strip()
    return bool(txt) and len(txt) <= 180 and "\n" not in txt and _SIMPLE_FACTUAL_RE.match(txt) is not None


def separate_thinking_and_final(raw_content: str, raw_thinking: str = "") -> Tuple[str, str, bool]:
    """Separate final answer from internal thinking fields/tags.

    Returns `(final_answer, thinking_text, had_unclosed_think_tag)`.
    NEVER uses thinking text as the final answer.
    """
    content = str(raw_content or "")
    thinking_parts: List[str] = [str(raw_thinking).strip()] if str(raw_thinking or "").strip() else []

    for match in _THINK_TAG_RE.finditer(content):
        inner = re.sub(r"^<think>|</think>$", "", match.group(0), flags=re.IGNORECASE).strip()
        if inner:
            thinking_parts.append(inner)
    cleaned = _THINK_TAG_RE.sub("", content)

    unclosed = False
    if "<think>" in cleaned.lower():
        unclosed = True
        m_open = _THINK_OPEN_RE.search(cleaned)
        if m_open:
            inner = re.sub(r"^<think>", "", m_open.group(0), flags=re.IGNORECASE).strip()
            if inner:
                thinking_parts.append(inner)
            cleaned = _THINK_OPEN_RE.sub("", cleaned)

    return cleaned.strip(), "\n".join(thinking_parts).strip(), unclosed


def inspect_ollama_server(
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
    *,
    timeout: float = 3.0,
) -> OllamaServerStatus:
    root = base_url.strip().rstrip("/") or DEFAULT_OLLAMA_BASE_URL
    try:
        tags_data = _http_json(f"{root}/api/tags", timeout=timeout)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return OllamaServerStatus(
            base_url=root,
            reachable=False,
            error_message=f"Could not reach Ollama at {root} ({exc}).",
        )

    server_version = ""
    try:
        ver_data = _http_json(f"{root}/api/version", timeout=timeout)
        server_version = str(ver_data.get("version") or "").strip()
    except Exception:
        pass

    loaded_names: Set[str] = set()
    vram_map: Dict[str, int] = {}
    try:
        ps_data = _http_json(f"{root}/api/ps", timeout=timeout)
        for item in ps_data.get("models") or []:
            nm = str(item.get("name") or item.get("model") or "").strip()
            if nm:
                loaded_names.add(nm)
                vram_map[nm] = int(item.get("size_vram") or 0)
    except Exception:
        pass

    installed: List[OllamaModelInfo] = []
    for m in tags_data.get("models") or []:
        name = str(m.get("name") or m.get("model") or "").strip()
        if not name:
            continue
        details = m.get("details") or {}
        caps = tuple(str(c) for c in (m.get("capabilities") or []))
        installed.append(
            OllamaModelInfo(
                name=name,
                size_bytes=int(m.get("size") or 0),
                parameter_size=str(details.get("parameter_size") or ""),
                quantization=str(details.get("quantization_level") or ""),
                context_length=int(details["context_length"]) if details.get("context_length") else None,
                modified_at=str(m.get("modified_at") or ""),
                is_loaded=(name in loaded_names),
                size_vram_bytes=vram_map.get(name, 0),
                capabilities=caps,
            )
        )
    installed.sort(key=lambda x: x.name.lower())
    return OllamaServerStatus(
        base_url=root,
        reachable=True,
        installed_models=installed,
        loaded_model_names=loaded_names,
        server_version=server_version,
    )


def unload_ollama_model(
    model_id: str,
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
    *,
    timeout: float = 5.0,
) -> bool:
    root = base_url.strip().rstrip("/") or DEFAULT_OLLAMA_BASE_URL
    try:
        _http_json(
            f"{root}/api/generate",
            method="POST",
            payload={"model": model_id, "prompt": "", "keep_alive": 0},
            timeout=timeout,
        )
        return True
    except Exception:
        return False


def recommend_local_budget(model_info: Optional[OllamaModelInfo], requested_tokens: int, requested_ctx: int) -> Tuple[int, int]:
    """Adjust token budget & context window safely for 8 GB RAM laptops."""
    base_tokens = max(256, int(requested_tokens or 1024))
    base_ctx = max(1024, min(4096, int(requested_ctx or 2048)))
    if model_info is not None:
        if model_info.is_thinking_model:
            base_tokens = max(base_tokens, 1024)
        if model_info.context_length:
            base_ctx = min(base_ctx, int(model_info.context_length))
    return min(2048, base_tokens), base_ctx


class OllamaProvider(BaseProvider):
    provider_name = "ollama"
    is_mock = False

    def __init__(self, model_id: str, base_url: str = DEFAULT_OLLAMA_BASE_URL) -> None:
        super().__init__(model_id=model_id)
        self.base_url = base_url.strip().rstrip("/") or DEFAULT_OLLAMA_BASE_URL

    def list_available_models(self) -> List[str]:
        status = inspect_ollama_server(self.base_url)
        return [m.name for m in status.installed_models] if status.reachable else []

    def test_connection(self) -> ConnectionTestResult:
        t0 = time.perf_counter()
        status = inspect_ollama_server(self.base_url)
        latency = (time.perf_counter() - t0) * 1000.0
        if not status.reachable:
            return ConnectionTestResult(
                ok=False,
                provider=self.provider_name,
                model_id=self.model_id,
                message=status.error_message,
                latency_ms=latency,
                error_type=ProviderStatus.NETWORK_ERROR,
            )
        names = [m.name for m in status.installed_models]
        if self.model_id not in names:
            return ConnectionTestResult(
                ok=False,
                provider=self.provider_name,
                model_id=self.model_id,
                message=(
                    f"Ollama server is connected at {self.base_url}, but '{self.model_id}' is not installed. "
                    f"Installed models: {', '.join(names) if names else 'none'}."
                ),
                latency_ms=latency,
                error_type=ProviderStatus.MODEL_UNAVAILABLE,
            )
        m_info = next(m for m in status.installed_models if m.name == self.model_id)
        tags = []
        tags.append("currently loaded" if m_info.is_loaded else "installed, not loaded")
        if m_info.is_thinking_model:
            tags.append("thinking-capable")
        return ConnectionTestResult(
            ok=True,
            provider=self.provider_name,
            model_id=self.model_id,
            message=f"Connected to local Ollama model '{self.model_id}' ({', '.join(tags)}).",
            latency_ms=latency,
        )

    def _single_chat_call(
        self,
        *,
        prompt: str,
        params: GenerationParams,
        num_predict: int,
        num_ctx: int,
        think_flag: Optional[bool],
    ) -> Tuple[Dict[str, Any], float]:
        messages: List[Dict[str, str]] = []
        if params.system_prompt and params.system_prompt.strip():
            messages.append({"role": "system", "content": params.system_prompt.strip()})
        messages.append({"role": "user", "content": prompt})

        payload: Dict[str, Any] = {
            "model": self.model_id,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": float(params.temperature),
                "num_predict": int(num_predict),
                "num_ctx": int(num_ctx),
            },
        }
        if think_flag is not None:
            payload["think"] = bool(think_flag)

        t0 = time.perf_counter()
        data = _http_json(
            f"{self.base_url}/api/chat",
            method="POST",
            payload=payload,
            timeout=max(5.0, float(params.timeout_seconds)),
        )
        return data, (time.perf_counter() - t0) * 1000.0

    def _call_api(self, prompt: str, params: GenerationParams) -> ProviderResponse:
        status = inspect_ollama_server(self.base_url, timeout=3.0)
        if not status.reachable:
            raise NetworkError(
                status.error_message or f"Ollama server unreachable at {self.base_url}.",
                provider=self.provider_name,
                model_id=self.model_id,
            )
        model_map = {m.name: m for m in status.installed_models}
        if self.model_id not in model_map:
            raise ModelUnavailableError(
                f"Local Ollama model '{self.model_id}' is not installed at {self.base_url}. Refresh Installed Models.",
                provider=self.provider_name,
                model_id=self.model_id,
            )
        m_info = model_map[self.model_id]
        num_predict, num_ctx = recommend_local_budget(
            m_info,
            int(params.max_tokens),
            int(getattr(params, "num_ctx", 2048) or 2048),
        )

        # Disable thinking ONLY when both server version AND model explicitly support it for simple prompts
        think_flag: Optional[bool] = None
        if (
            getattr(params, "disable_thinking_for_simple", True)
            and m_info.is_thinking_model
            and ("thinking" in {c.lower() for c in m_info.capabilities})
            and _supports_think_flag(status.server_version)
            and _is_simple_prompt(prompt)
        ):
            think_flag = False

        total_latency = 0.0
        attempts = 0
        final_answer = ""
        thinking_text = ""
        done_reason = ""
        in_tok_i: Optional[int] = None
        out_tok_i: Optional[int] = None
        unclosed_think = False
        budgets_tried: List[int] = []

        # Allow AT MOST 1 bounded retry with larger token budget on incomplete generation
        for attempt_idx in range(2):
            budget = num_predict if attempt_idx == 0 else min(2048, max(num_predict + 512, num_predict * 2))
            if attempt_idx == 1 and budget <= budgets_tried[-1]:
                break
            budgets_tried.append(budget)
            attempts += 1

            try:
                data, lat = self._single_chat_call(
                    prompt=prompt,
                    params=params,
                    num_predict=budget,
                    num_ctx=num_ctx,
                    think_flag=think_flag,
                )
            except TimeoutError as exc:
                raise ProviderTimeoutError(
                    f"Ollama request timed out after {params.timeout_seconds}s ({exc}).",
                    provider=self.provider_name,
                    model_id=self.model_id,
                ) from exc
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")[:300]
                if exc.code == 400 and think_flag is not None and "think" in body.lower():
                    # Server/model rejected think flag; retry once without it
                    think_flag = None
                    data, lat = self._single_chat_call(
                        prompt=prompt,
                        params=params,
                        num_predict=budget,
                        num_ctx=num_ctx,
                        think_flag=None,
                    )
                elif exc.code == 404:
                    raise ModelUnavailableError(
                        f"Ollama model '{self.model_id}' not found (404): {body}",
                        provider=self.provider_name,
                        model_id=self.model_id,
                        status_code=404,
                    ) from exc
                else:
                    raise ProviderError(
                        f"Ollama HTTP error {exc.code}: {body}",
                        provider=self.provider_name,
                        model_id=self.model_id,
                        status_code=exc.code,
                        retryable=(exc.code >= 500),
                    ) from exc
            except (urllib.error.URLError, OSError) as exc:
                if "timed out" in str(exc).lower():
                    raise ProviderTimeoutError(
                        f"Ollama request timed out after {params.timeout_seconds}s.",
                        provider=self.provider_name,
                        model_id=self.model_id,
                    ) from exc
                raise NetworkError(
                    f"Failed to connect to Ollama at {self.base_url}: {exc}",
                    provider=self.provider_name,
                    model_id=self.model_id,
                ) from exc

            total_latency += lat
            msg = data.get("message") or {}
            raw_content = str(msg.get("content") or data.get("response") or "")
            raw_thinking = str(msg.get("thinking") or data.get("thinking") or "")
            done_reason = str(data.get("done_reason") or "").strip().lower()
            final_answer, thinking_text, unclosed_think = separate_thinking_and_final(raw_content, raw_thinking)

            if data.get("prompt_eval_count") is not None:
                in_tok_i = int(data["prompt_eval_count"])
            if data.get("eval_count") is not None:
                out_tok_i = int(data["eval_count"])

            is_incomplete = (done_reason == "length") or unclosed_think or (not final_answer and bool(thinking_text))
            if not is_incomplete:
                break

        total_tok = (in_tok_i + out_tok_i) if (in_tok_i is not None and out_tok_i is not None) else None
        is_incomplete_final = (done_reason == "length") or unclosed_think or (not final_answer and bool(thinking_text))
        meta = {
            "done_reason": done_reason or "stop",
            "attempts": attempts,
            "num_predict_budgets": budgets_tried,
            "num_ctx": num_ctx,
            "think_flag": think_flag,
            "is_thinking_model": m_info.is_thinking_model,
            "thinking_chars": len(thinking_text),
            "truncated": (done_reason == "length" or unclosed_think),
        }

        if is_incomplete_final:
            reason_msg = (
                f"Incomplete generation: reached output token limit ({budgets_tried[-1]} tokens) "
                f"before producing a final answer (attempts: {attempts})."
                if not final_answer
                else f"Incomplete generation: response was truncated at {budgets_tried[-1]} output tokens (attempts: {attempts})."
            )
            return ProviderResponse(
                provider=self.provider_name,
                model_id=self.model_id,
                response_text=final_answer,
                status=ProviderStatus.INCOMPLETE,
                latency_ms=round(total_latency, 2),
                input_tokens=in_tok_i,
                output_tokens=out_tok_i,
                total_tokens=total_tok,
                retry_count=attempts - 1,
                is_mock=False,
                error_type=ProviderStatus.INCOMPLETE,
                error_message=reason_msg,
                raw_metadata=meta,
            )

        return ProviderResponse(
            provider=self.provider_name,
            model_id=self.model_id,
            response_text=final_answer,
            status=ProviderStatus.SUCCESS,
            latency_ms=round(total_latency, 2),
            input_tokens=in_tok_i,
            output_tokens=out_tok_i,
            total_tokens=total_tok,
            retry_count=attempts - 1,
            is_mock=False,
            raw_metadata=meta,
        )
