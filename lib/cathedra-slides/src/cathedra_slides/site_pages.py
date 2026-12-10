"""The slides of the course's pages: each lecture's decks.

The pages themselves (templates, `pages:` block, `data`, `url()`, the
wording, the lectures, filtering by site) are the core's: cathedra.site. The
slides give each lecture its `slides` (`SlidesKind.lecture_entries`,
plugin.py; `deck_views`): the entries with a deck (or a PDF only), each with
`deck`, `title`, `url`, `pdf_url`, `synopsis`, `outline` (paths from the
site's root) and, on a live page, `recorded`. The `slides:` block's
`timePerSlide` (minutes, 2 by default; a deck's own wins) and `timing` (the
outline's times: true, false, or `dev`, the default: in the development
sites only) shape the outlines; a site's own `timing` / `timePerSlide`
(cathedra.sites) win.

`render_pages`, `environment`, `edit_url` here take the schedule as a
mapping (paths relative to the course file's directory).
"""

from __future__ import annotations

from pathlib import Path

from cathedra import site as core_site
from cathedra.course import Course as CourseModel
from cathedra.kinds import SiteContext
from cathedra.sites import Site, as_site
from markupsafe import Markup, escape

from .outline import fmt_minutes, plan
from .paths import course_file


# ------------------------------------------------------------- the schedule
def schedule_dir() -> Path:
    """What the schedule's paths are relative to."""
    f = course_file()
    return f.parent if f else Path.cwd()


def course_model(sched: dict) -> CourseModel:
    """The core's course for a schedule (a mapping, from the course file)."""
    f = course_file()
    return CourseModel.from_dict(sched, root=schedule_dir(), path=f)


def join(decks: str, path: str) -> str:
    return f"{decks.strip('/')}/{path}" if decks else path


# ---------------------------------------------------------------- lectures
def rich(text: str) -> Markup:
    """A synopsis as HTML: its "- " lines (list items, see `plain` in
    lib/slides.typ) as a list, the rest as text."""
    lines = [x.strip() for x in str(text).split("\n") if x.strip()]
    prose = " ".join(x for x in lines if not x.startswith("- "))
    items = Markup("").join(
        Markup("<li>%s</li>") % x[2:].strip() for x in lines if x.startswith("- ")
    )
    return escape(prose) + (Markup("<ul>%s</ul>") % items if items else "")


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def deck_views(
    course,
    sched: dict,
    outline_of: dict,
    site: "Site | bool",
    decks: str,
    lectures: list,
    live: bool = False,
) -> list[list[dict]]:
    """The slides of each lecture (`lectures`: the core's, those the site
    lists), as the pages show them: per lecture, the entries the site
    includes that have a deck or a PDF, each with `deck` (its id, None for a
    PDF only), `title`, `url`, `pdf_url`, `synopsis` (its #synopsis, else the
    lecture's `summary`), `outline`, `target`, `timePerSlide`, `tags` (paths
    from the root); on a live page, `recorded`: the days slide times were
    recorded for the deck ([{date, time, written}], timing.py)."""
    from .site import entries, is_deck, setting
    from .timing import fmt_duration, log_path, read_log, recorded_days, written_days

    site = as_site(site)
    records = read_log(log_path(course)) if live else []

    rate = setting(sched, site, "timePerSlide")
    default_rate = rate if _number(rate) else 2
    timing = setting(sched, site, "timing", "dev")
    show_time = site.dev if timing == "dev" else bool(timing)

    def items(node: dict, rate: float, href: str | None) -> list[dict]:
        out = []
        for c in node.get("children") or []:
            if c["kind"] not in ("section", "subsection"):
                continue
            m = round(plan(c, rate)["seconds"] / 60) if show_time else 0
            out.append(
                {
                    "kind": c["kind"],
                    "title": c["title"],
                    "href": f"{href}#/{c['id']}" if href and c.get("id") else None,
                    "time": fmt_minutes(m) if m else None,
                    "synopsis": rich(c["synopsis"]) if c.get("synopsis") else None,
                    "children": items(c, rate, href),
                }
            )
        return out

    def view(rec: dict) -> dict:
        deck = bool(rec["id"]) and not rec["externalPdf"]
        v = {k: x for k, x in rec.items() if k not in ("lecture", "externalPdf")}
        v["deck"] = rec["id"] if deck else None
        v["url"] = join(decks, rec["externalPdf"] if not deck else f"{rec['id']}/")
        v["pdf_url"] = (
            join(decks, f"pdf/{rec['id']}.pdf") if deck and rec["pdf"] else None
        )
        root = outline_of.get(rec["id"]) if deck else None
        text = (root or {}).get("synopsis") or rec.get("summary")
        v["synopsis"] = rich(text) if text else None
        v["outline"] = None
        if root:
            rate = (
                rec["timePerSlide"]
                if _number(rec.get("timePerSlide"))
                else default_rate
            )
            its = items(root, rate, v["url"])
            if its:
                m = round(plan(root, rate)["seconds"] / 60) if show_time else 0
                v["outline"] = {"total": fmt_minutes(m) if m else None, "sections": its}
        v["recorded"] = None
        if live and deck:
            days = recorded_days(records, rec["id"])
            done = written_days(root) if root else set()
            v["recorded"] = [
                {"date": d, "time": fmt_duration(secs), "written": d in done}
                for d, secs in days.items()
            ] or None
        return v

    by_lecture: dict[int, list[dict]] = {}
    for rec in entries(sched, site):
        if rec["externalPdf"] or is_deck(course, rec):
            by_lecture.setdefault(id(rec["lecture"]), []).append(view(rec))
    return [by_lecture.get(id(lec.data), []) for lec in lectures]


def attach(course, sched: dict, outline_of: dict, ctx: SiteContext) -> dict:
    """The slides' entries of the pages' lectures (cathedra.site's
    `lecture_views`, `attach`), from computed outlines."""
    return {
        "slides": lambda c, lectures: deck_views(
            course,
            sched,
            outline_of,
            c.site,
            c.decks.strip("/"),
            lectures,
            c.live,
        )
    }


# --------------------------------------------------------- former entry points
def environment(sched: dict):
    return core_site.environment(course_model(sched))


def edit_url(rel: str, line: int = 1) -> str:
    """`rel` (from the schedule's directory) as a VS Code link to its line."""
    return core_site.edit_url(schedule_dir(), rel, line)


def site_context(
    sched: dict,
    site: "Site | bool" = False,
    decks: str = "",
    site_url: str = "",
    **kw,
) -> SiteContext:
    """The core's context for a site's pages (`site`: a Site, or the former
    `dev` flag: the course's `dev` or `main` site); `site_url` default: the
    site's `url`."""
    model = course_model(sched)
    if not isinstance(site, Site):
        site = model.site("dev" if site else "main")
    return SiteContext(
        course=model,
        site=site,
        decks=decks.strip("/"),
        url=site_url or site.url,
        **kw,
    )


def render_pages(
    course,
    sched: dict,
    outline_of: dict,
    dev: "Site | bool" = False,
    decks: str = "",
    site_url: str = "",
    live: bool = False,
) -> dict[str, str]:
    """`out` path (from the site's root) -> HTML, for every page: the
    lectures from `outline_of`, the other kinds' entries from the installed
    plugins. `dev`: the site (or the former flag)."""
    ctx = site_context(sched, dev, decks, site_url, live=live)
    entries = core_site.collect(ctx, skip=("slides",))
    return core_site.render_pages(ctx, entries, attach(course, sched, outline_of, ctx))


def write_pages(course, sched: dict, out: Path, outline_of: dict, **kw) -> None:
    for rel, html in render_pages(course, sched, outline_of, **kw).items():
        f = out / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(html)
        print(f"{course.rel(f)}")  # noqa: T201
