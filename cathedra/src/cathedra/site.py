# ruff: noqa: T201
"""The course's pages: Jinja2 templates fed with the course and what each
resource kind gives them (cathedra.kinds: `site_entries`).

The core knows the course file and nothing of the resources: the slides give
`lectures`, the notebooks `data.practicals`. The course file's `site:` block
says what to render:

    site:
      templates: slides/templates   # the course's templates (searched first)
      data:                         # files loaded as data.<name> (JSON / YAML)
        readme: pratical/sources/STUDENT_README.md
      pages:                        # default: index.html, and with --decks a
        - {template: index.html, out: index.html}   # redirect in <decks>/
        - {template: cathedra/redirect.html, out: slides/index.html, to: ./}

Paths are relative to the course file. In the production site, every entry
of a list (lecture, practical, anything) with `dev: true` is dropped, in the
course file and in the data alike (cathedra.variants).

`data.<name>`: a kind's entry of that name (the notebooks plugin's
`practicals`, the manifest of the practicals), unless `site.data` names a
file for it: the file wins (a course that still writes it, say with `make
manifest`, keeps it).

A template sees `lectures` (from the slides: the listed ones, each with
`url`, `pdf_url`, `deck`, `synopsis`, `outline`), any other variable a kind
gives, `schedule` (the course file), `data`, `site` (`dev`, `url`,
`decks`, `live`), `t` (the wording), `lang`, `page` (its `out`, and its
other keys) and `url(path)`: a path from the site's root (or an absolute
URL), as a link from the page. Data files in `.md` / `.html` / `.txt` are
text, as is (filter `markdown(shift=0)`: Markdown as HTML, its headings
`shift` levels down). `cathedra/index.html` is the default index (blocks
`head`, `style`, `title`, `lecture`, `lecture_extra`, `after_lectures`,
`scripts`): a course's `index.html` extends it. Filter `index_by(key)`: a
list of mappings as a mapping by that key. `edit_url(path, line=1)`: a file
from the course file's directory, as a link opening it in VS Code — on a
page served live (the course server) only, "" otherwise: e.g.
`{% if edit_url(f) %}<a href="{{ edit_url(f) }}">edit</a>{% endif %}`.
"""

from __future__ import annotations

import json
import posixpath
import sys
from pathlib import Path
from typing import Iterable

import yaml
from jinja2 import ChoiceLoader, Environment, FileSystemLoader, PrefixLoader
from markupsafe import Markup

from .course import Course
from .kinds import SiteContext, SiteEntries
from .variants import strip_dev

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


# ------------------------------------------------------------------- data
def load_data(course: Course, dev: bool) -> dict:
    """The `site.data` files, by name (None when missing, with a warning)."""
    out = {}
    for name, rel in (course.site.get("data") or {}).items():
        f = course.root / rel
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


def data_files(course: Course) -> list[Path]:
    """The files the pages are made from, besides what the kinds use (for a
    server to know when they changed)."""
    conf = course.site
    files = [course.root / rel for rel in (conf.get("data") or {}).values()]
    if conf.get("templates"):
        d = course.root / conf["templates"]
        if d.is_dir():
            files += [p for p in d.rglob("*") if p.is_file()]
    return files


def pages(course: Course, decks: str) -> list[dict]:
    conf = course.site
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


def edit_url(root: Path, rel: str, line: int = 1) -> str:
    """`rel` (from `root`, the course file's directory) as a VS Code link to
    its line."""
    target = (root / rel).resolve().as_posix()
    return f"vscode://file/{target.lstrip('/')}:{max(int(line), 1)}"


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


def environment(course: Course) -> Environment:
    loaders = []
    conf = course.site
    if conf.get("templates"):
        loaders.append(FileSystemLoader(str(course.root / conf["templates"])))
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


def collect(ctx: SiteContext, skip: Iterable[str] = ()) -> list[SiteEntries]:
    """What the installed kinds give the pages (those named in `skip` left
    out: a caller giving its own)."""
    from .plugins import kinds

    skip = set(skip)
    return [k.site_entries(ctx) for k in kinds() if k.name not in skip]


def kind_files(course: Course) -> list[Path]:
    """The files the installed kinds' entries are made from (`site_files`)."""
    from .plugins import kinds

    return [
        f
        for k in kinds()
        if (files := getattr(k, "site_files", None))
        for f in files(course)
    ]


def render_pages(
    ctx: SiteContext, entries: list[SiteEntries] | None = None
) -> dict[str, str]:
    """`out` path (from the site's root) -> HTML, for every page. `entries`:
    the kinds' (default: every installed kind's, `collect`)."""
    course = ctx.course
    dev = ctx.dev
    decks = ctx.decks.strip("/")
    entries = collect(ctx) if entries is None else entries
    lang = course.lang
    strings = {
        **STRINGS["en"],
        **STRINGS.get(lang, {}),
        **(course.data.get("index") or {}),
    }
    env = environment(course)
    variables: dict = {"lectures": []}
    data: dict = {}
    for e in entries:
        variables.update(e.variables)
        data.update({k: ctx.variant.keep(v) for k, v in e.data.items()})
    data.update(load_data(course, dev))  # a site.data file wins
    site_url = ctx.url
    base = {
        **variables,
        "schedule": ctx.variant.keep(course.data),
        "data": data,
        "site": {
            "dev": dev,
            "url": site_url
            if not site_url or site_url.endswith("/")
            else site_url + "/",
            "decks": decks,
            "live": ctx.live,
        },
        "t": strings,
        "lang": lang,
    }
    root = course.root
    out = {}
    for p in pages(course, decks):
        page_out = p["out"].lstrip("/")
        page_ctx = {
            **base,
            "page": p,
            "url": lambda target, _o=page_out: relurl(target, _o),
            "edit_url": (lambda rel, line=1: edit_url(root, rel, line))
            if ctx.live
            else (lambda rel, line=1: ""),
        }
        out[page_out] = env.get_template(p["template"]).render(page_ctx)
    return out


def write_pages(
    ctx: SiteContext,
    out: Path,
    entries: list[SiteEntries] | None = None,
    rel=None,
) -> list[Path]:
    """The pages, written in `out`; each written file printed (`rel`: how,
    by default as given)."""
    written = []
    for name, html in render_pages(ctx, entries).items():
        f = out / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(html)
        print(rel(f) if rel else f)
        written.append(f)
    return written
