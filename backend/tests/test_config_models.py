import os

from src.agent.graph import _graph_key
from src.agent.models import ModelSpec
from src.config import load_config


def test_config_accepts_missing_groq_key(monkeypatch):
    env = {
        "DATABASE_URL": "postgresql://user:pass@localhost:6543/db",
        "GEMINI_API_KEY": "g",
        "TAVILY_API_KEY": "t",
        "APP_TOKEN": "tok",
        "ALLOWED_ORIGIN": "http://localhost:5173",
    }
    cfg = load_config(env)
    assert cfg.GROQ_API_KEY == ""
    assert cfg.GEMINI_API_KEY == "g"


def test_graph_key_by_model_spec():
    assert _graph_key(None) == "default"
    spec = ModelSpec(provider="groq", model="openai/gpt-oss-20b", label="x")
    assert _graph_key(spec) == "groq:openai/gpt-oss-20b"

from src.agent.models import ModelSelectionError
from src.agent.retry import map_exception, MODEL_NOT_FOUND, PROVIDER_NOT_CONFIGURED


class _NotFound(Exception):
    status_code = 404


def test_error_mapping_messages_pt_br():
    code, message = map_exception(_NotFound("not found"))
    assert code == MODEL_NOT_FOUND
    assert "modelo" in message.lower()

    code, message = map_exception(
        ModelSelectionError("provider_not_configured", "A chave do Groq não está configurada.")
    )
    assert code == PROVIDER_NOT_CONFIGURED
    assert "chave" in message.lower() and "configurada" in message.lower()
