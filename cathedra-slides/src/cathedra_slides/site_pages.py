# ruff: noqa: T201
"""The course site's pages: Jinja2 templates fed with the schedule.

cathedra knows the decks and nothing else. The schedule's own keys
(`lectures[].id/title/dev/pdf/externalPdf/summary/timePerSlide`, `lang`,
`index`, `timing`, `timePerSlide`) give each lecture its computed fields;
every other key — on a lecture or at the top — goes to the templates as is.
Its `site:` block says what to render:

    site:
      templates: slides/templates   # the course's templates (searched first)
      data:                         # files loaded as data.<name> (JSON / YAML)
        practicals: slides/practicals.json
      pages:                        # default: index.html, and with --decks a
        - {template: index.html, out: index.html}   # redirect in <decks>/
        - {template: cathedra/redirect.html, out: slides/index.html, to: ./}

Paths are relative to the schedule file. In the production site, every entry
of a list (lecture, practical, anything) with `dev: true` is dropped, in the
schedule and in the data alike.

A template sees `lectures` (the listed ones, each with `url`, `pdf_url`,
`deck`, `synopsis`, `outline`), `schedule`, `data`, `site` (`dev`, `url`,
`decks`), `t` (the wording), `page` (its `out`, and its other keys) and
`url(path)`: a path from the site's root (or an absolute URL), as a link
from the page. Data files in `.md` / `.html` / `.txt` are text, as is
(filter `markdown(shift=0)`: Markdown as HTML, its headings `shift` levels
down). `cathedra/index.html` is the default index (blocks `head`,
`style`, `title`, `lecture`, `lecture_extra`, `after_lectures`, `scripts`):
a course's `index.html` extends it. Filter `index_by(key)`: a list of
mappings as a mapping by that key. `edit_url(path, line=1)`: a file from the
schedule's directory, as a link opening it in VS Code — on a page served
live (the course server) only, "" otherwise: e.g.
`{% if edit_url(f) %}<a href="{{ edit_url(f) }}">edit</a>{% endif %}`.
"""

from __future__ import annotations

import json
import os
import posixpath
import sys
from pathlib import Path

import yaml
from jinja2 import ChoiceLoader, Environment, FileSystemLoader, PrefixLoader
from markupsafe import Markup, escape

from .outline import fmt_minutes, plan

BUILTIN = Path(__file__).resolve().parent / "site_templates"

STRINGS = {
    "en": {
        "title": "Lectures & Practicals",
        "lectures": "Lectures",
        "practicals": "Practicals",
        "optional": "optional",
        "outline": "Outline",
        "expandAll": "Show the full synopsis",
        "collapseAll": "Hide the synopsis",
    },
    "fr": {
        "title": "Cours et travaux pratiques",
        "lectures": "Cours",
        "practicals": "Travaux pratiques",
        "optional": "optionnel",
        "outline": "Plan",
        "expandAll": "Afficher le synopsis complet",
        "collapseAll": "Masquer le synopsis",
    },
}


# ------------------------------------------------------------- the schedule
def schedule_dir() -> Path:
    """What the schedule's paths are relative to."""
    f = os.environ.get("SLIDES_SCHEDULE")
    return Path(f).resolve().parent if f else Path.cwd()


def strip_dev(x):
    """`x` without the list entries marked `dev: true`, at any depth."""
    if isinstance(x, list):
        return [strip_dev(i) for i in x if not (isinstance(i, dict) and i.get("dev"))]
    if isinstance(x, dict):
        return {k: strip_dev(v) for k, v in x.items()}
    return x


def site_config(sched: dict) -> dict:
    return sched.get("site") or {}


def load_data(sched: dict, dev: bool) -> dict:
    """The `site.data` files, by name (None when missing, with a warning)."""
    out = {}
    for name, rel in (site_config(sched).get("data") or {}).items():
        f = schedule_dir() / rel
        if not f.exists():
            print(f"[site] no data file {rel} (data.{name})", file=sys.stderr)
            out[name] = None
            continue
        text = f.read_text()
        if f.suffix in (".md", ".html", ".txt"):
            out[name] = text  # as is: `{{ data.x | markdown }}` for Markdown
            continue
        value = json.loads(text) if f.suffix == ".json" else yaml.safe_load(text)
        out[name] = value if dev else strip_dev(value)
    return out


def data_files(sched: dict) -> list[Path]:
    """The files the pages are made from, besides the decks (for a server
    to know when they changed)."""
    conf = site_config(sched)
    files = [schedule_dir() / rel for rel in (conf.get("data") or {}).values()]
    if conf.get("templates"):
        d = schedule_dir() / conf["templates"]
        if d.is_dir():
            files += [p for p in d.rglob("*") if p.is_file()]
    return files


def pages(sched: dict, decks: str) -> list[dict]:
    conf = site_config(sched)
    if conf.get("pages"):
        return conf["pages"]
    out = [{"template": "index.html", "out": "index.html"}]
    if decks:
        out.append(
            {
                "template": "cathedra/redirect.html",
                "out": f"{decks}/index.html",
                "to": "./",
            }
        )
    return out


# ------------------------------------------------------------------- links
def relurl(target: str, page_out: str) -> str:
    """`target`, a path from the site's root, as a link from the page
    `page_out`; absolute URLs, `/…`, `#…` left alone."""
    if not target or "://" in target or target.startswith(("/", "#", "mailto:")):
        return target
    path, sep, frag = target.partition("#")
    here = posixpath.dirname(page_out) or "."
    rel = posixpath.relpath(path or ".", here)
    if path.endswith("/") or not path:
        rel = "" if rel == "." else rel + "/"
    return rel + sep + frag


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
    course, sched: dict, outline_of: dict, dev: bool, decks: str, live: bool = False
) -> list[dict]:
    """The lectures the site lists, each a copy of its schedule entry plus
    `deck`, `url`, `pdf_url`, `synopsis`, `outline` (paths from the root);
    on a live page, `recorded`: the days slide times were recorded for the
    deck ([{date, time, written}], timing.py)."""
    from .site import entries, is_deck
    from .timing import fmt_duration, log_path, read_log, recorded_days, written_days

    records = read_log(log_path(course)) if live else []

    default_rate = (
        sched.get("timePerSlide") if _number(sched.get("timePerSlide")) else 2
    )
    timing = sched.get("timing", "dev")
    show_time = dev if timing == "dev" else bool(timing)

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
    for lec in entries(sched, dev):
        if not (lec.get("externalPdf") or is_deck(course, lec)):
            continue
        v = dict(lec if dev else strip_dev(lec))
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


# ------------------------------------------------------------------- render
def markdown(text: str | None, shift: int = 0) -> Markup:
    """Markdown (CommonMark, with tables) as HTML; `shift` moves the headings
    down (1: # is <h2>), for a document placed under a page's own."""
    from markdown_it import MarkdownIt

    md = MarkdownIt("commonmark").enable("table")
    tokens = md.parse(text or "")
    for tok in tokens:
        if tok.type in ("heading_open", "heading_close") and shift:
            tok.tag = f"h{min(6, int(tok.tag[1:]) + shift)}"
    return Markup(md.renderer.render(tokens, md.options, {}))


def environment(sched: dict) -> Environment:
    loaders = []
    conf = site_config(sched)
    if conf.get("templates"):
        loaders.append(FileSystemLoader(str(schedule_dir() / conf["templates"])))
    builtin = FileSystemLoader(str(BUILTIN))
    loaders += [PrefixLoader({"cathedra": builtin}), builtin]
    env = Environment(
        loader=ChoiceLoader(loaders),
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters["markdown"] = markdown
    env.filters["index_by"] = lambda xs, key: {
        x[key]: x for x in xs or [] if isinstance(x, dict) and key in x
    }
    return env


def render_pages(
    course,
    sched: dict,
    outline_of: dict,
    dev: bool = False,
    decks: str = "",
    site_url: str = "",
    live: bool = False,
) -> dict[str, str]:
    """`out` path (from the site's root) -> HTML, for every page."""
    decks = decks.strip("/")
    lang = str(sched.get("lang") or "en").lower().split("-")[0]
    strings = {**STRINGS["en"], **STRINGS.get(lang, {}), **(sched.get("index") or {})}
    env = environment(sched)
    base = {
        "lectures": lecture_views(course, sched, outline_of, dev, decks, live),
        "schedule": sched if dev else strip_dev(sched),
        "data": load_data(sched, dev),
        "site": {
            "dev": dev,
            "url": site_url
            if not site_url or site_url.endswith("/")
            else site_url + "/",
            "decks": decks,
            "live": live,
        },
        "t": strings,
        "lang": lang,
    }
    out = {}
    for p in pages(sched, decks):
        page_out = p["out"].lstrip("/")
        ctx = {
            **base,
            "page": p,
            "url": lambda target, _o=page_out: relurl(target, _o),
            "edit_url": edit_url if live else lambda rel, line=1: "",
        }
        out[page_out] = env.get_template(p["template"]).render(ctx)
    return out


def edit_url(rel: str, line: int = 1) -> str:
    """`rel` (from the schedule's directory) as a VS Code link to its line."""
    target = (schedule_dir() / rel).resolve().as_posix()
    return f"vscode://file/{target.lstrip('/')}:{max(int(line), 1)}"


def write_pages(course, sched: dict, out: Path, outline_of: dict, **kw) -> None:
    for rel, html in render_pages(course, sched, outline_of, **kw).items():
        f = out / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(html)
        print(f"{course.rel(f)}")
