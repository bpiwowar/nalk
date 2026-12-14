"""Exams: a copy per student, each its own random sample of questions with
the same profile (as many questions of each category and difficulty), then
the papers to print and, once scanned, the marks (scan.py).

An exam is a directory with `exam.yaml`::

    id: llm-2027-01            # in the QR codes: one exam's sheets are not
                               # mistaken for another's
    title: Large Language Models — final exam
    date: 2027-01-15
    seed: 2027                 # the same seed, the same copies
    copies: 130                # how many (else: the roster's size + spares)
    roster: students.csv       # the students (a column `id`; `name`
                               # optional): the scan checks the numbers
    spares: 10
    studentId: {digits: 8}     # the student number's digits (bubbles)
    shuffleQuestions: true
    shuffleAnswers: true
    duplex: false              # each copy, and its answer sheet, starting
                               # on a new sheet of paper (two-sided printing)
    instructions: |            # Markdown, on the subject's first page
      No documents allowed...
    draws:                     # each copy: `count` questions of the
                               # categories, of the difficulties
      - {category: attention, difficulty: 1, count: 2}
      - {categories: [quantization, lora], difficulty: [2, 3], count: 3}
    scoring:
      correct: 1               # a question answered right
      wrong: -0.25             # answered wrong
      blank: 0                 # not answered
      multiple: exact          # several right answers: exact (all or
                               # nothing), or partial (each box right counts
                               # 1/n of correct, each wrong one 1/n of wrong)
    scan: {ticked: 0.40, blank: 0.12}   # a box's fill (dark share of its
                               # inside) from which it is ticked, up to which
                               # it is blank (in between: to review)

`nalk quiz exam sample DIR` draws the copies into DIR/copies.json (once:
the copies may already be printed; --force to draw again); `nalk quiz exam
build DIR` writes DIR/build/: subjects.pdf, sheets.pdf, print.pdf (each
copy's subject then its answer sheet), corrige.pdf, layout.json (where each
box of the answer sheets is, for the scan).
"""

from __future__ import annotations

import csv
import datetime as _dt
import hashlib
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .bank import Bank, Question

LETTERS = "ABCDEFGHIJ"


class ExamError(Exception):
    pass


@dataclass
class Draw:
    categories: list[str]
    difficulties: list[int] | None  # None: any
    count: int

    def matches(self, q: Question) -> bool:
        return q.category in self.categories and (
            self.difficulties is None or q.difficulty in self.difficulties
        )

    def describe(self) -> str:
        d = (
            "any"
            if self.difficulties is None
            else ",".join(map(str, self.difficulties))
        )
        return f"{self.count} × {'/'.join(self.categories)} (difficulty {d})"


@dataclass
class Scoring:
    correct: float = 1.0
    wrong: float = 0.0
    blank: float = 0.0
    multiple: str = "exact"


@dataclass
class Spec:
    dir: Path
    id: str
    title: str
    seed: int | str
    draws: list[Draw]
    copies: int
    date: str | None = None
    roster: Path | None = None
    digits: int = 8
    shuffle_questions: bool = True
    shuffle_answers: bool = True
    duplex: bool = False
    instructions: str | None = None
    scoring: Scoring = field(default_factory=Scoring)
    allow_unchecked: bool = False
    #: a box's fill (0 to 1) from which it is ticked, up to which it is blank
    ticked: float = 0.40
    blank: float = 0.12

    @property
    def copies_file(self) -> Path:
        return self.dir / "copies.json"

    @property
    def build_dir(self) -> Path:
        return self.dir / "build"


def read_roster(path: Path) -> list[dict]:
    """The students: rows with `id` (and `name`), from a CSV file (`,` or `;`)."""
    text = path.read_text(encoding="utf-8-sig")
    dialect = csv.Sniffer().sniff(text.splitlines()[0] if text else ",", ",;\t")
    rows = list(csv.DictReader(text.splitlines(), dialect=dialect))
    if rows and "id" not in rows[0]:
        raise ExamError(f"{path.name}: a column `id` (the student numbers) is needed")
    out = []
    for r in rows:
        sid = (r.get("id") or "").strip()
        if sid:
            out.append({"id": sid, "name": (r.get("name") or "").strip()})
    return out


def _levels(value) -> list[int] | None:
    if value is None or value == "any":
        return None
    if isinstance(value, int):
        return [value]
    if isinstance(value, list) and all(isinstance(v, int) for v in value):
        return value
    raise ExamError(f"difficulty: a level, a list of levels or `any`, not {value!r}")


def load_spec(path: Path) -> Spec:
    d = path if path.is_dir() else path.parent
    f = d / "exam.yaml"
    if not f.is_file():
        raise ExamError(f"no {f}")
    data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    for key in ("id", "draws"):
        if key not in data:
            raise ExamError(f"{f.name}: `{key}` is needed")
    draws = []
    for i, r in enumerate(data["draws"]):
        cats = r.get("categories") or ([r["category"]] if r.get("category") else [])
        if not cats or not isinstance(r.get("count"), int) or r["count"] < 1:
            raise ExamError(f"draws #{i + 1}: categories (or category) and a count ≥ 1")
        draws.append(
            Draw([str(c) for c in cats], _levels(r.get("difficulty")), r["count"])
        )
    roster = d / data["roster"] if data.get("roster") else None
    copies = data.get("copies")
    if copies is None:
        if roster is None:
            raise ExamError("`copies`, or a `roster` (copies: its size + `spares`)")
        copies = len(read_roster(roster)) + int(data.get("spares", 0))
    sc = data.get("scoring") or {}
    scoring = Scoring(
        float(sc.get("correct", 1)),
        float(sc.get("wrong", 0)),
        float(sc.get("blank", 0)),
        str(sc.get("multiple", "exact")),
    )
    if scoring.multiple not in ("exact", "partial"):
        raise ExamError("scoring.multiple: exact or partial")
    return Spec(
        dir=d,
        id=str(data["id"]),
        title=str(data.get("title") or data["id"]),
        seed=data.get("seed", data["id"]),
        draws=draws,
        copies=int(copies),
        date=str(data["date"]) if data.get("date") else None,
        roster=roster,
        digits=int((data.get("studentId") or {}).get("digits", 8)),
        shuffle_questions=bool(data.get("shuffleQuestions", True)),
        shuffle_answers=bool(data.get("shuffleAnswers", True)),
        duplex=bool(data.get("duplex", False)),
        instructions=data.get("instructions"),
        scoring=scoring,
        allow_unchecked=bool(data.get("allowUnchecked", False)),
        ticked=float((data.get("scan") or {}).get("ticked", 0.40)),
        blank=float((data.get("scan") or {}).get("blank", 0.12)),
    )


# ------------------------------------------------------------------ sampling
def digest(q: Question) -> str:
    """What a copy depends on: the text, the answers, which are right."""
    d = q.to_json()
    d.pop("checked", None)
    return hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()[:12]


def pools(
    spec: Spec, bank: Bank, allow_unchecked: bool = False
) -> list[list[Question]]:
    allow = allow_unchecked or spec.allow_unchecked
    qs = [q for q in bank if q.examinable and (q.checked or allow)]
    return [[q for q in qs if d.matches(q)] for d in spec.draws]


def check_feasible(spec: Spec, ps: list[list[Question]]) -> list[str]:
    problems = []
    for d, p in zip(spec.draws, ps):
        if len(p) < d.count:
            problems.append(f"{d.describe()}: only {len(p)} question(s) to draw from")
    # draws sharing questions: their union must hold their counts
    for i, (d, p) in enumerate(zip(spec.draws, ps)):
        ids = {q.id for q in p}
        group = [j for j, pj in enumerate(ps) if ids & {q.id for q in pj}]
        union = {q.id for j in group for q in ps[j]}
        need = sum(spec.draws[j].count for j in group)
        if group[0] == i and len(union) < need:
            problems.append(
                f"draws {', '.join(str(j + 1) for j in group)} share questions: "
                f"{len(union)} for {need}"
            )
    return problems


def sample(spec: Spec, bank: Bank, allow_unchecked: bool = False) -> dict:
    """The copies: each draw deals its questions out over the copies in
    turn (a shuffled pool, shuffled again once dealt), so that every question
    is used about as often; a copy never gets a question twice."""
    ps = pools(spec, bank, allow_unchecked)
    problems = check_feasible(spec, ps)
    if problems:
        raise ExamError("not enough questions:\n  " + "\n  ".join(problems))
    decks: list[list[Question]] = []
    rngs = []
    for j, p in enumerate(ps):
        rng = random.Random(f"{spec.seed}/draw/{j}")
        deck = sorted(p, key=lambda q: q.id)
        rng.shuffle(deck)
        decks.append(deck)
        rngs.append(rng)
    copies = []
    used_ids: set[str] = set()
    for k in range(1, spec.copies + 1):
        chosen: list[Question] = []
        taken: set[str] = set()
        for j, d in enumerate(spec.draws):
            for _ in range(d.count):
                deck = decks[j]
                pick = next((q for q in deck if q.id not in taken), None)
                if pick is None:  # all dealt, or all already in this copy
                    deck = sorted(ps[j], key=lambda q: q.id)
                    rngs[j].shuffle(deck)
                    decks[j] = deck
                    pick = next(q for q in deck if q.id not in taken)
                decks[j].remove(pick)
                if not decks[j]:
                    decks[j] = []
                chosen.append(pick)
                taken.add(pick.id)
        rng = random.Random(f"{spec.seed}/copy/{k}")
        if spec.shuffle_questions:
            rng.shuffle(chosen)
        items = []
        for q in chosen:
            order = list(range(len(q.answers)))
            if spec.shuffle_answers:
                rng.shuffle(order)
            items.append({"id": q.id, "answers": order})
        used_ids |= taken
        copies.append({"copy": k, "questions": items})
    questions = bank.questions
    return {
        "exam": spec.id,
        "seed": spec.seed,
        "sampled": _dt.datetime.now().isoformat(timespec="seconds"),
        "draws": [d.describe() for d in spec.draws],
        "questions": {i: digest(questions[i]) for i in sorted(used_ids)},
        "copies": copies,
    }


def write_copies(spec: Spec, data: dict, force: bool = False) -> Path:
    f = spec.copies_file
    if f.exists() and not force:
        raise ExamError(
            f"{f} exists (its copies may be printed already): --force to draw again"
        )
    f.write_text(
        json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return f


def read_copies(spec: Spec) -> dict:
    f = spec.copies_file
    if not f.is_file():
        raise ExamError(f"no {f}: `nalk quiz exam sample` first")
    return json.loads(f.read_text(encoding="utf-8"))


def changed_questions(copies: dict, bank: Bank) -> list[str]:
    """The questions changed (or gone) since the copies were drawn."""
    qs = bank.questions
    return [
        i for i, dg in copies["questions"].items() if i not in qs or digest(qs[i]) != dg
    ]


def usage(copies: dict) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in copies["copies"]:
        for q in c["questions"]:
            out[q["id"]] = out.get(q["id"], 0) + 1
    return out


# -------------------------------------------------------------------- papers
#: the answer sheets' layout (mm): Python decides what goes on each page
SHEET = {
    "rows_first": 22,  # answer rows on a copy's first sheet page (ID grid above)
    "rows_next": 34,  # on the following ones
    "columns": 3,
}


def correct_letters(q: Question, order: list[int]) -> list[int]:
    """The positions (0 = A) of the right answers, in the copy's order."""
    return [pos for pos, orig in enumerate(order) if q.answers[orig].correct]


def paper_data(spec: Spec, copies: dict, bank: Bank) -> dict:
    """What the Typst template gets (exam.typ)."""
    qs = bank.questions
    missing = [i for i in copies["questions"] if i not in qs]
    if missing:
        raise ExamError(f"questions gone from the bank: {', '.join(missing)}")
    out_copies = []
    width = max(
        (len(qs[q["id"]].answers) for c in copies["copies"] for q in c["questions"]),
        default=4,
    )
    for c in copies["copies"]:
        items = []
        for n, item in enumerate(c["questions"], 1):
            q = qs[item["id"]]
            items.append(
                {
                    "n": n,
                    "id": q.id,
                    "multiple": q.type == "multiple",
                    "text": q.question,
                    "answers": [q.answers[i].text for i in item["answers"]],
                    "correct": correct_letters(q, item["answers"]),
                }
            )
        # the sheet's pages: rows of `columns` questions
        per_first = SHEET["rows_first"] * SHEET["columns"]
        per_next = SHEET["rows_next"] * SHEET["columns"]
        pages, start = [], 0
        while start < len(items) or not pages:
            cap = per_first if not pages else per_next
            pages.append([start, min(len(items), start + cap)])
            start += cap
        out_copies.append({"copy": c["copy"], "questions": items, "sheet": pages})
    used = sorted({q["id"] for c in copies["copies"] for q in c["questions"]})
    return {
        "exam": {
            "id": spec.id,
            "title": spec.title,
            "date": spec.date,
            "instructions": spec.instructions,
            "digits": spec.digits,
            "width": width,
            "columns": SHEET["columns"],
            "duplex": spec.duplex,
        },
        "copies": out_copies,
        "bank": [
            {
                "id": i,
                "category": qs[i].category,
                "difficulty": qs[i].difficulty,
                "multiple": qs[i].type == "multiple",
                "text": qs[i].question,
                "answers": [a.text for a in qs[i].answers],
                "correct": qs[i].correct,
                "why": [a.why for a in qs[i].answers],
                "explanation": qs[i].explanation,
            }
            for i in sorted(
                used, key=lambda i: (qs[i].category, qs[i].difficulty or 0, i)
            )
        ],
    }


PARTS = ("subjects", "sheets", "print", "corrige")


def build(spec: Spec, bank: Bank, parts=PARTS, log=print) -> dict[str, Path]:
    """Writes the PDFs and layout.json in spec.build_dir."""
    from importlib import resources

    from nalk_typst.engine import Compiler

    copies = read_copies(spec)
    data = paper_data(spec, copies, bank)
    out = spec.build_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / "data.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )
    tpl = resources.files("nalk_quiz").joinpath("static/exam.typ").read_text("utf-8")
    (out / "exam.typ").write_text(tpl, encoding="utf-8")
    written: dict[str, Path] = {}
    for part in parts:
        comp = Compiler(
            out, out / "exam.typ", inputs={"part": part, "data": "data.json"}
        ).compile()
        for d in comp.warnings:
            log(f"warning: {d.text}")
        if not comp.ok:
            raise ExamError("\n".join(d.text for d in comp.errors))
        pdf = out / f"{part}.pdf"
        pdf.write_bytes(comp.pdf())
        written[part] = pdf
        if part == "sheets":
            layout = sheet_layout(comp, spec)
            lf = out / "layout.json"
            lf.write_text(json.dumps(layout, indent=1) + "\n", encoding="utf-8")
            written["layout"] = lf
        log(f"{pdf.relative_to(spec.dir)}: {comp.num_pages} page(s)")
    return written


def sheet_layout(comp: Any, spec: Spec) -> dict:
    """Where everything of each answer-sheet page is, from the template's
    metadata (<quiz-box>, <quiz-marker>, <quiz-page>): positions in pt from
    the page's top-left corner."""
    items = comp.query("<quiz-layout>")
    pages: dict[int, dict] = {}
    for it in items:
        p = pages.setdefault(it["page"], {"boxes": [], "markers": []})
        kind = it["kind"]
        if kind == "page":
            p.update(copy=it["copy"], sheet=it["sheet"], width=it["w"], height=it["h"])
        elif kind == "marker":
            p["markers"].append({k: it[k] for k in ("id", "x", "y", "w", "h")})
        else:
            p["boxes"].append({k: v for k, v in it.items() if k != "page"})
    out = []
    for n in sorted(pages):
        p = pages[n]
        p["pdfPage"] = n
        out.append(p)
    return {"exam": spec.id, "unit": "pt", "pages": out}
