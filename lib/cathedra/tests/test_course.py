"""The core's course model (cathedra.course), and the former variants
(cathedra.variants, now cathedra.sites: see test_sites.py)."""

from __future__ import annotations

import pytest

from cathedra.course import Course, find_course_file, load_course
from cathedra.variants import DEV, PRODUCTION, Audience, State, Variant, strip_dev

COURSE = """
lang: fr
practical:
  solution: false
lectures:
  - id: one
    title: One
    practicals:
      - a
      - {id: b, solution: true}
      - {id: c, dev: true}
  - id: two
    title: Two
    dev: true
    practicals:
      - d
      - {id: e, optional: true, solution: false}
  - title: Three (a PDF)
    externalPdf: pdf/three.pdf
"""


@pytest.fixture
def course(tmp_path):
    f = tmp_path / "course.yaml"
    f.write_text(COURSE)
    return Course.load(f)


def test_lectures_and_practicals(course, tmp_path):
    assert course.root == tmp_path.resolve() and course.lang == "fr"
    assert [lec.id for lec in course.lectures] == ["one", "two", None]
    assert course.practical_order() == ["a", "b", "c", "d", "e"]
    e = course.practicals()[-1]
    assert e.optional and e.lecture.id == "two"


def test_dev_practicals_of_dev_lectures(course):
    # a dev lecture holds back its practicals; a practical can be dev alone
    assert course.dev_practicals() == ["c", "d", "e"]
    assert [p.id for p in course.practicals(PRODUCTION)] == ["a", "b"]
    assert len(course.practicals(DEV)) == 5
    assert [lec.id for lec in course.lectures_in(PRODUCTION)] == ["one", None]


def test_solution_release_course_default_and_override(course, tmp_path):
    assert course.released_solutions() == ["b"]
    # the course-wide default: every practical not saying otherwise
    f = tmp_path / "other.yaml"
    f.write_text(
        COURSE.replace("solution: false\nlectures", "solution: true\nlectures")
    )
    other = Course.load(f)
    assert other.solution_default
    assert other.released_solutions() == ["a", "b", "c", "d"]  # e says false


def test_groups_as_written(course):
    groups = course.practical_groups()
    assert [g["title"] for g in groups] == ["One", "Two"]
    assert groups[0]["names"][1] == {"id": "b", "solution": True}


def test_reload_on_change(tmp_path):
    f = tmp_path / "course.yaml"
    f.write_text("lectures: [{id: x}]\n")
    assert [lec.id for lec in Course.load(f).lectures] == ["x"]
    f.write_text("lectures: [{id: y}, {id: z}]\n")
    import os

    os.utime(f, (1, 1))  # another mtime than the first read's
    assert [lec.id for lec in Course.load(f).lectures] == ["y", "z"]


def test_find_course_file(tmp_path, monkeypatch):
    for v in ("CATHEDRA_COURSE", "SLIDES_SCHEDULE"):
        monkeypatch.delenv(v, raising=False)
    (tmp_path / "course.yaml").write_text("lectures: []\n")
    sub = tmp_path / "slides" / "src"
    sub.mkdir(parents=True)
    monkeypatch.chdir(sub)
    assert find_course_file() == (tmp_path / "course.yaml").resolve()
    other = tmp_path / "other.yaml"
    other.write_text("lang: fr\n")
    monkeypatch.setenv("SLIDES_SCHEDULE", str(other))
    assert find_course_file() == other.resolve()
    assert load_course().lang == "fr"
    # without a file: an empty course in the working directory
    monkeypatch.delenv("SLIDES_SCHEDULE")
    assert load_course(search=False).lectures == []


def test_variants_are_the_default_sites():
    assert PRODUCTION == Variant.site(False) and PRODUCTION.name == "main"
    assert DEV == Variant.site(True) and DEV.name == "dev"
    assert PRODUCTION.audience is Audience.STUDENT and State.DEV.value == "dev"
    assert DEV.dev and not PRODUCTION.dev
    assert PRODUCTION.includes({"id": "x"}) and not PRODUCTION.includes({"dev": True})
    assert DEV.includes({"dev": True}) and not PRODUCTION.includes(True)
    data = {"a": [{"dev": True}, {"x": [1, {"dev": 1}]}]}
    assert PRODUCTION.keep(data) == strip_dev(data) == {"a": [{"x": [1]}]}
    assert DEV.keep(data) is data
