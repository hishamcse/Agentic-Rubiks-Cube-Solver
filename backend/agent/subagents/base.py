"""
Each file in this package describes exactly one subagent: its metadata
(label, blurb, honest summary) plus which tool it calls to actually
solve. This is the modularization the project outgrew its old shape
for -- previously all of this metadata lived inline in agent/graph.py,
which made the file harder to navigate as the number of subagents grew.

Adding a new subagent now means: write its solver under backend/solvers/,
add one tool entry in tools.py, add one new file here describing it, and
register it in subagents/__init__.py's SUBAGENTS list. graph.py builds
its nodes and routing table generically from that registry -- it never
needs to be edited to add a subagent.
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class Subagent:
    key: str            # graph node name / routing choice, e.g. "kociemba"
    tool: str            # tool name in tools.py this subagent calls to solve
    label: str           # display name, e.g. "Kociemba two-phase agent"
    blurb: str           # one-line description for UI lists
    summary: str         # full honest paragraph for the UI's info panel
    self_contained: bool  # False if this subagent hands part of the work
                          # off to another subagent to finish
