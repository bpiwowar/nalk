"""The calls to some functions in a Typst source, read by Typst's parser.

For the tools that read or rewrite the sources (`#reference`, `#timing`,
`annot`, `img`, the work markers; the outline's headings and includes): comments, nested brackets, escapes,
named arguments and calls over several lines are what Typst makes of them.
Offsets are character indexes into the source.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field

from ._native import find_calls as _find_calls
from ._native import find_labels as _find_labels
from ._native import find_nodes as _find_nodes


@dataclass
class Arg:
    start: int  # the argument (with its `name:`)
    end: int
    name: str | None  # a named argument's name
    kind: str  # Typst's syntax kind of the value: "string", "label", ...
    value: str | None  # a string (unescaped) or a label (without <>)
    value_start: int  # the value alone
    value_end: int
    # a string, a label, an integer or an array (list) of them, as Python
    # values; None when it is computed: known only once compiled
    literal: str | int | list | None = None

    def text(self, src: str) -> str:
        """The value as written."""
        return src[self.value_start : self.value_end]

    @property
    def string(self) -> str | None:
        """The value of a string argument, else None."""
        return self.value if self.kind == "string" else None


@dataclass
class Call:
    name: str
    start: int  # the callee (a `#` before it is not included)
    end: int  # after the `)` (or the trailing content block)
    open: int | None  # the `(`, None for `f[…]`
    close: int | None  # the `)`
    line: int  # 1-based, of `start`
    args: list[Arg] = field(default_factory=list)

    def named(self, name: str) -> Arg | None:
        return next((a for a in self.args if a.name == name), None)

    @property
    def positional(self) -> list[Arg]:
        return [a for a in self.args if a.name is None]

    def hash_start(self, src: str) -> int:
        """`start`, with the `#` before it (markup) if any."""
        return (
            self.start - 1
            if self.start > 0 and src[self.start - 1] == "#"
            else self.start
        )


def _line_of(src: str):
    lines = [i for i, c in enumerate(src) if c == "\n"]
    return lambda offset: bisect.bisect_left(lines, offset) + 1


def find_calls(src: str, names: list[str] | tuple[str, ...]) -> list[Call]:
    """The calls to the functions `names` (`f(…)`, `pkg.f(…)`), nested ones
    too, in source order."""
    line_of = _line_of(src)
    out = []
    for c in _find_calls(src, list(names)):
        args = [
            Arg(
                a["start"],
                a["end"],
                a["name"],
                a["kind"],
                a["value"],
                a.get("value_start", a["start"]),
                a.get("value_end", a["end"]),
                a.get("literal"),
            )
            for a in c["args"]
        ]
        line = line_of(c["start"])
        out.append(
            Call(c["name"], c["start"], c["end"], c["open"], c["close"], line, args)
        )
    return out


@dataclass
class Node:
    kind: str  # "heading", "include" or "call"
    start: int
    end: int
    line: int  # 1-based, of `start`
    level: int = 0  # a heading's
    text: str = ""  # a heading's body, as written (stripped)
    label: str | None = None  # a heading's (without <>)
    plain: str = ""  # a heading's text, without its markup
    path: str | None = None  # an include's (None: not a string)
    name: str | None = None  # a call's function


def find_nodes(src: str, names: list[str] | tuple[str, ...] = ()) -> list[Node]:
    """The headings, `#include`s and calls to the functions `names` of a
    source, in source order (not those in comments or raw blocks)."""
    line_of = _line_of(src)
    out = []
    for n in _find_nodes(src, list(names)):
        text = src[n["body_start"] : n["body_end"]].strip() if "body_start" in n else ""
        out.append(
            Node(
                n["kind"],
                n["start"],
                n["end"],
                line_of(n["start"]),
                level=n.get("level", 0),
                text=text,
                label=n.get("label"),
                plain=n.get("plain", ""),
                path=n.get("path"),
                name=n.get("name"),
            )
        )
    return out


def find_labels(src: str) -> list[str]:
    """Every label written in a source (without the <>), in source order (not
    those in comments or raw blocks)."""
    return list(_find_labels(src))
