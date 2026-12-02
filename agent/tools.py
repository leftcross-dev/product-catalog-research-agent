"""The agent's four tools.

Every tool result is a JSON string of at most MAX_CHARS characters. Tools that
change state return a LangGraph ``Command`` carrying the ToolMessage plus the
state update.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Optional

from langchain.tools import InjectedState, InjectedToolCallId, tool
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from catalog import CatalogService, ProductNotFound

from .search import HybridSearcher, norm_category

MAX_CHARS = 2000

svc = CatalogService()
searcher = HybridSearcher(svc)
_CATEGORIES = sorted({c for c in svc.list_categories() if c != "Electricals"})


# -- formatting -------------------------------------------------------------

def _clip(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 15].rstrip() + " …[truncated]"


def _echo(value: Any, n: int = 60) -> str:
    """Quote user-supplied input for a message, clipped so it can't push the JSON past MAX_CHARS."""
    return repr(_clip(str(value), n))


def _price(p: dict) -> str:
    if p.get("price") is None:
        return "price on request"
    return f'{p["price"]:.2f} {p["currency"]} per {p["uom"]}'


def _stock(p: dict) -> str:
    return "stock unknown" if p.get("stock") is None else str(p["stock"])


def _summary(p: dict, desc_chars: int = 140) -> dict:
    out = {
        "id": p["id"],
        "code": p["code"].strip(),
        "name": p["name"],
        "category": "Electrical" if p["category"] == "Electricals" else p["category"],
        "price": _price(p),
        "stock": _stock(p),
        "description": _clip(p["description"], desc_chars),
    }
    if "discontinued" in p["description"].lower():
        out["warning"] = "discontinued line"
    return out


def _dump(payload: dict) -> str:
    """JSON within MAX_CHARS: shorten descriptions, then drop them, if needed."""
    text = json.dumps(payload, ensure_ascii=False)
    for limit in (80, 0):
        if len(text) <= MAX_CHARS:
            break
        for item in payload.get("results", []):
            if limit:
                item["description"] = _clip(item["description"], limit)
            else:
                item.pop("description", None)
        text = json.dumps(payload, ensure_ascii=False)
    return text[:MAX_CHARS]


def _reply(tool_call_id: str, payload: dict, update: Optional[dict] = None) -> Command:
    msg = ToolMessage(_dump(payload), tool_call_id=tool_call_id)
    return Command(update={"messages": [msg], **(update or {})})


# -- tools ------------------------------------------------------------------

@tool
async def search_products(
    query: str,
    tool_call_id: Annotated[str, InjectedToolCallId],
    category: Optional[str] = None,
) -> Command:
    """Find products by name, code or description. Optionally restrict to a category.

    Returns status "selected" (one confident match, now the selected product),
    "needs_clarification" (up to 5 options: show them to the user and let them
    pick) or "no_results".
    """
    if category and norm_category(category) not in {norm_category(c) for c in _CATEGORIES}:
        return _reply(tool_call_id, {
            "status": "no_results",
            "message": f"Unknown category {_echo(category)}.",
            "valid_categories": _CATEGORIES,
        })

    result = await searcher.asearch(query, category)
    ids = [h.product["id"] for h in result.hits]

    if result.status == "selected":
        p = result.hits[0].product
        return _reply(tool_call_id, {
            "status": "selected",
            "confidence": round(result.hits[0].score, 2),
            "results": [_summary(p)],
        }, {"selected_product": p, "seen_ids": ids})

    if result.status == "needs_clarification":
        return _reply(tool_call_id, {
            "status": "needs_clarification",
            "message": "Several products match. Show these options to the user and ask which one they mean.",
            "results": [dict(_summary(h.product), score=round(h.score, 2)) for h in result.hits],
        }, {"seen_ids": ids})

    return _reply(tool_call_id, {
        "status": "no_results",
        "message": f"Nothing in the catalogue matches {_echo(query)} closely enough.",
        "suggestion": "Try another wording, a product code, or one of these categories.",
        "valid_categories": _CATEGORIES,
    })


@tool
def get_product_details(
    product_id: str,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """Full detail for one product id: price, stock, unit and description."""
    pid = str(product_id).strip()
    try:
        p = svc.get_product(pid)
    except ProductNotFound:
        return _reply(tool_call_id, {
            "status": "error",
            "message": f"No product with id {_echo(pid)}. Use search_products to find the right id.",
        })
    detail = _summary(p, desc_chars=MAX_CHARS)
    detail["unit"] = p["uom"]
    # Fit the description into whatever room the other fields leave.
    room = MAX_CHARS - len(json.dumps({"status": "ok", "product": {**detail, "description": ""}},
                                      ensure_ascii=False)) - 5
    detail["description"] = _clip(p["description"], max(room, 40))
    return _reply(tool_call_id, {"status": "ok", "product": detail},
                  {"selected_product": p, "seen_ids": [p["id"]]})


@tool
def add_to_shortlist(
    product_id: str,
    quantity: int,
    state: Annotated[dict, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """Add a quantity of a product to the shortlist. Adding the same product again adds to its quantity.

    product_id must be an id returned by search_products or get_product_details in this conversation.
    """
    pid = str(product_id).strip()
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        return _reply(tool_call_id, {
            "status": "error",
            "message": f"Quantity must be a whole number of at least 1, got {_echo(quantity)}.",
        })
    if pid not in (state.get("seen_ids") or []):
        return _reply(tool_call_id, {
            "status": "error",
            "message": f"{_echo(pid)} has not come from a search or detail lookup in this conversation. "
                       "Search for the product first and use the id it returns.",
        })
    try:
        p = svc.get_product(pid)
    except ProductNotFound:
        return _reply(tool_call_id, {"status": "error", "message": f"No product with id {_echo(pid)}."})

    existing = next((i["quantity"] for i in state.get("shortlist") or [] if i["id"] == pid), 0)
    total_qty = existing + quantity
    payload: dict[str, Any] = {
        "status": "ok",
        "added": {"id": pid, "name": p["name"], "quantity": quantity},
        "quantity_now_on_shortlist": total_qty,
    }
    warnings = []
    if p.get("stock") is not None and total_qty > p["stock"]:
        warnings.append(f"only {p['stock']} in stock")
    if p.get("stock") is None:
        warnings.append("stock unknown")
    if p.get("price") is None:
        warnings.append("price on request, not included in the total")
    if "discontinued" in p["description"].lower():
        warnings.append("discontinued line")
    if warnings:
        payload["warnings"] = warnings

    line = {"id": pid, "quantity": quantity, "name": p["name"], "code": p["code"].strip(),
            "price": p["price"], "currency": p["currency"], "uom": p["uom"]}
    return _reply(tool_call_id, payload, {"shortlist": [line]})


@tool
def get_shortlist(state: Annotated[dict, InjectedState]) -> str:
    """Show the shortlist with quantities, line subtotals and the running total."""
    items = state.get("shortlist") or []
    if not items:
        return json.dumps({"status": "ok", "items": [], "message": "The shortlist is empty."})

    lines, total, unpriced = [], 0.0, []
    for i in items:
        if i.get("price") is None:
            subtotal = "price on request"
            unpriced.append(i["id"])
        else:
            value = i["price"] * i["quantity"]
            total += value
            subtotal = f'{value:.2f} {i["currency"]}'
        lines.append({"id": i["id"], "name": i["name"], "quantity": i["quantity"],
                      "unit": i["uom"], "subtotal": subtotal})

    currency = next((i["currency"] for i in items if i.get("currency")), "")
    payload: dict[str, Any] = {"status": "ok", "items": list(lines), "total": f"{total:.2f} {currency}"}
    if unpriced:
        payload["note"] = f"Total excludes {', '.join(unpriced)} (price on request)."

    text = json.dumps(payload, ensure_ascii=False)
    while len(text) > MAX_CHARS and len(payload["items"]) > 1:
        payload["items"].pop()
        payload["items_not_shown"] = len(lines) - len(payload["items"])
        text = json.dumps(payload, ensure_ascii=False)
    return text


TOOLS = [search_products, get_product_details, add_to_shortlist, get_shortlist]
