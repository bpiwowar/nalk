"""The question bank: the quiz's directory, one YAML file per category.

A file (`<root>/<category>.yaml`)::

    category: {id: attention, title: Attention, lecture: lecture-1}
    questions:
      - id: attn-scaling          # unique in the course, never changed:
                                  # students' progress, exam copies, scans
        type: single              # single (default) | multiple
        difficulty: 2             # on the course's scale (quiz.difficulty)
        question: Why are scores divided by $\\sqrt{d_k}$?   # Markdown, $math$
        answers:
          - {text: "...", correct: true}
          - {text: "...", why: "why it is wrong"}
        explanation: "..."        # shown once answered, and in the corrigé
        sources:                  # where the course says it
          - slides: attention:scaled-dot-product   # a slide's label
          - practical: attention:exercise-2        # a notebook's anchor
          - ref: doi://10.48550/arXiv.1706.03762   # as #reference
        exam: both                # both (default) | only (never practised)
                                  # | never (never in an exam)
        checked: false            # reviewed by the teacher (default: false)
        origin: llm               # llm | teacher (default)

`category` may be a bare string (its id; the file's name by default). Any
other key of a question is kept (`extra`) and written back as is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

import yaml

from .settings import Scale

TYPES = ("single", "multiple")
EXAM = ("both", "only", "never")
ORIGINS = ("teacher", "llm")
SOURCE_KINDS = ("slides", "practical", "ref")
KNOWN = {
    "id",
    "type",
    "difficulty",
    "question",
    "answers",
    "explanation",
    "sources",
    "exam",
    "checked",
    "origin",
}
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")


@dataclass
class Answer:
    text: str
    correct: bool = False
    why: str | None = None

    def to_json(self) -> dict:
        d: dict[str, Any] = {"text": self.text}
        if self.correct:
            d["correct"] = True
        if self.why:
            d["why"] = self.why
        return d


@dataclass
class Source:
    kind: str  # slides | practical | ref
    target: str

    @property
    def resource(self) -> str:
        """The deck module / notebook of a slides / practical source."""
        return self.target.split(":", 1)[0]

    @property
    def anchor(self) -> str | None:
        return self.target.split(":", 1)[1] if ":" in self.target else None

    def to_json(self) -> dict:
        return {self.kind: self.target}


@dataclass
class Question:
    id: str
    category: str
    question: str
    answers: list[Answer]
    type: str = "single"
    difficulty: int | None = None
    explanation: str | None = None
    sources: list[Source] = field(default_factory=list)
    exam: str = "both"
    checked: bool = False
    origin: str = "teacher"
    extra: dict[str, Any] = field(default_factory=dict)
    #: where it is: file, index in `questions:`
    file: Path | None = None
    index: int = 0

    @property
    def correct(self) -> list[int]:
        return [i for i, a in enumerate(self.answers) if a.correct]

    @property
    def practice(self) -> bool:
        return self.exam != "only"

    @property
    def examinable(self) -> bool:
        return self.exam != "never"

    def to_json(self) -> dict:
        """The question as the files write it (defaults left out)."""
        d: dict[str, Any] = {"id": self.id}
        if self.type != "single":
            d["type"] = self.type
        if self.difficulty is not None:
            d["difficulty"] = self.difficulty
        d["question"] = self.question
        d["answers"] = [a.to_json() for a in self.answers]
        if self.explanation:
            d["explanation"] = self.explanation
        if self.sources:
            d["sources"] = [s.to_json() for s in self.sources]
        if self.exam != "both":
            d["exam"] = self.exam
        d["checked"] = self.checked
        if self.origin != "teacher":
            d["origin"] = self.origin
        d.update(self.extra)
        return d


@dataclass
class Category:
    id: str
    title: str
    file: Path
    lecture: str | None = None
    questions: list[Question] = field(default_factory=list)


@dataclass
class Problem:
    """Something wrong in the bank: an error makes `check` fail."""

    where: str
    message: str
    error: bool = True

    def __str__(self) -> str:
        return f"{'error' if self.error else 'warning'}: {self.where}: {self.message}"


@dataclass
class Bank:
    root: Path
    categories: list[Category] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)

    def __iter__(self) -> Iterator[Question]:
        for c in self.categories:
            yield from c.questions

    @property
    def questions(self) -> dict[str, Question]:
        return {q.id: q for q in self}

    def category(self, cid: str) -> Category | None:
        return next((c for c in self.categories if c.id == cid), None)

    @property
    def errors(self) -> list[Problem]:
        return [p for p in self.problems if p.error]


# --------------------------------------------------------------------- parsing
def _bool(value, where: str, key: str, problems: list[Problem]) -> bool:
    if value is None:
        return False
    if not isinstance(value, bool):
        problems.append(Problem(where, f"{key}: true or false, not {value!r}"))
        return bool(value)
    return value


def _text(value) -> str | None:
    if value is None:
        return None
    return str(value).strip("\n") if not isinstance(value, str) else value.strip()


def _sources(raw, where: str, problems: list[Problem]) -> list[Source]:
    out = []
    if raw is None:
        return out
    if not isinstance(raw, list):
        problems.append(Problem(where, "sources: a list"))
        return out
    for s in raw:
        if isinstance(s, dict) and len(s) == 1:
            kind, target = next(iter(s.items()))
            if kind in SOURCE_KINDS and target:
                out.append(Source(kind, str(target)))
                continue
        problems.append(
            Problem(
                where,
                f"source {s!r}: one of {', '.join(k + ': ...' for k in SOURCE_KINDS)}",
            )
        )
    return out


def parse_question(
    raw: Any, category: str, scale: Scale, where: str, problems: list[Problem]
) -> Question | None:
    if not isinstance(raw, dict):
        problems.append(Problem(where, "a question is a mapping"))
        return None
    qid = raw.get("id")
    if qid is None or not ID_RE.match(str(qid)):
        problems.append(
            Problem(where, f"id {qid!r}: letters, digits, '-', '_', '.', ':'")
        )
        return None
    qid = str(qid)
    where = f"{where} ({qid})"
    answers = []
    for a in raw.get("answers") or []:
        if isinstance(a, dict) and "text" in a:
            answers.append(
                Answer(
                    _text(a["text"]) or "",
                    _bool(a.get("correct"), where, "correct", problems),
                    _text(a.get("why")),
                )
            )
        elif isinstance(a, (str, int, float)):
            answers.append(Answer(str(a)))
        else:
            problems.append(
                Problem(where, f"answer {a!r}: {{text: ..., correct: ...}}")
            )
    q = Question(
        id=qid,
        category=category,
        question=_text(raw.get("question")) or "",
        answers=answers,
        type=str(raw.get("type", "single")),
        difficulty=raw.get("difficulty"),
        explanation=_text(raw.get("explanation")),
        sources=_sources(raw.get("sources"), where, problems),
        exam=str(raw.get("exam", "both")),
        checked=_bool(raw.get("checked"), where, "checked", problems),
        origin=str(raw.get("origin", "teacher")),
        extra={k: v for k, v in raw.items() if k not in KNOWN},
    )
    validate(q, scale, where, problems)
    return q


def validate(q: Question, scale: Scale, where: str, problems: list[Problem]) -> None:
    def err(msg: str, error: bool = True):
        problems.append(Problem(where, msg, error))

    if not q.question:
        err("no question text")
    if q.type not in TYPES:
        err(f"type {q.type!r}: {' or '.join(TYPES)}")
    if q.exam not in EXAM:
        err(f"exam {q.exam!r}: one of {', '.join(EXAM)}")
    if q.origin not in ORIGINS:
        err(f"origin {q.origin!r}: one of {', '.join(ORIGINS)}")
    if len(q.answers) < 2:
        err("at least two answers")
    ncorrect = len(q.correct)
    if ncorrect == 0 and q.type == "single":
        err("no correct answer")
    if q.type == "single" and ncorrect > 1:
        err(f"{ncorrect} correct answers in a single-answer question")
    if len({a.text for a in q.answers}) != len(q.answers):
        err("two answers with the same text")
    if q.difficulty is None:
        err("no difficulty", error=False)
    elif (
        isinstance(q.difficulty, bool)
        or not isinstance(q.difficulty, int)
        or q.difficulty not in scale.levels
    ):
        err(f"difficulty {q.difficulty!r}: an integer in 1..{len(scale.names)}")


def load_file(path: Path, scale: Scale, problems: list[Problem]) -> Category | None:
    where = path.name
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        problems.append(Problem(where, f"not YAML: {e}"))
        return None
    if not isinstance(data, dict):
        problems.append(Problem(where, "a mapping with `category` and `questions`"))
        return None
    cat = data.get("category")
    if isinstance(cat, dict):
        cid = str(cat.get("id") or path.stem)
        title = str(cat.get("title") or cid)
        lecture = cat.get("lecture")
    else:
        cid = str(cat or path.stem)
        title, lecture = cid, None
    category = Category(cid, title, path, str(lecture) if lecture else None)
    raw = data.get("questions") or []
    if not isinstance(raw, list):
        problems.append(Problem(where, "questions: a list"))
        return category
    for i, r in enumerate(raw):
        q = parse_question(r, cid, scale, f"{where}#{i + 1}", problems)
        if q is not None:
            q.file, q.index = path, i
            category.questions.append(q)
    return category


def load_bank(root: Path, scale: Scale | None = None) -> Bank:
    """The questions of `root` (every `*.yaml` / `*.yml` file, by name)."""
    scale = scale or Scale()
    bank = Bank(root)
    files = sorted([*root.glob("*.yaml"), *root.glob("*.yml")])
    for f in files:
        c = load_file(f, scale, bank.problems)
        if c is not None:
            bank.categories.append(c)
    seen: dict[str, Question] = {}
    for q in bank:
        if q.id in seen:
            other = seen[q.id]
            bank.problems.append(
                Problem(
                    f"{q.file.name}#{q.index + 1}",
                    f"id {q.id!r} already used ({other.file.name}#{other.index + 1})",
                )
            )
        seen.setdefault(q.id, q)
    cats: dict[str, Category] = {}
    for c in bank.categories:
        if c.id in cats:
            bank.problems.append(
                Problem(
                    c.file.name, f"category {c.id!r} also in {cats[c.id].file.name}"
                )
            )
        cats.setdefault(c.id, c)
    return bank
