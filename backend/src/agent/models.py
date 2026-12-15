"""Model catalog, selection and fallback for chat/structured flows."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

from langchain_google_genai import ChatGoogleGenerativeAI

from ..config import settings

ProviderId = Literal["google", "groq"]
Purpose = Literal["chat", "structured"]

DEFAULT_CHAT = {"provider": "google", "model": "gemini-3.6-flash"}
DEFAULT_STRUCTURED = {"provider": "groq", "model": "openai/gpt-oss-20b"}
FALLBACK_ORDER = [
    ("google", "gemini-3.1-flash-lite"),
    ("google", "gemini-3.5-flash-lite"),
    ("groq", "openai/gpt-oss-20b"),
    ("groq", "openai/gpt-oss-120b"),
]
MAX_ATTEMPTS = 2

CATALOG: list[dict] = [
    {
        "id": "google",
        "label": "Google",
        "models": [
            {"id": "gemini-3.6-flash", "label": "Gemini 3.6 Flash"},
            {"id": "gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash Lite"},
            {"id": "gemini-3.1-flash-lite", "label": "Gemini 3.1 Flash Lite"},
        ],
    },
    {
        "id": "groq",
        "label": "Groq",
        "models": [
            {"id": "openai/gpt-oss-20b", "label": "GPT-OSS 20B"},
            {"id": "openai/gpt-oss-120b", "label": "GPT-OSS 120B"},
        ],
    },
]

_ALLOWED = {
    (provider["id"], model["id"])
    for provider in CATALOG
    for model in provider["models"]
}
_LABELS = {
    (provider["id"], model["id"]): model["label"]
    for provider in CATALOG
    for model in provider["models"]
}


class ModelSelectionError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ModelSpec:
    provider: ProviderId
    model: str
    label: str = ""

    @property
    def key(self) -> str:
        return f"{self.provider}:{self.model}"


def public_catalog() -> dict:
    return {"default": dict(DEFAULT_CHAT), "providers": CATALOG}


def _spec(provider: str, model: str) -> ModelSpec:
    return ModelSpec(provider=provider, model=model, label=_LABELS[(provider, model)])


def is_allowed(provider: str | None, model: str | None) -> bool:
    return (provider, model) in _ALLOWED


def provider_configured(provider: str, env=None) -> bool:
    source = os.environ if env is None else env
    if provider == "google":
        key = getattr(settings, "GEMINI_API_KEY", None) or source.get("GEMINI_API_KEY")
        return bool(key)
    if provider == "groq":
        key = getattr(settings, "GROQ_API_KEY", None) or source.get("GROQ_API_KEY")
        return bool(key)
    return False


def resolve_selection(
    provider: str | None = None,
    model: str | None = None,
    purpose: str = "chat",
) -> ModelSpec:
    if purpose not in ("chat", "structured"):
        purpose = "chat"
    if provider is None and model is None:
        default = DEFAULT_STRUCTURED if purpose == "structured" else DEFAULT_CHAT
        provider, model = default["provider"], default["model"]
    if provider is None or model is None:
        raise ModelSelectionError(
            "invalid_model",
            "Provedor e modelo devem ser informados juntos.",
        )
    if not is_allowed(provider, model):
        raise ModelSelectionError("invalid_model", "Modelo inválido.")
    return _spec(provider, model)


def fallback_plan(selected: ModelSpec, env=None) -> list[ModelSpec]:
    plan: list[ModelSpec] = []
    seen: set[str] = set()
    for provider, model in [(selected.provider, selected.model), *FALLBACK_ORDER]:
        if not is_allowed(provider, model):
            continue
        spec = _spec(provider, model)
        if spec.key in seen:
            continue
        if not provider_configured(spec.provider, env=env):
            continue
        seen.add(spec.key)
        plan.append(spec)
        if len(plan) >= MAX_ATTEMPTS:
            break
    return plan


def build_chat_model(spec: ModelSpec):
    if spec.provider == "google":
        return ChatGoogleGenerativeAI(
            model=spec.model,
            api_key=settings.GEMINI_API_KEY,
            temperature=0.3,
            streaming=True,
            timeout=60,
            max_retries=0,
        )
    if spec.provider == "groq":
        from langchain_groq import ChatGroq

        api_key = getattr(settings, "GROQ_API_KEY", "") or os.environ.get("GROQ_API_KEY", "")
        if not api_key:
            raise ModelSelectionError(
                "provider_not_configured",
                "A chave do Groq não está configurada.",
            )
        return ChatGroq(
            model=spec.model,
            api_key=api_key,
            temperature=0.3,
            streaming=True,
            timeout=60,
            max_retries=0,
        )
    raise ModelSelectionError("invalid_model", "Modelo inválido.")
