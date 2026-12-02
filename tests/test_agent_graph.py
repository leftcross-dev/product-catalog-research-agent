"""Async tool, middleware, and the full create_agent graph driven by a scripted (offline) model."""

import asyncio
import inspect
import json
import logging
import threading
import time
import uuid

import pytest
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

import agent.tools as tools_mod
from agent.agent import build_agent
from agent.middleware import StateAwareModelMiddleware
from tests.conftest import ScriptedModel, run


def tc(name, args, call_id):
    return {"name": name, "args": args, "id": call_id, "type": "tool_call"}


def run_script(*steps, thread=None):
    """Run one user turn where the model replays `steps`. Returns (final state, model)."""
    model = ScriptedModel(messages=iter([*steps, AIMessage("done")]))
    agent = build_agent(model=model)
    config = {"configurable": {"thread_id": thread or str(uuid.uuid4())}}
    state = run(agent.ainvoke({"messages": [{"role": "user", "content": "hi"}]}, config))
    return state, model


def tool_results(state):
    return [m for m in state["messages"] if isinstance(m, ToolMessage)]


# -- async ---------------------------------------------------------------------

def test_search_products_is_natively_async():
    # A @tool built from an `async def` has only a coroutine; a wrapped sync function would have .func.
    assert search_products_coroutine() is not None
    assert tools_mod.search_products.func is None
    assert inspect.iscoroutinefunction(search_products_coroutine())


def search_products_coroutine():
    return tools_mod.search_products.coroutine


def test_search_products_does_not_block_the_event_loop(monkeypatch):
    """search_async blocks the loop (see test_catalog_service), so the tool runs the
    catalog call in a worker thread: two concurrent searches must overlap."""
    real_sync = tools_mod.svc.search
    loop_threads, call_threads = set(), set()

    def slow_sync(*a, **kw):
        call_threads.add(threading.get_ident())
        time.sleep(0.2)
        return real_sync(*a, **kw)

    monkeypatch.setattr(tools_mod.svc, "search", slow_sync)

    async def both():
        loop_threads.add(threading.get_ident())
        t = time.perf_counter()
        await asyncio.gather(*(
            tools_mod.search_products.ainvoke(
                {"type": "tool_call", "name": "search_products", "args": {"query": q}, "id": q})
            for q in ("hex bolt", "pvc cable")))
        return time.perf_counter() - t

    elapsed = asyncio.run(both())
    assert elapsed < 0.35  # one after the other would be >= 0.4s
    assert len(call_threads) == 2 and not (call_threads & loop_threads)


# -- middleware ----------------------------------------------------------------

def test_middleware_wraps_every_model_call_and_injects_current_state(caplog):
    caplog.set_level(logging.INFO, logger="agent.model")
    state, model = run_script(
        AIMessage("", tool_calls=[tc("search_products", {"query": "FST-HB-M12X50"}, "a")]),
        AIMessage("", tool_calls=[tc("add_to_shortlist", {"product_id": "P-0001", "quantity": 2}, "b")]),
    )
    systems = [next(m.content for m in msgs if isinstance(m, SystemMessage)) for msgs in model.seen]
    assert len(systems) == 3  # three model calls, each wrapped
    assert all("## Current state" in s for s in systems)
    assert "Selected product: none" in systems[0] and "Shortlist: empty" in systems[0]
    assert "Selected product: P-0001" in systems[1]
    assert "2 x Hex Bolt M12 x 50mm (P-0001)" in systems[2]
    logged = [r.getMessage() for r in caplog.records if r.name == "agent.model"]
    assert len(logged) == 3 and "search_products" in logged[0]


def test_middleware_awrap_is_used_on_async_path(monkeypatch):
    hits = []
    orig = StateAwareModelMiddleware.awrap_model_call

    async def spy(self, request, handler):
        hits.append(1)
        return await orig(self, request, handler)

    monkeypatch.setattr(StateAwareModelMiddleware, "awrap_model_call", spy)
    run_script()
    assert hits == [1]


# -- full graph: state and errors ---------------------------------------------

def test_graph_merges_quantities_through_reducer():
    state, _ = run_script(
        AIMessage("", tool_calls=[tc("search_products", {"query": "FST-HB-M12X50"}, "a")]),
        AIMessage("", tool_calls=[tc("add_to_shortlist", {"product_id": "P-0001", "quantity": 2}, "b")]),
        AIMessage("", tool_calls=[tc("add_to_shortlist", {"product_id": "P-0001", "quantity": 3}, "c")]),
        AIMessage("", tool_calls=[tc("get_shortlist", {}, "d")]),
    )
    assert [(i["id"], i["quantity"]) for i in state["shortlist"]] == [("P-0001", 5)]
    last = json.loads(tool_results(state)[-1].content)
    assert last["items"][0]["quantity"] == 5


def test_graph_state_persists_across_turns():
    # Two user turns on one agent (one checkpointer), same thread id.
    thread = str(uuid.uuid4())
    model = ScriptedModel(messages=iter([
        AIMessage("", tool_calls=[tc("search_products", {"query": "FST-HB-M12X50"}, "a")]),
        AIMessage("", tool_calls=[tc("add_to_shortlist", {"product_id": "P-0001", "quantity": 2}, "b")]),
        AIMessage("ok"),
        AIMessage("", tool_calls=[tc("add_to_shortlist", {"product_id": "P-0001", "quantity": 4}, "c")]),
        AIMessage("ok"),
    ]))
    agent = build_agent(model=model)
    cfg = {"configurable": {"thread_id": thread}}
    run(agent.ainvoke({"messages": [{"role": "user", "content": "add 2"}]}, cfg))
    state = run(agent.ainvoke({"messages": [{"role": "user", "content": "4 more"}]}, cfg))
    assert [(i["id"], i["quantity"]) for i in state["shortlist"]] == [("P-0001", 6)]


@pytest.mark.parametrize("qty", ["abc", 2.5, 0, -1])
def test_graph_rejects_bad_quantity_cleanly(qty):
    state, _ = run_script(
        AIMessage("", tool_calls=[tc("search_products", {"query": "FST-HB-M12X50"}, "a")]),
        AIMessage("", tool_calls=[tc("add_to_shortlist", {"product_id": "P-0001", "quantity": qty}, "b")]),
    )
    msg = tool_results(state)[-1]
    assert msg.status == "error" or json.loads(msg.content)["status"] == "error"
    assert not state.get("shortlist")


def test_graph_rejects_hallucinated_id():
    state, _ = run_script(
        AIMessage("", tool_calls=[tc("add_to_shortlist", {"product_id": "P-0042", "quantity": 1}, "a")]),
    )
    assert json.loads(tool_results(state)[-1].content)["status"] == "error"
    assert not state.get("shortlist")


def test_graph_sync_invoke_is_not_supported():
    # search_products is async-only; callers must use ainvoke (main.py does).
    agent = build_agent(model=ScriptedModel(messages=iter([
        AIMessage("", tool_calls=[tc("search_products", {"query": "bolt"}, "a")]), AIMessage("x")])))
    with pytest.raises(NotImplementedError):
        agent.invoke({"messages": [{"role": "user", "content": "hi"}]},
                     {"configurable": {"thread_id": "s"}})
