"""Run three demo chats with the real model and save each as a markdown file.

Run:      python -m demo.run_demos
Needs:    OPENROUTER_API_KEY in .env
Output:   demo/transcripts/
            01_clarification.md           vague search -> pick an option -> details
            02_shortlist_across_turns.md  add items over several turns -> view totals
            03_errors.md                  unknown product and invalid quantity

Each file shows the user's messages, the tool calls, a short tool result,
the agent's replies, and the final shortlist.
"""

from __future__ import annotations

import asyncio
import json
import sys
import uuid
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from services.llm import MissingAPIKeyError, get_chat_model

OUT = Path(__file__).parent / "transcripts"

DEMOS = [
    ("01_clarification", "Ambiguous search, clarification, user picks, product details", [
        "I need a hex bolt",
        "The heavy duty galvanised one, please.",
    ]),
    ("02_shortlist_across_turns", "State across turns: quantities merge on the shortlist", [
        "Find FST-HB-M12X50 and add 10 to my shortlist.",
        "Also add 2 of CBL-PVC-25.",
        "Add 5 more of those hex bolts.",
        "What's on my shortlist now?",
    ]),
    ("03_errors", "Errors handled gracefully: unknown product id, invalid quantity", [
        "Add 3 of product P-0999 to my shortlist.",
        "Find TORQMAX and add 0 of it.",
        "OK, add -2 then.",
    ]),
]


def _short(text: str, n: int = 600) -> str:
    try:
        text = json.dumps(json.loads(text), ensure_ascii=False, indent=1)
    except (ValueError, TypeError):
        pass
    return text if len(text) <= n else text[:n] + "\n…"


def render(title: str, model_name: str, messages, shortlist) -> str:
    out = [f"# {title}", "", f"Model: `{model_name}` (via OpenRouter, temperature 0)", ""]
    for m in messages:
        if isinstance(m, HumanMessage):
            out += ["---", "", f"**User:** {m.content}", ""]
        elif isinstance(m, AIMessage):
            for c in m.tool_calls:
                out += [f"> tool call `{c['name']}({json.dumps(c['args'], ensure_ascii=False)})`", ""]
            if m.content:
                out += [f"**Agent:** {m.content}", ""]
        elif isinstance(m, ToolMessage):
            status = "" if getattr(m, "status", "success") == "success" else f" [{m.status}]"
            out += [f"<details><summary>tool result `{m.name}`{status}</summary>", "",
                    "```json", _short(m.content), "```", "</details>", ""]
    out += ["---", "", "**Shortlist in agent state at the end:**", ""]
    if shortlist:
        out += [f"- {i['quantity']} x {i['name']} ({i['id']})" for i in shortlist]
    else:
        out += ["- (empty)"]
    return "\n".join(out) + "\n"


async def run_demo(agent, turns):
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    state = {}
    for text in turns:
        state = await agent.ainvoke({"messages": [{"role": "user", "content": text}]}, config)
    return state


async def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        model = get_chat_model()
    except MissingAPIKeyError as e:
        print(f"error: {e}")
        return 2
    from agent.agent import build_agent

    OUT.mkdir(parents=True, exist_ok=True)
    for slug, title, turns in DEMOS:
        state = await run_demo(build_agent(model=model), turns)
        path = OUT / f"{slug}.md"
        path.write_text(render(title, model.model_name, state["messages"], state.get("shortlist")),
                        encoding="utf-8")
        calls = [c["name"] for m in state["messages"] if isinstance(m, AIMessage) for c in m.tool_calls]
        print(f"wrote {path}  tool calls: {calls}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
