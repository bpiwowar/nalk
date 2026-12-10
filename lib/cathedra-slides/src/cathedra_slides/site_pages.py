"""The lectures of the course's pages: what the slides give them.

The pages themselves (templates, `site:` block, `data`, `url()`, the
wording, `dev` filtering) are the core's: cathedra.site. The slides give the
`lectures` variable (`SlidesKind.site_entries`, plugin.py): the schedule's
lectures that have a deck (or an `externalPdf`), each a copy of its entry
(`lectures[].id/title/dev/pdf/externalPdf/summary/timePerSlide`, and any
other key, as is) plus `deck`, `url`, `pdf_url`, `synopsis`, `outline`
(paths from the site's root) and, on a live page, `recorded`. The schedule's
`timePerSlide` (minutes, 2 by default) and `timing` (the outline's times:
true, false, or `dev`, the default: in the development sites only) shape
the outlines; a site's own `timing` / `timePerSlide` (cathedra.sites) win.

`render_pages`, `environment`, `edit_url` here are the former entry points
(the schedule as a mapping, paths relative to $SLIDES_SCHEDULE's
directory), kept for the callers and tests that use them.
"""

from __future__ import annotations

import os
from pathlib import Path

from cathedra import site as core_site
from cathedra.course import Course as CourseModel
from cathedra.kinds import SiteContext, SiteEntries
from cathedra.site import relurl  # noqa: F401  (former API)
from cathedra.sites import Site, as_site, strip_dev  # noqa: F401  (former API)
from markupsafe import Markup, escape

from .outline import fmt_minutes, plan


# ------------------------------------------------------------- the schedule
def schedule_dir() -> Path:
    """What the schedule's paths are relative to."""
    f = os.environ.get("SLIDES_SCHEDULE")
    return Path(f).resolve().parent if f else Path.cwd()


def course_model(sched: dict) -> CourseModel:
    """The core's course for a schedule (a mapping, from $SLIDES_SCHEDULE)."""
    f = os.environ.get("SLIDES_SCHEDULE")
    return CourseModel.from_dict(
        sched, root=schedule_dir(), path=Path(f).resolve() if f else None
    )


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


def lecture_views(
    course,
    sched: dict,
    outline_of: dict,
    site: "Site | bool",
    decks: str,
    live: bool = False,
) -> list[dict]:
    """The lectures the site lists, each a copy of its schedule entry plus
    `deck`, `url`, `pdf_url`, `synopsis`, `outline` (paths from the root);
    on a live page, `recorded`: the days slide times were recorded for the
    deck ([{date, time, written}], timing.py)."""
    from .site import entries, is_deck
    from .timing import fmt_duration, log_path, read_log, recorded_days, written_days

    site = as_site(site)
    records = read_log(log_path(course)) if live else []

    rate = site.setting(sched, "timePerSlide")
    default_rate = rate if _number(rate) else 2
    timing = site.setting(sched, "timing", "dev")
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

    views = []
    for lec in entries(sched, site):
        if not (lec.get("externalPdf") or is_deck(course, lec)):
            continue
        v = dict(site.keep_lecture(lec))
        v["deck"] = not lec.get("externalPdf")
        v["url"] = join(decks, lec["externalPdf"] if not v["deck"] else f"{lec['id']}/")
        v["pdf_url"] = (
            join(decks, f"pdf/{lec['id']}.pdf")
            if v["deck"] and lec.get("pdf")
            else None
        )
        root = outline_of.get(lec.get("id")) if lec.get("id") else None
        text = (root or {}).get("synopsis") or lec.get("summary")
        v["synopsis"] = rich(text) if text else None
        v["outline"] = None
        if root:
            rate = (
                lec["timePerSlide"]
                if _number(lec.get("timePerSlide"))
                else default_rate
            )
            its = items(root, rate, v["url"] if v["deck"] else None)
            if its:
                m = round(plan(root, rate)["seconds"] / 60) if show_time else 0
                v["outline"] = {"total": fmt_minutes(m) if m else None, "sections": its}
        v["recorded"] = None
        if live and v["deck"]:
            days = recorded_days(records, lec["id"])
            done = written_days(root) if root else set()
            v["recorded"] = [
                {"date": d, "time": fmt_duration(secs), "written": d in done}
                for d, secs in days.items()
            ] or None
        views.append(v)
    return views


def lecture_entries(
    course, sched: dict, outline_of: dict, ctx: SiteContext
) -> SiteEntries:
    """The slides' part of the pages: `lectures`, from computed outlines."""
    return SiteEntries(
        variables={
            "lectures": lecture_views(
                course, sched, outline_of, ctx.site, ctx.decks.strip("/"), ctx.live
            )
        }
    )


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
    entries = [lecture_entries(course, sched, outline_of, ctx)]
    entries += core_site.collect(ctx, skip=("slides",))
    return core_site.render_pages(ctx, entries)


def write_pages(course, sched: dict, out: Path, outline_of: dict, **kw) -> None:
    for rel, html in render_pages(course, sched, outline_of, **kw).items():
        f = out / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(html)
        print(f"{course.rel(f)}")  # noqa: T201
