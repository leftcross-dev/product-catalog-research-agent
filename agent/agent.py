"""Builds the product catalog research agent."""

from __future__ import annotations

from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver

from .middleware import StateAwareModelMiddleware
from .state import AgentState
from .tools import TOOLS
from services.llm import get_chat_model

SYSTEM_PROMPT = """You help buyers find products in a hardware and electrical catalogue and build a shortlist.

Tools:
- search_products: use it for any product the user describes or names, including product codes.
- get_product_details: full detail for one id.
- add_to_shortlist: add a quantity of a product.
- get_shortlist: show the shortlist and total.

Rules:
1. Always search before adding. Only use product ids that a tool returned in this conversation. Never guess or construct an id.
2. When search_products returns "selected", tell the user which product it found (name, code, price) and continue.
3. When it returns "needs_clarification", list the options it gave you (number, name, code, price) and ask the user which one they mean. Do not add anything and do not ask other questions. When the user picks one, call get_product_details for that id, then continue with what they asked.
4. When it returns "no_results", say so plainly and suggest another wording or a category. Do not offer products the tool did not return.
5. Never invent prices, stock or specifications. If a price is "price on request", say so.
6. If a tool returns an error, explain it to the user in plain words and say what they can do next.
7. If the user asks to add a product and gives no quantity, ask for the quantity.
Keep replies short."""


def build_agent(model=None, checkpointer=None):
    return create_agent(
        model or get_chat_model(),
        tools=TOOLS,
        system_prompt=SYSTEM_PROMPT,
        middleware=[StateAwareModelMiddleware()],
        state_schema=AgentState,
        checkpointer=checkpointer or InMemorySaver(),
    )
