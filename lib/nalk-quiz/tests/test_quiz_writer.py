import yaml

from nalk_quiz import writer
from nalk_quiz.bank import load_bank

TEXT = """\
# a comment kept
category: {id: colours, title: Colours}
questions:
  - id: c1
    difficulty: 1   # easy
    question: |
      Which colour is
      the sky?
    answers:
      - {text: Blue, correct: true}
      - {text: "Green"}
    checked: false

  - id: c2
    type: single
    question: Grass?
    answers:
      - {text: Green, correct: true}
      - {text: Red}
"""


def test_round_trip_unchanged(tmp_path):
    f = tmp_path / "colours.yaml"
    f.write_text(TEXT)
    for q in yaml.safe_load(TEXT)["questions"]:
        writer.update_question(f, q["id"], q)
    assert f.read_text() == TEXT


def test_update_minimal(tmp_path):
    f = tmp_path / "colours.yaml"
    f.write_text(TEXT)
    q = yaml.safe_load(TEXT)["questions"][0]
    q["checked"] = True
    q["answers"].append({"text": "Grey", "why": "on a cloudy day"})
    q["sources"] = [{"slides": "colours:sky"}]
    writer.update_question(f, "c1", q)
    text = f.read_text()
    assert "# a comment kept" in text and "difficulty: 1   # easy" in text
    assert "checked: true" in text
    assert (
        '      - {text: "Green"}\n      - {text: Grey, why: on a cloudy day}\n' in text
    )
    bank = load_bank(tmp_path)
    (c1, c2) = list(bank)
    assert c1.checked and c1.sources[0].target == "colours:sky"
    assert [a.text for a in c1.answers] == ["Blue", "Green", "Grey"]
    assert "Which colour is\nthe sky?" == c1.question


def test_add_move_delete(tmp_path):
    f = tmp_path / "colours.yaml"
    f.write_text(TEXT)
    other = tmp_path / "shapes.yaml"
    writer.new_file(other, "shapes", "Shapes", "lec-1")
    new = {
        "id": "c3",
        "difficulty": 2,
        "question": "Line one\nline two",
        "answers": [{"text": "A", "correct": True}, {"text": "B"}],
        "checked": False,
    }
    writer.add_question(f, new, after="c1")
    assert [q.id for q in load_bank(tmp_path).category("colours").questions] == [
        "c1",
        "c3",
        "c2",
    ]
    value = writer.delete_question(f, "c3")
    writer.add_question(other, value)
    bank = load_bank(tmp_path)
    assert not bank.errors, bank.problems
    assert [q.id for q in bank.category("shapes").questions] == ["c3"]
    assert bank.category("shapes").lecture == "lec-1"
    assert "c3" not in f.read_text()
    assert "question: |\n" in other.read_text()
