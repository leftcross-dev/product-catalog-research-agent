"""The four tools, invoked directly with a ToolCall (no model)."""

import json

import pytest
from langgraph.types import Command

from agent.tools import (MAX_CHARS, add_to_shortlist, get_product_details, get_shortlist,
                         search_products, svc)
from tests.conftest import run, tool_call


def payload(cmd: Command) -> dict:
    assert isinstance(cmd, Command)
    [msg] = cmd.update["messages"]
    assert len(msg.content) <= MAX_CHARS
    return json.loads(msg.content)


def search(query, **kw):
    return run(search_products.ainvoke(tool_call(search_products, {"query": query, **kw})))


def add(pid, qty, state):
    return add_to_shortlist.invoke(tool_call(add_to_shortlist,
                                             {"product_id": pid, "quantity": qty, "state": state}))


# -- search_products -----------------------------------------------------------

def test_high_confidence_selects_one_and_updates_state():
    cmd = search("FST-HB-M12X50")
    p = payload(cmd)
    assert p["status"] == "selected"
    assert [r["id"] for r in p["results"]] == ["P-0001"]
    assert cmd.update["selected_product"]["id"] == "P-0001"
    assert cmd.update["seen_ids"] == ["P-0001"]


def test_ambiguous_returns_up_to_five_for_clarification_without_selecting():
    cmd = search("hex bolt")
    p = payload(cmd)
    assert p["status"] == "needs_clarification"
    assert 2 <= len(p["results"]) <= 5
    assert {"P-0001", "P-0002"} <= {r["id"] for r in p["results"]}
    assert "selected_product" not in cmd.update
    assert cmd.update["seen_ids"] == [r["id"] for r in p["results"]]


@pytest.mark.parametrize("q", ["xqzv", "laptop", "zzzz-no-match", ""])
def test_no_results_is_friendly_and_suggests_alternatives(q):
    cmd = search(q)
    p = payload(cmd)
    assert p["status"] == "no_results"
    assert "suggestion" in p and p["valid_categories"]
    assert "seen_ids" not in cmd.update and "selected_product" not in cmd.update


def test_unknown_category_lists_valid_ones():
    p = payload(search("bolt", category="Spaceships"))
    assert p["status"] == "no_results" and "Fasteners" in p["valid_categories"]


def test_category_filter_is_applied_and_aliases_electricals():
    p = payload(search("cable", category="Fasteners"))
    assert all(r["category"] == "Fasteners" for r in p.get("results", []))
    p = payload(search("timer", category="Electricals"))
    assert p["status"] != "no_results"


# -- get_product_details -------------------------------------------------------

def test_details_not_found_is_an_error_payload_not_an_exception():
    cmd = get_product_details.invoke(tool_call(get_product_details, {"product_id": "P-9999"}))
    p = payload(cmd)
    assert p["status"] == "error" and "search_products" in p["message"]
    assert "seen_ids" not in cmd.update


def test_details_found_marks_id_seen_and_selected():
    cmd = get_product_details.invoke(tool_call(get_product_details, {"product_id": "P-0053"}))
    p = payload(cmd)
    assert p["product"]["price"] == "price on request"
    assert cmd.update["seen_ids"] == ["P-0053"] and cmd.update["selected_product"]["id"] == "P-0053"


# -- add_to_shortlist ----------------------------------------------------------

def test_add_unseen_but_real_id_is_rejected():
    # P-0001 exists but no tool showed it in this conversation: a guessed id.
    p = payload(add("P-0001", 1, {"seen_ids": []}))
    assert p["status"] == "error"


def test_add_invented_id_is_rejected():
    p = payload(add("P-0999", 1, {"seen_ids": ["P-0001"]}))
    assert p["status"] == "error"


def test_add_invented_id_even_if_somehow_marked_seen_is_rejected():
    cmd = add("P-0999", 1, {"seen_ids": ["P-0999"]})
    assert payload(cmd)["status"] == "error" and "shortlist" not in cmd.update


@pytest.mark.parametrize("qty", [0, -2])
def test_add_invalid_quantity_rejected_by_tool(qty):
    cmd = add("P-0001", qty, {"seen_ids": ["P-0001"]})
    assert payload(cmd)["status"] == "error" and "shortlist" not in cmd.update


def test_finding_bool_quantity_is_coerced_to_1_before_the_guard():
    # pydantic's lax int parsing turns True into 1, so the tool's isinstance(bool) check never fires.
    cmd = add("P-0001", True, {"seen_ids": ["P-0001"]})
    assert payload(cmd)["status"] == "ok" and cmd.update["shortlist"][0]["quantity"] == 1


@pytest.mark.parametrize("qty", ["abc", 2.5, None])
def test_add_non_int_quantity_rejected_by_schema(qty):
    # Rejected before the function body runs; the agent's ToolNode turns this
    # into an error ToolMessage (see test_agent_graph.py).
    with pytest.raises(Exception, match="quantity"):
        add("P-0001", qty, {"seen_ids": ["P-0001"]})


def test_add_valid_emits_one_line_for_the_reducer():
    cmd = add("P-0001", 3, {"seen_ids": ["P-0001"], "shortlist": [{"id": "P-0001", "quantity": 2}]})
    p = payload(cmd)
    assert p["status"] == "ok" and p["quantity_now_on_shortlist"] == 5
    [line] = cmd.update["shortlist"]
    assert line["id"] == "P-0001" and line["quantity"] == 3  # the reducer does the summing


def test_add_warns_on_null_price_and_stock():
    p = payload(add("P-0053", 1, {"seen_ids": ["P-0053"]}))
    assert any("price on request" in w for w in p["warnings"])
    p = payload(add("P-0008", 1, {"seen_ids": ["P-0008"]}))
    assert "stock unknown" in p["warnings"]


# -- get_shortlist -------------------------------------------------------------

def test_get_shortlist_reads_injected_state_not_catalog():
    # A price that is not in the catalog proves the value came from state.
    state = {"shortlist": [{"id": "P-0001", "name": "from state", "quantity": 4,
                            "price": 10.0, "currency": "MYR", "uom": "PCS"}]}
    p = json.loads(get_shortlist.invoke(tool_call(get_shortlist, {"state": state})).content)
    assert p["items"][0]["name"] == "from state" and p["total"] == "40.00 MYR"


def test_get_shortlist_empty():
    p = json.loads(get_shortlist.invoke(tool_call(get_shortlist, {"state": {}})).content)
    assert p["items"] == []


def test_get_shortlist_total_excludes_price_on_request():
    state = {"shortlist": [
        {"id": "P-0001", "name": "a", "quantity": 2, "price": 1.85, "currency": "MYR", "uom": "PCS"},
        {"id": "P-0053", "name": "b", "quantity": 1, "price": None, "currency": "MYR", "uom": "PRS"},
    ]}
    p = json.loads(get_shortlist.invoke(tool_call(get_shortlist, {"state": state})).content)
    assert p["total"] == "3.70 MYR" and "P-0053" in p["note"]


# -- the 2000-character limit --------------------------------------------------

def _longest_rows(n=5):
    return sorted(svc.all_products(), key=lambda r: -len(json.dumps(r, ensure_ascii=False)))[:n]


@pytest.mark.parametrize("row", _longest_rows(), ids=lambda r: r["id"])
def test_details_of_longest_rows_fit(row):
    p = payload(get_product_details.invoke(tool_call(get_product_details, {"product_id": row["id"]})))
    assert p["product"]["id"] == row["id"]


def test_every_product_detail_fits():
    for row in svc.all_products():
        payload(get_product_details.invoke(tool_call(get_product_details, {"product_id": row["id"]})))


def test_search_listing_longest_rows_fits():
    # P-0061 (Gate Valve 50mm) is the 3.8k-char row; "valve" lists it among several options.
    shown = set()
    for q in ["valve", "gate valve", "torqmax", "cable", "legacy"]:
        shown |= {r["id"] for r in payload(search(q)).get("results", [])}
    assert "P-0061" in shown


def _shortlist_of(rows, name=lambda r: r["name"]):
    return {"shortlist": [{"id": r["id"], "name": name(r), "quantity": 1, "price": r["price"],
                           "currency": r["currency"], "uom": r["uom"]} for r in rows]}


def test_full_catalog_shortlist_fits_and_reports_hidden_lines():
    text = get_shortlist.invoke(tool_call(get_shortlist, {"state": _shortlist_of(svc.all_products())})).content
    p = json.loads(text)
    assert len(text) <= MAX_CHARS
    assert p["items_not_shown"] == 63 - len(p["items"]) > 0


def test_oversized_shortlist_drops_lines_but_keeps_true_total():
    rows = svc.all_products()
    state = _shortlist_of(rows, name=lambda r: r["name"] + " " + "x" * 80)
    text = get_shortlist.invoke(tool_call(get_shortlist, {"state": state})).content
    p = json.loads(text)
    assert len(text) <= MAX_CHARS and p["items_not_shown"] > 0
    assert p["total"] == f'{sum(r["price"] for r in rows if r["price"] is not None):.2f} MYR'


@pytest.mark.parametrize("make", [
    lambda: search("x" * 3000),
    lambda: search("bolt", category="c" * 3000),
    lambda: add("P" * 3000, 1, {}),
    lambda: get_product_details.invoke(tool_call(get_product_details, {"product_id": "P" * 3000})),
], ids=["long-query", "long-category", "long-id-add", "long-id-details"])
def test_long_user_input_still_gives_valid_json_within_limit(make):
    payload(make())  # json.loads fails if the limit was enforced by slicing the JSON text
