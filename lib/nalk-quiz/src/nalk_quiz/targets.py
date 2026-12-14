"""What a question's `sources:` may point to, found by reading the sources
as text (cheap: nothing is compiled).

- slides: each Typst file (read by Typst's parser, nalk_typst.calls) of the slides' sources is a *module*, named by its
  `#module-meta(id: "...")` (else its file name). A slide is named by the
  label of its heading, `=== Scaled dot-product <attention:scaled-dot-product>`,
  the module's id, a colon, a name: `slides: attention:scaled-dot-product`.
  `slides: attention` points to the module as a whole.
- practicals: a notebook (its source's name) and the `anchor="..."` of a
  cell's header, `# %% [markdown] anchor="exercise-2"`:
  `practical: attention:exercise-2`; `practical: attention` for the notebook.
- ref: an identifier as `#reference` takes it (doi://, isbn://, a URL, a
  <bibkey>): only its shape is checked.

The decks a module is in (`#include`, followed from the lectures' decks,
`<src>/lectures/<deck>/<deck>.typ`) give its slides' URLs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from nalk_typst.calls import find_calls, find_nodes

from .bank import Bank, Problem, Source

ANCHOR_RE = re.compile(r"^# %%.*?\banchor=\"([^\"]+)\"", re.M)
HEADING_MD_RE = re.compile(r"^# #+\s+(.*)$", re.M)
NAME_RE = re.compile(r"^#\s+practical_name:\s*(.+)$", re.M)
REF_RE = re.compile(r"^(doi://\S+|isbn://\S+|arxiv://\S+|https?://\S+|<[^<>\s]+>.*)$")


@dataclass
class Module:
    id: str
    file: Path
    #: label -> heading text
    slides: dict[str, str] = field(default_factory=dict)
    decks: list[str] = field(default_factory=list)


@dataclass
class Targets:
    modules: dict[str, Module] = field(default_factory=dict)
    #: notebook id -> {anchor: the cell's title}
    notebooks: dict[str, dict[str, str]] = field(default_factory=dict)
    #: notebook id -> its title (practical_name)
    notebook_titles: dict[str, str] = field(default_factory=dict)
    #: slide label -> module id
    labels: dict[str, str] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)

    def resolve(self, s: Source) -> str | None:
        """None when `s` points to something that exists, else why not."""
        if s.kind == "slides":
            if s.anchor is None:
                return (
                    None if s.resource in self.modules else f"no module {s.resource!r}"
                )
            if s.target not in self.labels:
                return f"no slide labelled <{s.target}>"
            return None
        if s.kind == "practical":
            anchors = self.notebooks.get(s.resource)
            if anchors is None:
                return f"no practical {s.resource!r}"
            if s.anchor is not None and s.anchor not in anchors:
                return f"no anchor {s.anchor!r} in practical {s.resource!r}"
            return None
        if s.kind == "ref":
            return (
                None
                if REF_RE.match(s.target)
                else f"ref {s.target!r}: doi://, isbn://, a URL or <key>"
            )
        return f"unknown kind {s.kind!r}"

    def completions(self) -> list[dict]:
        """Every target, for the editor's picker."""
        out = []
        for m in self.modules.values():
            out.append({"slides": m.id, "title": m.id})
            out += [{"slides": lab, "title": t} for lab, t in m.slides.items()]
        for nb, anchors in self.notebooks.items():
            out.append({"practical": nb, "title": nb})
            out += [{"practical": f"{nb}:{a}", "title": a} for a in anchors]
        return out


def _module_id(text: str, path: Path) -> str:
    for c in find_calls(text, ["module-meta"]):
        if (a := c.named("id")) and a.string:
            return a.string
    return path.stem


def scan_slides(src: Path, t: Targets) -> None:
    files = sorted(p for p in src.rglob("*.typ") if "figures" not in p.parts)
    by_file: dict[Path, Module] = {}
    includes: dict[Path, list[str]] = {}
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        mid = _module_id(text, f)
        mod = Module(mid, f)
        nodes = find_nodes(text)
        for h in nodes:
            if h.kind != "heading" or not h.label:
                continue
            label = h.label
            if not label.startswith(mid + ":"):
                t.problems.append(
                    Problem(
                        str(f.relative_to(src)),
                        f"label <{label}>: slide labels start with the module's id ({mid}:)",
                        error=False,
                    )
                )
            if label in t.labels and t.labels[label] != mid:
                t.problems.append(
                    Problem(
                        str(f.relative_to(src)),
                        f"label <{label}> also in {t.labels[label]}",
                    )
                )
            mod.slides[label] = h.text
            t.labels[label] = mid
        by_file[f.resolve()] = mod
        includes[f.resolve()] = [
            n.path for n in nodes if n.kind == "include" and n.path
        ]
        if mid in t.modules and t.modules[mid].file != f:
            # several files of one module (a module split in files): merge
            t.modules[mid].slides.update(mod.slides)
            by_file[f.resolve()] = t.modules[mid]
        else:
            t.modules[mid] = mod
    # decks: <src>/lectures/<deck>/<deck>.typ and what they include
    lectures = src / "lectures"
    if not lectures.is_dir():
        return
    root = src.parent  # Typst's root: "/src/..." paths
    for deck_dir in sorted(p for p in lectures.iterdir() if p.is_dir()):
        deck = deck_dir / f"{deck_dir.name}.typ"
        if not deck.is_file():
            continue
        todo, seen = [deck.resolve()], set()
        while todo:
            f = todo.pop()
            if f in seen or not f.is_file():
                continue
            seen.add(f)
            mod = by_file.get(f)
            if mod and deck_dir.name not in mod.decks:
                mod.decks.append(deck_dir.name)
            if f not in includes:  # (not under src, or a figure)
                text = f.read_text(encoding="utf-8", errors="replace")
                includes[f] = [
                    n.path for n in find_nodes(text) if n.kind == "include" and n.path
                ]
            for inc in includes[f]:
                todo.append(
                    (root / inc.lstrip("/")).resolve()
                    if inc.startswith("/")
                    else (f.parent / inc).resolve()
                )


def _notebook_title(text: str, default: str) -> str:
    m = NAME_RE.search(text)
    return m.group(1).strip().strip("\"'") if m else default


def scan_notebooks(src: Path, t: Targets) -> None:
    for f in sorted(src.glob("*.py")):
        text = f.read_text(encoding="utf-8", errors="replace")
        anchors: dict[str, str] = {}
        for m in ANCHOR_RE.finditer(text):
            if m.group(1) in anchors:
                t.problems.append(Problem(f.name, f"anchor {m.group(1)!r} twice"))
            # the cell's title: its first Markdown heading, else the anchor
            h = HEADING_MD_RE.search(text, m.end(), m.end() + 2000)
            nxt = text.find("\n# %%", m.end())
            ok = h and (nxt < 0 or h.start() < nxt)
            anchors[m.group(1)] = h.group(1).strip() if ok else m.group(1)
        t.notebooks[f.stem] = anchors
        t.notebook_titles[f.stem] = _notebook_title(text, f.stem)


def scan(slides: Path | None, practicals: Path | None) -> Targets:
    t = Targets()
    if slides:
        scan_slides(slides, t)
    if practicals:
        scan_notebooks(practicals, t)
    return t


def check_sources(bank: Bank, t: Targets) -> list[Problem]:
    out = []
    for q in bank:
        for s in q.sources:
            if s.kind == "slides" and not t.modules:
                continue  # no slides known: nothing to check against
            if s.kind == "practical" and not t.notebooks:
                continue
            why = t.resolve(s)
            if why:
                out.append(Problem(f"{q.file.name} ({q.id})", why))
    return out
