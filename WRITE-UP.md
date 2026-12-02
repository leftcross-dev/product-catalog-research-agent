# Write-up

Demo transcripts with the real model (`nvidia/nemotron-3-ultra-550b-a55b:free` via OpenRouter) are in [demo/transcripts/](demo/transcripts/). There are three: [01_clarification.md](demo/transcripts/01_clarification.md) (an ambiguous search, the user picks, then product details), [02_shortlist_across_turns.md](demo/transcripts/02_shortlist_across_turns.md) (quantities merging on the shortlist across turns) and [03_errors.md](demo/transcripts/03_errors.md) (an unknown product id and an invalid quantity). `python -m demo.run_demos` regenerates them.

## 1. How the scoring formula works

Code: [agent/search.py](agent/search.py). Every weight and threshold is in the `SearchConfig` dataclass.

**Two strategies.**
- Semantic: TF-IDF over character 3–5-grams of name, code, description and category, scored by cosine similarity. The service's keyword search fails on partial words, plurals and spelling variants (section 2), and character n-grams still give a score there. They need no download and run in milliseconds on 63 rows.
- Keyword: the service's `search` supplies candidates, plus products my stemmed matcher finds that the service misses (`bolts`, `glands`). Each candidate scores the share of query words it contains, with name and code hits weighted 0.6 and description hits 0.4.

**The score.**
```
score = 0.5·semantic + 0.5·keyword
      + 1.0   if the query equals the product's code (or name) after normalisation
      + 0.1   if the product is in the top 3 of both strategies
      − 0.3   if the row has no real specification ("No specification recorded")
```
- The exact-match bonus is deliberately large: a code is the most specific thing a user can type. Normalising both sides handles the dirty codes (finding 7).
- The agreement bonus is small. It only breaks near-ties in favour of products both strategies like.
- The penalty stops the TORQMAX brand-listing row from winning (finding 5).

**Query expansion.** A small alias table maps trade terms the catalogue doesn't use: `elcb` to RCCB, `dynabolt` to anchor bolt, `hard hat` to safety helmet, `wd40` to WD-40, and a few more. The user's words and the expansion are scored separately and the better score counts. An expansion can rescue a query but never dilutes one that already matches.

**The decision rule.**
- Auto-select when the top score is at least 0.55 and beats the runner-up by at least 0.12.
- `needs_clarification` with the top 5 when the top score is at least 0.25 but the first rule fails.
- No results below 0.25. `laptop`, `zzzz-no-match`, `no`, `xqzv` and `office chair` all return nothing.

**The trade-off I accepted.** The gap rule asks whenever two products are close, and the catalogue is full of near-twins: P-0001/P-0002 (the same bolt, standard and HD), P-0032/P-0033 (LED panel 18 W and 36 W), P-0017/P-0018 (same name, nylon and brass). I preferred an extra question to silently picking the wrong twin. The cost is that 4 of the 20 eval queries ask even though the top result is right. One is `brass cable gland pg16`, where the user already said "brass" and the gap is 0.11. Lowering the threshold to 0.10 would auto-select it, and in my spot checks that change caused no wrong picks. I left it at 0.12 because I had already fitted the alias table to this eval, and I didn't want to fit the thresholds to it as well. A held-out set (section 5) should decide this.

**When auto-select will be wrong.** I checked these two cases against the running code:
- `steel toe boots size 9` auto-selects Safety Boots Size 7 (score 0.65). Size 9 isn't stocked, and no other boot is close enough to force a question, so the agent confidently returns the wrong size. A size or rating the user asks for that isn't stocked will fail this way whenever there is only one neighbour.
- `cable jacket` auto-selects the High Visibility Vest, because the alias table always expands `jacket` to `vest`.

## 2. What I verified about `CatalogService`

I didn't write `CatalogService`, so I checked its behaviour with printed calls against the real service in [probes/probe.py](probes/probe.py) and [probes/probe2.py](probes/probe2.py), rather than trusting the README. The checks that matter are now tests in [tests/test_catalog_service.py](tests/test_catalog_service.py).

**Confirmed.** `search(query, *, category=None, limit=10, offset=0)` and `search_async` share a signature and return `list[dict]`. There are 63 products, all with the same nine fields, all priced in MYR. `""` and `"   "` return `[]`. Search is case-insensitive. It matches whole words only, with no stemming: `bolt` finds 5 products, but `bol`, `bolts` and `blot` find none, which is why I added the TF-IDF strategy. `get_product` raises `ProductNotFound` for an unknown id or a non-string id.

**`search_async` is not really async.** Its body is `await asyncio.sleep(0)` followed by the blocking sync `search`. A test confirms that two concurrent calls run one after the other. So the async tool, `search_products`, doesn't await it. It runs the service call and the TF-IDF ranking in a worker thread with `asyncio.to_thread`, and a test checks that two concurrent tool calls overlap and run off the event-loop thread.

| # | Finding | How I found it | What I do about it |
|---|---|---|---|
| 1 | `search` returns no relevance score, so I can't threshold on it. | Inspecting results. | My own scoring (section 1). |
| 2 | Nonsense queries return results. `zzzz-no-match` returns P-0042 and P-0061, because search splits on punctuation and matches any token, including `no`. | Searching each piece separately: `zzzz`, `match` and `xqzv` return nothing, `no` returns both rows. | An empty list can't mean "nothing relevant", so a confidence threshold decides that. |
| 3 | An exact code returns many products. `FST-HB-M12X50` returns 9, every `FST` fastener, though the exact match ranks first. | Product-code query. | Check for an exact code match first and give it a bonus. |
| 4 | `Electrical` and `Electricals` are duplicate categories. One row, P-0061, is over 2,000 characters when serialised. | `list_categories()`, and the serialised length of every row. | Treat the two categories as one. Fit tool output to 2,000 characters (see below). |
| 5 | A junk row shadows a real product. P-0042 is named `TORQMAX` ("brand listing… No specification recorded"). P-0043, the real torque wrench, has the code `TORQMAX`. Search returns the junk row first, but the eval expects P-0043. | Comparing both rows with `get_product`. | An exact code beats a name, and the low-information penalty keeps P-0042 from being auto-selected. |
| 6 | Nulls and off-pattern ids. P-0008 has `stock: null`, and P-0053 has `price: null` (and is an eval answer). `0090012` and `0090013` don't match `P-NNNN`. | Scanning `all_products()`. | Show "price on request" or "stock unknown". Never assume the `P-` prefix. |
| 7 | Dirty codes. P-0011 has a trailing space. P-0024 uses en dashes, so a typed `MCB-63A-C` matches P-0023. P-0030 and P-0031 differ only in case. P-0055 has its code and name swapped. P-0017 and P-0018 share a name. | Listing every product. | Normalise both sides (NFKC, dashes to `-`, strip, uppercase) and also match against the name. Ask when two rows tie. |
| 8 | `search(category=...)` ignores the category. `bolt` in `Plumbing` returns bolts. The source filters a local `rows` list, then searches the whole catalogue. | Probing, then reading `catalog/service.py`. | Apply the category filter myself after scoring. |

**What gets dropped to fit 2,000 characters.** Every tool result keeps id, code, name, category, price and stock in full, because those are what the buyer decides on and what `add_to_shortlist` needs. Only the description shrinks. Search results clip it to 140 characters, then 80, then drop it if the results still don't fit. `get_product_details` gives the description whatever room the other fields leave. `get_shortlist` drops the last lines and reports how many it left out, but always shows the total.

**Not verified.** Whether `limit` and `offset` paginate stably. I only use top results. The source shows the optional `"legacy"` page mode repeats the last page when you page past the end, but nothing uses that mode.

## 3. Eval numbers

Run with `python -m eval.run_eval`. The table shows top-1 accuracy on the 20 queries in `eval/queries.json`. "Ranking" counts the right product ranked first. "With decision rule" counts it only when the agent doesn't answer "no results".

| Ranker | Ranking | With decision rule | Failing (ranking) |
|---|---|---|---|
| `CatalogService.search` (baseline) | 10/20 | n/a | armoured cable 6mm, TORQMAX, wd40, elcb, hard hat with vents, rust loosener can, disposable hand protection, fluorescent worker jacket, spike arrestor for switchboard, dynabolt |
| Hybrid, before (alias table off) | 15/20 | 13/20 | elcb, rust loosener can, disposable hand protection, fluorescent worker jacket, dynabolt (and wd40, spike arrestor for switchboard fall below the no-results threshold) |
| Hybrid, after (alias table on) | 20/20 | 20/20 | none |

**The tuning change** was switching on the alias table. The queries it fixed use words that appear nowhere in the catalogue: a legacy name (ELCB), a brand (Dynabolt), or everyday words ("rust loosener", "hand protection", "fluorescent jacket"). Neither strategy can match a word that isn't there.

**Reading the 20/20 honestly.** I wrote the alias table after seeing those failures, so 20/20 is partly fitted to this eval. 15/20 is the fairer estimate for unseen wording. The aliases are real trade synonyms (ELCB is the older name for an RCCB, and Dynabolt is a sleeve-anchor brand), but only a held-out set would show whether they generalise.

**Also from the eval.** With aliases on, 16 queries auto-select the right product and 4 ask a question with the right product among the options. None auto-selects a wrong product, and all 5 negatives return no results. Changing the semantic/keyword split from 0.3/0.7 to 0.7/0.3 still scores 20/20, so the exact-match bonus, the penalty and the aliases do the real work. Outside the eval, `something for cutting wood` returns no results instead of the circular saw.

## 4. What stops the agent adding a `product_id` it invented

`add_to_shortlist` only accepts an id in the state's `seen_ids`, the ids that `search_products` or `get_product_details` actually returned in this conversation. It then re-checks the id with `get_product`, and it rejects quantities that aren't whole numbers of 1 or more. I tested this on the tools directly and through the full graph with a scripted model. `P-0001` (real but never shown) and `P-0099` (invented) were both rejected, and so were quantities of 0 and −2.

**The holes I know of.**
- `get_product_details` launders ids. It accepts any id that exists and adds it to `seen_ids`, so a model that guesses a real id can look it up and then add it. The guard stops ids that don't exist, not lucky guesses.
- Every clarification option counts as seen, so the model could add option 2 when the user picked option 1. Nothing checks the user's actual choice.
- Beyond that, the only defence is the system prompt's instruction, which isn't enforced.

A stricter version would record the id the user confirmed after a clarification and allow only that one.

## 5. One thing I would improve with more time

A held-out eval. The 20/20 is partly fitted, and the gap threshold (section 1) is waiting on the same evidence. Before touching the scoring again, I would write 20–30 new queries the way buyers actually type them, typos included, and measure on those. The obvious follow-ups would wait for its results: synonyms drawn from supplier catalogues instead of eval failures, and real embeddings for paraphrases like "something for cutting wood".
