"""The add_shortlist_items reducer (and add_seen_ids)."""

from agent.state import REPLACE, add_seen_ids, add_shortlist_items


def item(pid, qty, **extra):
    return {"id": pid, "quantity": qty, "name": f"name-{pid}", **extra}


def test_appends_new_items_in_order():
    out = add_shortlist_items([item("A", 1)], [item("B", 2), item("C", 3)])
    assert [(i["id"], i["quantity"]) for i in out] == [("A", 1), ("B", 2), ("C", 3)]


def test_sums_quantity_for_existing_product():
    out = add_shortlist_items([item("A", 2), item("B", 1)], [item("A", 5)])
    assert [(i["id"], i["quantity"]) for i in out] == [("A", 7), ("B", 1)]


def test_sums_duplicates_inside_one_update():
    out = add_shortlist_items([], [item("A", 1), item("A", 4)])
    assert [(i["id"], i["quantity"]) for i in out] == [("A", 5)]


def test_refreshes_other_fields_but_keeps_summed_quantity():
    out = add_shortlist_items([item("A", 2, price=1.0)], [item("A", 3, price=1.5)])
    assert out == [item("A", 5, price=1.5)]


def test_does_not_mutate_inputs():
    existing, new = [item("A", 2)], [item("A", 3)]
    add_shortlist_items(existing, new)
    assert existing == [item("A", 2)] and new == [item("A", 3)]


def test_replace_alone_clears():
    assert add_shortlist_items([item("A", 2)], [REPLACE]) == []


def test_replace_then_items_resets_to_exactly_those():
    out = add_shortlist_items([item("A", 2), item("B", 1)], [REPLACE, item("B", 4)])
    assert [(i["id"], i["quantity"]) for i in out] == [("B", 4)]


def test_replace_not_in_first_position_is_ignored():
    out = add_shortlist_items([item("A", 2)], [item("B", 1), REPLACE])
    assert [i["id"] for i in out] == ["A", "B"]


def test_none_update_keeps_existing():
    assert add_shortlist_items([item("A", 2)], None) == [item("A", 2)]


def test_empty_update_keeps_existing():
    assert add_shortlist_items([item("A", 2)], []) == [item("A", 2)]


def test_none_existing_is_treated_as_empty():
    assert add_shortlist_items(None, [item("A", 1)]) == [item("A", 1)]
    assert add_shortlist_items(None, None) == []


def test_seen_ids_union_keeps_first_seen_order():
    assert add_seen_ids(["A", "B"], ["B", "C", "A"]) == ["A", "B", "C"]
    assert add_seen_ids(None, None) == []
