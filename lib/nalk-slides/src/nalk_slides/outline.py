# ruff: noqa: T201
"""The structure of a deck: sections, sub-sections (modules) and slides, each
with its source location (file:line and the #include chain that got there).

Used by the deck build (Reveal grouping, the structure browser `T`, the edit
links `E`) and by `nalk outline` (the tree of every deck of the
schedule, with slide counts and times).

Where things come from:
- one query on the compiled document, in document order: <page-marker>
  (every page: logical slide, kind, headings in force), <synopsis>,
  <module-meta>, <slide-type>, <timing> and <time-target> (slides.typ),
  and Touying's speaker notes (<pdfpc> `Note`). The metadata are placed just
  before the page they belong to: a synopsis or a target goes with the next
  (sub)section or the title slide (the deck's), a module-meta with the next
  sub-section, slide types, timings and notes with the next slide;
- source lines: a static scan of the deck file, following #include, for its
  headings, matched in order with the compiled slides (same level).
"""

from __future__ import annotations

import os
import re
import sys
import unicodedata
from pathlib import Path

from nalk_typst.calls import find_calls, find_nodes

from .paths import Course

# slide-app's built-in slide types
SLIDE_TYPES = {
    "todo": {"label": "work in progress", "icon": "🚧", "time": True},
    "check": {"label": "to check", "icon": "👀", "time": True},
    "optional": {"label": "optional", "icon": "◇", "time": True},
    "practical": {"label": "practical", "icon": "💻", "time": False},
    "details": {"label": "in detail", "icon": "🔍", "time": False},
    # the deck's lists of references and of sources (`sources-appendix`)
    "references": {"label": "references", "icon": "📚", "time": False},
}

# the format of an outline (outline.json): bumped when what readers rely on
# changes, so that an outline written by older code is recomputed, not misread
# (2: nodes carry their slide's id; 3: slides their timings and notes)
OUTLINE_VERSION = 3

# the labels of the structure query, in document order
SELECTOR = (
    "selector(<page-marker>).or(<synopsis>).or(<module-meta>).or(<slide-type>).or(<slide-type-why>)"
    ".or(<timing>).or(<time-target>).or(<pdfpc>)"
)
STRUCTURE_EXPR = f"query({SELECTOR}).map(x => x.value)"


def _target(course: Course, name: str, file: Path) -> Path:
    if name.startswith("/"):
        return course.root / name.lstrip("/")
    return (file.parent / name).resolve()


def scan(
    course: Course,
    file: Path,
    chain: list | None = None,
    out: list | None = None,
    deferred: list | None = None,
    calls: tuple[str, ...] = (),
) -> list[dict]:
    """Headings of `file` and of what it includes, in document order; the
    headings inside `#details[…]` come last (in the deck, they are in the "in
    detail" appendix), each group behind a `details: True` entry.

    With `calls` (function names), also, at `level` -1: these calls
    (`call`: a nalk_typst.calls.Call) and where each file starts (`enter`:
    True) (deps.py)."""
    chain = chain or []
    out = [] if out is None else out
    top = deferred is None
    if deferred is None:
        deferred = []
    try:
        src = Path(file).read_text()
    except OSError:
        return out
    # the open #details calls (Typst's parser: nalk_typst.calls): their end, their entries
    open_groups: list[tuple[int, list]] = []

    def sink():
        return open_groups[-1][1] if open_groups else out

    found = {c.start: c for c in find_calls(src, calls)} if calls else {}
    if calls:
        out.append(
            {
                "level": -1,
                "text": "",
                "enter": True,
                "file": Path(file),
                "line": 1,
                "chain": chain,
            }
        )
    for n in find_nodes(src, ["title-slide", "details", *calls]):
        while open_groups and n.start >= open_groups[-1][0]:
            open_groups.pop()
        here = {"file": Path(file), "line": n.line}
        if n.kind == "call" and n.name == "details":
            group = [{"level": 2, "text": "", "details": True, **here, "chain": chain}]
            deferred.append(group)
            open_groups.append((n.end, group))
        elif n.kind == "call" and n.name in calls:
            sink().append(
                {
                    "level": -1,
                    "text": "",
                    "call": found[n.start],
                    **here,
                    "chain": chain,
                }
            )
        elif n.kind == "call":  # title-slide
            sink().append({"level": 0, "text": "", **here, "chain": chain})
        elif n.kind == "heading":
            sink().append(
                {
                    "level": n.level,
                    "text": n.text,
                    "plain": n.plain,
                    "label": n.label,
                    **here,
                    "chain": chain,
                }
            )
        elif n.path is not None:  # an include
            scan(
                course,
                _target(course, n.path, Path(file)),
                [here, *chain],
                sink(),
                deferred,
                calls,
            )
    if top:
        for g in deferred:
            out.extend(g)
    return out


def includes(course: Course, file: Path, out: list | None = None) -> list[dict]:
    """Every `#include` of `file` and of what it includes."""
    out = [] if out is None else out
    try:
        src = Path(file).read_text()
    except OSError:
        return out
    for n in find_nodes(src):
        if n.kind != "include" or n.path is None:
            continue
        target = _target(course, n.path, Path(file))
        out.append({"file": target, "from": {"file": Path(file), "line": n.line}})
        includes(course, target, out)
    return out


def duplicates(course: Course, decks: list[dict]) -> list[dict]:
    """The files included more than once by `decks` ([{id, file}]), most first."""
    by: dict[Path, list] = {}
    for d in decks:
        for inc in includes(course, d["file"]):
            by.setdefault(inc["file"], []).append({"deck": d["id"], **inc["from"]})
    found = [(f, lst) for f, lst in by.items() if len(lst) > 1]
    found.sort(key=lambda x: (-len(x[1]), str(x[0])))
    return [{"file": f, "list": lst} for f, lst in found]


def _norm(s: str | None) -> str:
    """Letters and digits only: markup and plain text compare."""
    s = re.sub(r"#[\w.-]+\[", "", s or "")
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if c.isalnum()).lower()


_LEVEL = {"title": 0, "section": 1, "subsection": 2, "slide": 3}


def _title_of(m: dict, info_title: str | None) -> str | None:
    kind = m["kind"]
    if kind == "slide":
        return m.get("h3")
    if kind == "subsection":
        return m.get("h2")
    if kind == "section":
        return m.get("h1")
    return info_title or "Title"


def slug(title: str | None) -> str:
    s = unicodedata.normalize("NFKD", title or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60]
    return s.rstrip("-")


def layout(outline: dict, count: int):
    """Reveal layout, as slide-app: a main section (`=`) is a vertical
    stack (its title card first), slides outside any section stand alone."""
    stack_of: list[int | None] = [None] * count
    nodes: list[dict] = []

    def walk(n: dict, stack: int | None) -> None:
        if n.get("g") is not None:
            stack_of[n["g"]] = stack
            nodes.append(n)
        for c in n.get("children") or []:
            walk(c, n["g"] if n.get("kind") == "section" else stack)

    for n in outline["children"]:
        walk(n, n["g"] if n.get("kind") == "section" else None)
    pos: list[dict] = []
    h = -1
    for g in range(count):
        stack = stack_of[g]
        prev = stack_of[g - 1] if g > 0 else "none"
        if stack is not None and stack == prev:
            pos.append({"h": h, "v": pos[g - 1]["v"] + 1})
        else:
            h += 1
            pos.append({"h": h, "v": 0})
    for n in nodes:
        n.update(pos[n["g"]])
    return nodes, pos, stack_of


def slide_ids(nodes: list[dict], count: int) -> list[str]:
    """Stable slide ids, from the titles: the URL says #/marks rather than
    #/3/1 (an untitled slide takes the previous title, -2, -3…)."""
    ids: list[str] = []
    taken: set[str] = set()
    last = "slide"
    for g in range(count):
        ns = [x for x in nodes if x["g"] == g]
        s = slug(ns[-1].get("title") if ns else "")
        good = bool(s) and not s[0].isdigit()
        if good:
            last = s
        base = s if good else last
        i, k = base, 2
        while i in taken:
            i = f"{base}-{k}"
            k += 1
        taken.add(i)
        ids.append(i)
    return ids


def deck_structure(  # noqa: C901
    course: Course,
    items: list,
    details_refs: list,
    deck_path: Path,
    title: str | None = None,
) -> tuple[list[dict], dict]:
    """-> (groups, outline)

    `items`: the values of the structure query (STRUCTURE_EXPR), in document
    order; `details_refs`: the values of <details-ref>.
    groups: consecutive pages of one logical slide (one Reveal <section> each),
    [{key, kind, pages}].
    outline: {title, synopsis, file, children: [node]}, node = {kind, title,
    g (group = leaf Reveal slide), slide, page, src: {file, line}, chain, types,
    synopsis, meta, children}. Files are relative to the project root.
    """
    markers = [x for x in items if isinstance(x, dict) and "kind" in x and "page" in x]

    groups: list[dict] = []
    for m in sorted(markers, key=lambda m: m["page"]):
        last = groups[-1] if groups else None
        # the pages of an allow-breaks slide (`cont` 0, 1…) are slides of their own
        cont = m.get("cont")
        if (
            last
            and last["key"] == m["slide"]
            and last["kind"] == m["kind"]
            and last.get("cont") == cont
        ):
            if m["page"] not in last["pages"]:
                last["pages"].append(m["page"])
            last["label"] = last.get("label") or m.get("label")
        else:
            groups.append(
                {
                    "key": m["slide"],
                    "kind": m["kind"],
                    "pages": [m["page"]],
                    "cont": cont,
                    # the label of its heading (`=== Title <label>`), if any
                    "label": m.get("label"),
                }
            )
    g_of_page = {p: h for h, g in enumerate(groups) for p in g["pages"]}

    def rel(f) -> str:
        return os.path.relpath(f, course.root)

    statics = scan(course, Path(deck_path).resolve())
    state = {"j": 0, "prev": None}

    def locate(m: dict):
        level = _LEVEL[m["kind"]]
        title_ = _title_of(m, None)
        k = state["j"]
        card = m["kind"] == "subsection" and m.get("details")
        while k < len(statics) and (
            not statics[k].get("details")
            if card
            else statics[k]["level"] != level or statics[k].get("details")
        ):
            k += 1
        cand = statics[k] if k < len(statics) else None
        if m["kind"] == "slide" and not card:
            want = _norm(title_)
            if not want and cand and _norm(cand["text"]):
                # a slide no `===` opened (content between the theme and the
                # title slide, or after a section heading): it has no source
                # heading, and must not take the next one
                return None
            if want and cand and _norm(cand["text"]) != want:
                # the scan and the document disagree here: the next heading of
                # this title, if any, rather than shifting all those after
                for k2 in range(k + 1, len(statics)):
                    s = statics[k2]
                    if (
                        s["level"] == level
                        and not s.get("details")
                        and _norm(s["text"]) == want
                    ):
                        k, cand = k2, s
                        break
        prev = state["prev"]
        if (
            m["kind"] == "slide"
            and prev
            and title_ == prev["title"]
            and cand
            and _norm(cand["text"]) != _norm(title_)
        ):
            return prev["src"]
        if not cand:
            return None
        state["j"] = k + 1
        return {
            "file": rel(cand["file"]),
            "line": cand["line"],
            "chain": [
                {"file": rel(c["file"]), "line": c["line"]} for c in cand["chain"]
            ],
        }

    outline: dict = {
        "title": title,
        "synopsis": None,
        "file": rel(Path(deck_path).resolve()),
        "children": [],
    }
    section = subsection = None
    pending_synopsis: list[str] = []
    pending_meta = None
    # #target: the time to spend on the next (sub)section, seconds
    pending_target: int | None = None
    pending_types: list[str] = []
    # #slide-type-why: (type, why) of the next slide
    pending_why: list[dict] = []
    # #timing (timing.py) and Touying's speaker notes, of the next slide
    pending_timings: list[dict] = []
    pending_notes: list[str] = []
    seen: set[str] = set()

    def add_pending(node: dict) -> None:
        for w in pending_why:
            if w not in node.setdefault("why", []):
                node["why"].append(w)
        for t in pending_timings:
            if t not in node.setdefault("timings", []):
                node["timings"].append(t)
        for t in pending_notes:
            if t not in node.setdefault("notes", []):
                node["notes"].append(t)

    for x in items:
        if isinstance(x, list):
            for t in x:
                if t not in pending_types:
                    pending_types.append(t)
            continue
        if not isinstance(x, dict):
            continue
        if "why" in x:
            pending_why.append({"type": x["why"], "text": str(x.get("text") or "")})
            continue
        if "t" in x:  # Touying's pdfpc data: only the notes
            if x.get("t") == "Note" and str(x.get("v") or "").strip():
                pending_notes.append(str(x["v"]).strip())
            continue
        if "date" in x and "duration" in x:
            secs = _seconds(x["duration"])
            if secs is not None:
                pending_timings.append({"date": str(x["date"]), "seconds": secs})
            continue
        if set(x) == {"target"}:
            pending_target = _seconds(x["target"])
            continue
        if "text" in x and "body" in x:
            pending_synopsis.append(str(x["text"]).strip())
            continue
        if "prereqs" in x:
            if pending_meta is None:
                pending_meta = x  # a slide with steps repeats its content
            continue
        key = f"{x['kind']}:{x['slide']}:{g_of_page.get(x['page'])}"
        if key in seen:
            prev = state["prev"]
            if x["kind"] == "slide" and prev:
                for t in pending_types:
                    if t not in prev["types"]:
                        prev["types"].append(t)
                add_pending(prev)
            pending_types = []
            pending_timings, pending_notes, pending_why = [], [], []
            continue
        seen.add(key)
        src = locate(x)
        node = {
            "kind": x["kind"],
            "title": _title_of(x, title),
            "g": g_of_page.get(x["page"]),
            "slide": x["slide"],
            "page": x["page"],
            "src": src and {"file": src["file"], "line": src["line"]},
            "chain": (src or {}).get("chain", []),
            "types": ["details"] if x.get("details") is not None else [],
            "details": x.get("details"),
            "children": [],
        }
        kind = x["kind"]
        if kind == "title":
            if pending_synopsis:
                outline["synopsis"] = " ".join(pending_synopsis)
            pending_synopsis = []
            if pending_target is not None:
                outline["target"] = pending_target
            pending_target = None
            outline["children"].append(node)
        elif kind == "section":
            node["synopsis"] = " ".join(pending_synopsis) or None
            pending_synopsis = []
            if pending_target is not None:
                node["target"] = pending_target
            pending_target = None
            outline["children"].append(node)
            section, subsection = node, None
        elif kind == "subsection":
            node["synopsis"] = " ".join(pending_synopsis) or None
            node["meta"] = pending_meta
            pending_synopsis = []
            pending_meta = None
            if pending_target is not None:
                node["target"] = pending_target
            pending_target = None
            (section or outline)["children"].append(node)
            subsection = node
        else:
            # a later page of an allow-breaks slide is a slide of its own,
            # of the same types as the first (marked there only)
            prev = state.get("prev")
            inherited = prev["types"] if x.get("cont") and prev else []
            for t in [*inherited, *pending_types]:
                if t not in node["types"]:
                    node["types"].append(t)
            add_pending(node)
            # a #target inside the slide: its (sub)section's, if it has none
            holder = subsection or section
            if pending_target is not None and holder and "target" not in holder:
                holder["target"] = pending_target
            pending_target = None
            (subsection or section or outline)["children"].append(node)
            state["prev"] = node
        pending_types = []
        pending_timings, pending_notes, pending_why = [], [], []

    outline["lang"] = markers[0].get("lang") if markers else None
    details: dict = {}
    for m in markers:
        if (
            m["kind"] == "subsection"
            and m.get("details")
            and m["details"] not in details
        ):
            details[m["details"]] = {"g": g_of_page.get(m["page"]), "refs": []}
    for r in details_refs:
        d = details.get(r.get("id"))
        g = g_of_page.get(r.get("page"))
        if d is not None and g not in d["refs"]:
            d["refs"].append(g)
    outline["details"] = details
    # where each slide is in the deck (h, v) and its address (#/<id>)
    nodes, _, _ = layout(outline, len(groups))
    ids = slide_ids(nodes, len(groups))
    for n in nodes:
        n["id"] = ids[n["g"]]
    outline["version"] = OUTLINE_VERSION
    return groups, outline


# ------------------------------------------------------------- statistics
def stats(node: dict) -> dict:
    """Slides, timed slides and per-type counts below `node` (slides only)."""
    s = {"slides": 0, "timed": 0, "types": {}}

    def walk(n: dict) -> None:
        if n.get("kind") == "slide":
            s["slides"] += 1
            if all(SLIDE_TYPES.get(t, {}).get("time") is not False for t in n["types"]):
                s["timed"] += 1
            for t in n["types"]:
                s["types"][t] = s["types"].get(t, 0) + 1
        for c in n.get("children") or []:
            walk(c)

    walk(node)
    return s


def _fmt_seconds(s: float) -> str:
    from .timing import fmt_duration

    return fmt_duration(s)


def _seconds(d) -> int | None:
    from .timing import parse_duration as seconds

    return seconds(d)


def is_timed(node: dict) -> bool:
    """Whether the slide counts in the deck's time (its types)."""
    return all(SLIDE_TYPES.get(t, {}).get("time") is not False for t in node["types"])


def slide_time(node: dict, rate: float) -> tuple[float, bool]:
    """The time slide `node` needs (seconds) and whether it was measured:
    its latest #timing, else the estimate (`rate` minutes, 0 for the slide
    types not timed). The one place a better estimate would go."""
    timings = node.get("timings") or []
    if timings:
        return max(timings, key=lambda t: t["date"])["seconds"], True
    return (rate * 60 if is_timed(node) else 0), False


def plan(node: dict, rate: float) -> dict:
    """The time the slides below `node` need: {seconds, measured (how many
    of them have a #timing), slides}."""
    out = {"seconds": 0.0, "measured": 0, "slides": 0}

    def walk(n: dict) -> None:
        if n.get("kind") == "slide":
            secs, known = slide_time(n, rate)
            out["seconds"] += secs
            out["measured"] += known
            out["slides"] += 1
        for c in n.get("children") or []:
            walk(c)

    walk(node)
    return out


TARGET_TOLERANCE = 30  # seconds: targets that add up to within this agree


def allocate(outline: dict, rate: float, deck_target: float | None = None) -> list[str]:
    """The time budgets (#target) shared down the outline: `budget` (seconds)
    on the deck and its (sub)sections, `plan` on its slides. At each level,
    the parent's budget goes to the children with a #target as it says, the
    rest to the others in proportion to their slides' times (slide_time);
    when the children's targets do not fit in it, a warning, and the parent's
    budget is shared in proportion between all of them. Without a budget, a
    part takes its #target, else its slides' times. `deck_target`: the deck's
    when it has no #target (the schedule's). -> the warnings."""
    warnings: list[str] = []
    need_of: dict[int, float] = {}

    def need(n: dict) -> float:
        k = id(n)
        if k not in need_of:
            if n.get("kind") == "slide":
                need_of[k] = slide_time(n, rate)[0]
            else:
                need_of[k] = sum(need(c) for c in n.get("children") or [])
        return need_of[k]

    def share(nodes: list[dict], amount: float) -> dict[int, float]:
        total = sum(need(c) for c in nodes)
        return {
            id(c): amount * need(c) / total if total else amount / max(len(nodes), 1)
            for c in nodes
        }

    def walk(n: dict, budget: float | None, name: str) -> float:
        """Give `n` its budget (None: its #target, else its parts') -> it."""
        children = n.get("children") or []
        if n.get("kind") == "slide":
            n["plan"] = budget if budget is not None else need(n)
            return n["plan"]
        if budget is None:
            budget = n.get("target")
        if budget is None:  # what its parts take
            n["budget"] = sum(
                walk(c, c.get("target"), c.get("title") or "?") for c in children
            )
            return n["budget"]
        given = [c for c in children if c.get("target") is not None]
        rest = [c for c in children if c.get("target") is None]
        left = budget - sum(c["target"] for c in given)
        fits = left >= -TARGET_TOLERANCE and (
            (rest and sum(need(c) for c in rest) > 0) or abs(left) <= TARGET_TOLERANCE
        )
        if not given or fits:
            of = {id(c): c["target"] for c in given} | share(rest, max(left, 0))
        else:
            parts = ", ".join(
                f"{c.get('title') or '?'} {_fmt_seconds(c['target'])}" for c in given
            )
            what = "target" if n.get("target") == budget else "share of the time"
            warnings.append(
                f"{name}: its parts' targets ({parts}) add up to"
                f" {_fmt_seconds(budget - left)}"
                + (", the others' slides have no time" if rest else "")
                + f", not its {what} {_fmt_seconds(budget)}: that is used,"
                " shared in proportion to the slides' times"
            )
            of = share(children, budget)
        for c in children:
            walk(c, of[id(c)], c.get("title") or "?")
        n["budget"] = budget
        return budget

    root_target = outline.get("target")
    if root_target is None and deck_target is not None:
        root_target = deck_target
    walk(outline, root_target, outline.get("title") or "the deck")
    return warnings


def parse_duration(d) -> int | None:
    """ "2h", "2h30", "150", "150m", 150 -> minutes."""
    if d is None:
        return None
    if isinstance(d, (int, float)):
        return int(d)
    m = re.match(r"^\s*(?:(\d+)\s*h\s*(\d+)?|(\d+)\s*m?)\s*$", str(d))
    if not m:
        return None
    if m.group(3):
        return int(m.group(3))
    return int(m.group(1)) * 60 + (int(m.group(2)) if m.group(2) else 0)


def _js_num(v: float) -> str:
    """A number as JavaScript prints it (7, 7.5)."""
    return str(int(v)) if float(v).is_integer() else repr(float(v))


def fmt_minutes(minutes: float) -> str:
    if minutes >= 60:
        rest = _js_num(minutes % 60)
        return f"{int(minutes // 60)}h{rest.rjust(2, '0')}"
    return f"{_js_num(minutes)} min"


# -------------------------------------------------------------------- CLI
def brief_errors(errors: list, limit: int = 5) -> list[str]:
    """`errors` (engine Diagnostics), one line each, with the place in the
    course's sources nearest to it (the first of its trace outside packages,
    else where it is: the trace of an error in a cetz canvas stops in cetz).
    Once per message, its parenthesised details aside (an error in a figure
    repeats on each of its steps)."""
    lines: list[str] = []
    seen: set = set()
    for e in errors:
        locs = e.locations
        loc = next((x for x in locs if not x.name.startswith("@")), None)
        loc = loc or (locs[0] if locs else None)
        where = f"{loc.name}:{loc.line}:{loc.column}" if loc else ""
        message = e.message.strip().splitlines()[0] if e.message.strip() else ""
        key = (where, re.sub(r"\(.*", "", message))
        if key in seen:
            continue
        seen.add(key)
        if len(message) > 160:
            message = message[:157] + "…"
        lines.append(f"{where}: {message}" if where else message)
    if len(lines) > limit:
        lines = lines[:limit] + [f"… and {len(lines) - limit} more"]
    return lines


def compile_outlines(course: Course, decks: list[dict], jobs: int = 0) -> list[tuple]:
    """The outlines of `decks` ([{id, file, title?…}]), compiled as handouts
    (`handout=1`: one page per slide instead of one per step, the same
    structure for a fraction of the layout), in parallel threads (typst
    releases the GIL; its memoization is shared, so common modules are laid
    out once). -> [(deck, outline)] in `decks` order (failed decks left out)."""
    from concurrent.futures import ThreadPoolExecutor

    from .engine import DeckCompiler

    def one(d: dict):
        comp = DeckCompiler(course, d["file"], {"handout": "1"}).compile()
        if not comp.ok:
            print(
                f"{d['id']}: does not compile as a handout"
                f" (`nalk pdf --handout {course.rel(d['file'])}` shows all)",
                file=sys.stderr,
            )
            for line in brief_errors(comp.errors):
                print(f"  {line}", file=sys.stderr)
            return None
        _, outline = deck_structure(
            course,
            comp.query(SELECTOR),
            comp.query("<details-ref>"),
            d["file"],
            d.get("title"),
        )
        return (d, outline)

    with ThreadPoolExecutor(jobs or min(8, os.cpu_count() or 4)) as ex:
        results = list(ex.map(one, decks))
    return [r for r in results if r]


def only_on(sched: dict, deck: dict) -> str:
    """How the outline marks a deck some of the course's sites leave out:
    `  (dev only)`, `  (on a, b)`, `  (on no site)`; empty when every site
    lists it."""
    from nalk.sites import parse_sites

    sites = parse_sites(sched.get("sites"))
    on = [n for n, s in sites.items() if s.includes_item(deck, deck["lecture"])]
    if len(on) == len(sites):
        return ""
    if not on:
        return "  (on no site)"
    return f"  ({on[0]} only)" if len(on) == 1 else f"  (on {', '.join(on)})"


def schedule_decks(course: Course, args: list[str]) -> list[dict]:
    """The decks of the course file that have a file, or every
    deck; `args` (ids or .typ files) select some."""
    from .paths import schedule

    from .site import decks as deck_records

    sched = schedule()
    lectures = (
        [r for r in deck_records(sched) if r["id"]]
        if sched
        else [{"id": i} for i in course.deck_ids()]
    )
    if sched:
        lectures = [{**r, "only": only_on(sched, r)} for r in lectures]
    decks = [
        {**lec, "file": course.deck_path(lec["id"])}
        for lec in lectures
        if lec.get("id") and course.deck_path(lec["id"])
    ]
    if args:
        decks = []
        for a in args:
            f = course.resolve_deck(a)
            i = f.stem
            lec = next((x for x in lectures if x.get("id") == i), {"id": i})
            decks.append({**lec, "file": f})
    return decks


def print_duplicates(course: Course, decks: list[dict]) -> None:
    found = duplicates(course, decks)
    out = [
        f"Files included more than once ({len(found)}), in "
        + ", ".join(d["id"] for d in decks)
    ]
    if not found:
        out.append("  none: every file is included once")
    for item in found:
        ds = {i["deck"] for i in item["list"]}
        where = f"in {next(iter(ds))}" if len(ds) == 1 else f"across {len(ds)} decks"
        out.append(f"\n{course.rel(item['file'])}  ({len(item['list'])}× {where})")
        for i in item["list"]:
            out.append(f"  {i['deck']:<14} {course.rel(i['file'])}:{i['line']}")
    print("\n".join(out))


def _vs_target(seconds: float, target: float) -> str:
    gap = seconds - target
    if abs(gap) < 30:
        return f"  🎯 {_fmt_seconds(target)} (on target)"
    return f"  🎯 {_fmt_seconds(target)} ({_fmt_seconds(abs(gap))} {'over' if gap > 0 else 'under'})"


def _row(label: str, node: dict, rate: float, width: int = 64) -> str:
    s = stats(node)
    p = plan(node, rate)
    time = p["seconds"] / 60
    label = label[: width - 1] + "…" if len(label) > width else label.ljust(width)
    badges = " ".join(
        f"{SLIDE_TYPES.get(t, {}).get('icon', '•')}{n}" for t, n in s["types"].items()
    )
    real = f"  ⏱{p['measured']}" if p["measured"] else ""
    if node.get("target") is not None:
        real += _vs_target(p["seconds"], node["target"])
    return f"{label}{s['slides']:>4}  {fmt_minutes(round(time)):>7}  {badges}{real}".rstrip()


def print_outlines(results: list[tuple], rate: float, show_slides: bool) -> None:  # noqa: C901
    w = 64
    print(f"Deck outline (Typst) — {len(results)} deck(s), in course.yaml order")
    print(
        "Legend: § section · sub-section (+ its file)   right: slides, time (each"
        f" slide: its latest #timing, else {rate:g} min; ⏱N slides measured;"
        " 🎯 #target),"
    )
    print(
        "        "
        + ", ".join(
            f"{v['icon']}N {v['label']}{'' if v['time'] else ' (not timed)'}"
            for v in SLIDE_TYPES.values()
        )
    )
    total = 0

    def loc(n: dict) -> str:
        return f"{n['src']['file']}:{n['src']['line']}" if n.get("src") else "?"

    def slide_rows(n: dict, indent: str) -> None:
        if not show_slides:
            return
        for c in n["children"]:
            if c["kind"] != "slide":
                continue
            badges = "".join(
                SLIDE_TYPES.get(t, {}).get("icon", "•") for t in c["types"]
            )
            title = (c.get("title") or "(untitled)")[:46]
            secs, known = slide_time(c, rate)
            real = f"  ⏱ {_fmt_seconds(secs)}" if known else ""
            print(f"{indent}{c['g']:>3}  {title:<47}{badges:<3} {loc(c)}{real}")

    for deck, outline in results:
        deck_target = parse_duration(deck.get("target"))
        target_warnings = allocate(
            outline, rate, deck_target * 60 if deck_target is not None else None
        )
        s = stats(outline)
        p = plan(outline, rate)
        time = p["seconds"] / 60
        total += time
        print("\n" + "─" * (w + 16))
        print(f"{deck['id']}{deck.get('only') or ''} — {deck.get('title') or ''}")
        print(f"  {outline['file']}")
        todo = (
            f" · 🚧 {s['types']['todo']} still marked todo"
            if s["types"].get("todo")
            else ""
        )
        if s["types"].get("check"):
            todo += f" · 👀 {s['types']['check']} to check"
        untimed = (
            f" · {s['slides'] - s['timed']} more not timed"
            if s["slides"] - s["timed"]
            else ""
        )
        measured = f", ⏱ {p['measured']} measured" if p["measured"] else ""
        print(
            f"  {s['timed']} slides in the linear flow ({fmt_minutes(round(time))}"
            f"{measured}){untimed}{todo}"
        )
        if outline.get("target") is not None:
            print(_vs_target(p["seconds"], outline["target"]) + " (#target)")
        for w in target_warnings:
            print(f"  ⚠️  #target: {w}")
        target = parse_duration(deck.get("target"))
        if target is not None:
            gap = time - target
            state = "over" if gap > 0 else "under" if gap < 0 else "on target"
            print(
                f"  target {deck['target']} — main flow {'+' if gap > 0 else ''}{_js_num(gap)} min ({state})"
            )
        syn = " ".join((outline.get("synopsis") or "").split())
        if syn:
            print(f"  {syn[: 2 * w]}{'…' if len(syn) > 2 * w else ''}")
        print("")
        top = {
            "kind": "deck",
            "children": [n for n in outline["children"] if n["kind"] == "slide"],
            "types": [],
        }
        if top["children"]:
            print(_row("  (deck level, outside any section)", top, rate))
        slide_rows(top, "      ")
        for sec in (n for n in outline["children"] if n["kind"] == "section"):
            print(_row(f"  § {sec['title']}", sec, rate))
            slide_rows(sec, "        ")
            for sub in (n for n in sec["children"] if n["kind"] == "subsection"):
                meta = sub.get("meta") or {}
                declared = (
                    f"  (module says {meta['minutes']} min)"
                    if meta.get("minutes") is not None
                    else ""
                )
                print(_row(f"     · {sub['title']}", sub, rate) + declared)
                print(f"        + {(sub.get('src') or {}).get('file', '?')}")
                slide_rows(sub, "          ")
    if len(results) > 1:
        print(f"\nTotal: {fmt_minutes(round(total))}")
