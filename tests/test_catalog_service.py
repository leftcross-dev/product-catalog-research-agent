"""Does CatalogService do what its signatures and docstrings claim? (write-up Q2)

Each test pins the behaviour actually observed. Tests named ``test_finding_*``
assert a DISCREPANCY between the contract and the behaviour; if the vendor
fixes one, that test fails and tells us a workaround can go.
"""

import asyncio
import inspect
import json
import time

import pytest

from catalog import CatalogService, ProductNotFound


@pytest.fixture(scope="module")
def svc():
    return CatalogService()


def ids(rows):
    return [r["id"] for r in rows]


# -- return types -------------------------------------------------------------

def test_search_returns_list_of_full_rows(svc):
    rows = svc.search("bolt")
    assert isinstance(rows, list) and rows
    fields = {"id", "code", "name", "category", "description", "price", "currency", "uom", "stock"}
    assert all(isinstance(r, dict) and set(r) == fields for r in rows)


def test_finding_search_returns_no_score(svc):
    # Docstring: "Rank catalog rows". It ranks, but exposes nothing to threshold on.
    assert all("score" not in r for r in svc.search("hex bolt"))


def test_field_types_and_nulls(svc):
    rows = svc.all_products()
    assert len(rows) == 63
    assert {type(r["price"]) for r in rows} == {float, type(None)}
    assert {type(r["stock"]) for r in rows} == {int, type(None)}
    assert {r["currency"] for r in rows} == {"MYR"}
    assert [r["id"] for r in rows if r["price"] is None] == ["P-0053", "0090012"]
    assert [r["id"] for r in rows if r["stock"] is None] == ["P-0008"]


def test_finding_ids_do_not_all_follow_one_pattern(svc):
    odd = [r["id"] for r in svc.all_products() if not r["id"].startswith("P-")]
    assert odd == ["0090012", "0090013"]


def test_default_limit_is_10(svc):
    assert len(svc.search("cable")) == 10
    assert len(svc.search("cable", limit=100)) == 13


# -- get_product: missing ids and case ----------------------------------------

@pytest.mark.parametrize("bad", ["P-9999", "p-0001", " P-0001", "P-0001 ", "", None, 1])
def test_get_product_missing_or_unnormalised_id_raises(svc, bad):
    with pytest.raises(ProductNotFound):
        svc.get_product(bad)


def test_product_not_found_is_a_keyerror(svc):
    # Callers catching KeyError also catch it; callers expecting None get an exception.
    assert issubclass(ProductNotFound, KeyError)


# -- search: case, empty, tokenisation -----------------------------------------

def test_search_is_case_insensitive(svc):
    assert ids(svc.search("bolt")) == ids(svc.search("BOLT"))
    assert ids(svc.search("fst-hb-m12x50")) == ids(svc.search("FST-HB-M12X50"))


@pytest.mark.parametrize("q", ["", "   ", "\t\n", "---", "!!!"])
def test_empty_or_punctuation_query_returns_empty(svc, q):
    assert svc.search(q) == []


def test_finding_none_query_raises_attribute_error(svc):
    with pytest.raises(AttributeError):
        svc.search(None)


def test_finding_whole_word_only_no_partial_plural_or_typo(svc):
    assert len(svc.search("bolt")) == 5
    for q in ["bol", "olt", "bolts", "blot"]:
        assert svc.search(q) == [], q


def test_finding_any_token_matches_so_nonsense_returns_rows(svc):
    # "no" is a token of "zzzz-no-match"; rows saying "No specification" match it.
    assert ids(svc.search("zzzz-no-match")) == ["P-0042", "P-0061"]
    assert svc.search("zzzz") == []


def test_finding_exact_code_returns_many_rows(svc):
    rows = svc.search("FST-HB-M12X50", limit=100)
    assert rows[0]["id"] == "P-0001"
    assert len(rows) == 9  # every FST-* row shares the "fst" token


def test_finding_junk_row_outranks_real_product_on_its_code(svc):
    assert ids(svc.search("TORQMAX"))[:2] == ["P-0042", "P-0043"]


def test_search_never_returns_duplicate_ids(svc):
    for q in ["bolt", "cable", "no", "led panel", "FST-HB-M12X50", "gland"]:
        got = ids(svc.search(q, limit=100))
        assert len(got) == len(set(got)), q


# -- category ------------------------------------------------------------------

def test_finding_category_argument_is_ignored(svc):
    assert {r["category"] for r in svc.search("cable", category="Fasteners")} != {"Fasteners"}
    assert ids(svc.search("bolt", category="Plumbing")) == ids(svc.search("bolt"))
    assert ids(svc.search("cable", category="No Such Category")) == ids(svc.search("cable"))


def test_finding_duplicate_category_spellings(svc):
    cats = svc.list_categories()
    assert cats == sorted(cats) and len(cats) == len(set(cats)) == 10
    assert "Electrical" in cats and "Electricals" in cats


# -- data duplicates and dirty codes ------------------------------------------

def test_ids_are_unique(svc):
    rows = svc.all_products()
    assert len({r["id"] for r in rows}) == len(rows)


def test_finding_duplicate_codes_and_names(svc):
    by = {r["id"]: r for r in svc.all_products()}
    assert by["P-0030"]["code"].lower() == by["P-0031"]["code"].lower()
    assert by["P-0030"]["code"] != by["P-0031"]["code"]
    assert by["P-0017"]["name"] == by["P-0018"]["name"] == "Cable Gland PG16"


def test_finding_dirty_codes(svc):
    assert svc.get_product("P-0011")["code"] == "CBL-PVC-25 "            # trailing space
    assert "–" in svc.get_product("P-0024")["code"]                 # en dash
    assert svc.get_product("P-0055")["name"] == "WD-40/400ML"            # code/name swapped


# -- over-long rows ------------------------------------------------------------

def test_finding_one_row_exceeds_2000_chars(svc):
    long_rows = [r["id"] for r in svc.all_products()
                 if len(json.dumps(r, ensure_ascii=False)) > 2000]
    assert long_rows == ["P-0061"]


# -- shared mutable rows -------------------------------------------------------

def test_finding_returned_rows_are_live_references(svc):
    """Docstrings imply copies; they are the service's own dicts. Mutating one corrupts the catalog."""
    local = CatalogService()
    row = local.get_product("P-0001")
    assert row is local.search("hex bolt")[0] is local.all_products()[0]
    row["price"] = 999
    assert local.get_product("P-0001")["price"] == 999


def test_all_products_copies_the_list_only(svc):
    a = svc.all_products()
    a.clear()
    assert len(svc.all_products()) == 63


# -- paging --------------------------------------------------------------------

def test_strict_paging_slices(svc):
    full = ids(svc.search("bolt"))
    assert ids(svc.search("bolt", limit=2, offset=1)) == full[1:3]
    assert svc.search("bolt", limit=2, offset=100) == []
    assert svc.search("bolt", limit=0) == [] and svc.search("bolt", limit=-1) == []


def test_finding_negative_offset_returns_tail_slice(svc):
    full = ids(svc.search("bolt"))
    assert ids(svc.search("bolt", offset=-2)) == full[-2:]


def test_finding_legacy_paging_repeats_last_page_and_snaps_offset():
    legacy, strict = CatalogService(page_mode="legacy"), CatalogService()
    full = ids(strict.search("bolt"))
    assert ids(legacy.search("bolt", limit=2, offset=100)) == full[4:6]   # past end -> last page again
    assert ids(legacy.search("bolt", limit=2, offset=1)) == full[0:2]     # offset 1 snaps to page 0


def test_finding_unknown_page_mode_accepted_silently():
    assert CatalogService(page_mode="nonsense").search("bolt", limit=2, offset=1)


# -- async ---------------------------------------------------------------------

def test_search_async_is_a_coroutine_with_same_results(svc):
    assert inspect.iscoroutinefunction(svc.search_async)
    assert ids(asyncio.run(svc.search_async("bolt"))) == ids(svc.search("bolt"))


def test_finding_search_async_blocks_the_event_loop():
    """It is `await sleep(0)` then the sync search: two concurrent calls run one after the other."""
    local = CatalogService()
    original = local._index.lookup

    def slow(q):
        time.sleep(0.2)
        return original(q)

    local._index.lookup = slow

    async def both():
        t = time.perf_counter()
        await asyncio.gather(local.search_async("bolt"), local.search_async("cable"))
        return time.perf_counter() - t

    assert asyncio.run(both()) >= 0.39  # concurrent would be ~0.2s
