# ruff: noqa: T201
"""The course site: every deck of the schedule, its PDF, and the pages that
list them (nalk.site, the core's: Jinja2 templates, fed by every
plugin's kind; by default one index page). Run
from the course directory (makefile.mk does: `make site`, `site-pdf`,
`serve-course`, `deploy`…).

    nalk site decks [--site=NAME] [--pdf]       ids of the decks to build
    nalk site build --out=DIR [--site=NAME] [--static=DIR] [--decks=PATH] [--url=URL]
         the decks (DIR/[PATH/]<id>/) with the static files, then the pages
    nalk site index --out=DIR [--site=NAME] [--decks=PATH] [--url=URL]
         the pages alone (the decks' outlines from DIR/[PATH/]<id>/outline.json)
    nalk site pdf --out=DIR [--site=NAME] [--force]
         DIR/<id>.pdf of the decks with `pdf: true`, compiled again only when
         the MD5 of what they read changed (.cache/pdf/)
    nalk site check --out=DIR    no local absolute path in DIR
    nalk site serve [--site=NAME] [--port=9010] [--static=DIR …] [--decks=PATH] [--url=URL]
         dev server of the whole course: the pages, each deck on /[PATH/]<id>/
         (its own dev server, started on the first request), DIR files else

`--site`: a site of the course (nalk.sites: `main` by default), what
it includes, for whom (a teacher's or a development site: the decks with the
teacher's notes), its URL (`--url` wins).

The schedule is the course file (course.yaml, found as nalk.course
does). Each lecture lists its slides (`lectures[].slides`), entries of
this kind:

    slides:
      - {deck: lecture-1, pdf: true}   # a deck, lectures/<deck>(/<deck>).typ;
                                       # pdf: true, its PDF built and linked
      - {pdf: pdf/lecture-6.pdf}       # a PDF only (a path under the decks'
                                       # directory, e.g. from STATIC)
      - lecture-2                      # = {deck: lecture-2}

with, per entry, `title` (default: the lecture's), `target` (the time the
outline compares it with), `timePerSlide` (minutes) and `tags` (an entry
follows its lecture in a site, unless its tags decide). The course-wide
settings of the slides are the `slides:` block: `root`, `src` (where the
decks are, paths.Course.of), `timePerSlide` (minutes, 2 by default),
`timing` (the outline's times: true, false, or `dev`, the default: in the
development sites only); a site's own key of that name wins. A deck's
synopsis on the pages: its #synopsis, else its lecture's `summary`. Without
a course file, every lectures/*.typ is a deck.

`--decks=PATH`: the decks (and the static files, the PDFs) go in DIR/PATH/,
the pages stay in DIR — say a course page above `slides/`, next to the
course's other directories (`practical/`). `--url`: the site's public URL
(`site.url` in the templates).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from nalk.sites import Site, as_site

from .outline import OUTLINE_VERSION, compile_outlines
from .paths import TYPST, Course, course_file, schedule as load_schedule

# ---------------------------------------------------------------- schedule


def schedule(course: Course) -> dict:
    """The course file (a mapping); without one, a lecture per deck of
    lectures/."""
    sched = load_schedule()
    if course_file() is None:
        return {
            "lectures": [
                {"id": i, "title": i, "slides": [{"deck": i}]}
                for i in course.deck_ids()
            ]
        }
    return {**sched, "lectures": sched.get("lectures") or []}


#: a slides entry's own keys, besides `deck` and `pdf`
DECK_KEYS = ("title", "target", "timePerSlide", "tags")


def decks(sched: dict) -> list[dict]:
    """The slides entries of the schedule's lectures, in order, each a
    record: `id` (the deck, or None for a PDF only), `pdf` (true: build the
    PDF), `externalPdf` (a PDF only: its path), `title` (the entry's, else
    the lecture's), `target`, `timePerSlide`, `summary` (the lecture's),
    `tags` (the entry's own), and `lecture` (the lecture's mapping)."""
    out = []
    for lec in sched.get("lectures") or []:
        if not isinstance(lec, dict):
            continue
        for e in lec.get("slides") or []:
            e = e if isinstance(e, dict) else {"deck": str(e)}
            deck = e.get("deck")
            pdf = e.get("pdf")
            rec = {k: e[k] for k in DECK_KEYS if k in e}
            rec.update(
                id=str(deck) if deck else None,
                pdf=pdf is True,
                externalPdf=pdf if not deck and isinstance(pdf, str) else None,
                title=e.get("title") or lec.get("title"),
                summary=lec.get("summary"),
                lecture=lec,
            )
            out.append(rec)
    return out


def is_deck(course: Course, rec: dict) -> bool:
    return (
        bool(rec.get("id"))
        and not rec.get("externalPdf")
        and course.deck_path(rec["id"]) is not None
    )


def entries(sched: dict, site: "Site | bool" = False) -> list[dict]:
    """The slides entries a site lists (`decks`): those of its lectures,
    unless their own tags decide."""
    site = as_site(site)
    return [d for d in decks(sched) if site.includes_item(d, d["lecture"])]


def setting(sched: dict, site: "Site", key: str, default=None):
    """A course-wide setting of the slides (the `slides:` block), the
    site's own key of that name winning."""
    return site.setting(sched.get("slides") or {}, key, default)


def deck_ids(
    course: Course, sched: dict, site: "Site | bool" = False, pdf: bool = False
) -> list[str]:
    out = []
    for rec in entries(sched, site):
        if rec["id"] and not is_deck(course, rec):
            print(
                f"[site] {rec['id']}: no lectures/{rec['id']}.typ, left out",
                file=sys.stderr,
            )
        if is_deck(course, rec) and (not pdf or rec["pdf"]) and rec["id"] not in out:
            out.append(rec["id"])
    return out


# ------------------------------------------------------------------ outlines
def outlines(
    course: Course,
    sched: dict,
    ids: list[str],
    directory: Path | None,
    newer: float = 0,
) -> dict:
    """Deck outlines by id: `<dir>/<id>/outline.json` when there is one (what
    the build, or a deck's dev server, wrote) not older than `newer`, else
    computed (compiled as handouts, in parallel)."""
    result: dict = {}
    missing = []
    for i in ids:
        f = directory / i / "outline.json" if directory else None
        data = None
        if f and f.exists() and f.stat().st_mtime >= newer:
            data = json.loads(f.read_text())
        # one written by older code (another format) is recomputed
        if data and data.get("version") == OUTLINE_VERSION:
            result[i] = data
        else:
            missing.append(i)
    if missing:
        records = {d["id"]: d for d in decks(sched) if d["id"]}
        todo = [
            {**records.get(i, {"id": i}), "id": i, "file": course.deck_file(i)}
            for i in missing
        ]
        for deck, outline in compile_outlines(course, todo):
            result[deck["id"]] = outline
    return result


# ------------------------------------------------------------------- pages
def site_context(
    sched: dict,
    site: "Site | bool",
    decks: str = "",
    site_url: str = "",
    out: Path | None = None,
    **kw,
):
    """The core's context for the pages of this schedule."""
    from .site_pages import site_context as ctx

    return ctx(sched, site, decks, site_url, out=out, **kw)


def write_index(
    course: Course,
    sched: dict,
    out: Path,
    site: "Site | bool",
    decks: str = "",
    site_url: str = "",
) -> None:
    """The site's pages (nalk.site): the lectures with the outlines of
    the built decks (SlidesKind), the other kinds' entries."""
    from nalk.site import write_pages

    ctx = site_context(sched, site, decks, site_url, out=out)
    write_pages(ctx, out, rel=course.rel)


# ---------------------------------------------------------------- the site
def copy_static(src: Path, dest: Path) -> None:
    """Copies `src` into `dest`, recursively (dotfiles left out)."""
    for e in src.iterdir():
        if e.name.startswith("."):
            continue
        to = dest / e.name
        if e.is_dir():
            to.mkdir(parents=True, exist_ok=True)
            copy_static(e, to)
        else:
            s = e.stat()
            if (
                not to.exists()
                or to.stat().st_size != s.st_size
                or to.stat().st_mtime < s.st_mtime
            ):
                shutil.copy2(e, to)


def build_site(
    course: Course,
    sched: dict,
    out: Path,
    site: "Site | bool",
    statics: list[Path],
    jobs: int = 0,
    decks: str = "",
    site_url: str = "",
) -> bool:
    """The decks in out/<decks>/<id>/ with the static files, then the pages."""
    from .build import DeckBuild

    site = as_site(site)
    ids = deck_ids(course, sched, site)
    decks = decks.strip("/")
    decks_out = out / decks if decks else out
    decks_out.mkdir(parents=True, exist_ok=True)
    # deck builds left at the root (before --decks): the pages' rsync would
    # publish them there
    if decks:
        for e in out.iterdir():
            if e.is_dir() and (e / "slides.html").exists():
                print(f"[site] removing {e.name}/ (the decks are in {decks}/)")
                shutil.rmtree(e)
    # a deck that left the site (removed, or no longer in its rule) goes too
    for e in decks_out.iterdir():
        if e.is_dir() and e.name not in ids and (e / "slides.html").exists():
            print(f"[site] removing {e.name}/ (no longer in the site)")
            shutil.rmtree(e)

    def one(i: str) -> bool:
        # a students' site (not a development one): no #todo / #to-check
        # notes, no speaker notes
        return DeckBuild(
            course, course.deck_file(i), decks_out, notes=site.notes
        ).build_all()

    with ThreadPoolExecutor(jobs or min(8, os.cpu_count() or 4)) as ex:
        ok = all(list(ex.map(one, ids)))
    for d in statics:
        if d.exists():
            copy_static(d, decks_out)
    # what the other kinds put in the site themselves (`write_site`: the
    # quiz's practice page)
    from nalk.plugins import kinds as all_kinds

    writers = [w for k in all_kinds() if (w := getattr(k, "write_site", None))]
    if writers:
        ctx = site_context(sched, site, decks, site_url, out=out)
        for w in writers:
            ok = w(ctx, out) and ok
    write_index(course, sched, out, site, decks, site_url)
    check_paths(course, out)
    return ok


# ---------------------------------------------------------------- PDFs
def _md5(data: bytes | str) -> str:
    return hashlib.md5(data.encode() if isinstance(data, str) else data).hexdigest()


def build_pdfs(
    course: Course,
    ids: list[str],
    out: Path,
    force: bool = False,
    jobs: int = 0,
    notes: bool = True,
) -> bool:
    """The PDF of each deck, unless the MD5 of everything its last compilation
    read (and of its inputs) is unchanged and the PDF is there. The cache
    (.cache/pdf/) is per output directory. `notes=False`: without the
    `#todo` / `#to-check` notes (`--input todo=0`)."""
    inputs = {} if notes else {"todo": "0"}
    from .engine import DeckCompiler

    cache = course.root / ".cache" / "pdf" / _md5(str(out.resolve()))[:8]
    cache.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)

    def key(i: str) -> str | None:
        try:
            deps = json.loads((cache / f"{i}.deps.json").read_text())["inputs"]
        except (OSError, ValueError, KeyError):
            return None
        h = hashlib.md5(b"nalk pdf" + json.dumps(inputs).encode())
        for f in sorted(deps):
            h.update(f.encode())
            try:
                h.update((course.root / f).read_bytes())
            except OSError:
                return None
        return h.hexdigest()

    def one(i: str) -> bool:
        pdf = out / f"{i}.pdf"
        stamp = cache / f"{i}.md5"
        before = key(i)
        if (
            not force
            and before
            and pdf.exists()
            and stamp.exists()
            and stamp.read_text() == before
        ):
            print(f"{course.rel(pdf)}: up to date")
            return True
        print(course.rel(pdf))
        comp = DeckCompiler(course, course.deck_file(i), inputs).compile()
        for d in comp.diagnostics:
            print(d.text, file=sys.stderr)
        if not comp.ok:
            return False
        pdf.write_bytes(comp.pdf())
        deps = [os.path.relpath(p, course.root) for p in comp.dependencies]
        (cache / f"{i}.deps.json").write_text(json.dumps({"inputs": deps}))
        stamp.write_text(key(i) or "")
        return True

    with ThreadPoolExecutor(jobs or min(8, os.cpu_count() or 4)) as ex:
        return all(list(ex.map(one, ids)))


# ------------------------------------------------------- absolute paths
def check_paths(course: Course, out: Path) -> bool:
    """Fails when a text file of the site holds a local absolute path (the
    course's directory, the engine's, or the home directory)."""
    needles = {str(course.root), str(TYPST.parent), os.environ.get("HOME", "")}
    needles = {n for n in needles if n and len(n) > 1}
    bad = []
    for root, _, files in os.walk(out):
        for f in files:
            if not f.endswith(
                (".html", ".json", ".mjs", ".js", ".css", ".svg", ".txt")
            ):
                continue
            p = Path(root) / f
            text = p.read_text(errors="replace")
            hit = next((n for n in needles if n in text), None)
            if hit:
                bad.append(f"{course.rel(p)}: {hit}")
    if bad:
        print(
            f"[site] local absolute paths in {course.rel(out)} (not publishable):\n  "
            + "\n  ".join(bad),
            file=sys.stderr,
        )
        return False
    return True
