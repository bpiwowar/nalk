"""Marks from the scanned sheets (scan_sheets.py's readings.json): what each
box says, the student of each copy, the score; what a person must look at.

A box is ticked (fill ≥ `ticked`), blank (≤ `blank`), or doubtful (in
between: a light mark, a box half covered with correction fluid): the
doubtful ones, the student numbers that are unreadable, unknown (not in the
roster) or found twice, and the copies with a sheet page missing go to the
review (EXAM/scan/review.html), each with its picture.

The corrections (EXAM/scan/corrections.yaml) win over what was read::

    copies:
      12:
        student: "21401234"      # the student number, read by a person
        answers: {5: [A, C], 7: []}   # question -> the boxes ticked
      31: {absent: true}         # a copy to leave out (a spare, spoilt)

Outputs, in EXAM/scan/: results.csv (a line per copy: student, score, how
many right / wrong / blank, what is left to review), details.csv (a line
per question of each copy), marks.json (for the annotated copies).
"""

from __future__ import annotations

import csv
import html
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .bank import Bank
from .exam import LETTERS, Spec, read_copies, read_roster

TICKED = 0.40  # the defaults (exam.yaml's `scan:`)
BLANK = 0.12


@dataclass
class Issue:
    copy: int | None
    kind: str  # box, student, page, sheet
    message: str
    images: list[str] = field(default_factory=list)
    snippet: str = ""


@dataclass
class CopyResult:
    copy: int
    student: str | None = None
    student_read: str | None = None
    name: str = ""
    answers: dict[int, list[int]] = field(default_factory=dict)  # q -> ticked
    doubtful: dict[int, list[int]] = field(default_factory=dict)
    score: float = 0.0
    right: int = 0
    wrong: int = 0
    blank: int = 0
    pages: dict[int, dict] = field(default_factory=dict)  # sheet -> reading
    issues: list[Issue] = field(default_factory=list)
    absent: bool = False


def status(fill: float, ticked: float = TICKED, blank: float = BLANK) -> str:
    return "ticked" if fill >= ticked else "blank" if fill <= blank else "doubtful"


def letters(xs) -> str:
    return "".join(LETTERS[i] for i in sorted(xs))


def parse_letters(v) -> list[int]:
    if v is None:
        return []
    if isinstance(v, str):
        v = list(v.replace(",", "").replace(" ", ""))
    return sorted({LETTERS.index(str(x).upper()) for x in v})


def score_question(
    spec: Spec, ticked: set[int], correct: set[int], n_answers: int, multiple: bool
):
    """(points, outcome: right | wrong | blank)."""
    sc = spec.scoring
    if not ticked:
        return sc.blank, "blank"
    if ticked == correct:
        return sc.correct, "right"
    if multiple and sc.multiple == "partial" and correct:
        good = len(ticked & correct) / len(correct)
        bad = len(ticked - correct) / len(correct)
        return max(sc.wrong, good * sc.correct + bad * sc.wrong), "wrong"
    return sc.wrong, "wrong"


def _boxes(spec: Spec, res: CopyResult) -> dict[int, list[tuple[int, str]]]:
    """The answers ticked or doubtful (in `res`); the student number's
    boxes, by column."""
    id_cols: dict[int, list[tuple[int, str]]] = {}
    for sheet, r in sorted(res.pages.items()):
        for b in r["boxes"]:
            st = status(b["fill"], spec.ticked, spec.blank)
            if b["kind"] == "answer":
                if st == "ticked":
                    res.answers.setdefault(b["q"], []).append(b["a"])
                elif st == "doubtful":
                    res.doubtful.setdefault(b["q"], []).append(b["a"])
            elif b["kind"] == "id":
                id_cols.setdefault(b["col"], []).append((b["value"], st))
    return id_cols


def _student(res: CopyResult, id_cols, fix: dict, roster, scan_dir: Path) -> dict:
    """The student number (read, or corrected), checked against the roster;
    returns the first sheet page's reading."""
    k = res.copy
    digits, unsure = [], False
    for col in sorted(id_cols):
        ticked = [v for v, st in id_cols[col] if st == "ticked"]
        doubt = [v for v, st in id_cols[col] if st == "doubtful"]
        if len(ticked) == 1 and not doubt:
            digits.append(str(ticked[0]))
        else:
            digits.append("?")
            unsure = True
    res.student_read = "".join(digits) if id_cols else None
    res.student = (
        str(fix["student"])
        if fix.get("student")
        else (None if unsure else res.student_read)
    )
    first = res.pages.get(1) or next(iter(res.pages.values()))
    images = [scan_dir / x for x in (first.get("crops") or {}).values()]
    images = [str(p.relative_to(scan_dir)) for p in images]
    if res.student is None:
        res.issues.append(
            Issue(
                k,
                "student",
                f"student number unreadable ({res.student_read})",
                images,
                f'  {k}:\n    student: "{res.student_read}"',
            )
        )
    elif roster is not None and res.student not in roster:
        res.issues.append(
            Issue(
                k,
                "student",
                f"student number {res.student} not in the roster",
                images,
                f'  {k}:\n    student: "{res.student}"',
            )
        )
    if roster is not None and res.student in roster:
        res.name = roster[res.student]["name"]
    return first


def _answers(res: CopyResult, fix: dict, first: dict) -> None:
    """The corrections; the doubtful boxes left, to review."""
    k = res.copy
    for qn, v in (fix.get("answers") or {}).items():
        res.answers[int(qn)] = parse_letters(v)
        res.doubtful.pop(int(qn), None)
    for qn, boxes in sorted(res.doubtful.items()):
        ticked = res.answers.get(qn, [])
        res.issues.append(
            Issue(
                k,
                "box",
                f"question {qn}: box(es) {letters(boxes)} doubtful (read as ticked: {letters(ticked) or 'none'})",
                [first.get("image", "")] if first.get("image") else [],
                f"  {k}:\n    answers: {{{qn}: [{', '.join(LETTERS[i] for i in sorted(set(ticked) | set(boxes)))}]}}",
            )
        )


def _score(spec: Spec, res: CopyResult, c: dict, qs: dict) -> None:
    for n, item in enumerate(c["questions"], 1):
        q = qs.get(item["id"])
        if q is None:
            continue
        correct = {
            pos for pos, orig in enumerate(item["answers"]) if q.answers[orig].correct
        }
        pts, outcome = score_question(
            spec,
            set(res.answers.get(n, [])),
            correct,
            len(q.answers),
            q.type == "multiple",
        )
        res.score += pts
        setattr(res, outcome, getattr(res, outcome) + 1)


def _read_copy(spec, res, c, fix, roster, qs, scan_dir) -> None:
    id_cols = _boxes(spec, res)
    first = _student(res, id_cols, fix, roster, scan_dir)
    _answers(res, fix, first)
    _score(spec, res, c, qs)


def grade(
    spec: Spec, bank: Bank, scan_dir: Path
) -> tuple[list[CopyResult], list[Issue]]:
    readings = json.loads((scan_dir / "readings.json").read_text())
    copies = {c["copy"]: c for c in read_copies(spec)["copies"]}
    layout = json.loads((spec.build_dir / "layout.json").read_text())
    sheets_of: dict[int, set[int]] = {}
    for p in layout["pages"]:
        sheets_of.setdefault(p["copy"], set()).add(p["sheet"])
    corr_file = scan_dir / "corrections.yaml"
    corrections = (
        (yaml.safe_load(corr_file.read_text()) or {}).get("copies", {})
        if corr_file.exists()
        else {}
    )
    corrections = {int(k): v or {} for k, v in corrections.items()}
    roster = {r["id"]: r for r in read_roster(spec.roster)} if spec.roster else None
    qs = bank.questions
    general: list[Issue] = []

    results: dict[int, CopyResult] = {}
    for r in readings["pages"]:
        if "error" in r:
            general.append(
                Issue(
                    None,
                    "sheet",
                    f"{Path(r['source']).name} page {r['index'] + 1}: {r['error']}",
                )
            )
            continue
        res = results.setdefault(r["copy"], CopyResult(r["copy"]))
        if r["sheet"] in res.pages:
            general.append(
                Issue(
                    r["copy"],
                    "sheet",
                    f"copy {r['copy']}: sheet page {r['sheet']} scanned twice (the last one is kept)",
                )
            )
        res.pages[r["sheet"]] = r

    for k, res in sorted(results.items()):
        c = copies.get(k)
        fix = corrections.get(k, {})
        if fix.get("absent"):
            res.absent = True
            continue
        if c is None:
            general.append(Issue(k, "sheet", f"copy {k} is not in copies.json"))
            continue
        missing = sorted(sheets_of.get(k, set()) - set(res.pages))
        if missing:
            res.issues.append(Issue(k, "page", f"sheet page(s) {missing} not scanned"))
        _read_copy(spec, res, c, fix, roster, qs, scan_dir)

    # students found twice, or missing
    by_student: dict[str, list[int]] = {}
    for res in results.values():
        if res.student and not res.absent:
            by_student.setdefault(res.student, []).append(res.copy)
    for sid, ks in by_student.items():
        if len(ks) > 1:
            for k in ks:
                results[k].issues.append(
                    Issue(
                        k,
                        "student",
                        f"student number {sid} also on copies {[x for x in ks if x != k]}",
                        [],
                        f'  {k}:\n    student: "{sid}"',
                    )
                )
    if roster is not None:
        for sid, row in roster.items():
            if sid not in by_student:
                general.append(
                    Issue(
                        None,
                        "student",
                        f"no copy for student {sid} {row['name']}".strip(),
                    )
                )
    return [results[k] for k in sorted(results)], general


def write_outputs(
    spec: Spec,
    bank: Bank,
    scan_dir: Path,
    results: list[CopyResult],
    general: list[Issue],
) -> dict:
    copies = {c["copy"]: c for c in read_copies(spec)["copies"]}
    qs = bank.questions
    maxi = None
    with open(scan_dir / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "student",
                "name",
                "copy",
                "score",
                "max",
                "right",
                "wrong",
                "blank",
                "to_review",
            ]
        )
        for r in results:
            if r.absent:
                continue
            maxi = (
                len(copies[r.copy]["questions"]) * spec.scoring.correct
                if r.copy in copies
                else None
            )
            w.writerow(
                [
                    r.student or "",
                    r.name,
                    r.copy,
                    round(r.score, 3),
                    maxi,
                    r.right,
                    r.wrong,
                    r.blank,
                    len(r.issues),
                ]
            )
    with open(scan_dir / "details.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["copy", "student", "n", "question", "ticked", "correct"])
        for r in results:
            if r.absent or r.copy not in copies:
                continue
            for n, item in enumerate(copies[r.copy]["questions"], 1):
                q = qs.get(item["id"])
                correct = [
                    pos
                    for pos, orig in enumerate(item["answers"])
                    if q and q.answers[orig].correct
                ]
                w.writerow(
                    [
                        r.copy,
                        r.student or "",
                        n,
                        item["id"],
                        letters(r.answers.get(n, [])),
                        letters(correct),
                    ]
                )
    # the annotated copies' marks
    marks = {"copies": {}}
    for r in results:
        if r.absent or r.copy not in copies:
            continue
        c = copies[r.copy]
        pages = {}
        for sheet, reading in r.pages.items():
            on_page = {b["q"] for b in reading["boxes"] if b["kind"] == "answer"}
            ms = []
            for n, item in enumerate(c["questions"], 1):
                if n not in on_page or item["id"] not in qs:
                    continue
                q = qs[item["id"]]
                correct = {
                    pos
                    for pos, orig in enumerate(item["answers"])
                    if q.answers[orig].correct
                }
                ticked = set(r.answers.get(n, []))
                for a in ticked | correct:
                    ms.append(
                        {
                            "q": n,
                            "a": a,
                            "status": "right"
                            if a in ticked and a in correct
                            else "wrong"
                            if a in ticked
                            else "missed",
                        }
                    )
            header = (
                f"{r.score:g} / {len(c['questions']) * spec.scoring.correct:g}"
                if sheet == 1
                else ""
            )
            pages[sheet] = {"image": reading["image"], "marks": ms, "header": header}
        marks["copies"][r.copy] = {"pages": pages}
    (scan_dir / "marks.json").write_text(json.dumps(marks))
    write_review(scan_dir, results, general)
    return marks


def write_review(
    scan_dir: Path, results: list[CopyResult], general: list[Issue]
) -> None:
    issues = general + [i for r in results for i in r.issues]
    snippets = [i.snippet for i in issues if i.snippet]
    parts = [
        "<!DOCTYPE html><meta charset=utf-8><title>Scan review</title>",
        "<style>body{font:14px system-ui;max-width:60rem;margin:auto;padding:1rem}"
        ".i{border:1px solid #ddd;border-radius:6px;padding:.6rem;margin:.6rem 0}"
        "img{max-width:100%;border:1px solid #eee;margin-top:.4rem}pre{background:#f5f5f7;padding:.6rem}</style>",
        f"<h1>Scan review: {len(issues)} item(s)</h1>",
        "<p>Fix them in <code>corrections.yaml</code> (next to this page), then "
        "<code>nalk quiz exam grade</code>. A start, to edit:</p>",
        "<pre>" + html.escape("copies:\n" + "\n".join(snippets)) + "</pre>"
        if snippets
        else "",
    ]
    for i in issues:
        imgs = "".join(
            f'<br><img src="{html.escape(p)}" loading=lazy>' for p in i.images if p
        )
        parts.append(
            f"<div class=i><b>{'copy ' + str(i.copy) if i.copy else 'scan'}</b> · {html.escape(i.kind)}: {html.escape(i.message)}{imgs}</div>"
        )
    (scan_dir / "review.html").write_text("\n".join(parts), encoding="utf-8")
