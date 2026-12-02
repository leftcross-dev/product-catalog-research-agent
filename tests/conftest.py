import asyncio
import os

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from pydantic import Field

from services.llm import load_env

load_env()  # so `pytest -m llm` picks up the key from .env


def pytest_collection_modifyitems(config, items):
    if os.environ.get("OPENROUTER_API_KEY", "").strip():
        return
    skip = pytest.mark.skip(reason="OPENROUTER_API_KEY not set")
    for item in items:
        if "llm" in item.keywords:
            item.add_marker(skip)


def tool_call(tool, args, call_id="call-1"):
    """A ToolCall dict, so @tool functions receive an InjectedToolCallId and return a Command."""
    return {"type": "tool_call", "name": tool.name, "args": args, "id": call_id}


def run(coro):
    return asyncio.run(coro)


class ScriptedModel(GenericFakeChatModel):
    """Fake chat model for create_agent: replays scripted AIMessages, records what it was sent."""

    seen: list = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(list(messages))
        return super()._generate(messages, *args, **kwargs)
