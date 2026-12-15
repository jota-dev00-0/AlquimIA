"""Configuration loading and validation.

Required environment variables are validated at import time so that a missing
variable fails fast with a clear message listing every missing name.
"""

import os
from types import SimpleNamespace

REQUIRED_VARS = (
    "DATABASE_URL",
    "GEMINI_API_KEY",
    "TAVILY_API_KEY",
    "APP_TOKEN",
    "ALLOWED_ORIGIN",
)

DEFAULT_LLM_MODEL = "gemini-3.6-flash"


class ConfigError(RuntimeError):
    """Raised when a required environment variable is missing."""


def load_config(env=None) -> SimpleNamespace:
    env = os.environ if env is None else env
    missing = [name for name in REQUIRED_VARS if not env.get(name)]
    if missing:
        raise ConfigError(
            "Variáveis de ambiente obrigatórias ausentes: " + ", ".join(missing)
        )
    return SimpleNamespace(
        DATABASE_URL=env["DATABASE_URL"],
        DATABASE_URL_DIRECT=env.get("DATABASE_URL_DIRECT") or env["DATABASE_URL"],
        GEMINI_API_KEY=env["GEMINI_API_KEY"],
        GROQ_API_KEY=env.get("GROQ_API_KEY", ""),
        LLM_MODEL=env.get("LLM_MODEL") or DEFAULT_LLM_MODEL,
        TAVILY_API_KEY=env["TAVILY_API_KEY"],
        APP_TOKEN=env["APP_TOKEN"],
        ALLOWED_ORIGIN=env["ALLOWED_ORIGIN"],
    )


settings = load_config()
