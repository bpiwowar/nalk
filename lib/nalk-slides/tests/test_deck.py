"""A deck of the made-up course: the web build, the outline, the site."""

from __future__ import annotations

import json

from typer.testing import CliRunner

from nalk_slides.build import DeckBuild, slug
from nalk_slides.engine import DeckCompiler
from nalk.cli import load_plugins
from nalk_slides.site_pages import render_pages

from conftest import FIXTURE

app = load_plugins()


def test_web_deck(course, course_dir):
    deck = DeckBuild(course, course.deck_file("demo"), course_dir / "out", dev=True)
    assert deck.build_all()
    out = course_dir / "out" / "demo"
    for f in (
        "index.html",
        "main.js",
        "main.css",
        "svg.json",
        "slides.html",
        "layout.json",
        "outline.json",
        "morph.json",
        "docs.json",
    ):
        assert (out / f).exists(), f
    manifest = json.loads((out / "svg.json").read_text())
    assert len(manifest["pages"]) == deck.last.num_pages
    assert all((out / "svg" / f"{h}.svg").exists() for h in manifest["pages"])
    outline = json.loads((out / "outline.json").read_text())
    titles = []

    def walk(n):
        titles.append((n.get("kind"), n.get("title")))
        for c in n.get("children") or []:
            walk(c)

    walk(outline)
    assert ("section", "First part") in titles
    assert ("subsection", "Introduction") in titles
    assert ("slide", "A slide with steps") in titles
    intro = next(
        c
        for s in outline["children"]
        for c in s.get("children", [])
        if c.get("title") == "Introduction"
    )
    assert intro["synopsis"] == "What this part is about."
    assert intro["src"] == {"file": "modules/intro/intro.typ", "line": 3}
    assert "more" in outline["details"]
    skeleton = (out / "slides.html").read_text()
    assert (
        '<i id="a-slide-with-steps" hidden>' in skeleton
        and 'class="page fragment"' in skeleton
    )
    docs = json.loads((out / "docs.json").read_text())
    assert "README.md" in docs and "#### details-link" in docs["docs/api.md"]


def test_rebuild_reports_changes(course, course_dir):
    deck = DeckBuild(course, course.deck_file("demo"), course_dir / "out", serve=True)
    deck.build_all()
    module = course_dir / "modules" / "intro" / "intro.typ"
    module.write_text(module.read_text().replace("Some *text*", "Other *text*"))
    r = deck.build()
    assert r.ok and r.changed and not r.skeleton
    assert deck.slide_at("modules/intro/intro.typ", 8) is not None


def test_speaker_notes_typeset(course, course_dir):
    """A speaker note is typeset on a page of its own after the deck (named by
    its <p class="nalk-note">, out of svg.json), in the builds with notes
    only; the deck's slides are the same either way, a note after an
    explicit #slide[…] included."""
    module = course_dir / "modules" / "intro" / "intro.typ"
    module.write_text(
        module.read_text()
        + "\n#speaker-note[Mind $x^2$ and *this*.]\n"
        + "\n#slide[An explicit slide.]\n#speaker-note[After an explicit slide.]\n"
    )

    def build(notes):
        d = DeckBuild(course, course.deck_file("demo"), course_dir / "out", notes=notes)
        assert d.build_all()
        out = course_dir / "out" / "demo"
        return (
            d,
            out,
            json.loads((out / "svg.json").read_text()),
            (out / "slides.html").read_text(),
        )

    _, _, plain, plain_html = build(False)
    assert "nalk-note" not in plain_html
    deck, out, manifest, skeleton = build(True)
    assert manifest["pages"] == plain["pages"]
    assert deck.last.num_pages == len(manifest["pages"]) + 2
    assert skeleton.count("<section data-g") == plain_html.count("<section data-g")
    # (the text, Touying's pdfpc note, has no math: the typeset note has)
    notes = ["Mind  and *this*.", "After an explicit slide."]
    assert sorted(deck.note_svgs) == sorted(notes)
    for text in notes:
        h = deck.note_svgs[text][0]
        assert f'data-svg="{h}"' in skeleton and h not in manifest["pages"]
        assert (out / "svg" / f"{h}.svg").exists()


def test_slug():
    assert slug("Élan & Co: 2nd try!") == "elan-co-2nd-try"


def test_cli_check_and_outline(course_dir):
    runner = CliRunner()
    r = runner.invoke(app, ["check", "--out", "out"])
    assert r.exit_code == 0, r.output
    assert (
        "check: all decks compile (also as plain typst and as handouts), no overflow"
        in r.output
    )
    assert (course_dir / "out" / "demo.pdf").read_bytes().startswith(b"%PDF")
    r = runner.invoke(app, ["outline", "--slides"])
    assert r.exit_code == 0, r.output
    assert "§ First part" in r.output and "A slide with steps" in r.output


def test_index_page(course, course_dir):
    sched = {
        "lectures": [
            {"id": "l1", "title": "The demo", "slides": [{"deck": "demo", "pdf": True}]}
        ]
    }
    page = render_pages(course, sched, {})["index.html"]
    assert '<a href="demo/">The demo</a>' in page
    assert 'href="pdf/demo.pdf"' in page


def test_index_page_above_the_decks(course, course_dir):
    """--decks: the index above the decks' directory, a redirect in it."""
    sched = {
        "lectures": [
            {"id": "l1", "title": "The demo", "slides": [{"deck": "demo", "pdf": True}]}
        ]
    }
    pages = render_pages(course, sched, {}, decks="slides")
    assert '<a href="slides/demo/">The demo</a>' in pages["index.html"]
    assert 'href="slides/pdf/demo.pdf"' in pages["index.html"]
    assert 'url=../"' in pages["slides/index.html"]


def test_outline_sources_after_untitled_slide(course, course_dir):
    """Content between the theme and the title slide opens a slide with no
    heading: it must not take the first `===` as its source (shifting every
    slide after it)."""
    from nalk_slides.outline import compile_outlines

    deck = course.deck_file("demo")
    src = deck.read_text()
    deck.write_text(src.replace("#title-slide()", "#synopsis[About.]\n#title-slide()"))
    [(_, outline)] = compile_outlines(course, [{"id": "demo", "file": deck}])
    lines = deck.read_text().split("\n")

    def walk(n):
        for c in n.get("children") or []:
            yield c
            yield from walk(c)

    slides = {n["title"]: n["src"] for n in walk(outline) if n["kind"] == "slide"}
    steps = slides["A slide with steps"]
    assert lines[steps["line"] - 1] == "=== A slide with steps"


def test_index_outline_times_dev_only(course, course_dir):
    """The outline's times are in the dev site only, unless `timing` says."""
    from nalk_slides.outline import compile_outlines

    [(_, outline)] = compile_outlines(
        course, [{"id": "demo", "file": course.deck_file("demo")}]
    )
    sched = {"lectures": [{"title": "The demo", "slides": ["demo"]}]}

    def page(sched, dev):
        return render_pages(course, sched, {"demo": outline}, dev=dev)["index.html"]

    assert 'class="outline-time"' in page(sched, True)
    assert 'class="outline-time"' not in page(sched, False)
    on, off = {"slides": {"timing": True}}, {"slides": {"timing": False}}
    assert 'class="outline-time"' in page({**sched, **on}, False)
    assert 'class="outline-time"' not in page({**sched, **off}, True)


def _steps_deck(course, course_dir, body: str):
    deck = course_dir / "lectures" / "steps" / "steps.typ"
    deck.parent.mkdir(parents=True, exist_ok=True)
    deck.write_text(
        '#import "/common/course.typ": *\n'
        "#show: course-theme.with(config-info(title: [Steps]))\n"
        f"=== A slide\n{body}\n"
    )
    return DeckCompiler(course, deck, plain=True).compile()


def test_pause_in_a_frame(course, course_dir):
    # a #pause in a list in a frame, in a frame in a frame: Touying sees them
    comp = _steps_deck(
        course,
        course_dir,
        "#example(title: [E])[\n  - a\n    #pause\n    - b\n]\n"
        "#pause\n#idea[c #definition[d #pause e]]\n",
    )
    assert comp.ok, comp.errors
    assert comp.num_pages == 4


def test_pause_in_a_frame_in_a_frag(course, course_dir):
    # Touying does not reach it: an error, not a frame left out
    comp = _steps_deck(course, course_dir, "#frag(2)[#definition[a #pause b]]\n")
    assert not comp.ok
    assert any("#pause in a frame" in e.message for e in comp.errors)


def test_index_outline_times_per_site(course, course_dir):
    """A site's own `timing` wins; a teacher's site shows the times as a
    development one does (it includes the dev entries)."""
    from nalk.sites import Site

    from nalk_slides.outline import compile_outlines

    [(_, outline)] = compile_outlines(
        course, [{"id": "demo", "file": course.deck_file("demo")}]
    )
    sched = {"lectures": [{"title": "The demo", "slides": [{"deck": "demo"}]}]}

    def page(site):
        return render_pages(course, sched, {"demo": outline}, dev=site)["index.html"]

    ta = Site.parse("ta", {"include": "all", "audience": "teacher"})
    assert ta.notes and 'class="outline-time"' in page(ta)
    shown = Site.parse("x", {"timing": True})
    assert not shown.notes and 'class="outline-time"' in page(shown)
    hidden = Site.parse("dev", {"timing": False})
    assert 'class="outline-time"' not in page(hidden)


def test_cli_site_decks_by_site(course_dir, monkeypatch):
    """`nalk site decks --site NAME`: the decks of a site of the course
    file."""
    (course_dir / "course.yaml").write_text(
        "lectures:\n"
        "  - {title: Demo, tags: [dev], slides: [{deck: demo, pdf: true}]}\n"
        "sites:\n"
        "  ta: {include: all, audience: teacher}\n"
        "  fc: {include: {tags: [fc]}}\n"
    )
    monkeypatch.setenv("NALK_COURSE", str(course_dir / "course.yaml"))
    runner = CliRunner()

    def decks(*args):
        r = runner.invoke(app, ["site", "decks", *args])
        assert r.exit_code == 0, r.output
        return r.output.strip()

    assert decks() == "" and decks("--site", "fc") == ""
    assert decks("--site", "dev") == decks("--site", "ta") == "demo"
    r = runner.invoke(app, ["site", "decks", "--site", "nope"])
    assert r.exit_code == 2 and "no site 'nope'" in r.output


def test_slides_block_lists_the_decks_from_the_course_root(tmp_path, monkeypatch):
    """The course file's `slides:` block says where the decks are: the kind
    finds them from any directory (here the course's root, above them)."""
    import shutil

    from nalk.course import Course as CourseModel
    from nalk.sites import MAIN_SITE
    from nalk_slides.plugin import SlidesKind

    shutil.copytree(FIXTURE, tmp_path / "slides" / "src")
    (tmp_path / "course.yaml").write_text(
        "slides: {root: slides, src: src}\n"
        "lectures:\n"
        "  - {title: Demo, slides: [demo]}\n"
        "  - {title: Other, slides: [other]}\n"
        "  - {title: No slides}\n"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SLIDES_SRC", raising=False)
    model = CourseModel.load(tmp_path / "course.yaml")
    (r,) = SlidesKind().resources(model, MAIN_SITE)
    assert r.id == "demo" and r.title == "Demo"
    assert r.source == tmp_path / "slides" / "src" / "lectures" / "demo" / "demo.typ"
    # without the block, from the root: no deck there
    bare = CourseModel.from_dict({"lectures": [{"slides": ["demo"]}]}, root=tmp_path)
    bare.path = tmp_path / "course.yaml"
    assert SlidesKind().resources(bare, MAIN_SITE) == []
