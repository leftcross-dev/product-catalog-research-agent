# Write-up

## 2. What I verified about `CatalogService`

`CatalogService` is a third-party API I did not write, so before building on it I checked what it actually does with two short probe scripts ([probe.py](probe.py) and [probe2.py](probe2.py)). Each check was a printed call against the real service, not a reading of the README.

### What I confirmed

- **Signatures.** `search(query, *, category=None, limit=10, offset=0)` and `search_async` have the same signature. Both return `list[dict]`. `get_product(product_id)` returns a `dict`.
- **Data shape.** 63 products. Every row has the same nine fields: `id`, `code`, `name`, `category`, `description`, `price`, `currency`, `uom` and `stock`. Every row's currency is MYR.
- **Empty queries.** `""` and `"   "` return `[]`, so they are safe.
- **Case.** Search is case-insensitive (`bolt` and `BOLT` return identical results).
- **Whole-word matching, no stemming.** `bolt` returns 5 products, but `bol`, `olt`, the plural `bolts` and the typo `blot` all return nothing. Search matches exact whole words only. So a partial word, a plural or a typo finds nothing, and my semantic half (TF-IDF or embeddings) has to cover those queries.
- **Errors.** `get_product` raises `ProductNotFound` for an unknown id and for a wrongly typed id (`123`), rather than returning `None`.
- **`search_async`.** I read its source with `inspect.getsource`. It is a real coroutine (`inspect.iscoroutinefunction` is `True`), but its body is `await asyncio.sleep(0)` followed by a call to the sync `search` with the same arguments. So it returns the same results as `search`, yields to the event loop once, and then does the same blocking work, with no I/O wait. I use it for the async tool because it is the documented async entry point.

### What was wrong or surprising, and how I found it

| # | Finding | How I found it | What I do about it |
|---|---|---|---|
| 1 | **`search` returns no relevance score.** The README says it ranks "with simple keyword overlap", and an exact code match did come first, but the list carries no score I can threshold on. | Signature and result inspection (probe 1), and the product-code query (probe 2). | I build my own scoring on top of the results. |
| 2 | **Nonsense queries return results.** `zzzz-no-match` returned 2 products, including a junk row (P-0042, TORQMAX, whose description says "No specification recorded"). | Probe 1 searched `zzzz-no-match`. Probe 2 searched the pieces: `zzzz`, `match` and `xqzv` return nothing, but `no` and `zzzz-no` return P-0042 and P-0061, which both contain the word "no". | Search splits the query on punctuation (hyphens, commas and slashes all behave the same) and matches on **any** token, so a short common word like "no" causes a false hit. An empty list can't mean "nothing relevant", so a confidence threshold has to make that decision. |
| 3 | **Searching an exact product code returns many products.** `FST-HB-M12X50` returned 9 products, not 1. The exact match (P-0001) came first. The other 8 are every fastener whose code starts with `FST`, including nuts, washers and screws, because the code is split into tokens like the query. | Probe 2, product-code query and a listing of what it returned. | I check for an exact `code` match first, before using search, and give exact matches a scoring bonus. |
| 4 | **Duplicate categories.** `Electrical` (sockets, LED panels, busbar) and `Electricals` (fan, doorbell, timer, enclosure) both hold electrical goods. | `list_categories()` in probe 1, then listing the products in each in probe 2. | I treat them as one category when filtering. |
| 5 | **One oversized product.** P-0061 is over 2,000 characters when serialised. | Probe 1 checked every product's serialised length. | Tool output is truncated to fit the 2,000-character limit. |
| 6 | **A junk row shadows a real product.** P-0042 is named `TORQMAX` and is a "brand listing carried over from the legacy catalogue. No specification recorded." The real product, P-0043 (Torque Wrench 1/2 inch), has the *code* `TORQMAX` and the same price and stock. Searching `TORQMAX` returns the junk row first, but the eval expects P-0043. | Seen in the results from finding 2, then comparing the two rows with `get_product`. | An exact `code` match beats a name match, and rows like P-0042 score low, so they shouldn't be auto-selected. |
| 7 | **Nulls and an off-pattern id.** P-0008 has `stock: null` (its description says "Discontinued line"). P-0053 has `price: null` ("Price under review with supplier"), and it is the expected answer for one eval query. Two rows have ids that don't match the `P-NNNN` pattern: `0090012` (Copper Busbar 100A, `price: null`) and `0090013` (Weatherproof Enclosure IP65). Both are "legacy catalogue rows". | Scanning `all_products()` for null `price` or `stock`, and for ids that don't match `P-NNNN`. | Tools show "price on request" or "stock unknown" instead of failing, and never assume an id starts with `P-`. |

### Not verified

- Whether `limit` and `offset` paginate stably. My agent only uses the top results, so I don't rely on `offset`.