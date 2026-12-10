"""The core's pages (cathedra.site), fed by resource kinds."""

from __future__ import annotations

import json

import pytest

from cathedra import plugins
from cathedra import site as core_site
from cathedra.course import Course
from cathedra.kinds import Resource, ResourceKind, SiteContext, SiteEntries
from cathedra.sites import DEV_SITE, MAIN_SITE


class LecturesKind:
    """Gives each lecture its entries, `lec.slides` (as the slides do): the
    lectures but `three`."""

    name = "slides"
    variants = ("student",)

    def resources(self, course, site):
        return [
            Resource(self.name, lec.id, lec.title, dev=lec.dev)
            for lec in course.lectures_in(site)
        ]

    def site_entries(self, ctx):
        return SiteEntries()

    def lecture_entries(self, ctx, lectures):
        return [
            [] if lec.id == "three" else [{"deck": lec.id, "url": f"{lec.id}/"}]
            for lec in lectures
        ]


class ThingsKind:
    """Gives `data.things` (as the notebooks give `data.practicals`)."""

    name = "things"
    variants = ("student",)

    def __init__(self, files=()):
        self.files = list(files)

    def resources(self, course, site):
        return []

    def site_entries(self, ctx):
        return SiteEntries(
            data={"things": {"all": [{"id": "t1"}, {"id": "t2", "tags": "dev"}]}}
        )

    def site_files(self, course):
        return self.files


TEMPLATE = (
    '{% extends "cathedra/index.html" %}'
    "{% block after_lectures %}"
    "<p>{% for t in data.things.all %}[{{ t.id }}]{% endfor %}</p>"
    "{% endblock %}"
)


@pytest.fixture
def course(tmp_path):
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "index.html").write_text(TEMPLATE)
    (tmp_path / "course.yaml").write_text(
        "pages: {templates: templates}\n"
        "lectures:\n"
        "  - {id: one, title: One}\n"
        "  - {id: two, title: Two, tags: [dev]}\n"
        "  - {id: three, title: Three}\n"
    )
    return Course.load(tmp_path / "course.yaml")


@pytest.fixture
def kinds(monkeypatch, tmp_path):
    ks = [LecturesKind(), ThingsKind([tmp_path / "x.py"])]

    class P:
        name = "p"
        kinds = ks

        def register(self, app):
            pass

    monkeypatch.setattr(plugins, "_installed", [P()])
    return ks


def test_kinds_conform(kinds):
    assert all(isinstance(k, ResourceKind) for k in kinds)
    assert [k.name for k in plugins.kinds()] == ["slides", "things"]
    assert plugins.kind("things") is kinds[1]


def test_pages_from_kinds_production_and_dev(course, kinds):
    prod = core_site.render_pages(SiteContext(course, MAIN_SITE))
    page = prod["index.html"]
    assert '<a href="one/">One</a>' in page and "Two" not in page
    assert "<p>[t1]</p>" in page  # dev entries of a kind's data dropped
    # every lecture, with or without entries of a kind (its title alone)
    assert "<li>Three" in page and 'href="three/"' not in page
    dev = core_site.render_pages(SiteContext(course, DEV_SITE))["index.html"]
    assert '<a href="two/">Two</a>' in dev and "[dev]" in dev
    assert "<p>[t1][t2]</p>" in dev


def test_a_data_file_named_like_a_kind_entry_fails(course, kinds, tmp_path):
    (tmp_path / "things.json").write_text(json.dumps({"all": [{"id": "file"}]}))
    f = tmp_path / "course.yaml"
    f.write_text(f.read_text() + "  \n")
    data = course.data | {
        "pages": {"templates": "templates", "data": {"things": "things.json"}}
    }
    c = Course.from_dict(data, path=f)
    with pytest.raises(ValueError, match="things"):
        core_site.render_pages(SiteContext(c, MAIN_SITE))


def test_decks_redirect_and_url(course, kinds):
    ctx = SiteContext(course, MAIN_SITE, decks="slides", url="https://x.org")
    pages = core_site.render_pages(ctx)
    assert set(pages) == {"index.html", "slides/index.html"}
    assert 'url=../"' in pages["slides/index.html"]


def test_files_to_watch(course, kinds, tmp_path):
    assert core_site.kind_files(course) == [tmp_path / "x.py"]
    assert (tmp_path / "templates" / "index.html") in core_site.data_files(course)


def test_edit_url_only_live(course, kinds, tmp_path):
    (tmp_path / "templates" / "index.html").write_text(
        TEMPLATE.replace("</p>", "{{ edit_url('a.py', 3) }}</p>")
    )
    live = SiteContext(course, MAIN_SITE, live=True)
    page = core_site.render_pages(live)["index.html"]
    assert f"vscode://file{(tmp_path / 'a.py').as_posix()}:3" in page
    page = core_site.render_pages(SiteContext(course, MAIN_SITE))
    assert "vscode://" not in page["index.html"]


def test_wording_and_lang(tmp_path, kinds):
    (tmp_path / "course.yaml").write_text("lang: fr-FR\nindex: {lectures: Séances}\n")
    c = Course.load(tmp_path / "course.yaml")
    page = core_site.render_pages(SiteContext(c, MAIN_SITE))["index.html"]
    assert '<html lang="fr">' in page and "<h1>Séances</h1>" in page
    assert "<title>Cours et travaux pratiques</title>" in page
