import json
import re

from nalk.course import Course

from nalk_quiz.page import write_page
from nalk_quiz.render import to_html

BANK = """\
category: {id: colours, title: Colours, lecture: lec-1}
questions:
  - id: ok-checked
    difficulty: 1
    question: "Sky colour? </script> $x^2$"
    answers: [{text: Blue, correct: true}, {text: Green}]
    checked: true
  - id: not-checked
    difficulty: 1
    question: Grass colour?
    answers: [{text: Green, correct: true}, {text: Blue}]
  - id: exam-only
    difficulty: 2
    question: Secret?
    answers: [{text: A, correct: true}, {text: B}]
    exam: only
    checked: true
"""
LATER = """\
category: {id: later, lecture: lec-2}
questions:
  - id: later-1
    difficulty: 1
    question: Later?
    answers: [{text: A, correct: true}, {text: B}]
    checked: true
"""


def course(tmp_path):
    (tmp_path / "quiz").mkdir()
    (tmp_path / "quiz" / "colours.yaml").write_text(BANK)
    (tmp_path / "quiz" / "later.yaml").write_text(LATER)
    return Course.from_dict(
        {
            "lectures": [
                {"id": "lec-1", "title": "One"},
                {"id": "lec-2", "title": "Two", "tags": ["dev"]},
            ]
        },
        root=tmp_path,
    )


def data_of(path):
    text = path.read_text()
    m = re.search(
        r'<script type="application/json" id="quiz-data">(.*?)</script>', text, re.S
    )
    return json.loads(m.group(1))


def test_main_and_dev(tmp_path):
    c = course(tmp_path)
    main = data_of(write_page(c, c.site("main"), tmp_path / "main"))
    assert [q["id"] for q in main["questions"]] == ["ok-checked"]
    assert [x["id"] for x in main["categories"]] == ["colours"]  # lec-2 is dev
    assert not main["dev"]
    dev = data_of(write_page(c, c.site("dev"), tmp_path / "dev"))
    ids = [q["id"] for q in dev["questions"]]
    assert ids == ["ok-checked", "not-checked", "later-1"]
    assert "exam-only" not in (tmp_path / "dev" / "quiz" / "index.html").read_text()
    assert next(q for q in dev["questions"] if q["id"] == "not-checked")["u"]
    q = dev["questions"][0]
    assert q["a"][0]["ok"] and "ok" not in q["a"][1]
    assert '<span class="math"' in q["q"]


def test_no_page_without_questions(tmp_path):
    c = course(tmp_path)
    (tmp_path / "quiz" / "colours.yaml").write_text(
        BANK.replace("checked: true", "checked: false")
    )
    (tmp_path / "quiz" / "later.yaml").unlink()
    assert write_page(c, c.site("main"), tmp_path / "out") is None


def test_render_math():
    h = to_html("costs $5 or $a_1$, `$x$`", inline=True)
    assert "$5" in h and "<code>$x$</code>" in h
    assert '<span class="math" data-display="false">a_1</span>' in h


def test_dev_only(tmp_path):
    c = course(tmp_path)
    c.data["quiz"] = {"tags": ["dev"]}
    assert write_page(c, c.site("main"), tmp_path / "main") is None
    assert write_page(c, c.site("dev"), tmp_path / "dev") is not None
