# Product Catalog Research Agent

An agent that searches the catalog with hybrid scoring, asks the user to choose
when a search is ambiguous, and keeps a shortlist with quantities across turns.
The write-up is in [WRITE-UP.md](WRITE-UP.md).

The catalog data and `CatalogService` come from the
[Product Catalog starter kit](https://github.com/aseriousco/product-catalog-kit).
`data/products.json`, `catalog/service.py` and `eval/queries.json` are unchanged from
the kit. Everything this agent found wrong in them is in the write-up, section 2.

## Setup

Python 3.10+. Run every command from the repo root.

```
python -m venv .venv
.venv\Scripts\activate          # Windows;  source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
cp .env.example .env              # then put your OpenRouter key in .env
```

The agent reaches its model through [OpenRouter](https://openrouter.ai). `.env` holds
`OPENROUTER_API_KEY`, `OPENROUTER_MODEL` and `OPENROUTER_BASE_URL`. The model can be any
OpenRouter model id that supports tool calling. The default, used when
`OPENROUTER_MODEL` is empty, is `nvidia/nemotron-3-ultra-550b-a55b:free`. `.env` is git-ignored.
The model is built in one place, `services/llm.py` (`get_chat_model()`); without a key
it stops with a one-line error.

Search, ranking, the eval and the offline tests never touch OpenRouter.

## Run

```
python main.py                  # chat with the agent
python main.py --verbose        # also log model latency and tool calls

pytest                          # offline tests (LLM tests deselected)
pytest -m llm                   # integration tests against the real model; skipped without a key

python -m eval.run_eval                                   # baseline + before/after, no key needed
python -m eval.run_eval --change exact_code_bonus=0:1.0   # any ONE SearchConfig field, BEFORE:AFTER
python -m eval.run_eval --sensitivity                     # also sweep the semantic/keyword weight

python -m demo.run_demos        # writes demo/transcripts/*.md with the real model
```

The eval writes `eval/results/before.json` and `eval/results/after.json`. The agent graph
must be driven with `ainvoke` (`search_products` is async-only, and runs the catalog call
in a worker thread so it doesn't block the event loop).

## Layout

```
agent/state.py       AgentState, the add_shortlist_items reducer, seen-id tracking
agent/tools.py       search_products (async), get_product_details, add_to_shortlist, get_shortlist
agent/search.py      hybrid scoring: TF-IDF char n-grams + keyword, bonuses, confidence rule
agent/middleware.py  wraps every model call: injects current state, logs latency
agent/agent.py       create_agent + system prompt
services/llm.py      get_chat_model(): OpenRouter config from .env
main.py              terminal chat
tests/               pytest suite (CatalogService verification, reducer, tools, graph, llm)
eval/run_eval.py     baseline vs hybrid before/after one tuning change
demo/run_demos.py    records demo/transcripts/*.md
probes/              the first ad-hoc checks against the catalog service

From the starter kit (unchanged):
data/products.json   63 products
catalog/service.py   CatalogService, the catalog backend the agent calls
eval/queries.json    20 query -> expected product pairs
```
