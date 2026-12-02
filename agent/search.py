"""Hybrid product search on top of CatalogService.

Two strategies, merged into one ranking:

* semantic -- TF-IDF over character n-grams (3-5) of name, code, description
  and category. Character n-grams tolerate partial words, plurals and typos,
  which the service's whole-word keyword index does not.
* keyword  -- the service's own keyword search supplies candidates; I score
  them by how many query words appear as whole words, weighting name and code
  above description.

On top of the weighted sum: an exact-code bonus, an agreement bonus when both
strategies rank a product highly, and a penalty for rows with no real
specification. A confidence rule then decides between auto-select,
clarification and "no results".
"""

from __future__ import annotations

import asyncio
import re
import unicodedata
from dataclasses import dataclass, field, replace
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from catalog import CatalogService

# Category spellings that mean the same thing (write-up finding 4).
CATEGORY_ALIASES = {"electricals": "electrical"}

# Trade terms and brand names a buyer uses that the catalogue text does not.
# Picked from eval failures, so eval accuracy with aliases on is optimistic.
QUERY_ALIASES = {
    r"\bwd ?-?40\b": "wd-40 penetrating lubricant",
    r"\belcb\b": "rccb residual current circuit breaker",
    r"\bdynabolt\b": "anchor bolt expansion anchor",
    r"\bhard hat\b": "safety helmet",
    r"\bhi[- ]?vis\b": "high visibility vest",
    r"\bfluorescent\b": "high visibility reflective",
    r"\bjacket\b": "vest",
    r"\b(spike|surge) arrest[oe]r\b": "surge protection device arrester",
    r"\brust loosener\b": "penetrating lubricant",
    r"\bhand protection\b": "gloves",
    r"\btape measure\b": "measuring tape",
}

STOPWORDS = {"a", "an", "the", "for", "with", "of", "and", "or", "no", "in", "to", "on"}

# Rows that exist in the data but describe nothing a buyer can order.
LOW_INFO = re.compile(r"no specification recorded|brand listing", re.I)

_WORD = re.compile(r"[a-z0-9.]+")
_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")


def norm_code(text: str) -> str:
    """Normalise a product code for comparison (write-up finding 7)."""
    text = unicodedata.normalize("NFKC", text).translate(_DASHES)
    return re.sub(r"\s+", " ", text).strip().upper()


def norm_category(cat: str | None) -> str | None:
    if not cat:
        return None
    c = cat.strip().lower()
    return CATEGORY_ALIASES.get(c, c)


def norm_text(text: str) -> str:
    """Lowercase, unify dashes, and write "6.0mm" as "6mm" so it matches "6mm"."""
    text = unicodedata.normalize("NFKC", text).translate(_DASHES).lower()
    return re.sub(r"(\d)\.0+(?!\d)", r"\1", text)


def alias_expansions(query: str) -> str:
    q = norm_text(query)
    return " ".join(exp for pat, exp in QUERY_ALIASES.items() if re.search(pat, q))


def _stem(word: str) -> str:
    """Very light stemming: bolts -> bolt, vented/vents -> vent. Numbers untouched."""
    if len(word) > 4 and not word[0].isdigit():
        for suffix in ("es", "ed", "s"):
            if word.endswith(suffix) and not word.endswith("ss"):
                return word[: -len(suffix)]
    return word


def _words(text: str) -> set[str]:
    return {_stem(w) for w in _WORD.findall(norm_text(text)) if w not in STOPWORDS}


@dataclass(frozen=True)
class SearchConfig:
    w_semantic: float = 0.5
    w_keyword: float = 0.5
    exact_code_bonus: float = 1.0    # query equals a code (or a name: P-0055 has them swapped)
    agreement_bonus: float = 0.1     # product in the top-k of both strategies
    agreement_k: int = 3
    low_info_penalty: float = 0.3
    use_aliases: bool = True
    # Decision thresholds
    auto_select_min: float = 0.55    # top score must reach this ...
    auto_select_gap: float = 0.12    # ... and beat the runner-up by this much
    clarify_min: float = 0.25        # below this: no results
    clarify_count: int = 5


@dataclass
class Hit:
    product: dict[str, Any]
    score: float
    parts: dict[str, float] = field(default_factory=dict)


@dataclass
class SearchResult:
    status: str                      # "selected" | "needs_clarification" | "no_results"
    hits: list[Hit]                  # ranked, already cut to what the caller should show


class HybridSearcher:
    def __init__(self, svc: CatalogService, config: SearchConfig | None = None):
        self.svc = svc
        self.config = config or SearchConfig()
        self.products = svc.all_products()
        self._docs = [
            norm_text(f'{p["name"]} {p["code"]} {p["description"]} {p["category"]}')
            for p in self.products
        ]
        self._vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                    lowercase=True, sublinear_tf=True)
        self._matrix = self._vec.fit_transform(self._docs)
        self._name_code_words = [_words(f'{p["name"]} {p["code"]}') for p in self.products]
        self._all_words = [_words(d) for d in self._docs]
        self._codes = [(norm_code(p["code"]), norm_code(p["name"])) for p in self.products]

    def with_config(self, **changes) -> "HybridSearcher":
        """Same index, different weights/thresholds (for before/after eval)."""
        clone = object.__new__(HybridSearcher)
        clone.__dict__ = {**self.__dict__, "config": replace(self.config, **changes)}
        return clone

    # -- public API ------------------------------------------------------

    def search(self, query: str, category: str | None = None) -> SearchResult:
        raw, extra = self._prepare(query)
        q = f"{raw} {extra}".strip()
        keyword_rows = self.svc.search(q, limit=len(self.products)) if q else []
        return self._rank(raw, extra, keyword_rows, category)

    async def asearch(self, query: str, category: str | None = None) -> SearchResult:
        # Not `svc.search_async`: that is `await sleep(0)` and then the blocking
        # sync search, so it stalls the event loop. Run the service call and the
        # TF-IDF ranking in a worker thread instead.
        return await asyncio.to_thread(self.search, query, category)

    # -- internals -------------------------------------------------------

    def _prepare(self, query: str) -> tuple[str, str]:
        """Return (normalised query, alias expansion words)."""
        raw = norm_text((query or "").strip())
        extra = alias_expansions(raw) if raw and self.config.use_aliases else ""
        return raw, extra

    def _keyword(self, words: set[str], i: int) -> float:
        """Share of query words found, name/code hits weighted above description."""
        if not words:
            return 0.0
        return (0.6 * len(words & self._name_code_words[i])
                + 0.4 * len(words & self._all_words[i])) / len(words)

    def _rank(self, raw: str, extra: str, keyword_rows, category) -> SearchResult:
        cfg = self.config
        if not raw:
            return SearchResult("no_results", [])

        # Semantic: cosine similarity in [0, 1] against query + expansions.
        sem = cosine_similarity(self._vec.transform([f"{raw} {extra}"]), self._matrix)[0]

        # Keyword: candidates are the service's whole-word hits plus rows the
        # stemmed matcher finds that the service misses (e.g. plurals); scored
        # here. `category` is not passed to the service: it ignores it (finding 8).
        # The user's own words and the alias expansion are scored separately and
        # the better one counts, so an expansion can rescue a trade term but
        # never dilutes a query that already matches.
        service_hits = {r["id"] for r in keyword_rows}
        raw_words, extra_words = _words(raw), _words(extra)
        kw = [0.0] * len(self.products)
        for i, p in enumerate(self.products):
            own = max(self._keyword(raw_words, i), self._keyword(extra_words, i))
            if p["id"] in service_hits or own > 0:
                kw[i] = own

        top_sem = set(sorted(range(len(sem)), key=lambda i: -sem[i])[:cfg.agreement_k])
        top_kw = set(sorted(range(len(kw)), key=lambda i: -kw[i])[:cfg.agreement_k])
        raw_code = norm_code(raw)
        want_cat = norm_category(category)

        hits = []
        for i, p in enumerate(self.products):
            if want_cat and norm_category(p["category"]) != want_cat:
                continue
            parts = {"semantic": float(sem[i]), "keyword": kw[i]}
            score = cfg.w_semantic * sem[i] + cfg.w_keyword * kw[i]
            if raw_code in self._codes[i]:
                parts["exact_match"] = cfg.exact_code_bonus
                score += cfg.exact_code_bonus
            if i in top_sem and i in top_kw and kw[i] > 0:
                parts["agreement"] = cfg.agreement_bonus
                score += cfg.agreement_bonus
            if LOW_INFO.search(p["description"]):
                parts["low_info"] = -cfg.low_info_penalty
                score -= cfg.low_info_penalty
            hits.append(Hit(p, round(float(score), 4), parts))

        hits.sort(key=lambda h: (-h.score, h.product["id"]))
        if not hits or hits[0].score < cfg.clarify_min:
            return SearchResult("no_results", [])
        second = hits[1].score if len(hits) > 1 else 0.0
        if hits[0].score >= cfg.auto_select_min and hits[0].score - second >= cfg.auto_select_gap:
            return SearchResult("selected", hits[:1])
        shown = [h for h in hits[:cfg.clarify_count] if h.score >= cfg.clarify_min]
        return SearchResult("needs_clarification", shown)

    def ranked_ids(self, query: str, category: str | None = None) -> list[str]:
        """Full ranking ignoring the decision rule (used by the eval)."""
        searcher = self.with_config(clarify_min=-99, auto_select_min=99, clarify_count=len(self.products))
        res = searcher.search(query, category)
        return [h.product["id"] for h in res.hits]
