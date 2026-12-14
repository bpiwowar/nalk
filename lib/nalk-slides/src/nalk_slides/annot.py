"""Writes a moved element annotation back into its Typst source.

Sets (or adds) `dx:`, `dy:`, `width:` on the `annot("<target>", …)` call.
Used by the dev server (POST /annot, from the viewer's shift-M editor; see
docs/annotations.md).

The call is found by its key, the target id (first argument) or its `id:`
when it has one, between the lines of its slide (from the outline): a call
written over several lines, or with other arguments, is fine (Typst's
parser reads it: nalk_typst.calls).
"""

from __future__ import annotations

from dataclasses import dataclass

from nalk_typst.calls import Call as Parsed
from nalk_typst.calls import find_calls


@dataclass
class Call:
    target: str
    id: str | None
    key: str
    parsed: Parsed

    @property
    def line(self) -> int:
        return self.parsed.line


def find_annot_calls(src: str) -> list[Call]:
    """Every `annot(…)` call of `src` (`key` = id or target, as in
    slides.typ)."""
    calls = []
    for c in find_calls(src, ["annot"]):
        positional = c.positional
        target = positional[0].string if positional else None
        id_arg = c.named("id")
        id_ = id_arg.string if id_arg else None
        if target is None or c.close is None:
            continue
        calls.append(Call(target, id_, id_ or target, c))
    return calls


def set_annot_args(src: str, call: Call, values: dict[str, str]) -> str:
    """`src` with the named arguments `values` ({"dx": "12pt", …}) set on
    `call` (replaced where present, added at the end otherwise)."""
    p = call.parsed
    edits: list[tuple[int, int, str]] = []
    added = []
    for name, value in values.items():
        a = p.named(name)
        if a:
            edits.append((a.value_start, a.value_end, value))
        else:
            added.append(f"{name}: {value}")
    if added:
        i = p.close
        while i > p.open + 1 and src[i - 1].isspace():
            i -= 1
        comma = src[i - 1] == ","
        text = (" " + ", ".join(added) + ",") if comma else (", " + ", ".join(added))
        edits.append((i, i, text))
    for start, end, text in sorted(edits, key=lambda e: -e[0]):
        src = src[:start] + text + src[end:]
    return src


def pick_annot_call(
    src: str, key: str, start: int = 1, end: float = float("inf")
) -> Call | str:
    """The call with key `key` between lines `start` (inclusive) and `end`
    (exclusive), else the only one of the file; an error message otherwise."""
    every = [c for c in find_annot_calls(src) if c.key == key]
    in_slide = [c for c in every if start <= c.line < end]
    pool = in_slide or every
    if len(pool) == 1:
        return pool[0]
    if not pool:
        return f'no annot("{key}") call found'
    return (
        f'{len(pool)} annot calls with the key "{key}" on this slide: '
        'give them an id: (id: "…")'
    )
