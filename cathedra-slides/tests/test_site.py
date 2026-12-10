"""The course site's pages: links, `dev: true` filtering, templates."""

from cathedra_slides.site_pages import environment, relurl, strip_dev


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
            {"id": "a", "extra": ["x", {"id": "y", "dev": True}]},
            {"id": "b", "dev": True},
        ],
        "other": {"items": [{"dev": True}, {"dev": False}]},
    }
    assert strip_dev(sched) == {
        "lectures": [{"id": "a", "extra": ["x"]}],
        "other": {"items": [{"dev": False}]},
    }


def test_course_template_extends_builtin(tmp_path, monkeypatch):
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "index.html").write_text(
        '{% extends "cathedra/index.html" %}'
        "{% block after_lectures %}<p>{{ schedule.motto }}"
        '{{ (data.things or [{"k": 1}]) | index_by("k") | list }}</p>{% endblock %}'
    )
    monkeypatch.setenv("SLIDES_SCHEDULE", str(tmp_path / "course.yaml"))
    sched = {"motto": "hello", "site": {"templates": "templates"}}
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

    from cathedra.cli import load_plugins

    app = load_plugins()

    runner = CliRunner()
    for cmd in ("snapshots", "pdf", "check"):
        r = runner.invoke(app, [cmd, "--help"])
        assert r.exit_code == 0 and "decks..." in r.output, (cmd, r.output)


def test_edit_url_links_a_schedule_file_in_vscode(tmp_path, monkeypatch):
    from cathedra_slides.site_pages import edit_url

    monkeypatch.setenv("SLIDES_SCHEDULE", str(tmp_path / "course.yaml"))
    target = (tmp_path / "sources" / "a.py").resolve().as_posix()
    assert edit_url("sources/a.py") == f"vscode://file{target}:1"
    assert edit_url("sources/a.py", 12).endswith("a.py:12")
