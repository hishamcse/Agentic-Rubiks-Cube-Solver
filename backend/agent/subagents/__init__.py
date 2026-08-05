"""
The single place a new subagent gets registered. graph.py imports
SUBAGENTS from here and builds one graph node + one routing edge per
entry automatically -- it never needs editing to add a new subagent.

To add a new one: write its solver under backend/solvers/, add a tool
entry in tools.py that calls it, add a new `<name>.py` file in this
package following the pattern of the existing ones, then add it to the
list below.
"""
from . import kociemba, layer_by_layer, cfop_lite, thistlethwaite, korf, genetic
from .base import Subagent

_ALL = [
    kociemba.INFO,
    layer_by_layer.INFO,
    cfop_lite.INFO,
    thistlethwaite.INFO,
    korf.INFO,
    genetic.INFO,
]

SUBAGENTS: dict[str, Subagent] = {s.key: s for s in _ALL}

COMPARE_INFO = {
    "label": "Compare all",
    "blurb": "agent picks the shortest",
    "summary": (
        "Runs every registered subagent above on the same scramble, reports move "
        "count and time for each, and the agent picks whichever produced the "
        "shortest solution."
    ),
}


def algorithm_catalog() -> list[dict]:
    """Public metadata for the UI's mode selector / info panel."""
    items = [
        {"value": s.key, "label": s.label, "blurb": s.blurb, "summary": s.summary,
         "self_contained": s.self_contained}
        for s in _ALL
    ]
    items.append({"value": "compare", **COMPARE_INFO, "self_contained": None})
    return items
