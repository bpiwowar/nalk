"""Overflowing slides, from two sources:

- the overflow markers (lib/slides.typ `overflow-markers`), at no cost and
  always there: on each page, the bottom of the slide's room, the end of its
  content, and the height the elements filling the room (`1fr`) got;
- Touying's check (`--input overflow=1`), costly, which also sees a content
  too wide: its "detecting slide content overflow at page N" warnings.

Content ending below the room overflows; ending exactly at its bottom, it
overflows unless an element filling the room got some height (a block that
overflows, such as a list, is cut at the bottom of the room).
"""

from __future__ import annotations

import re

# positions are in points; a filling element "got some height" above this
EPSILON = 1e-6

MARKER_LABEL = "overflow-marker"


def marker_overflows(values: list[dict]) -> dict[int, str]:
    """The `<overflow-marker>` values (in document order) -> {page: message}."""
    pages: dict[int, dict] = {}
    for v in values:
        page = pages.setdefault(v["page"], {"fills": [], "starts": []})
        kind = v["kind"]
        if kind == "fill-start":
            page["starts"].append(v["y"])
        elif kind == "fill-end":
            if page["starts"]:
                page["fills"].append(v["y"] - page["starts"].pop())
        else:  # "bottom", "end"
            page[kind] = v["y"]
    out: dict[int, str] = {}
    for n, page in sorted(pages.items()):
        if "end" not in page or "bottom" not in page:
            continue  # not a slide with the markers (title, section)
        past = page["end"] - page["bottom"]
        if past > EPSILON:
            out[n] = f"slide content overflow at page {n} (by {past:.1f}pt)"
        elif past > -EPSILON and not any(h > EPSILON for h in page["fills"]):
            out[n] = (
                f"slide content overflow at page {n} (a block cut at the bottom"
                " of the slide)"
            )
    return out


def touying_overflows(messages: list[str]) -> dict[int, str]:
    """Touying's "detecting slide content overflow at page N" warnings ->
    {page: message}."""
    out: dict[int, str] = {}
    for text in messages:
        m = re.search(r"slide content overflow at page (\d+)", text)
        if m and int(m.group(1)) not in out:
            msg = re.sub(r"^.*\[touying\] ", "", text, flags=re.S).split("\n")[0]
            out[int(m.group(1))] = msg
    return out


def overflows(
    messages: list[str], values: list[dict], groups: list[dict]
) -> list[dict]:
    """Both sources -> [{g, page, message}] by page (g: the slide of the
    page); Touying's message when it has one (it gives the sizes)."""
    found = {**marker_overflows(values), **touying_overflows(messages)}
    out: list[dict] = []
    for page, msg in sorted(found.items()):
        g = next((i for i, x in enumerate(groups) if page in x["pages"]), -1)
        if g >= 0:
            out.append({"g": g, "page": page, "message": msg})
    return out
