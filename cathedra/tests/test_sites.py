"""The course's sites (cathedra.sites): rules, defaults, dates, policies."""

from __future__ import annotations

import datetime as dt

import pytest
from typer.testing import CliRunner

from cathedra import cli, plugins
from cathedra import site as core_site
from cathedra.course import Course
from cathedra.kinds import Resource, SiteContext, SiteEntries
from cathedra.sites import (
    DEV_SITE,
    MAIN_SITE,
    Audience,
    Rule,
    Site,
    SiteError,
    Solutions,
    parse_sites,
    strip_dev,
    tags_of,
)

COURSE = """
practical:
  solution: false
lectures:
  - id: one
    title: One
    practicals:
      - a
      - {id: b, tags: [fc]}
      - {id: c, dev: true}
  - id: two
    title: Two
    tags: [dev]
    practicals:
      - d
      - {id: e, tags: [fc, optional]}
  - id: three
    title: Three
    tags: [fc]
    practicals:
      - f
      - {id: g, tags: [draft]}
"""


@pytest.fixture
def course(tmp_path):
    f = tmp_path / "course.yaml"
    f.write_text(COURSE)
    return Course.load(f)


def site(include, **kw) -> Site:
    return Site.parse("x", {"include": include, **kw})


def lectures(course, s):
    return [lec.id for lec in course.lectures_in(s)]


def practicals(course, s):
    return [p.id for p in course.practicals(s)]


# ------------------------------------------------------------------- rules
def test_tags_and_dev_shorthand():
    assert tags_of({"dev": True}) == {"dev"}
    assert tags_of({"tags": "fc", "dev": False}) == {"fc"}
    assert tags_of({"tags": ["a", "b"], "dev": 1}) == {"a", "b", "dev"}
    assert tags_of("name") == frozenset()
    # `dev: true` and `tags: [dev]` are the same to every rule
    for s in (MAIN_SITE, DEV_SITE, site({"tags": ["dev"]})):
        assert s.includes({"id": "x", "dev": True}) == s.includes(
            {"id": "x", "tags": ["dev"]}
        )


def test_rule_all(course):
    s = site("all")
    assert lectures(course, s) == ["one", "two", "three"]
    assert practicals(course, s) == list("abcdefg")
    assert s.dev and s.notes


def test_rule_exclude_tags_is_main(course):
    s = site({"exclude-tags": ["dev"]})
    assert lectures(course, s) == lectures(course, MAIN_SITE) == ["one", "three"]
    # c is dev itself; d and e follow their dev lecture (e's tags do not
    # name an excluded one, nor a selected one)
    assert practicals(course, s) == ["a", "b", "f", "g"]
    assert not s.dev and not s.notes


def test_rule_tags(course):
    s = site({"tags": ["fc"]})
    assert lectures(course, s) == ["three"]
    # b and e are tagged fc (e although its lecture is not in); f, g follow
    # three
    assert practicals(course, s) == ["b", "e", "f", "g"]
    assert not s.dev


def test_rule_lectures(course):
    s = site({"lectures": ["one", "two"]})
    assert lectures(course, s) == ["one", "two"]
    assert practicals(course, s) == ["a", "b", "c", "d", "e"]


def test_rules_combined(course):
    s = site({"lectures": ["one"], "tags": ["fc"], "exclude-tags": ["draft", "dev"]})
    assert lectures(course, s) == ["one", "three"]
    # c: dev, g: draft (its own tags decide); e: fc, its lecture excluded
    assert practicals(course, s) == ["a", "b", "e", "f"]
    s = site({"tags": ["fc"], "exclude-tags": ["optional"]})
    assert practicals(course, s) == ["b", "f", "g"]


def test_bad_rules():
    with pytest.raises(SiteError, match="unknown key"):
        Rule.parse({"tag": ["x"]})
    with pytest.raises(SiteError, match="`all` or a mapping"):
        Rule.parse("some")
    with pytest.raises(SiteError, match="audience"):
        Site.parse("x", {"audience": "parents"})
    with pytest.raises(SiteError, match="solutions"):
        Site.parse("x", {"solutions": "some"})


# --------------------------------------------------------------- defaults
def test_defaults_without_sites(course):
    sites = course.sites()
    assert list(sites) == ["main", "dev"]
    assert sites["main"] == MAIN_SITE and sites["dev"] == DEV_SITE
    assert course.held_back() == ["c", "d", "e"] == course.dev_practicals()
    assert course.held_back(course.site("dev")) == []
    with pytest.raises(SiteError, match="no site 'ta'"):
        course.site("ta")


def test_sites_block_overrides_and_adds():
    sites = parse_sites(
        {
            "main": {"url": "https://x.org/c/", "deploy": "h:c"},
            "ta": {"include": "all", "audience": "teacher", "solutions": "all"},
            "fc": {"include": {"tags": ["fc"]}, "lang": "fr"},
        }
    )
    assert list(sites) == ["main", "dev", "ta", "fc"]
    # main keeps its rule (no dev entry) when the block gives none
    assert (
        sites["main"].rule == MAIN_SITE.rule and sites["main"].url == "https://x.org/c/"
    )
    assert sites["main"].deploy == "h:c"
    ta = sites["ta"]
    assert ta.teacher and ta.audience is Audience.TEACHER and ta.notes
    assert ta.solutions is Solutions.ALL
    assert sites["fc"].options == {"lang": "fr"} and not sites["fc"].notes
    # a new site without `include` leaves the dev entries out
    assert Site.parse("other", {}).rule == MAIN_SITE.rule
    assert Site.parse("other", {"dev": True}).dev


# ------------------------------------------------------------------- data
def test_keep_nested_data():
    data = {
        "a": [{"dev": True}, {"x": [1, {"tags": ["dev"]}, {"tags": ["fc"]}]}],
        "b": [{"id": 1}, {"id": 2, "tags": "other"}],
    }
    assert MAIN_SITE.keep(data) == strip_dev(data)
    assert MAIN_SITE.keep(data) == {
        "a": [{"x": [1, {"tags": ["fc"]}]}],
        "b": [{"id": 1}, {"id": 2, "tags": "other"}],
    }
    assert DEV_SITE.keep(data) is data
    # a selection keeps the untagged entries, and the tagged ones it names
    fc = site({"tags": ["fc"]})
    assert fc.keep(data) == {
        "a": [{"x": [1, {"tags": ["fc"]}]}],
        "b": [{"id": 1}],
    }


def test_keep_course(course):
    fc = site({"tags": ["fc"]})
    seen = fc.keep_course(course.data)
    assert [lec["id"] for lec in seen["lectures"]] == ["three"]
    assert seen["lectures"][0]["practicals"] == ["f", {"id": "g", "tags": ["draft"]}]
    main = MAIN_SITE.keep_course(course.data)
    assert main == strip_dev(course.data)
    one = site({"lectures": ["two"]}).keep_lecture(course.data["lectures"][1])
    assert one["practicals"] == ["d", {"id": "e", "tags": ["fc", "optional"]}]


def test_setting_site_over_course():
    s = Site.parse("x", {"lang": "fr", "timing": True})
    assert s.setting({"lang": "en", "timePerSlide": 3}, "lang") == "fr"
    assert s.setting({"timePerSlide": 3}, "timePerSlide") == 3
    assert s.setting({}, "nothing", 7) == 7
    assert s.get("timing") is True and s.get("audience") == "student"


# ------------------------------------------------------------------ dates
DATED = """
practical:
  solution: 2027-02-01
lectures:
  - id: one
    practicals:
      - a
      - {id: b, solution: 2027-01-15}
      - {id: c, solution: "2027-01-20"}
      - {id: d, solution: true}
      - {id: e, solution: false}
"""


def test_solutions_released_from_a_date(tmp_path, monkeypatch):
    monkeypatch.delenv("CATHEDRA_TODAY", raising=False)
    f = tmp_path / "course.yaml"
    f.write_text(DATED)
    c = Course.load(f)
    assert c.released_solutions(c.site(today="2027-01-01")) == ["d"]
    assert c.released_solutions(c.site(today="2027-01-15")) == ["b", "d"]
    assert c.released_solutions(c.site(today=dt.date(2027, 1, 20))) == ["b", "c", "d"]
    # the course's default is a date too
    assert c.released_solutions(c.site(today="2027-02-01")) == ["a", "b", "c", "d"]
    # $CATHEDRA_TODAY, when no date is given
    monkeypatch.setenv("CATHEDRA_TODAY", "2027-01-16")
    assert c.released_solutions() == ["b", "d"]
    assert c.site().date == dt.date(2027, 1, 16)
    monkeypatch.setenv("CATHEDRA_TODAY", "soon")
    with pytest.raises(SiteError, match="CATHEDRA_TODAY"):
        c.released_solutions()


def test_solutions_policy_per_site(tmp_path, monkeypatch):
    monkeypatch.setenv("CATHEDRA_TODAY", "2027-01-01")
    f = tmp_path / "course.yaml"
    f.write_text(
        DATED
        + "sites:\n  ta: {include: all, audience: teacher, solutions: all}\n"
        + "  exam: {solutions: none}\n"
    )
    c = Course.load(f)
    assert c.released_solutions(c.site("main")) == ["d"]
    assert c.released_solutions(c.site("ta")) == list("abcde")
    assert c.released_solutions(c.site("exam")) == []


# -------------------------------------------------------------- the pages
class LecturesKind:
    name = "lectures"
    variants = ("student",)

    def resources(self, course, site):
        return [
            Resource(self.name, lec.id, lec.title, dev=lec.dev)
            for lec in course.lectures_in(site)
        ]

    def site_entries(self, ctx):
        return SiteEntries(
            variables={
                "lectures": [
                    {"id": lec.id, "title": lec.title, "url": f"{lec.id}/"}
                    for lec in ctx.course.lectures_in(ctx.site)
                ]
            }
        )


@pytest.fixture
def kinds(monkeypatch):
    class P:
        name = "p"
        kinds = [LecturesKind()]

        def register(self, app):
            pass

    monkeypatch.setattr(plugins, "_installed", [P()])


def test_pages_of_a_site(tmp_path, kinds):
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "index.html").write_text(
        '{% extends "cathedra/index.html" %}{% block after_lectures %}'
        "<p>{{ site.name }} {{ site.audience }} {{ site.solutions }} "
        "{{ site.colour }}</p>{% endblock %}"
    )
    (tmp_path / "course.yaml").write_text(
        COURSE
        + "lang: en\nindex: {lectures: Sessions}\nsite: {templates: templates}\n"
        + "sites:\n"
        + "  fc: {include: {tags: [fc]}, lang: fr, colour: blue,"
        + " index: {practicals: TP}}\n"
    )
    c = Course.load(tmp_path / "course.yaml")
    page = core_site.render_pages(SiteContext(c, c.site("fc")))["index.html"]
    assert '<html lang="fr">' in page and "<h1>Sessions</h1>" in page
    assert ">Three</a>" in page and ">One</a>" not in page
    assert "<p>fc student course blue</p>" in page


# ------------------------------------------------------------------- CLI
@pytest.fixture
def runner(tmp_path, monkeypatch, kinds):
    for v in ("CATHEDRA_COURSE", "SLIDES_SCHEDULE", "CATHEDRA_TODAY"):
        monkeypatch.delenv(v, raising=False)
    (tmp_path / "course.yaml").write_text(
        COURSE
        + "sites:\n"
        + "  main: {url: 'https://x.org/c/', deploy: 'h:www/c'}\n"
        + "  ta: {include: all, audience: teacher, solutions: all}\n"
    )
    monkeypatch.chdir(tmp_path)
    return CliRunner()


def test_cli_site_and_dev_alias(runner):
    dev = runner.invoke(cli.app, ["resources", "--dev"])
    assert dev.exit_code == 0, dev.output
    assert runner.invoke(cli.app, ["resources", "--site", "dev"]).output == dev.output
    assert "two: Two [dev]" in dev.output
    main = runner.invoke(cli.app, ["resources"]).output
    assert "two:" not in main and "one: One" in main
    r = runner.invoke(cli.app, ["resources", "--dev", "--site", "ta"])
    assert r.exit_code == 2
    r = runner.invoke(cli.app, ["resources", "--site", "nope"])
    assert r.exit_code == 2 and "no site 'nope'" in r.output


def test_cli_sites(runner):
    r = runner.invoke(cli.app, ["sites"])
    assert r.exit_code == 0, r.output
    assert r.output.splitlines() == [
        "main: include: everything except tags dev",
        "  url: https://x.org/c/",
        "  deploy: h:www/c",
        "dev: include: all",
        "ta: include: all; audience: teacher; solutions: all",
    ]
    get = ["sites", "--get"]
    assert runner.invoke(cli.app, [*get, "main", "deploy"]).output == "h:www/c\n"
    assert runner.invoke(cli.app, [*get, "dev", "url"]).output == "\n"
    assert runner.invoke(cli.app, [*get, "ta", "audience"]).output == "teacher\n"
    assert runner.invoke(cli.app, [*get, "nope", "url"]).exit_code == 2
