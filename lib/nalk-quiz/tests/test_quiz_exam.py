import json
import os
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from nalk_quiz.bank import load_bank
from nalk_quiz.exam import ExamError, load_spec, sample, usage, write_copies
from nalk_quiz.grade import grade, score_question, status, write_outputs


def bank_dir(tmp_path: Path) -> Path:
    """Made-up questions: 2 categories × 2 difficulties × 4 questions."""
    d = tmp_path / "quiz"
    d.mkdir()
    for cat in ("shapes", "colours"):
        qs = []
        for diff in (1, 2):
            for i in range(4):
                qs.append(
                    f"  - id: {cat}-{diff}-{i}\n"
                    f"    difficulty: {diff}\n"
                    f"    question: {cat} {diff} {i}?\n"
                    "    answers: [{text: right, correct: true}, {text: no}, {text: neither}]\n"
                    "    checked: true\n"
                )
        (d / f"{cat}.yaml").write_text("questions:\n" + "".join(qs))
    return d


def exam_dir(tmp_path: Path, copies=12, extra="") -> Path:
    e = tmp_path / "exam"
    e.mkdir(exist_ok=True)
    (e / "exam.yaml").write_text(
        f"id: t\nseed: 7\ncopies: {copies}\n{extra}"
        "draws:\n"
        "  - {category: shapes, difficulty: 1, count: 2}\n"
        "  - {category: colours, difficulty: [1, 2], count: 3}\n"
        "scoring: {correct: 1, wrong: -0.5}\n"
    )
    return e


def test_sample_profile(tmp_path):
    bank = load_bank(bank_dir(tmp_path))
    spec = load_spec(exam_dir(tmp_path))
    data = sample(spec, bank)
    qs = bank.questions
    for c in data["copies"]:
        ids = [q["id"] for q in c["questions"]]
        assert len(ids) == len(set(ids)) == 5
        prof = Counter((qs[i].category, qs[i].difficulty == 1) for i in ids)
        assert prof[("shapes", True)] == 2
        assert sum(v for (cat, _), v in prof.items() if cat == "colours") == 3
        for q in c["questions"]:
            assert sorted(q["answers"]) == [0, 1, 2]
    # every shapes-1 question used 6 times (12 copies × 2 / 4): dealt evenly
    use = usage(data)
    assert {use[f"shapes-1-{i}"] for i in range(4)} == {6}
    # reproducible
    again = sample(spec, bank)
    assert again["copies"] == data["copies"]
    write_copies(spec, data)
    with pytest.raises(ExamError):
        write_copies(spec, data)  # never overwritten unasked


def test_not_enough(tmp_path):
    bank = load_bank(bank_dir(tmp_path))
    e = exam_dir(tmp_path)
    (e / "exam.yaml").write_text(
        "id: t\ncopies: 2\ndraws:\n  - {category: shapes, difficulty: 2, count: 5}\n"
    )
    with pytest.raises(ExamError, match="only 4"):
        sample(load_spec(e), bank)


def test_scoring(tmp_path):
    spec = load_spec(exam_dir(tmp_path, extra="scan: {ticked: 0.5}\n"))
    assert score_question(spec, {1}, {1}, 3, False) == (1, "right")
    assert score_question(spec, {0}, {1}, 3, False) == (-0.5, "wrong")
    assert score_question(spec, set(), {1}, 3, False) == (0, "blank")
    assert spec.ticked == 0.5
    assert status(0.6, 0.5, 0.1) == "ticked"
    assert status(0.3, 0.5, 0.1) == "doubtful"
    assert status(0.05, 0.5, 0.1) == "blank"


def fake_readings(spec, data, layout_pages, ticks):
    pages = []
    for c in data["copies"]:
        boxes = [
            {
                "kind": "id",
                "col": col,
                "value": v,
                "fill": 1.0 if str(v) == "4321"[col] else 0.0,
            }
            for col in range(4)
            for v in range(10)
        ]
        for n, q in enumerate(c["questions"], 1):
            for a in range(3):
                boxes.append(
                    {
                        "kind": "answer",
                        "q": n,
                        "a": a,
                        "id": q["id"],
                        "fill": ticks(c["copy"], n, a),
                    }
                )
        pages.append(
            {
                "source": "x.pdf",
                "index": c["copy"] - 1,
                "copy": c["copy"],
                "sheet": 1,
                "boxes": boxes,
                "image": "",
                "crops": {},
            }
        )
        layout_pages.append({"copy": c["copy"], "sheet": 1})
    return {"exam": spec.id, "pages": pages}


def test_grade(tmp_path):
    bank = load_bank(bank_dir(tmp_path))
    spec = load_spec(exam_dir(tmp_path, copies=2, extra="studentId: {digits: 4}\n"))
    data = sample(spec, bank)
    write_copies(spec, data)
    right = {
        (c["copy"], n): q["answers"].index(0)  # the right answer is the bank's first
        for c in data["copies"]
        for n, q in enumerate(c["questions"], 1)
    }

    def ticks(copy, n, a):
        if copy == 1:
            return 1.0 if a == right[(copy, n)] else 0.0
        if n == 1:
            return 0.25  # doubtful
        return 1.0 if a == (right[(copy, n)] + 1) % 3 else 0.0  # all wrong

    layout = []
    scan = spec.dir / "scan"
    scan.mkdir()
    (scan / "readings.json").write_text(
        json.dumps(fake_readings(spec, data, layout, ticks))
    )
    spec.build_dir.mkdir()
    (spec.build_dir / "layout.json").write_text(json.dumps({"pages": layout}))
    results, general = grade(spec, bank, scan)
    r1, r2 = results
    assert r1.score == 5 and r1.right == 5 and r1.student == "4321"
    assert r2.wrong == 4 and r2.blank == 1 and r2.score == -2
    kinds = sorted(i.kind for r in results for i in r.issues)
    assert kinds == ["box", "student", "student"]  # doubtful box, 4321 twice
    write_outputs(spec, bank, scan, results, general)
    assert (scan / "results.csv").read_text().count("4321") == 2


@pytest.mark.skipif(
    not os.environ.get("NALK_QUIZ_SCAN") or not shutil.which("uv"),
    reason="NALK_QUIZ_SCAN=1: builds papers, fakes scans and reads them (uv, OpenCV)",
)
def test_scan_end_to_end(tmp_path):
    here = Path(__file__).parent
    bank = load_bank(bank_dir(tmp_path))
    spec = load_spec(exam_dir(tmp_path, copies=3, extra="studentId: {digits: 4}\n"))
    write_copies(spec, sample(spec, bank))
    from nalk_quiz.exam import build

    build(spec, bank, ["sheets"], log=lambda m: None)
    d = json.loads((spec.build_dir / "data.json").read_text())
    key = {
        c["copy"]: {q["n"]: q["correct"] for q in c["questions"]} for c in d["copies"]
    }
    plan = {
        "1": {
            "student": "1234",
            "answers": {str(n): v for n, v in key[1].items()},
            "skew": 1.5,
        },
        "2": {
            "student": "5678",
            "answers": {"1": [(key[2][1][0] + 1) % 3]},
            "rotate": 180,
            "skew": -2,
        },
        "3": {"student": "9012", "light": {"1": key[3][1]}},
    }
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    scans = tmp_path / "scans.pdf"
    subprocess.run(
        [
            "uv",
            "run",
            "--quiet",
            "--script",
            str(here / "make_scans.py"),
            str(spec.build_dir / "sheets.pdf"),
            str(spec.build_dir / "layout.json"),
            str(tmp_path / "plan.json"),
            str(scans),
        ],
        check=True,
    )
    script = here.parent / "src" / "nalk_quiz" / "scan_sheets.py"
    out = spec.dir / "scan"
    subprocess.run(
        [
            "uv",
            "run",
            "--quiet",
            "--script",
            str(script),
            "read",
            str(spec.build_dir / "layout.json"),
            str(out),
            str(scans),
        ],
        check=True,
    )
    results, _ = grade(spec, bank, out)
    by = {r.copy: r for r in results}
    assert by[1].student == "1234" and by[1].right == 5
    assert by[2].student == "5678" and by[2].wrong == 1 and by[2].blank == 4
    assert by[3].student == "9012" and [i.kind for i in by[3].issues] == ["box"]
