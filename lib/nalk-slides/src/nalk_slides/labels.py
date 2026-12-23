"""Slide labels: a stable address for a slide, `=== Title <module:name>`.

The label of a slide's heading is its address in the web deck
(`<deck>/#/<label>`, next to the one made from its title) and what other
tools point to (nalk-quiz's `sources: [{slides: module:name}]`): unlike the
title's address, it does not change when the title does.

A label is the module's id (`#module-meta(id: ...)`, else the file's name),
a colon and a name, by default the title's slug. `nalk label` adds one to the
headings that have none; a label once written is the author's: it is never
changed, even when the title is.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from nalk_typst.calls import find_calls, find_labels, find_nodes

from .outline import slug


def module_id(text: str, path: Path) -> str:
    for c in find_calls(text, ["module-meta"]):
        if (a := c.named("id")) and a.string:
            return a.string
    return path.stem


@dataclass
class Change:
    line: int  # 1-based
    old: str
    new: str


def add_labels(
    text: str, mid: str, levels: tuple[int, ...] = (3,)
) -> tuple[str, list[Change]]:
    """`text` with a label on each heading of `levels` that has none."""
    taken = set(find_labels(text))
    changes: list[Change] = []
    out, done = [], 0
    for n in find_nodes(text):
        # the headings at the start of a line that open a slide: a `===` alone
        # continues the previous one
        if n.kind != "heading" or n.level not in levels or n.label or not n.text:
            continue
        start = text.rfind("\n", 0, n.start) + 1
        if start != n.start:
            continue
        name = slug(n.plain) or "slide"
        label, k = f"{mid}:{name}", 2
        while label in taken:
            label, k = f"{mid}:{name}-{k}", k + 1
        taken.add(label)
        heading = text[n.start : n.end].rstrip()
        out += [text[done : n.start], new := f"{heading} <{label}>"]
        done = n.start + len(heading)
        changes.append(Change(n.line, heading, new))
    return "".join(out) + text[done:], changes


def label_files(
    files: list[Path], levels: tuple[int, ...] = (3,), write: bool = True
) -> dict[Path, list[Change]]:
    out = {}
    for f in files:
        text = f.read_text(encoding="utf-8")
        new, changes = add_labels(text, module_id(text, f), levels)
        if changes:
            out[f] = changes
            if write:
                f.write_text(new, encoding="utf-8")
    return out
