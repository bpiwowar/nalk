"""What builds on what (deps.py), on a made-up course."""

from pathlib import Path

import pytest

from nalk_slides import deps, deps_page
from nalk_slides.paths import Course

IMPORT = '#import "/common/course.typ": *\n'


def write(root: Path, decks: dict[str, list[str]], modules: dict[str, str]) -> Course:
    for name, text in modules.items():
        f = root / "modules" / name / f"{name}.typ"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(IMPORT + text)
    for name, included in decks.items():
        f = root / "lectures" / name / f"{name}.typ"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(
            IMPORT + "".join(f'#include "/modules/{m}/{m}.typ"\n' for m in included)
        )
    return Course(root)


def graph(course: Course, *decks: str, sites=None) -> deps.Graph:
    lectures = [{"id": d, "title": d, "slides": [{"deck": d}]} for d in decks]
    if "extra" in decks:
        lectures[decks.index("extra")]["tags"] = ["dev"]
    sched = {"lectures": lectures}
    if sites:
        sched["sites"] = sites
    return deps.build(course, sched)


def statuses(g: deps.Graph) -> dict[tuple[str, str], str]:
    return {(e.kind, e.target): e.status for e in g.edges}


def meta(id: str, *prereqs: str) -> str:
    ids = "".join(f'"{p}", ' for p in prereqs)
    return f'#module-meta(id: "{id}", prereqs: ({ids}))\n'


CLOUDS = meta("clouds") + "=== Drops <clouds:drops>\n"


def test_order_holds(course_dir):
    rain = meta("rain", "clouds") + '=== Rain\n#needs("clouds:drops")\n'
    course = write(
        course_dir,
        {"one": ["clouds"], "two": ["rain"]},
        {"clouds": CLOUDS, "rain": rain},
    )
    g = graph(course, "one", "two")
    assert statuses(g) == {("prereq", "clouds"): "ok", ("needs", "clouds:drops"): "ok"}
    assert not deps.report(g, strict=True)


def test_later_warns_and_strict_fails(course_dir, capsys):
    rain = meta("rain") + '=== Rain\n#needs("clouds:drops")\n'
    course = write(
        course_dir,
        {"one": ["rain"], "two": ["clouds"]},
        {"clouds": CLOUDS, "rain": rain},
    )
    g = graph(course, "one", "two")
    assert statuses(g) == {("needs", "clouds:drops"): "later"}
    assert "introduced later, in lecture 2" in g.edges[0].message
    assert not deps.report(g)
    assert "warning: " in capsys.readouterr().out
    assert deps.report(g, strict=True)


def test_later_in_the_same_module(course_dir):
    text = meta("clouds") + '=== A\n#needs("clouds:b")\n=== B <clouds:b>\n'
    g = graph(write(course_dir, {"one": ["clouds"]}, {"clouds": text}), "one")
    # one module: not a cycle
    assert statuses(g) == {("needs", "clouds:b"): "later"}


def test_unknown_and_computed_are_errors(course_dir):
    rain = meta("rain", "nowhere") + '#let x = "clouds"\n=== Rain\n#needs(x)\n'
    g = graph(write(course_dir, {"one": ["rain"]}, {"rain": rain}), "one")
    assert statuses(g) == {("prereq", "nowhere"): "unknown", ("needs", "?"): "computed"}
    assert deps.report(g)


def test_cycle_between_modules(course_dir):
    modules = {"clouds": meta("clouds", "rain"), "rain": meta("rain", "clouds")}
    g = graph(write(course_dir, {"one": ["clouds", "rain"]}, modules), "one")
    assert statuses(g) == {("prereq", "rain"): "cycle", ("prereq", "clouds"): "ok"}
    assert "clouds -> rain -> clouds" in g.edges[0].message


def test_unscheduled(course_dir):
    modules = {"clouds": CLOUDS, "rain": meta("rain", "clouds")}
    g = graph(write(course_dir, {"one": ["rain"]}, modules), "one")
    assert statuses(g) == {("prereq", "clouds"): "unscheduled"}


@pytest.mark.parametrize(("number", "status"), [(2, "ok"), (3, "number")])
def test_see_checks_the_number_not_the_order(course_dir, number, status):
    rain = meta("rain") + f'=== Rain\n#see("clouds", lecture: {number})\n'
    course = write(
        course_dir,
        {"one": ["rain"], "two": ["clouds"]},
        {"clouds": CLOUDS, "rain": rain},
    )
    assert statuses(graph(course, "one", "two")) == {("see", "clouds"): status}


def test_missing_from_a_site(course_dir):
    course = write(
        course_dir,
        {"extra": ["clouds"], "two": ["rain"]},
        {"clouds": CLOUDS, "rain": meta("rain", "clouds")},
    )
    sites = {"main": {}, "dev": {"include": "all"}}
    g = graph(course, "extra", "two", sites=sites)
    assert statuses(g) == {("prereq", "clouds"): "site"}


def test_note_on_an_optional_target(course_dir):
    clouds = CLOUDS + '#slide-type("optional")\n'
    rain = meta("rain") + '=== Rain\n#needs("clouds:drops")\n'
    course = write(
        course_dir, {"one": ["clouds", "rain"]}, {"clouds": clouds, "rain": rain}
    )
    (edge,) = graph(course, "one").edges
    assert edge.status == "ok"
    assert "optional" in edge.note


def test_comments_and_code_are_not_declarations(course_dir):
    text = meta("clouds") + '=== A\n// #needs("x")\n```typ\n#needs("y")\n```\n'
    g = graph(write(course_dir, {"one": ["clouds"]}, {"clouds": text}), "one")
    assert g.edges == []


def test_missed(course_dir):
    g = graph(write(course_dir, {"one": ["clouds"]}, {"clouds": CLOUDS}), "one")
    (line,) = deps.missed(g, {"needs": [{"needs": ["rain"]}]}, "one")
    assert "<rain> is computed" in line


@pytest.mark.parametrize("slides", [False, True])
def test_page(course_dir, slides):
    rain = meta("rain") + '=== Rain & wind\n#needs("clouds:drops")\n'
    course = write(
        course_dir,
        {"one": ["rain"], "two": ["clouds"]},
        {"clouds": CLOUDS, "rain": rain},
    )
    g = graph(course, "one", "two")
    html = deps_page.render(g, slides, {}, course_dir / "out", "/_events")
    assert "<svg" in html
    assert "bad" in html
    assert "Rain & wind" not in html  # escaped
