"""The graph of the course's dependencies (deps.py), a page of the dev
servers (/_deps: the course's, and each deck's), made when it is asked for
and never written to a site.

A column per lecture, its modules from top to bottom in the course's order:
that order is the layout, so an arrow goes from what is introduced to what
needs it, right or down when all is well. `?slides=1` lists in each module
the slides that need something or that something needs. A click on a name
opens the slide, on ✎ its source (or the declaration's) in VS Code.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

from nalk.site import edit_url

from .deps import ERRORS, STATUSES, Edge, Graph, Place, address, heading_of

W, ROW, GAP, TOP, SIDE = 230, 24, 110, 64, 24  # column, row, between columns…
UNPLACED = "in no lecture"

STYLE = """
body { font-family: -apple-system, 'Segoe UI', Roboto, Ubuntu, sans-serif; margin: 1rem 1.5rem; color: #222; }
h1 { font-size: 1.3rem; margin: 0 0 .3rem; } .bar, .key { color: #666; font-size: .85rem; margin-bottom: .6rem; }
.key b { font-weight: 600; } a { color: #0066cc; text-decoration: none; } a:hover { text-decoration: underline; }
.graph { overflow-x: auto; } svg text { font-size: 12px; fill: #222; } svg a:hover text { text-decoration: underline; }
.column { fill: #f7f8fa; } .column.dev { fill: #fdf5ec; } text.head { font-weight: 600; } text.sub { font-size: 10px; fill: #999; }
.box { fill: #fff; stroke: #c8ccd4; } .missing .box { stroke: #cc0000; stroke-dasharray: 3 2; } .missing text { fill: #cc0000; }
.optional text { fill: #888; font-style: italic; } .slide text { font-size: 11px; } text.edit { fill: #b5bac4; }
path.edge { fill: none; stroke: #8a93a3; stroke-width: 1.2; opacity: .75; } path.see { stroke-dasharray: 4 3; opacity: .45; }
path.bad { stroke: #cc0000; stroke-width: 1.8; opacity: .9; } marker path { fill: #8a93a3; } #bad path { fill: #cc0000; }
svg.focus path.edge:not(.on) { opacity: .06; } svg.focus g.node:not(.on) { opacity: .3; }
ul.problems { font-size: .85rem; padding-left: 1.1rem; } .error { color: #cc0000; } .warning { color: #b35900; } .note { color: #777; }
"""

SCRIPT = """
const svg = document.querySelector('svg');
const edges = [...document.querySelectorAll('path.edge')];
document.querySelectorAll('g.node').forEach((n) => {
  n.addEventListener('mouseenter', () => {
    const mine = edges.filter((e) => e.dataset.from === n.dataset.id || e.dataset.to === n.dataset.id);
    const ids = new Set([n.dataset.id, ...mine.flatMap((e) => [e.dataset.from, e.dataset.to])]);
    edges.forEach((e) => e.classList.toggle('on', mine.includes(e)));
    document.querySelectorAll('g.node').forEach((m) => m.classList.toggle('on', ids.has(m.dataset.id)));
    svg.classList.toggle('focus', mine.length > 0);
  });
  n.addEventListener('mouseleave', () => svg.classList.remove('focus'));
});
// the sources changed: the course's server says `reload`, a deck's `built`; a
// restarted server has another `boot`
let boot = null;
new EventSource(EVENTS).onmessage = (e) => {
  let id = null;
  if (e.data.startsWith('boot:')) id = e.data;
  else if (e.data !== 'reload') {
    const m = JSON.parse(e.data);
    if (m.type === 'hello') id = m.boot;
    else if (m.type !== 'built') return;
  }
  if (id && (boot === null || boot === id)) { boot = id; return; }
  location.reload();
};
"""


def _esc(s) -> str:
    return html.escape(str(s), quote=True)


def _short(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def _slide_ids(outlines: Path, deck: str) -> dict[tuple[str, int], str]:
    """{(file, line): the slide's id} of a deck built by its dev server."""
    try:
        root = json.loads((outlines / deck / "outline.json").read_text())
    except (OSError, ValueError):
        return {}
    ids, todo = {}, list(root.get("children") or [])
    while todo:
        n = todo.pop()
        if n.get("src") and n.get("id"):
            ids[(n["src"]["file"], n["src"]["line"])] = n["id"]
        todo += n.get("children") or []
    return ids


class _Page:
    def __init__(self, g: Graph, slides: bool, decks: dict[str, str], outlines: Path):
        self.g, self.slides, self.decks = g, slides, decks
        self.outlines = outlines
        self.ids: dict[str, dict] = {}
        self.boxes: dict[str, tuple[float, float]] = {}  # id -> x, y (its middle)
        self.column: dict[str, int] = {}
        self.svg: list[str] = []

    def href(self, p: Place) -> str:
        """The slide's address, when its deck is served here, else its source."""
        s = heading_of(self.g, p)
        if s and s.at and (base := self.decks.get(s.at[0][2])):
            deck = s.at[0][2]
            if deck not in self.ids:
                self.ids[deck] = _slide_ids(self.outlines, deck)
            key = (self.g.course.rel(s.file), s.line)
            return f"{base}#/{self.ids[deck].get(key) or address(s)}"
        return self.edit(p)

    def edit(self, p: Place | Edge) -> str:
        return edit_url(self.g.course.root, self.g.course.rel(p.file), p.line)

    def node_of(self, p: Place) -> str:
        """What stands for `p`: its own row, or its module's."""
        return p.id if p.id in self.boxes else p.module

    def node(self, p: Place, x: float, y: float, col: int, indent: float) -> None:
        self.boxes[p.id] = (x, y + ROW / 2)
        self.column[p.id] = col
        kinds = f"node {p.kind}" + (" optional" if p.optional else "")
        box = ""
        if p.kind == "module":
            box = f'<rect class="box" x="{x}" y="{y + 2}" width="{W}" height="{ROW - 4}" rx="4"/>'
        name = _short(p.title, 32 if p.kind == "module" else 34)
        where = f"{self.g.course.rel(p.file)}:{p.line}"
        self.svg.append(
            f'<g class="{kinds}" data-id="{_esc(p.id)}">{box}'
            f'<a href="{_esc(self.href(p))}" target="nalk-slide"><title>{_esc(p.title)} ({_esc(where)})</title>'
            f'<text x="{x + 8 + indent}" y="{y + 16}">{_esc(name)}</text></a>'
            f'<a href="{_esc(self.edit(p))}"><title>{_esc(where)}</title>'
            f'<text class="edit" x="{x + W - 16}" y="{y + 16}">✎</text></a></g>'
        )

    def missing(self, id: str, x: float, y: float, col: int) -> None:
        self.boxes[id] = (x, y + ROW / 2)
        self.column[id] = col
        self.svg.append(
            f'<g class="node missing" data-id="{_esc(id)}">'
            f'<rect class="box" x="{x}" y="{y + 2}" width="{W}" height="{ROW - 4}" rx="4"/>'
            f'<text x="{x + 8}" y="{y + 16}">{_esc(_short(id, 32))} ?</text></g>'
        )

    def columns(self) -> list[tuple[str, str, bool, list[Place]]]:
        """(title, subtitle, dev, modules) of each lecture, then what is in none."""
        used = {e.source.module for e in self.g.edges}
        used |= {p.module for e in self.g.edges if (p := self.g.place(e.target))}
        decks = {d for lec in self.g.lectures for d in lec["decks"]}
        first = sorted(
            (m for m in self.g.modules.values() if m.at), key=lambda m: m.at[0]
        )
        out = []
        for lec in self.g.lectures:
            # a deck's own slides: only when they need or give something
            mine = [
                m
                for m in first
                if m.at[0][1] == lec["number"] and (m.id not in decks or m.id in used)
            ]
            sub = "" if lec["decks"] else "no deck: contents unknown"
            out.append((f"{lec['number']}. {lec['title']}", sub, lec["dev"], mine))
        rest = [m for m in self.g.modules.values() if not m.at and m.id in used]
        unknown = any(e.status == "unknown" for e in self.g.edges)
        if rest or unknown:
            out.append((UNPLACED, "", False, rest))
        return out

    def rows(self, m: Place) -> list[Place]:
        if not self.slides:
            return []
        ends = {e.target for e in self.g.edges} | {e.source.id for e in self.g.edges}
        mine = [s for s in self.g.slides.values() if s.module == m.id and s.id in ends]
        return sorted(mine, key=lambda s: s.at[0] if s.at else (0, 0, ""))

    def edge(self, e: Edge) -> None:
        target = self.g.place(e.target)
        a = self.node_of(target) if target else e.target
        b = self.node_of(e.source)
        if a not in self.boxes or b not in self.boxes or a == b:
            return
        (x1, y1), (x2, y2) = self.boxes[a], self.boxes[b]
        ca, cb = self.column[a], self.column[b]
        if ca == cb:  # beside the column
            x1, x2 = x1 + W, x2 + W
            bend = min(GAP - 20, 24 + abs(y2 - y1) * 0.18)
            curve = f"C{x1 + bend} {y1} {x2 + bend} {y2} {x2 + 3} {y2}"
        else:
            right = ca < cb
            x1, x2 = (x1 + W, x2 - 3) if right else (x1, x2 + W + 3)
            mid = GAP * (0.6 if right else -0.6)
            curve = f"C{x1 + mid} {y1} {x2 - mid} {y2} {x2} {y2}"
        bad = e.status != "ok"
        kinds = "edge" + (" see" if e.kind == "see" else "") + (" bad" if bad else "")
        tip = e.message or f"{e.kind}: {e.source.title} → {e.target}"
        self.svg.append(
            f'<path class="{kinds}" data-from="{_esc(a)}" data-to="{_esc(b)}" '
            f'd="M{x1} {y1} {curve}" marker-end="url(#{"bad" if bad else "arrow"})">'
            f"<title>{_esc(tip)}</title></path>"
        )

    def draw(self) -> str:
        height = TOP
        back = []
        for col, (title, sub, dev, modules) in enumerate(self.columns()):
            x, y = SIDE + col * (W + GAP), TOP
            back.append((x, dev))
            self.svg.append(
                f'<text class="head" x="{x}" y="26"><title>{_esc(title)}</title>{_esc(_short(title, 32))}</text>'
                f'<text class="sub" x="{x}" y="42">{_esc(sub or ("dev only" if dev else ""))}</text>'
            )
            for m in modules:
                self.node(m, x, y, col, 0)
                y += ROW
                for s in self.rows(m):
                    self.node(s, x, y, col, 12)
                    y += ROW
                y += 10
            if title == UNPLACED:
                for id in dict.fromkeys(
                    e.target for e in self.g.edges if e.status == "unknown"
                ):
                    self.missing(id, x, y, col)
                    y += ROW + 10
            height = max(height, y)
        for e in sorted(self.g.edges, key=lambda e: e.status != "ok"):
            self.edge(e)  # the broken ones on top
        width = SIDE * 2 + len(back) * (W + GAP)
        columns = "".join(
            f'<rect class="column{" dev" if dev else ""}" x="{x - 10}" y="8" width="{W + 20}" height="{height}" rx="8"/>'
            for x, dev in back
        )
        arrow = (
            '<marker id="{}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" '
            'markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z"/></marker>'
        )
        return (
            f'<svg width="{width}" height="{height + 16}" xmlns="http://www.w3.org/2000/svg">'
            f"<defs>{arrow.format('arrow')}{arrow.format('bad')}</defs>{columns}{''.join(self.svg)}</svg>"
        )

    def problems(self) -> str:
        items = []
        for e in sorted(
            self.g.problems(), key=lambda e: (STATUSES.index(e.status), e.line)
        ):
            items.append(("error" if e.status in ERRORS else "warning", e, e.message))
        items += [("note", e, e.note) for e in self.g.edges if e.note]
        return "".join(
            f'<li class="{kind}">{_esc(text)} <a href="{_esc(self.edit(e))}">✎</a></li>'
            for kind, e, text in items
        )


def render(
    g: Graph, slides: bool, decks: dict[str, str], outlines: Path, events: str
) -> str:
    """The page. `decks`: the URL of each deck served here; `outlines`: where
    their servers write their outline (`<deck>/outline.json`: the slides'
    addresses); `events`: the server's event stream."""
    page = _Page(g, slides, decks, outlines)
    svg, problems = page.draw(), page.problems()
    toggle = (
        '<a href="?">modules only</a>' if slides else '<a href="?slides=1">slides</a>'
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><title>Dependencies</title><style>{STYLE}</style></head><body>
<h1>What builds on what</h1>
<div class="bar">{len(g.edges)} declarations, {len(g.problems())} broken · show {toggle}</div>
<div class="key">An arrow goes from what is introduced to what needs it · dashed: a reference (<code>#see</code>) ·
<b class="error">red</b>: broken · orange column: dev only · <i>italic</i>: optional · click: the slide, ✎: its source</div>
<div class="graph">{svg}</div>
<ul class="problems">{problems}</ul>
<script>const EVENTS = {json.dumps(events)};{SCRIPT}</script>
</body></html>
"""
