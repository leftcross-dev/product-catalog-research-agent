"""Agent state and its reducers."""

from __future__ import annotations

from typing import Annotated, Any, Dict, List, Optional

from typing_extensions import NotRequired

from langchain.agents import AgentState as BaseAgentState

# Put this first in an update to clear the shortlist before merging the rest:
#   [REPLACE]               -> empty shortlist
#   [REPLACE, item, item]   -> shortlist is exactly these items
REPLACE: Dict[str, Any] = {"__replace__": True}


def add_shortlist_items(
    existing: Optional[List[Dict]], new: Optional[List[Dict]]
) -> List[Dict]:
    """Merge shortlist updates.

    Items are dicts with at least ``id`` and ``quantity``. An item whose id is
    already present has its quantity added to the existing line (and its other
    fields refreshed); a new id is appended. Order of first appearance is kept.
    A leading ``REPLACE`` marker discards the existing list first.
    """
    if new is None:
        return list(existing or [])
    if new and new[0] == REPLACE:
        base: List[Dict] = []
        new = new[1:]
    else:
        base = [dict(item) for item in (existing or [])]

    index = {item["id"]: item for item in base}
    for item in new:
        if item == REPLACE:
            continue
        line = index.get(item["id"])
        if line is None:
            line = dict(item)
            base.append(line)
            index[item["id"]] = line
        else:
            qty = line["quantity"] + item["quantity"]
            line.update(item)
            line["quantity"] = qty
    return base


def add_seen_ids(existing: Optional[List[str]], new: Optional[List[str]]) -> List[str]:
    """Union of product ids that a tool has shown the agent, in first-seen order."""
    out = list(existing or [])
    for pid in new or []:
        if pid not in out:
            out.append(pid)
    return out


class AgentState(BaseAgentState):
    """``messages`` comes from the base class (with ``add_messages``)."""

    selected_product: NotRequired[Optional[Dict[str, Any]]]
    shortlist: NotRequired[Annotated[Optional[List[Dict]], add_shortlist_items]]
    # Ids that search/detail tools actually returned. add_to_shortlist only
    # accepts these, so the model cannot shortlist an id it made up.
    seen_ids: NotRequired[Annotated[List[str], add_seen_ids]]
