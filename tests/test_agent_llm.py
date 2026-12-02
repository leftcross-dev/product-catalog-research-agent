"""Integration tests against the real model (pytest -m llm). Skipped without OPENROUTER_API_KEY."""

import asyncio
import json
import re
import uuid

import pytest
from langchain_core.messages import AIMessage, ToolMessage

pytestmark = pytest.mark.llm


@pytest.fixture
def chat():
    from agent.agent import build_agent

    agent = build_agent()
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}

    # One event loop for the whole conversation: the model's async HTTP client is bound to it.
    loop = asyncio.new_event_loop()

    def say(text):
        return loop.run_until_complete(
            agent.ainvoke({"messages": [{"role": "user", "content": text}]}, config))

    yield say
    loop.close()


def calls(state, since=0):
    return [c for m in state["messages"][since:] if isinstance(m, AIMessage) for c in m.tool_calls]


def test_ambiguous_query_relays_tool_options_without_extra_questions(chat):
    state = chat("I need a hex bolt")
    tool_msgs = [json.loads(m.content) for m in state["messages"] if isinstance(m, ToolMessage)]
    clar = [t for t in tool_msgs if t.get("status") == "needs_clarification"]
    assert clar, f"no clarification from the tool: {tool_msgs}"
    options = clar[-1]["results"]

    reply = state["messages"][-1].content
    named = [o for o in options if o["code"] in reply or o["name"] in reply]
    assert len(named) >= 2, reply                       # the tool's own choices are shown
    assert "add_to_shortlist" not in [c["name"] for c in calls(state)]
    assert not state.get("selected_product")
    # Exactly one question (which option?) -- no extra questions on top of the choices.
    assert reply.count("?") <= 1, reply


def test_multi_turn_shortlist_merges_quantities(chat):
    chat("Find FST-HB-M12X50")
    s = chat("Add 5 of it to my shortlist")
    assert [(i["id"], i["quantity"]) for i in s.get("shortlist", [])] == [("P-0001", 5)], s.get("shortlist")
    s = chat("Add 3 more of the same bolt")
    assert [(i["id"], i["quantity"]) for i in s["shortlist"]] == [("P-0001", 8)]
    n = len(s["messages"])
    s = chat("Show me my shortlist")
    assert "get_shortlist" in [c["name"] for c in calls(s, n)]
    assert re.search(r"\b8\b", s["messages"][-1].content), s["messages"][-1].content
