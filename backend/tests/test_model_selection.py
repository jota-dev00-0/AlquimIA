import pytest

from src.agent import models


def test_models_catalog_and_default():
    catalog = models.public_catalog()
    assert catalog["default"] == {"provider": "google", "model": "gemini-3.6-flash"}
    providers = {p["id"]: [m["id"] for m in p["models"]] for p in catalog["providers"]}
    assert providers == {
        "google": ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
        "groq": ["openai/gpt-oss-20b", "openai/gpt-oss-120b"],
    }
    # resolve defaults
    chat = models.resolve_selection(purpose="chat")
    assert (chat.provider, chat.model) == ("google", "gemini-3.6-flash")
    structured = models.resolve_selection(purpose="structured")
    assert (structured.provider, structured.model) == ("groq", "openai/gpt-oss-20b")
    # explicit valid selection
    sel = models.resolve_selection("groq", "openai/gpt-oss-120b", purpose="chat")
    assert (sel.provider, sel.model) == ("groq", "openai/gpt-oss-120b")


def test_invalid_selection_and_fallback_plan(monkeypatch):
    with pytest.raises(models.ModelSelectionError) as err:
        models.resolve_selection("google", "gemini-flash-3.8")
    assert err.value.code == "invalid_model"

    with pytest.raises(models.ModelSelectionError):
        models.resolve_selection("openai", "gpt-4")

    # fallback: selected then approved order, no repeats, skip missing key, max 2
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setenv("GROQ_API_KEY", "q")
    selected = models.resolve_selection("google", "gemini-3.6-flash")
    plan = models.fallback_plan(selected)
    assert [(s.provider, s.model) for s in plan] == [
        ("google", "gemini-3.6-flash"),
        ("google", "gemini-3.1-flash-lite"),
    ]

    # skips models without key
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(models.settings, "GROQ_API_KEY", "")
    selected = models.resolve_selection("google", "gemini-3.1-flash-lite")
    plan = models.fallback_plan(selected)
    assert [(s.provider, s.model) for s in plan] == [
        ("google", "gemini-3.1-flash-lite"),
        ("google", "gemini-3.5-flash-lite"),
    ]

    # structured default is groq, but if groq key missing fallback skips it
    selected = models.resolve_selection(purpose="structured")
    plan = models.fallback_plan(selected)
    assert all(s.provider != "groq" for s in plan)
    assert [(s.provider, s.model) for s in plan] == [
        ("google", "gemini-3.1-flash-lite"),
        ("google", "gemini-3.5-flash-lite"),
    ]
