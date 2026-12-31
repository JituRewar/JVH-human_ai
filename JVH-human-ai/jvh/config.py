"""Centralized configuration and generation budgets for JVH Human AI."""

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
BOOKS_DIR = DATA_DIR / "books"
MEMORY_DB_PATH = DATA_DIR / "memory.db"
CONVERSATIONS_DIR = PROJECT_ROOT / "conversations"

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
MODEL_NAME = os.environ.get("JVH_MODEL", "qwen3:1.7b")
REQUEST_TIMEOUT_S = float(os.environ.get("JVH_TIMEOUT_S", "90.0"))
KEEP_ALIVE = os.environ.get("JVH_KEEP_ALIVE", "5m")

NUM_CTX = int(os.environ.get("JVH_NUM_CTX", "4096"))
MAX_SAFE_NUM_CTX = 16384
CONTEXT_TOKEN_BUDGET = 2800  # Leave headroom for system prompt, retrieved chunks & response

# Retrieval thresholds calibrated separately by channel (NEVER compare RRF scores to these!)
RAG_TOP_K = 5
RAG_MIN_SCORE = 0.28       # Dense cosine similarity floor for paraphrase-multilingual-MiniLM-L12-v2
RAG_STRONG_SCORE = 0.42    # Dense cosine similarity strong match for implicit/follow-up queries
RAG_BM25_MIN_SCORE = 3.0   # Okapi BM25 floor for sparse-only exact/lexical candidate eligibility
RAG_BM25_STRONG_SCORE = 5.0  # Okapi BM25 strong exact-entity/lexical signal when dense is weak/absent
RAG_MAX_CONTEXT_TOKENS = 900
MAX_GROUNDING_RETRIES = 1  # Bounded corrective generation limit for factual/citation failures

# Dynamic generation budgets (mode -> (num_predict, temperature))
MODE_BUDGETS: dict[str, tuple[int, float]] = {
    "greeting": (64, 0.55),
    "farewell": (64, 0.45),
    "acknowledgment": (64, 0.4),
    "emotional_grief": (160, 0.3),
    "emotional_listen": (140, 0.35),
    "emotional_safety": (180, 0.2),
    "ambiguous": (100, 0.3),
    "casual": (220, 0.45),
    "advice": (384, 0.35),
    "general_knowledge": (384, 0.25),
    "technical": (512, 0.2),
    "book_question": (448, 0.2),
    "book_discuss": (448, 0.35),
    "book_followup": (448, 0.3),
    "grammar_edit": (320, 0.1),
    "translation": (320, 0.15),
    "summarization": (448, 0.2),
    "creative_writing": (448, 0.65),
    "memory_command": (96, 0.1),
    "deterministic_tool": (64, 0.0),
}

REPEAT_PENALTY = 1.15
REPEAT_LAST_N = 64
TOP_P: float | None = None
TOP_K: int | None = None
THINK_DEFAULT = False
MAX_VALIDATOR_RETRIES = 1
MIN_FREE_RAM_MB = 1536.0


class RuntimeConfigError(ValueError):
    """Raised when runtime model configuration is invalid or incompatible."""


@dataclass(frozen=True)
class ModelCapabilities:
    """Verified runtime metadata & capabilities returned by Ollama."""

    model_name: str
    installed: bool = False
    digest: str = ""
    size_bytes: int = 0
    architecture: str = ""
    parameter_size: str = ""
    quantization: str = ""
    context_length: int = 0
    supports_thinking: bool = False
    thinking_default: bool = False
    stop_tokens: tuple[str, ...] = ()
    license: str = ""
    raw_capabilities: tuple[str, ...] = ()
    error: str = ""


@dataclass(frozen=True)
class RuntimeConfig:
    """Single authoritative model & inference runtime configuration."""

    ollama_host: str = OLLAMA_HOST
    model_name: str = MODEL_NAME
    request_timeout_s: float = REQUEST_TIMEOUT_S
    keep_alive: str = KEEP_ALIVE
    num_ctx: int = NUM_CTX
    max_safe_num_ctx: int = MAX_SAFE_NUM_CTX
    repeat_penalty: float = REPEAT_PENALTY
    repeat_last_n: int = REPEAT_LAST_N
    top_p: float | None = TOP_P
    top_k: int | None = TOP_K
    think_default: bool = THINK_DEFAULT
    enable_selective_thinking: bool = False
    min_free_ram_mb: float = MIN_FREE_RAM_MB
    mode_budgets: dict[str, tuple[int, float]] = field(default_factory=lambda: dict(MODE_BUDGETS))

    def to_provenance_dict(self) -> dict[str, Any]:
        return {
            "ollama_host": self.ollama_host,
            "model": self.model_name,
            "num_ctx": self.num_ctx,
            "think_default": self.think_default,
            "enable_selective_thinking": self.enable_selective_thinking,
            "repeat_penalty": self.repeat_penalty,
            "repeat_last_n": self.repeat_last_n,
            "top_p": self.top_p,
            "top_k": self.top_k,
            "keep_alive": self.keep_alive,
            "request_timeout_s": self.request_timeout_s,
        }


def _parse_bool_env(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    norm = raw.strip().lower()
    if norm in ("1", "true", "yes", "on"):
        return True
    if norm in ("0", "false", "no", "off"):
        return False
    raise RuntimeConfigError(
        f"Invalid boolean value '{raw}' for {name}. Expected one of: true/false/1/0/yes/no/on/off."
    )


def get_runtime_config() -> RuntimeConfig:
    """Load the authoritative RuntimeConfig from environment variables with safe defaults."""
    top_p_env = os.environ.get("JVH_TOP_P")
    top_k_env = os.environ.get("JVH_TOP_K")
    return RuntimeConfig(
        ollama_host=os.environ.get("OLLAMA_HOST", OLLAMA_HOST),
        model_name=os.environ.get("JVH_MODEL", MODEL_NAME),
        request_timeout_s=float(os.environ.get("JVH_TIMEOUT_S", str(REQUEST_TIMEOUT_S))),
        keep_alive=os.environ.get("JVH_KEEP_ALIVE", KEEP_ALIVE),
        num_ctx=int(os.environ.get("JVH_NUM_CTX", str(NUM_CTX))),
        repeat_penalty=float(os.environ.get("JVH_REPEAT_PENALTY", str(REPEAT_PENALTY))),
        repeat_last_n=int(os.environ.get("JVH_REPEAT_LAST_N", str(REPEAT_LAST_N))),
        top_p=float(top_p_env) if top_p_env else TOP_P,
        top_k=int(top_k_env) if top_k_env else TOP_K,
        think_default=_parse_bool_env("JVH_THINK", THINK_DEFAULT),
        enable_selective_thinking=_parse_bool_env("JVH_SELECTIVE_THINK", False),
    )


def validate_ollama_host(host: str) -> str | None:
    """Return error message if host URL is invalid, else None."""
    s = (host or "").strip()
    if not s:
        return "OLLAMA_HOST is empty."
    parsed = urlparse(s)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return f"Invalid OLLAMA_HOST URL '{s}'. Expected http(s)://host[:port]."
    return None


def validate_runtime_config(
    config: RuntimeConfig,
    caps: ModelCapabilities | None = None,
    *,
    requested_think: bool | None = None,
    available_ram_mb: float | None = None,
) -> tuple[bool, list[str], list[str]]:
    """Validate runtime config against safe limits and model capabilities.

    Returns `(is_valid, errors, warnings)`.
    """
    errors: list[str] = []
    warnings: list[str] = []

    host_err = validate_ollama_host(config.ollama_host)
    if host_err:
        errors.append(host_err)

    if not (config.model_name or "").strip():
        errors.append("MODEL_NAME (JVH_MODEL) is empty.")

    if config.num_ctx < 256:
        errors.append(f"num_ctx={config.num_ctx} is too small (minimum 256).")
    elif config.num_ctx > config.max_safe_num_ctx:
        errors.append(
            f"num_ctx={config.num_ctx} exceeds safe host limit {config.max_safe_num_ctx}."
        )

    if config.request_timeout_s <= 0:
        errors.append(f"request_timeout_s={config.request_timeout_s} must be > 0.")

    if config.repeat_penalty <= 0:
        errors.append(f"repeat_penalty={config.repeat_penalty} must be > 0.")

    if config.repeat_last_n < 0:
        errors.append(f"repeat_last_n={config.repeat_last_n} must be >= 0.")

    if config.top_p is not None and not (0.0 < config.top_p <= 1.0):
        errors.append(f"top_p={config.top_p} must be in (0, 1].")

    if config.top_k is not None and config.top_k < 1:
        errors.append(f"top_k={config.top_k} must be >= 1.")

    if caps is not None:
        if not caps.installed:
            errors.append(
                f"Model '{config.model_name}' is not installed on {config.ollama_host}."
                + (f" ({caps.error})" if caps.error else "")
            )
        else:
            if caps.context_length > 0 and config.num_ctx > caps.context_length:
                errors.append(
                    f"num_ctx={config.num_ctx} exceeds model context_length={caps.context_length}."
                )
            effective_think = config.think_default if requested_think is None else requested_think
            if effective_think and not caps.supports_thinking:
                errors.append(
                    f"Conflicting config: think=True requested, but model '{config.model_name}' "
                    "does not advertise 'thinking' capability."
                )
            if config.enable_selective_thinking and not caps.supports_thinking:
                warnings.append(
                    f"Selective thinking disabled: model '{config.model_name}' does not support 'thinking'."
                )
            if (
                available_ram_mb is not None
                and caps.size_bytes > 0
                and (available_ram_mb - (caps.size_bytes / (1024 * 1024))) < config.min_free_ram_mb
            ):
                warnings.append(
                    f"Tight RAM headroom: model '{config.model_name}' is "
                    f"{caps.size_bytes / (1024**3):.1f} GiB with {available_ram_mb / 1024:.1f} GiB available."
                )

    return (len(errors) == 0), errors, warnings


def build_chat_options(
    mode: str,
    config: RuntimeConfig,
    *,
    num_predict_override: int | None = None,
    temperature_override: float | None = None,
) -> dict[str, Any]:
    """Build consistent Ollama generation options from the authoritative RuntimeConfig."""
    default_predict, default_temp = config.mode_budgets.get(mode, (384, 0.3))
    opts: dict[str, Any] = {
        "num_ctx": config.num_ctx,
        "num_predict": num_predict_override if num_predict_override is not None else default_predict,
        "temperature": temperature_override if temperature_override is not None else default_temp,
        "repeat_penalty": config.repeat_penalty,
        "repeat_last_n": config.repeat_last_n,
    }
    if config.top_p is not None:
        opts["top_p"] = config.top_p
    if config.top_k is not None:
        opts["top_k"] = config.top_k
    return opts


def probe_ollama_runtime(client: Any, model_name: str) -> ModelCapabilities:
    """Query Ollama `list()` and `show(model_name)` to inspect actual installed capabilities."""
    digest = ""
    size_bytes = 0
    installed = False
    try:
        listed = client.list()
        models = getattr(listed, "models", None) or (listed.get("models", []) if isinstance(listed, dict) else [])
        target_norm = model_name if ":" in model_name else f"{model_name}:latest"
        for m in models:
            name = getattr(m, "model", None) or (m.get("model") or m.get("name", "") if isinstance(m, dict) else "")
            if name in (model_name, target_norm):
                installed = True
                digest = str(getattr(m, "digest", None) or (m.get("digest", "") if isinstance(m, dict) else ""))[:12]
                size_bytes = int(getattr(m, "size", 0) or (m.get("size", 0) if isinstance(m, dict) else 0))
                break
    except Exception as exc:
        return ModelCapabilities(model_name=model_name, installed=False, error=f"Cannot reach Ollama: {exc}")

    if not installed:
        return ModelCapabilities(
            model_name=model_name,
            installed=False,
            error=f"Tag '{model_name}' not found in `ollama list`.",
        )

    try:
        info = client.show(model_name)
    except Exception as exc:
        return ModelCapabilities(
            model_name=model_name,
            installed=False,
            digest=digest,
            size_bytes=size_bytes,
            error=f"ollama show failed: {exc}",
        )

    details = getattr(info, "details", None) or (info.get("details", {}) if isinstance(info, dict) else {})
    model_info = getattr(info, "modelinfo", None) or (info.get("model_info", {}) if isinstance(info, dict) else {})
    raw_caps = tuple(
        str(c) for c in (getattr(info, "capabilities", None) or (info.get("capabilities", []) if isinstance(info, dict) else ()))
    )
    arch = str(
        getattr(details, "family", None)
        or (details.get("family", "") if isinstance(details, dict) else "")
    )
    param_size = str(
        getattr(details, "parameter_size", None)
        or (details.get("parameter_size", "") if isinstance(details, dict) else "")
    )
    quant = str(
        getattr(details, "quantization_level", None)
        or (details.get("quantization_level", "") if isinstance(details, dict) else "")
    )

    ctx_len = 0
    if isinstance(model_info, dict):
        for k, v in model_info.items():
            if k.endswith(".context_length"):
                try:
                    ctx_len = int(v)
                    break
                except (TypeError, ValueError):
                    pass

    params_text = str(getattr(info, "parameters", None) or (info.get("parameters", "") if isinstance(info, dict) else ""))
    stops = tuple(
        ln.split(None, 1)[1].strip().strip('"')
        for ln in params_text.splitlines()
        if ln.strip().lower().startswith("stop ")
    )
    modelfile_text = str(getattr(info, "modelfile", None) or (info.get("modelfile", "") if isinstance(info, dict) else ""))
    supports_thinking = "thinking" in raw_caps
    thinking_default = supports_thinking and (".Think" in modelfile_text)

    return ModelCapabilities(
        model_name=model_name,
        installed=True,
        digest=digest,
        size_bytes=size_bytes,
        architecture=arch,
        parameter_size=param_size,
        quantization=quant,
        context_length=ctx_len,
        supports_thinking=supports_thinking,
        thinking_default=thinking_default,
        stop_tokens=stops,
        raw_capabilities=raw_caps,
    )

