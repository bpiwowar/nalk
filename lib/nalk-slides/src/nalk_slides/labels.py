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

import re
from dataclasses import dataclass
from pathlib import Path

from nalk_typst.calls import find_calls, find_nodes

from .outline import slug

HEADING_RE = re.compile(r"^(=+)[ \t]+(\S.*?)[ \t]*$")
LABEL_RE = re.compile(r"<[A-Za-z0-9_.:-]+>$")


def module_id(text: str, path: Path) -> str:
    for c in find_calls(text, ["module-meta"]):
        if (a := c.named("id")) and a.string:
            return a.string
    return path.stem


def plain_title(title: str) -> str:
    """The text of a heading's markup, roughly (for its slug)."""
    t = re.sub(r"#[A-Za-z][\w.-]*(?:\([^()]*\))?\[([^\]]*)\]", r"\1", title)
    t = re.sub(r"\$([^$]*)\$", r"\1", t)
    t = re.sub(r"#[A-Za-z][\w.-]*(?:\([^()]*\))?", "", t)
    return re.sub(r"[*_`\\]", "", t)


@dataclass
class Change:
    line: int  # 1-based
    old: str
    new: str


def add_labels(
    text: str, mid: str, levels: tuple[int, ...] = (3,)
) -> tuple[str, list[Change]]:
    """`text` with a label on each heading of `levels` that has none."""
    lines = text.split("\n")
    taken = set(re.findall(r"<([A-Za-z0-9_.:-]+)>", text))
    changes = []
    # the headings at the start of a line (Typst's parser: not in raw
    # blocks, comments or strings)
    starts = [0] + [i + 1 for i, c in enumerate(text) if c == "\n"]
    heading_lines = {
        n.line - 1
        for n in find_nodes(text)
        if n.kind == "heading" and n.start == starts[n.line - 1]
    }
    for i, line in enumerate(lines):
        if i not in heading_lines:
            continue
        m = HEADING_RE.match(line)
        if not m or len(m.group(1)) not in levels or LABEL_RE.search(m.group(2)):
            continue
        name = slug(plain_title(m.group(2))) or "slide"
        label, k = f"{mid}:{name}", 2
        while label in taken:
            label, k = f"{mid}:{name}-{k}", k + 1
        taken.add(label)
        lines[i] = f"{line.rstrip()} <{label}>"
        changes.append(Change(i + 1, line, lines[i]))
    return "\n".join(lines), changes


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
