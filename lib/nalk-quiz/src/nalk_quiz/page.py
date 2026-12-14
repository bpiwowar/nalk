"""The practice page: one self-contained HTML file, `<site>/<quiz.url>/index.html`.

The questions a site hands out are inlined in it as JSON (it works from a
file:// URL too): only those for practice (`exam: only` left out), and on a
site that does not show them (`quiz.unchecked`) not the unchecked ones. What
is left out is not in the page at all: hiding it in the browser would not
keep it from the students.

The students' progress stays in their browser (localStorage), with an
export / import as a JSON file.
"""

from __future__ import annotations

import datetime as _dt
import html
import json
from importlib import resources
from pathlib import Path

from nalk.course import Course
from nalk.sites import Site

from .bank import Bank, Question, Source, load_bank
from .render import to_html
from .settings import QuizSettings, settings
from .targets import Targets, scan

KATEX = "0.16.22"


def decks_in(course: Course, site: Site) -> list[str]:
    """The decks a site publishes, in order (the lectures' `slides:`)."""
    out = []
    for lec in course.lectures_in(site):
        for e in lec.items("slides", "deck"):
            if e.get("deck") and site.includes_item(e, lec) and e["deck"] not in out:
                out.append(str(e["deck"]))
    return out


def categories_of_lectures(course: Course, site: Site) -> dict[str, str]:
    """category id -> lecture id, from the lectures' `quiz:` lists."""
    out = {}
    for lec in course.lectures_in(site):
        for e in lec.items("quiz", "category"):
            if e.get("category"):
                out[str(e["category"])] = lec.id
    return out


def source_link(
    s: Source, t: Targets, decks: list[str], root: str, decks_dir: str
) -> dict:
    """{kind, text, url}: a source as the page shows it (url may be None)."""
    if s.kind == "slides":
        mod = t.modules.get(s.resource)
        deck = next((d for d in (mod.decks if mod else []) if d in decks), None)
        text = mod.slides.get(s.target, s.target) if mod and s.anchor else s.resource
        url = None
        if deck:
            base = f"{root}{decks_dir.strip('/') + '/' if decks_dir.strip('/') else ''}{deck}/"
            url = base + (f"#/{s.target}" if s.anchor else "")
        return {"kind": "slides", "text": text, "url": url, "deck": deck}
    if s.kind == "practical":
        name = t.notebook_titles.get(s.resource, s.resource)
        section = t.notebooks.get(s.resource, {}).get(s.anchor or "", None)
        text = f"{name} — {section}" if section else name
        return {
            "kind": "practical",
            "text": text,
            "url": f"{root}index.html#practicals",
        }
    target = s.target
    if target.startswith("doi://"):
        return {
            "kind": "ref",
            "text": target[6:],
            "url": "https://doi.org/" + target[6:],
        }
    if target.startswith("arxiv://"):
        return {
            "kind": "ref",
            "text": "arXiv:" + target[8:],
            "url": "https://arxiv.org/abs/" + target[8:],
        }
    if target.startswith(("http://", "https://")):
        return {"kind": "ref", "text": target, "url": target}
    if target.startswith("<") and ">" in target:
        rest = target.split(">", 1)[1].strip()
        return {"kind": "ref", "text": rest or target, "url": None}
    return {"kind": "ref", "text": target, "url": None}


def question_json(q: Question, links: list[dict], unchecked: bool) -> dict:
    d = {
        "id": q.id,
        "c": q.category,
        "d": q.difficulty,
        "t": q.type,
        "q": to_html(q.question),
        "a": [
            {
                "h": to_html(a.text, inline=True),
                **({"ok": True} if a.correct else {}),
                **({"why": to_html(a.why, inline=True)} if a.why else {}),
            }
            for a in q.answers
        ],
    }
    if q.explanation:
        d["e"] = to_html(q.explanation)
    if links:
        d["s"] = links
    if unchecked:
        d["u"] = True
    return d


def page_data(
    course: Course,
    site: Site,
    s: QuizSettings,
    bank: Bank,
    targets: Targets,
    decks_dir: str = "slides",
) -> dict:
    """What the page gets: its questions, categories, lectures."""
    depth = len([p for p in s.url.strip("/").split("/") if p])
    root = "../" * depth
    decks = decks_in(course, site)
    lectures = {lec.id: lec for lec in course.lectures_in(site)}
    by_lecture = categories_of_lectures(course, site)
    show_unchecked = s.shows_unchecked(site)
    cats, questions = [], []
    for c in bank.categories:
        lecture = by_lecture.get(c.id) or c.lecture
        if (
            lecture
            and lecture not in lectures
            and any(lec.id == lecture for lec in course.lectures)
        ):
            continue  # a lecture the site leaves out (dev)
        qs = [q for q in c.questions if q.practice and (q.checked or show_unchecked)]
        if not qs:
            continue
        cats.append({"id": c.id, "title": c.title, "lecture": lecture, "n": len(qs)})
        for q in qs:
            links = [source_link(x, targets, decks, root, decks_dir) for x in q.sources]
            questions.append(question_json(q, links, not q.checked))
    order = [lec.id for lec in course.lectures_in(site)]
    return {
        "version": 1,
        "key": str(course.data.get("id") or course.root.name),
        "title": course.pages.get("title") or course.data.get("title"),
        "built": _dt.date.today().isoformat(),
        "dev": bool(site.dev),
        "scale": s.scale.names,
        "lectures": [
            {"id": i, "title": lectures[i].title or i}
            for i in order
            if any(c["lecture"] == i for c in cats)
        ],
        "categories": cats,
        "questions": questions,
        "home": f"{root}index.html",
    }


def render_page(data: dict) -> str:
    tpl = (
        resources.files("nalk_quiz").joinpath("static/practice.html").read_text("utf-8")
    )
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    # inside <script>: no "</" that would close it
    payload = payload.replace("</", "<\\/")
    return (
        tpl.replace("{{KATEX}}", KATEX)
        .replace("{{TITLE}}", html.escape(data.get("title") or "Quiz"))
        .replace("{{DATA}}", payload)
    )


def write_page(
    course: Course, site: Site, out: Path, decks_dir: str = "slides"
) -> Path | None:
    """Writes the page in `out` (the site's root): out/<quiz.url>/index.html;
    None when the course has no quiz, or none for this site."""
    s = settings(course)
    if s is None or not s.in_site(site):
        return None
    bank = load_bank(s.root, s.scale)
    targets = scan(s.slides, s.practicals)
    data = page_data(course, site, s, bank, targets, decks_dir)
    if not data["questions"]:
        return None  # nothing for this site (yet): no page
    dest = out / s.url / "index.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(render_page(data), encoding="utf-8")
    return dest
