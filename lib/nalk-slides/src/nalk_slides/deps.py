# ruff: noqa: T201
"""What a module or a slide builds on, and whether the course's order
respects it: `nalk deps`, `nalk check`, and the graph of the dev servers
(/_deps, deps_page.py).

Declared in the sources (slides.typ):

- `#module-meta(id: "agents", prereqs: ("icl",))`: the module needs these;
- `#needs("evaluation:judge-biases")`, in a slide: the slide does;
- `#see("rl-training", lecture: 2)`: a reference, before or after.

A target is a module's id or a slide's label (`=== Title <module:name>`).
Everything is read in the sources by Typst's parser (outline.scan,
nalk_typst.calls), nothing is compiled: it is quick, has the source lines,
and works while a deck does not compile. So the ids must be literal; `nalk
check`, which compiles, says when a computed one was missed (`computed`).

The order is the course file's lectures, their decks, then the decks'
headings, `#include`s followed. A dependency holds when its target starts
before what needs it (hence a module may need the one that includes it); of
a module included several times, the first counts. The same is asked of each
site alone: a lecture it lists may need one it leaves out.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .labels import module_id
from .outline import scan, slug
from .paths import Course

CALLS = ("module-meta", "needs", "see", "slide-type")

#: how a declaration fares, worst first
STATUSES = ("unknown", "computed", "cycle", "later", "unscheduled", "site", "number")
ERRORS = ("unknown", "computed")


@dataclass
class Place:
    """A module, or a slide (a heading)."""

    id: str  # the module's id; a slide's label, else file:line
    kind: str  # "module" or "slide"
    title: str
    file: Path
    line: int
    module: str  # the module it is in (itself for a module)
    label: str | None = None
    optional: bool = False
    # where the course has it, in order: (position, lecture's number, deck)
    at: list[tuple[int, int, str]] = field(default_factory=list)


@dataclass
class Edge:
    kind: str  # "prereq", "needs" or "see"
    source: Place
    target: str
    file: Path
    line: int
    lecture: int | None = None  # the number a `#see` shows
    status: str = "ok"
    message: str = ""
    note: str = ""  # an advice, whatever the status


@dataclass
class Graph:
    course: Course
    #: {number, id, title, decks, dev}
    lectures: list[dict] = field(default_factory=list)
    modules: dict[str, Place] = field(default_factory=dict)
    slides: dict[str, Place] = field(default_factory=dict)
    #: module -> the modules whose file includes it
    parents: dict[str, set[str]] = field(default_factory=dict)
    edges: list[Edge] = field(default_factory=list)

    def place(self, id: str) -> Place | None:
        return self.slides.get(id) or self.modules.get(id)

    def within(self, module: str, other: str) -> bool:
        """Whether `module` is `other`, or included in it."""
        todo, seen = [module], set()
        while todo:
            m = todo.pop()
            if m == other:
                return True
            if m not in seen:
                seen.add(m)
                todo += self.parents.get(m, ())
        return False

    def problems(self) -> list[Edge]:
        return [e for e in self.edges if e.status != "ok"]

    def to_dict(self) -> dict:
        rel = self.course.rel

        def place(p: Place) -> dict:
            return {
                "id": p.id,
                "title": p.title,
                "module": p.module,
                "file": rel(p.file),
                "line": p.line,
                "optional": p.optional,
                "lectures": sorted({n for _, n, _ in p.at}),
            }

        return {
            "lectures": self.lectures,
            "modules": [place(m) for m in self.modules.values()],
            "slides": [place(s) for s in self.slides.values()],
            "edges": [
                {
                    "kind": e.kind,
                    "source": e.source.id,
                    "target": e.target,
                    "file": rel(e.file),
                    "line": e.line,
                    "lecture": e.lecture,
                    "status": e.status,
                    "message": e.message,
                    "note": e.note,
                }
                for e in self.edges
            ],
        }


class _Reader:
    """Fills a graph from the entries of outline.scan, deck by deck."""

    def __init__(self, g: Graph):
        self.g = g
        self.pos = 0
        self.ids: dict[Path, str] = {}  # file -> its module
        self.declared: set[tuple[Path, int]] = set()  # calls already read

    def module(self, file: Path) -> Place:
        if file not in self.ids:
            self.ids[file] = module_id(file.read_text(encoding="utf-8"), file)
        mid = self.ids[file]
        # (several files of one module: the first one's place)
        return self.g.modules.setdefault(mid, Place(mid, "module", mid, file, 1, mid))

    def read(self, entries: list[dict], at: tuple[int, str] | None) -> None:
        """`at`: the lecture's number and the deck; None: in no lecture."""
        current: dict[Path, Place] = {}  # the last heading of each file
        for x in entries:
            file = Path(x["file"]).resolve()
            if not file.is_file():
                continue
            self.pos += 1
            m = self.module(file)
            where = (self.pos, *at) if at else None
            if x.get("enter"):
                current.pop(file, None)
                if where:
                    m.at.append(where)
                if x["chain"]:
                    up = self.module(Path(x["chain"][0]["file"]).resolve())
                    if up.id != m.id:
                        self.g.parents.setdefault(m.id, set()).add(up.id)
            elif call := x.get("call"):
                self.call(call, m, current.get(file), file)
            elif x["level"] > 0 and "plain" in x:
                current[file] = self.heading(x, m, file, where, current.get(file))

    def heading(
        self, x: dict, m: Place, file: Path, where, before: Place | None
    ) -> Place:
        id = x["label"] or f"{self.g.course.rel(file)}:{x['line']}"
        s = self.g.slides.get(id)
        if s is None:
            # a `===` alone continues the previous slide
            title = x["plain"] or (before.title if before else "")
            s = Place(id, "slide", title, file, x["line"], m.id, x["label"])
            self.g.slides[id] = s
        if where:
            s.at.append(where)
        return s

    def call(self, call, m: Place, slide: Place | None, file: Path) -> None:
        if (file, call.start) in self.declared:
            return
        self.declared.add((file, call.start))
        source = slide or m

        def edge(kind: str, target, lecture=None) -> None:
            e = Edge(kind, source, str(target), file, call.line, lecture)
            if not isinstance(target, str):
                e.target, e.status = "?", "computed"
                e.message = f"the ids of `#{call.name}` must be literal strings"
            self.g.edges.append(e)

        if call.name == "slide-type":
            if any(a.string == "optional" for a in call.positional):
                source.optional = True
        elif call.name == "module-meta":
            source = m
            if a := call.named("prereqs"):
                ids = a.literal if isinstance(a.literal, list) else [a.literal]
                for i in ids:
                    edge("prereq", i)
        elif call.name == "needs":
            for a in call.args:
                edge("needs", a.literal)
        elif call.name == "see":
            first = next(iter(call.positional), None)
            n = call.named("lecture")
            if n and not isinstance(n.literal, int):
                edge("see", None)
            else:
                edge("see", first and first.literal, n and n.literal)


def build(course: Course, sched: dict) -> Graph:
    """The modules, slides and dependencies of the course of this schedule
    (site.schedule), each dependency with its status."""
    from nalk.sites import parse_sites

    from .site import decks, is_deck

    g = Graph(course)
    reader = _Reader(g)
    records = decks(sched)
    sites = parse_sites(sched.get("sites"))
    main = sites.get("main")
    lectures = [x for x in sched.get("lectures") or [] if isinstance(x, dict)]
    for n, lec in enumerate(lectures, 1):
        mine = [r for r in records if r["lecture"] is lec and is_deck(course, r)]
        for r in mine:
            file = course.deck_file(r["id"]).resolve()
            reader.read(scan(course, file, calls=CALLS), (n, r["id"]))
        g.lectures.append(
            {
                "number": n,
                "id": lec.get("id"),
                "title": lec.get("title") or lec.get("id") or f"Lecture {n}",
                "decks": [r["id"] for r in mine],
                "dev": bool(main) and not main.includes_lecture(lec),
            }
        )
    # the modules in no lecture: their ids exist, what they need does too
    for d in ("modules", "lectures"):
        for f in sorted((course.src / d).rglob("*.typ")):
            if "figures" in f.parts or f.resolve() in reader.ids:
                continue
            own = [x for x in scan(course, f, calls=CALLS) if not x["chain"]]
            reader.read(own, None)
    shown = {
        name: {r["id"] for r in records if site.includes_item(r, r["lecture"])}
        for name, site in sites.items()
    }
    _check(g, shown)
    return g


def _first(p: Place, decks: set[str] | None = None):
    return next((a for a in p.at if decks is None or a[2] in decks), None)


def describe(p: Place, at=None) -> str:
    name = f"module <{p.id}>" if p.kind == "module" else f'"{p.title}"'
    at = at or _first(p)
    return f"{name} (lecture {at[1]})" if at else name


def _check(g: Graph, sites: dict[str, set[str]]) -> None:
    for e in g.edges:
        if e.status != "ok":
            continue
        target = g.place(e.target)
        if target is None:
            e.status = "unknown"
            e.message = f"no module or slide <{e.target}>"
            continue
        here, there = _first(e.source), _first(target)
        if here is None:
            continue  # in no lecture: nothing to order
        who = describe(e.source, here)
        verb = "refers to" if e.kind == "see" else "needs"
        if there is None:
            e.status = "unscheduled"
            e.message = f"{who} {verb} <{e.target}>, which is in no lecture"
        elif e.kind == "see":
            numbers = sorted({a[1] for a in target.at})
            if e.lecture is not None and e.lecture not in numbers:
                e.status = "number"
                e.message = (
                    f"{who} says lecture {e.lecture} for <{e.target}>, which is in "
                    f"lecture {' and '.join(map(str, numbers))}"
                )
        elif there[0] >= here[0]:
            e.status = "later"
            when = (
                "later in the same lecture"
                if there[1] == here[1]
                else f"later, in lecture {there[1]}"
            )
            e.message = (
                f"{who} needs <{e.target}>, introduced {when} "
                f"({g.course.rel(target.file)}:{target.line})"
            )
        else:
            _check_sites(e, target, sites)
            if target.optional and not e.source.optional:
                e.note = f"{who} needs {describe(target, there)}, which is optional"
    _cycles(g)


def _check_sites(e: Edge, target: Place, sites: dict[str, set[str]]) -> None:
    """A dependency that holds in the whole course, in each of its sites."""
    for name, decks in sites.items():
        here, there = _first(e.source, decks), _first(target, decks)
        if here is None or (there and there[0] < here[0]):
            continue
        e.status = "site"
        what = "comes later in" if there else "is not in"
        e.message = (
            f"{describe(e.source, here)} needs <{e.target}>, which {what} "
            f"the site {name}"
        )
        return


def _cycles(g: Graph) -> None:
    """The dependencies no order can satisfy: a module's slides stay
    together, so a cycle is one between modules (not between a module and
    one it includes)."""
    after: dict[str, set[str]] = {}
    pairs = []
    for e in g.edges:
        target = g.place(e.target)
        if e.kind == "see" or target is None:
            continue
        a, b = e.source.module, target.module
        if g.within(a, b) or g.within(b, a):
            continue
        after.setdefault(a, set()).add(b)
        pairs.append((e, a, b))
    for e, a, b in pairs:
        if e.status == "later" and (path := _path(after, b, a)):
            e.status = "cycle"
            loop = " -> ".join([a, *path])
            e.message += f"; no order of the whole modules satisfies {loop}"


def _path(after: dict[str, set[str]], start: str, end: str) -> list[str] | None:
    """The shortest path from `start` to `end`, both included."""
    paths, seen = [[start]], {start}
    for path in paths:
        if path[-1] == end:
            return path
        for m in sorted(after.get(path[-1], ())):
            if m not in seen:
                seen.add(m)
                paths.append([*path, m])
    return None


# ------------------------------------------------------------------- report
def report(g: Graph, strict: bool = False) -> bool:
    """Prints what is wrong; whether that is a failure (an error, or with
    `strict` a warning)."""
    counts = {"error": 0, "warning": 0, "note": 0}

    def say(kind: str, e: Edge, text: str) -> None:
        counts[kind] += 1
        print(f"{kind}: {g.course.rel(e.file)}:{e.line}: {text}")

    for e in g.edges:
        if e.status != "ok":
            say("error" if e.status in ERRORS else "warning", e, e.message)
        if e.note:
            say("note", e, e.note)
    found = ", ".join(f"{n} {k}{'s' * (n != 1)}" for k, n in counts.items())
    print(f"deps: {len(g.edges)} declarations, {found}")
    return bool(counts["error"] or strict and counts["warning"])


def missed(g: Graph, compiled: dict[str, list], deck: str) -> list[str]:
    """What the compiled `deck` declares (the values of <module-meta>,
    <needs> and <see>) and the sources do not show: an id given by a
    variable, a function of the course calling `#needs`…"""
    known = {(e.kind, e.target) for e in g.edges}
    found: dict[tuple[str, str], None] = {}

    def ids(x) -> list:
        return x if isinstance(x, list) else [x]

    for v in compiled.get("module-meta", []):
        found |= dict.fromkeys(("prereq", str(i)) for i in ids(v.get("prereqs") or []))
    for v in compiled.get("needs", []):
        found |= dict.fromkeys(("needs", str(i)) for i in ids(v.get("needs") or []))
    for v in compiled.get("see", []):
        found[("see", str(v.get("see")))] = None
    return [
        f"{deck}: a {kind} of <{target}> is computed: `nalk deps` cannot see it"
        for kind, target in found
        if (kind, target) not in known
    ]


def heading_of(g: Graph, p: Place) -> Place | None:
    """The slide to show for `p`: itself, or a module's first heading."""
    if p.kind == "slide":
        return p
    inside = [s for s in g.slides.values() if s.module == p.id and s.at]
    return min(inside, key=lambda s: s.at[0], default=None)


def address(p: Place) -> str:
    """The slide's address in its deck, `#/<this>`, from its source: its
    label, else its title's."""
    return p.label or slug(p.title)
