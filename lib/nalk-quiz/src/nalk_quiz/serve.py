"""The editor: `nalk quiz serve`, a local web server (127.0.0.1) to review,
correct and write questions. Every request reads the files again (they may
change in an editor meanwhile); every change is written at once (writer.py:
comments and layout kept).

API (JSON):

    GET    /api/bank                     the categories, the questions (each
                                         as written: `raw`), their problems,
                                         the sources' targets
    POST   /api/preview  {raw}           the question as the students see it
    POST   /api/questions {category, raw, after?}      a new question
    PUT    /api/questions/<id> {category, raw, force?} saved (moved if its
                                         category changed); refused with its
                                         errors unless `force`
    DELETE /api/questions/<id>
    POST   /api/categories {id, title, lecture?}       a new file
"""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

import yaml
from aiohttp import web

from . import writer
from .bank import ID_RE, Bank, Problem, load_bank, parse_question
from .page import question_json, source_link
from .settings import QuizSettings
from .targets import scan


class Editor:
    def __init__(self, course, s: QuizSettings):
        self.course = course
        self.s = s

    # ------------------------------------------------------------ state
    def bank(self) -> Bank:
        return load_bank(self.s.root, self.s.scale)

    def raw_questions(self, path: Path) -> list:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            return []
        return data.get("questions") or [] if isinstance(data, dict) else []

    def state(self) -> dict:
        bank = self.bank()
        targets = scan(self.s.slides, self.s.practicals)
        problems: dict[str, list[dict]] = {}
        for p in bank.problems:
            m = re.search(r"\(([^()]+)\)$", p.where)
            key = m.group(1) if m else ""
            problems.setdefault(key, []).append(
                {"message": p.message, "error": p.error}
            )
        for q in bank:
            for src in q.sources:
                why = (
                    targets.resolve(src)
                    if (
                        (src.kind != "slides" or targets.modules)
                        and (src.kind != "practical" or targets.notebooks)
                    )
                    else None
                )
                if why:
                    problems.setdefault(q.id, []).append(
                        {"message": why, "error": True}
                    )
        questions = []
        for c in bank.categories:
            raws = self.raw_questions(c.file)
            for q in c.questions:
                questions.append(
                    {
                        "id": q.id,
                        "category": c.id,
                        "file": c.file.name,
                        "raw": raws[q.index] if q.index < len(raws) else q.to_json(),
                        "problems": problems.get(q.id, []),
                    }
                )
        return {
            "scale": self.s.scale.names,
            "lectures": [
                {"id": lec.id, "title": lec.title or lec.id}
                for lec in self.course.lectures
            ],
            "categories": [
                {
                    "id": c.id,
                    "title": c.title,
                    "lecture": c.lecture,
                    "file": c.file.name,
                }
                for c in bank.categories
            ],
            "questions": questions,
            "fileProblems": problems.get("", []),
            "targets": targets.completions(),
        }

    def validate(self, raw: dict, category: str) -> tuple[list[Problem], object]:
        problems: list[Problem] = []
        q = parse_question(raw, category, self.s.scale, raw.get("id", "?"), problems)
        if q is not None:
            targets = scan(self.s.slides, self.s.practicals)
            for src in q.sources:
                why = targets.resolve(src)
                if why:
                    problems.append(Problem(q.id, why))
        return problems, q

    def where(self, qid: str):
        for c in self.bank().categories:
            for q in c.questions:
                if q.id == qid:
                    return c, q
        return None, None


def _problems(ps: list[Problem]) -> list[dict]:
    return [{"message": p.message, "error": p.error} for p in ps]


def make_app(course, s: QuizSettings) -> web.Application:
    ed = Editor(course, s)
    routes = web.RouteTableDef()

    @routes.get("/")
    async def index(_req):
        page = (
            resources.files("nalk_quiz")
            .joinpath("static/editor.html")
            .read_text("utf-8")
        )
        from .page import KATEX

        return web.Response(
            text=page.replace("{{KATEX}}", KATEX), content_type="text/html"
        )

    @routes.get("/api/bank")
    async def bank(_req):
        return web.json_response(ed.state())

    @routes.post("/api/preview")
    async def preview(req):
        body = await req.json()
        raw = body.get("raw") or {}
        problems, q = ed.validate(raw, body.get("category") or "?")
        if q is None:
            return web.json_response({"problems": _problems(problems)})
        targets = scan(s.slides, s.practicals)
        from .page import decks_in

        decks = decks_in(course, course.site("dev"))
        links = [source_link(x, targets, decks, "/", "slides") for x in q.sources]
        return web.json_response(
            {
                "question": question_json(q, links, not q.checked),
                "problems": _problems(problems),
            }
        )

    @routes.post("/api/questions")
    async def create(req):
        body = await req.json()
        raw, cid = body.get("raw") or {}, body.get("category")
        cat = ed.bank().category(cid)
        if cat is None:
            return web.json_response({"error": f"no category {cid!r}"}, status=400)
        if not ID_RE.match(str(raw.get("id", ""))):
            return web.json_response(
                {"error": "an id is needed (letters, digits, - _ . :)"}, status=400
            )
        if raw["id"] in ed.bank().questions:
            return web.json_response(
                {"error": f"id {raw['id']!r} already used"}, status=409
            )
        writer.add_question(cat.file, raw, after=body.get("after"))
        return web.json_response({"ok": True})

    @routes.put("/api/questions/{qid}")
    async def update(req):
        qid = req.match_info["qid"]
        body = await req.json()
        raw, cid = body.get("raw") or {}, body.get("category")
        cat, q = ed.where(qid)
        if q is None:
            return web.json_response({"error": f"no question {qid!r}"}, status=404)
        if str(raw.get("id")) != qid:
            return web.json_response(
                {
                    "error": "the id of a question does not change (students' progress, exams)"
                },
                status=400,
            )
        problems, _ = ed.validate(raw, cid)
        errors = [p for p in problems if p.error]
        if errors and not body.get("force"):
            return web.json_response(
                {"saved": False, "problems": _problems(problems)}, status=422
            )
        target = ed.bank().category(cid) if cid and cid != cat.id else None
        if cid and cid != cat.id and target is None:
            return web.json_response({"error": f"no category {cid!r}"}, status=400)
        if target is not None:
            writer.add_question(target.file, raw)
            writer.delete_question(cat.file, qid)
        else:
            writer.update_question(cat.file, qid, raw)
        return web.json_response({"saved": True, "problems": _problems(problems)})

    @routes.delete("/api/questions/{qid}")
    async def delete(req):
        qid = req.match_info["qid"]
        cat, q = ed.where(qid)
        if q is None:
            return web.json_response({"error": f"no question {qid!r}"}, status=404)
        return web.json_response({"deleted": writer.delete_question(cat.file, qid)})

    @routes.post("/api/categories")
    async def category(req):
        body = await req.json()
        cid = str(body.get("id") or "")
        if not re.match(r"^[a-z0-9][a-z0-9_-]*$", cid):
            return web.json_response(
                {"error": "a category id: a-z, 0-9, - and _"}, status=400
            )
        path = s.root / f"{cid}.yaml"
        if path.exists() or ed.bank().category(cid):
            return web.json_response({"error": f"category {cid!r} exists"}, status=409)
        writer.new_file(
            path, cid, body.get("title") or cid, body.get("lecture") or None
        )
        return web.json_response({"ok": True})

    app = web.Application()
    app.add_routes(routes)
    return app


def serve(course, s: QuizSettings, port: int = 8770, host: str = "127.0.0.1") -> None:
    web.run_app(make_app(course, s), host=host, port=port, print=lambda *_: None)
