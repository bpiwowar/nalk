"""Markdown with math, as HTML: the practice page and the editor's preview.

`$...$` (inline) and `$$...$$` (display) are kept out of Markdown's way and
written as `<span class="math" data-display="...">TeX</span>`, typeset in the
browser by KaTeX (its text, the TeX, is what shows without it).
"""

from __future__ import annotations

import html
import re
from functools import lru_cache

MATH_RE = re.compile(
    r"(`+)(?:.|\n)*?\1"  # a code span: left as it is
    r"|(?<!\\)\$\$(.+?)(?<!\\)\$\$"  # display
    r"|(?<![\\$])\$(?![\s$])([^$]+?)(?<![\\\s])\$(?!\d)",  # inline
    re.S,
)
TOKEN = "MATHxPLACEHOLDERx{}x"


@lru_cache(maxsize=1)
def _md():
    from markdown_it import MarkdownIt

    return MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")


def _math(tex: str, display: bool) -> str:
    return (
        f'<span class="math" data-display="{"true" if display else "false"}">'
        f"{html.escape(tex.strip())}</span>"
    )


def to_html(text: str | None, inline: bool = False) -> str:
    """`text` (Markdown, $math$) as HTML; `inline`: without the paragraph."""
    if not text:
        return ""
    found: list[str] = []

    def keep(m: re.Match) -> str:
        if m.group(1):
            return m.group(0)
        found.append(_math(m.group(2) or m.group(3), m.group(2) is not None))
        return TOKEN.format(len(found) - 1)

    protected = MATH_RE.sub(keep, text)
    out = _md().renderInline(protected) if inline else _md().render(protected)
    for i, h in enumerate(found):
        out = out.replace(TOKEN.format(i), h)
    return out.strip()
