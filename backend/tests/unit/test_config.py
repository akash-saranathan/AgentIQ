from pathlib import Path

from backend.app.config import REPO_ROOT, load_settings


def test_defaults_resolve_db_inside_repo():
    settings = load_settings({})
    assert settings.database_path == REPO_ROOT / "data" / "agentiq.db"
    assert settings.provider_configured is False


def test_absolute_database_path_is_kept(tmp_path):
    settings = load_settings({"DATABASE_PATH": str(tmp_path / "x.db")})
    assert settings.database_path == tmp_path / "x.db"


def test_provider_requires_provider_model_and_key():
    assert load_settings({"LLM_PROVIDER": "gemini", "LLM_MODEL": "m"}).provider_configured is False
    full = load_settings({"LLM_PROVIDER": "gemini", "LLM_MODEL": "m", "LLM_API_KEY": "k"})
    assert full.provider_configured is True


def test_llm_offline_ignores_a_configured_key_and_blank_keys_count_as_none():
    keyed = {"LLM_PROVIDER": "gemini", "LLM_MODEL": "m", "LLM_API_KEY": "k"}
    for flag in ("1", "true", "YES"):
        settings = load_settings({**keyed, "LLM_OFFLINE": flag})
        assert settings.provider_configured is False and settings.llm_api_key is None
    assert load_settings({**keyed, "LLM_OFFLINE": "0"}).provider_configured is True
    assert load_settings({**keyed, "LLM_API_KEY": "  "}).provider_configured is False


def test_empty_values_are_treated_as_unset():
    settings = load_settings({"LLM_PROVIDER": "", "LLM_MODEL": "", "LLM_API_KEY": ""})
    assert settings.llm_provider is None
    assert settings.provider_configured is False
    assert isinstance(settings.database_path, Path)
