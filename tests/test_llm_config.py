"""services.llm: model construction, offline (no network call is made)."""

import pytest

import services.llm as llm


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(llm, "load_dotenv", lambda **kw: None)  # ignore the developer's .env
    for k in ["OPENROUTER_API_KEY", "OPENROUTER_MODEL", "OPENROUTER_BASE_URL"]:
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


def test_missing_key_fails_fast_with_clear_message(env):
    with pytest.raises(llm.MissingAPIKeyError, match="OPENROUTER_API_KEY is not set"):
        llm.get_chat_model()


def test_blank_key_counts_as_missing(env):
    env.setenv("OPENROUTER_API_KEY", "   ")
    with pytest.raises(llm.MissingAPIKeyError):
        llm.get_chat_model()


def test_defaults(env):
    env.setenv("OPENROUTER_API_KEY", "sk-test")
    m = llm.get_chat_model()
    assert m.model_name == llm.DEFAULT_MODEL == "nvidia/nemotron-3-ultra-550b-a55b:free"
    assert m.openai_api_base == "https://openrouter.ai/api/v1"
    assert m.temperature == 0


def test_env_overrides(env):
    env.setenv("OPENROUTER_API_KEY", "sk-test")
    env.setenv("OPENROUTER_MODEL", "anthropic/claude-x")
    env.setenv("OPENROUTER_BASE_URL", "http://localhost:9/v1")
    m = llm.get_chat_model()
    assert m.model_name == "anthropic/claude-x"
    assert m.openai_api_base == "http://localhost:9/v1"


def test_search_and_eval_do_not_import_the_llm_module():
    import subprocess
    import sys
    code = ("import sys, agent.search, eval.run_eval; "
            "print('services.llm' in sys.modules, 'langchain_openai' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.split() == ["False", "False"]
