"""The one place that builds the chat model (OpenRouter via the OpenAI-compatible API).

Search, ranking and the eval never import this module, so they run offline
without a key. Only the agent, the demos and the ``-m llm`` tests need it.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

DEFAULT_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"


class MissingAPIKeyError(RuntimeError):
    """OPENROUTER_API_KEY is not set. Entry points catch this and print one line."""


def load_env() -> None:
    # override=False: a variable already exported in the shell wins over .env.
    load_dotenv(override=False)


def get_chat_model(**overrides) -> ChatOpenAI:
    """Build the chat model from the environment (.env is read first).

    Raises MissingAPIKeyError with a readable message if the key is missing.
    """
    load_env()
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise MissingAPIKeyError(
            "OPENROUTER_API_KEY is not set. Copy .env.example to .env and put your "
            "OpenRouter key in it (https://openrouter.ai/keys)."
        )
    kwargs = dict(
        model=os.environ.get("OPENROUTER_MODEL", "").strip() or DEFAULT_MODEL,
        api_key=key,
        base_url=os.environ.get("OPENROUTER_BASE_URL", "").strip() or DEFAULT_BASE_URL,
        temperature=0,  # repeatable demos and tests
    )
    kwargs.update(overrides)
    return ChatOpenAI(**kwargs)
