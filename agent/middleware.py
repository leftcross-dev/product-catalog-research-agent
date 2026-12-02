"""Middleware wrapping every model call.

Before the call: append a short, current summary of the agent's state
(selected product, shortlist) to the system prompt. The model then sees the
real shortlist rather than reconstructing it from old tool messages, which
drift as the conversation grows.

Around the call: log how long the model took and which tools it asked for.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Awaitable, Callable

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse

from .state import AgentState

logger = logging.getLogger("agent.model")


def state_summary(state: dict[str, Any]) -> str:
    sel = state.get("selected_product")
    items = state.get("shortlist") or []
    lines = ["", "## Current state (authoritative, refreshed every turn)"]
    lines.append(f'Selected product: {sel["id"]} {sel["name"]}' if sel else "Selected product: none")
    if items:
        lines.append("Shortlist: " + "; ".join(f'{i["quantity"]} x {i["name"]} ({i["id"]})' for i in items))
    else:
        lines.append("Shortlist: empty")
    return "\n".join(lines)


class StateAwareModelMiddleware(AgentMiddleware[AgentState]):
    state_schema = AgentState

    def _prepare(self, request: ModelRequest) -> ModelRequest:
        return request.override(system_prompt=(request.system_prompt or "") + state_summary(request.state))

    def _log(self, started: float, response: ModelResponse) -> None:
        calls = []
        for msg in getattr(response, "result", []) or []:
            calls += [c["name"] for c in getattr(msg, "tool_calls", []) or []]
        logger.info("model call %.2fs, tool calls: %s", time.perf_counter() - started, calls or "none")

    def wrap_model_call(
        self, request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]
    ) -> ModelResponse:
        started = time.perf_counter()
        response = handler(self._prepare(request))
        self._log(started, response)
        return response

    async def awrap_model_call(
        self, request: ModelRequest, handler: Callable[[ModelRequest], Awaitable[ModelResponse]]
    ) -> ModelResponse:
        started = time.perf_counter()
        response = await handler(self._prepare(request))
        self._log(started, response)
        return response
