from pathlib import Path

from nalk_quiz.bank import load_bank
from nalk_quiz.settings import Scale
from nalk_quiz.stats import counts
from nalk_quiz.targets import check_sources, scan

GOOD = """\
category: {id: colours, title: Colours, lecture: lecture-1}
questions:
  - id: col-1
    difficulty: 1
    question: Which colour is the sky on a clear day?
    answers:
      - {text: Blue, correct: true}
      - {text: Green, why: "that is grass"}
    sources:
      - slides: colours:sky
      - practical: paint:mixing
      - ref: doi://10.0000/example
    checked: true
  - id: col-2
    type: multiple
    difficulty: 3
    question: Which are primary colours (RGB)?
    answers:
      - {text: Red, correct: true}
      - {text: Green, correct: true}
      - {text: Purple}
    exam: only
    origin: llm
"""


def write(tmp: Path, name: str, text: str) -> Path:
    p = tmp / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def test_load_good(tmp_path):
    write(tmp_path / "quiz", "colours.yaml", GOOD)
    bank = load_bank(tmp_path / "quiz", Scale.parse(5))
    assert not bank.errors, bank.problems
    q1, q2 = list(bank)
    assert q1.category == "colours" and q1.correct == [0] and q1.checked
    assert q1.answers[1].why == "that is grass"
    assert [s.kind for s in q1.sources] == ["slides", "practical", "ref"]
    assert q2.type == "multiple" and q2.correct == [0, 1]
    assert not q2.practice and q2.examinable and q2.origin == "llm"
    c = counts(bank)
    assert c[("colours", 1)]["exam"] == 1
    assert c[("colours", 3)]["all"] == 1 and c[("colours", 3)]["exam"] == 0


def test_problems(tmp_path):
    bad = """\
questions:
  - id: dup
    difficulty: 9
    question: Q?
    answers: [{text: A, correct: true}, {text: B, correct: true}]
  - id: dup
    difficulty: 1
    question: Q2?
    answers: [{text: A}, {text: B}]
"""
    write(tmp_path, "x.yaml", bad)
    bank = load_bank(tmp_path, Scale.parse(3))
    msgs = " | ".join(p.message for p in bank.errors)
    assert "difficulty 9" in msgs
    assert "2 correct answers" in msgs
    assert "no correct answer" in msgs
    assert "already used" in msgs
    assert bank.categories[0].id == "x"  # the file's name


def test_scale_names():
    s = Scale.parse(["easy", "medium", "hard"])
    assert list(s.levels) == [1, 2, 3] and s.name(2) == "medium"


def test_sources_resolve(tmp_path):
    write(tmp_path / "quiz", "colours.yaml", GOOD)
    src = tmp_path / "slides" / "src"
    write(
        src / "modules" / "colours",
        "colours.typ",
        '#module-meta(\n  id: "colours",\n)\n== Colours\n=== The sky <colours:sky>\n',
    )
    write(
        src / "lectures" / "lecture-1",
        "lecture-1.typ",
        '#include "/src/modules/colours/colours.typ"\n',
    )
    nb = tmp_path / "pratical" / "sources"
    write(nb, "paint.py", '# %% [markdown] anchor="mixing"\n# ## Mixing\n')
    t = scan(src, nb)
    assert t.notebooks["paint"] == {"mixing": "Mixing"}
    assert t.modules["colours"].decks == ["lecture-1"]
    assert t.labels["colours:sky"] == "colours"
    bank = load_bank(tmp_path / "quiz")
    assert check_sources(bank, t) == []
    # a broken anchor
    write(nb, "paint.py", "# %% [markdown]\n")
    t = scan(src, nb)
    (p,) = check_sources(bank, t)
    assert "mixing" in p.message
