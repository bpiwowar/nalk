"""The course site's pages: links, `dev` filtering, templates."""

import pytest

from nalk.site import relurl
from nalk.sites import strip_dev
from nalk_slides.site_pages import environment


def test_relurl_from_root_page():
    assert relurl("slides/lecture-1/", "index.html") == "slides/lecture-1/"
    assert (
        relurl("slides/lecture-1/#/intro", "index.html") == "slides/lecture-1/#/intro"
    )
    assert relurl("practical/local/a.ipynb", "index.html") == "practical/local/a.ipynb"


def test_relurl_from_sub_directory():
    assert relurl("./", "slides/index.html") == "../"
    assert relurl("index.html", "slides/index.html") == "../index.html"
    assert relurl("slides/pdf/a.pdf", "slides/index.html") == "pdf/a.pdf"
    assert relurl("practical/", "slides/index.html") == "../practical/"


def test_relurl_leaves_absolute_links():
    for url in ("https://example.org/x", "/abs/path", "#anchor", "mailto:a@b.c"):
        assert relurl(url, "slides/index.html") == url


def test_strip_dev_at_any_depth():
    sched = {
        "lectures": [
            {"id": "a", "extra": ["x", {"id": "y", "tags": ["dev"]}]},
            {"id": "b", "tags": "dev"},
        ],
        "other": {"items": [{"tags": ["dev"]}, {"tags": ["fc"]}]},
    }
    assert strip_dev(sched) == {
        "lectures": [{"id": "a", "extra": ["x"]}],
        "other": {"items": [{"tags": ["fc"]}]},
    }


def test_course_template_extends_builtin(tmp_path, monkeypatch):
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "index.html").write_text(
        '{% extends "nalk/index.html" %}'
        "{% block after_lectures %}<p>{{ schedule.motto }}"
        '{{ (data.things or [{"k": 1}]) | index_by("k") | list }}</p>{% endblock %}'
    )
    monkeypatch.setenv("NALK_COURSE", str(tmp_path / "course.yaml"))
    sched = {"motto": "hello", "pages": {"templates": "templates"}}
    html = (
        environment(sched)
        .get_template("index.html")
        .render(
            lectures=[],
            schedule=sched,
            data={},
            site={"dev": False, "live": False},
            t={"title": "T", "lectures": "L"},
            lang="en",
            url=lambda u: u,
        )
    )
    assert "<h1>L</h1>" in html and "<p>hello[1]</p>" in html


def test_site_decks_option_leaves_deck_arguments_alone():
    """`site --decks` (a directory) is not the decks argument of `pdf`,
    `snapshots`… (they once shared a name, and the last one won)."""
    from typer.testing import CliRunner

    from nalk.cli import load_plugins

    app = load_plugins()

    runner = CliRunner()
    for cmd in ("snapshots", "pdf", "check"):
        r = runner.invoke(app, [cmd, "--help"])
        assert r.exit_code == 0 and "decks..." in r.output, (cmd, r.output)


def test_edit_url_links_a_schedule_file_in_vscode(tmp_path, monkeypatch):
    from nalk_slides.site_pages import edit_url

    monkeypatch.setenv("NALK_COURSE", str(tmp_path / "course.yaml"))
    target = (tmp_path / "sources" / "a.py").resolve().as_posix()
    assert edit_url("sources/a.py") == f"vscode://file{target}:1"
    assert edit_url("sources/a.py", 12).endswith("a.py:12")


def test_pages_get_the_practicals_from_the_notebooks_plugin(tmp_path, monkeypatch):
    """The installed notebooks plugin gives `data.practicals` (no manifest
    file); a `pages.data` file of that name is an error."""
    # another plugin, found through the core like any other: present in the
    # workspace, not a dependency of this package
    pytest.importorskip("nalk_notebooks")
    from nalk_slides.paths import Course
    from nalk_slides.site_pages import render_pages

    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "index.html").write_text(
        '{% extends "nalk/index.html" %}{% block after_lectures %}'
        "{% for p in data.practicals.practicals %}<p>{{ p.name }}: "
        "{{ url(data.practicals.baseUrl ~ p.files[0].path) }}</p>{% endfor %}"
        "{% endblock %}"
    )
    src = tmp_path / "pratical" / "sources"
    src.mkdir(parents=True)
    (tmp_path / "pratical" / "pyproject.toml").write_text("[tool.nalk-notebooks]\n")
    header = "# ---\n# jupyter:\n#   metadata:\n#     practical_name: {}\n# ---\n"
    (src / "first.py").write_text(header.format("First steps"))
    (src / "next.py").write_text(header.format("Next"))
    sched = {
        "pages": {"templates": "templates"},
        "lectures": [
            {"id": "l1", "practicals": ["first", {"id": "next", "tags": ["dev"]}]}
        ],
    }
    monkeypatch.setenv("NALK_COURSE", str(tmp_path / "course.yaml"))
    page = render_pages(Course(tmp_path), sched, {})["index.html"]
    assert "<p>First steps: practical/local/first.ipynb</p>" in page
    assert "Next" not in page
    page = render_pages(Course(tmp_path), sched, {}, dev=True)["index.html"]
    assert "<p>Next: practical/local/next.ipynb</p>" in page

    (tmp_path / "p.json").write_text('{"baseUrl": "", "practicals": []}')
    sched["pages"]["data"] = {"practicals": "p.json"}
    with pytest.raises(ValueError, match="practicals"):
        render_pages(Course(tmp_path), sched, {})


def test_outline_marks_decks_some_sites_leave_out():
    from nalk_slides.outline import only_on
    from nalk_slides.site import decks

    sched = {
        "sites": {"main": {}, "dev": {"include": "all"}},
        "lectures": [
            {"id": "a", "slides": [{"deck": "a"}]},
            {"id": "b", "tags": ["dev"], "slides": [{"deck": "b"}]},
        ],
    }
    a, b = decks(sched)
    assert only_on(sched, a) == ""
    assert only_on(sched, b) == "  (dev only)"
