"""The notebooks plugin: the kind `practicals`, `cathedra notebooks ...`, the
schedule for make (cathedra_notebooks.practicals, .plugin, .schedule)."""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from cathedra.course import Course
from cathedra.kinds import ResourceKind, SiteContext
from cathedra.sites import DEV_SITE as DEV
from cathedra.sites import MAIN_SITE as PRODUCTION
from cathedra_notebooks import practicals as pr
from cathedra_notebooks import schedule
from cathedra_notebooks.plugin import PracticalsKind, app, plugin

COURSE = """
practicals:
  solution: false
  bundle: tp-demo-uv.zip
lectures:
  - id: one
    title: Lecture one
    practicals:
      - intro
      - {id: loops, solution: true}
      - {id: draft, tags: [dev]}
  - id: two
    title: Lecture two
    tags: [dev]
    practicals:
      - {id: later, optional: true, solution: true}
"""


def source(name: str, title: str, extra: str = "") -> str:
    return (
        "# ---\n# jupyter:\n#   metadata:\n"
        f"#     practical_name: {title}\n{extra}# ---\n\n"
        f"# %% [markdown]\n# # {title}\n#\n# ## Part A\n\n# %%\nx = 1\n"
    )


@pytest.fixture
def course(tmp_path):
    (tmp_path / "course.yaml").write_text(COURSE)
    root = tmp_path / "pratical"
    (root / "sources").mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        "[project]\nname = 'x'\n[tool.cathedra-notebooks]\npip-exclude = []\n"
    )
    for name, title, extra in [
        ("intro", "Introduction", "#     practical_description: First steps\n"),
        ("loops", "Loops", ""),
        ("draft", "Draft", ""),
        ("later", "Later", ""),
        ("hidden", "Hidden", "#     publish: no\n"),
    ]:
        (root / "sources" / f"{name}.py").write_text(source(name, title, extra))
    return Course.load(tmp_path / "course.yaml")


def test_layout_discovered_from_the_legacy_table(course, tmp_path):
    lay = pr.layout(course)
    assert lay.root == (tmp_path / "pratical").resolve()
    assert lay.url == "practical/" and lay.bundle == "tp-demo-uv.zip"
    assert lay.solution_dir == "solution" and lay.exercises is None


def test_layout_root_key_and_no_practicals(tmp_path):
    (tmp_path / "course.yaml").write_text("lectures: []\n")
    assert pr.layout(Course.load(tmp_path / "course.yaml")) is None
    (tmp_path / "tp" / "src").mkdir(parents=True)
    (tmp_path / "tp" / "src" / "a.py").write_text(source("a", "A"))
    (tmp_path / "course.yaml").write_text(
        "practicals: {root: tp, sources: src, url: labs}\n"
    )
    lay = pr.layout(Course.load(tmp_path / "course.yaml"))
    assert lay.sources == (tmp_path / "tp" / "src").resolve() and lay.url == "labs/"


def ids(manifest):
    return [p["id"] for p in manifest["practicals"]]


def test_manifest_production_and_dev(course):
    prod = pr.manifest(course, PRODUCTION)
    # schedule order; dev ones (own flag, or a dev lecture's) and `publish: no`
    # left out; then the sources the schedule does not name
    assert ids(prod) == ["intro", "loops"]
    assert prod["baseUrl"] == "practical/"
    assert prod["bundles"] == [{"id": "student", "path": "tp-demo-uv.zip"}]
    files = {p["id"]: [f["path"] for f in p["files"]] for p in prod["practicals"]}
    assert files["intro"] == ["local/intro.ipynb", "colab/intro.ipynb"]
    assert files["loops"][2:] == [
        "solution/local/loops.ipynb",
        "solution/colab/loops.ipynb",
    ]
    assert prod["practicals"][0]["description"] == "First steps"
    dev = pr.manifest(course, DEV, base_url="")
    assert ids(dev) == ["intro", "loops", "draft", "later"] and dev["baseUrl"] == ""


def test_a_header_wins_over_the_course(course, tmp_path):
    f = tmp_path / "pratical" / "sources" / "loops.py"
    f.write_text(source("loops", "Loops", "#     solution: no\n"))
    f = tmp_path / "pratical" / "sources" / "intro.py"
    f.write_text(source("intro", "Intro", "#     solution: yes\n"))
    m = pr.manifest(course, PRODUCTION)
    sol = {p["id"]: any(x.get("solution") for x in p["files"]) for p in m["practicals"]}
    assert sol == {"intro": True, "loops": False}


def test_solution_bundle_only_with_a_released_solution(course, tmp_path):
    f = tmp_path / "course.yaml"
    f.write_text(COURSE.replace("bundle: tp-demo-uv.zip", "solutionBundle: s.zip"))
    m = pr.manifest(Course.load(f), PRODUCTION)
    assert {"id": "solution", "path": "s.zip"} in m["bundles"]
    f.write_text(f.read_text().replace("{id: loops, solution: true}", "loops"))
    m = pr.manifest(Course.load(f), PRODUCTION)
    assert [b["id"] for b in m["bundles"]] == ["student"]


def test_kind(course):
    [kind] = plugin.kinds
    assert isinstance(kind, PracticalsKind) and isinstance(kind, ResourceKind)
    rs = kind.resources(course, DEV)
    assert [r.id for r in rs] == ["intro", "loops", "draft", "later"]
    later = rs[-1]
    assert later.dev and later.extra == {
        "lecture": "two",
        "optional": True,
        "solution": True,
    }
    assert [s.title for s in rs[0].sections] == ["Introduction", "Part A"]
    assert rs[0].links[0].path == "practical/local/intro.ipynb"
    assert rs[0].variants == ("student", "teacher")
    entries = kind.site_entries(SiteContext(course, PRODUCTION))
    assert ids(entries.data["practicals"]) == ["intro", "loops"]
    files = kind.site_files(course)
    assert any(f.name == "intro.py" for f in files)
    # each lecture's practicals, for the pages: the site's only
    ctx = SiteContext(course, DEV)
    one, two = kind.lecture_entries(ctx, course.lectures_in(DEV))
    assert [p["id"] for p in one] == ["intro", "loops", "draft"]
    assert one[2]["dev"] and not one[0]["dev"] and one[0]["name"]
    assert two[0]["optional"] and not two[0]["dev"]  # its lecture's tag
    prod = SiteContext(course, PRODUCTION)
    (one,) = kind.lecture_entries(prod, course.lectures_in(PRODUCTION))
    assert [p["id"] for p in one] == ["intro", "loops"]


def test_site_entries_without_practicals(tmp_path):
    (tmp_path / "course.yaml").write_text("lectures: []\n")
    c = Course.load(tmp_path / "course.yaml")
    assert PracticalsKind().site_entries(SiteContext(c, PRODUCTION)).data == {}


def test_manifest_command(course, tmp_path, monkeypatch):
    monkeypatch.delenv("CATHEDRA_COURSE", raising=False)
    monkeypatch.chdir(tmp_path / "pratical")  # course.yaml found above
    r = CliRunner().invoke(app, ["manifest"])
    assert r.exit_code == 0, r.output
    m = json.loads(r.output)
    assert m["baseUrl"] == "" and ids(m) == ["intro", "loops"]
    out = tmp_path / "m.json"
    r = CliRunner().invoke(app, ["manifest", "--site", "dev", "-o", str(out)])
    assert r.exit_code == 0 and "4 practicals, written" in r.output
    r = CliRunner().invoke(app, ["schedule", "held-back"])
    assert r.output == "draft later\n"


def test_schedule_for_make(course, capsys):
    f = str(course.path)
    for args, expected in [
        ([f], "intro loops draft later"),
        (["--held-back", f], "draft later"),
        (["--solutions", f], "loops later"),
    ]:
        schedule.main(args)
        assert capsys.readouterr().out == expected + "\n"
    schedule.main(["--groups", f])
    groups = json.loads(capsys.readouterr().out)
    assert groups[1] == {
        "title": "Lecture two",
        "names": [{"id": "later", "optional": True, "solution": True}],
    }


SITES = """
sites:
  ta: {include: all, audience: teacher, solutions: all}
  one: {include: {lectures: [one]}, solutions: none}
"""


def test_schedule_per_site(course, capsys, tmp_path):
    f = tmp_path / "course.yaml"
    f.write_text(COURSE + SITES)
    for args, expected in [
        (["--held-back", "--site", "ta"], ""),
        (["--held-back", "--site", "main"], "draft later"),
        # `lectures:` alone: draft follows lecture one (no exclude-tags)
        (["--held-back", "--site", "one"], "later"),
        (["--solutions", "--site", "ta"], "intro loops draft later"),
        (["--solutions", "--site", "one"], ""),
        (["--audience", "--site", "ta"], "teacher"),
        (["--audience"], "student"),
        (["--sites"], "main\ndev\nta\none"),
    ]:
        schedule.main([*args, str(f)])
        assert capsys.readouterr().out == expected + "\n", args
    with pytest.raises(SystemExit):
        schedule.main(["--site", "nope", str(f)])


def test_solution_dates(course, tmp_path, monkeypatch):
    f = tmp_path / "course.yaml"
    f.write_text(
        COURSE.replace(
            "{id: loops, solution: true}", "{id: loops, solution: 2027-01-15}"
        )
    )
    c = Course.load(f)

    def solutions(today):
        m = pr.manifest(c, c.site(today=today))
        return [
            p["id"]
            for p in m["practicals"]
            if any(x.get("solution") for x in p["files"])
        ]

    assert solutions("2027-01-14") == [] and solutions("2027-01-15") == ["loops"]
    monkeypatch.setenv("CATHEDRA_TODAY", "2027-01-15")
    r = CliRunner().invoke(app, ["manifest", "--course", str(f)])
    assert r.exit_code == 0, r.output
    assert "solution/local/loops.ipynb" in r.output
    r = CliRunner().invoke(
        app, ["manifest", "--course", str(f), "--today", "2027-01-01"]
    )
    assert "solution/local/loops.ipynb" not in r.output


def test_teacher_site_lists_the_teacher_notebooks(course, tmp_path):
    f = tmp_path / "course.yaml"
    f.write_text(COURSE + SITES)
    c = Course.load(f)
    ta = c.site("ta")
    m = pr.manifest(c, ta)
    assert ids(m) == ["intro", "loops", "draft", "later"]
    intro = {x["path"]: x for x in m["practicals"][0]["files"]}
    # every solution (solutions: all), then the teacher notebooks
    assert list(intro) == [
        "local/intro.ipynb",
        "colab/intro.ipynb",
        "solution/local/intro.ipynb",
        "solution/colab/intro.ipynb",
        "teacher/local/intro.ipynb",
        "teacher/colab/intro.ipynb",
    ]
    assert intro["teacher/local/intro.ipynb"]["teacher"] is True
    [kind] = plugin.kinds
    links = kind.resources(c, ta)[0].links
    assert [x.variant for x in links][-2:] == ["teacher", "teacher"]
    # a students' site: no teacher notebook
    main = pr.manifest(c, c.site("main"))
    assert not any(x.get("teacher") for p in main["practicals"] for x in p["files"])
    # the same through the command (no --dev: --site dev)
    r = CliRunner().invoke(app, ["manifest", "--course", str(f), "--site", "ta"])
    assert r.exit_code == 0 and json.loads(r.output) == pr.manifest(c, ta, base_url="")
    dev = CliRunner().invoke(app, ["manifest", "--course", str(f), "--dev"])
    assert dev.exit_code == 2
