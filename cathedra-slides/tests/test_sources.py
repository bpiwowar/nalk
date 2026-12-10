"""The sources of a slide's material: `#source`, `#img(origin:, source:)`,
the ⓒ of a page, the deck's lists of references and sources, and the
figures' sources from Zotero (lib/zotero-sources.json). All data made up."""

from __future__ import annotations

import json
import re
from pathlib import Path

from cathedra_typst import sync, zotero
from cathedra_slides.engine import DeckCompiler

DECK = """#import "/common/course.typ": *
#show: course-theme.with(config-info(title: [Sources], author: [A. Teacher]))
#title-slide()

= Part

=== From a deck
#source(title: [A Made-Up Course], author: "J. Doe", url: "https://example.org/deck")
Some text.

=== From a web page
#img(path("pixel.png"), origin: "https://example.org/pixel.png")
#img(path("pixel.png"), origin: "https://example.org/other.png", source: none)

=== From Zotero
#img(path("pixel.png"), origin: "zotero://open-pdf/library/items/AAAA1111?page=2&annotation=BBBB2222")
#img(path("pixel.png"), origin: "zotero://open-pdf/library/items/CCCC3333?page=1&annotation=DDDD4444",
  source: (title: "Given Title"))

=== The same deck again
#source(url: "https://example.org/deck")
#reference("https://example.org/paper A. Nobody 2020, A Paper")
"""


def _deck(course_dir: Path, sources: dict | None = None, **kw):
    (course_dir / "lectures/demo/pixel.png").write_bytes(_png())
    (course_dir / "lib").mkdir(exist_ok=True)
    (course_dir / "lib/zotero-sources.json").write_text(json.dumps(sources or {}))
    deck = course_dir / "lectures/demo/sources.typ"
    deck.write_text(DECK)
    return deck


def _png() -> bytes:
    import base64

    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )


def test_sources_listed_once_with_their_slides(course, course_dir):
    deck = _deck(
        course_dir,
        {
            "AAAA1111": {
                "title": "A Zotero Paper",
                "author": "Roe & Moe",
                "year": "2021",
                "url": "https://doi.org/10.1234/zzz",
            }
        },
    )
    comp = DeckCompiler(course, deck).compile()
    assert comp.ok, comp.diagnostics
    srcs = comp.query("<source>")
    # #source twice (one URL), two web images (one without source), two Zotero
    assert len({json.dumps(s, sort_keys=True) for s in srcs}) == 5
    labels = {x["label"] for x in comp.query("metadata", None) if x.get("label")}
    # (a label with a "/" is written `label("…")`)
    keys = {
        re.sub(r'^(?:<|label\(")(.*?)(?:>|"\))$', r"\1", s)
        for s in labels
        if "cathedra-source:" in s
    }
    assert keys == {
        "cathedra-source:url:https://example.org/deck",
        "cathedra-source:url:https://example.org/pixel.png",
        "cathedra-source:url:https://doi.org/10.1234/zzz",
        "cathedra-source:zotero:CCCC3333",
    }
    # the references' list: the #reference, found again
    assert len(comp.query("<reference-src>")) == 1


def test_web_mark_lists_the_page_sources(course, course_dir):
    deck = _deck(course_dir)
    comp = DeckCompiler(course, deck, inputs={"target": "web"}).compile()
    assert comp.ok, comp.diagnostics
    marks = [w for w in comp.query("<interactive>") if w["id"] == "sources"]
    by_title = {s["title"] or s["url"] for w in marks for s in w["props"]["sources"]}
    # not synced: the Zotero item is named by its key; given fields win
    assert by_title == {
        "A Made-Up Course",
        "https://example.org/pixel.png",
        "Zotero item AAAA1111",
        "Given Title",
        # the same deck by its URL alone, on another slide
        "https://example.org/deck",
    }


def test_source_needs_something(course, course_dir):
    deck = course_dir / "lectures/demo/bad.typ"
    deck.write_text('#import "/common/course.typ": *\n#source()\n')
    comp = DeckCompiler(course, deck).compile()
    assert not comp.ok
    assert "a source needs a title, an author or a url" in str(comp.diagnostics)


def test_sync_sources(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.typ").write_text(
        '#img(path("x.png"), origin: "zotero://open-pdf/library/items/AAAA1111?page=2")\n'
        '#img(path("y.png"), origin: "zotero://open-pdf/groups/7/items/EEEE5555")\n'
    )
    calls = []

    def item_source(key):
        calls.append(key)
        return (
            {"zotero": None, "title": "T", "author": "Doe", "year": "2020", "url": None}
            if key == "AAAA1111"
            else None
        )

    monkeypatch.setattr(zotero, "item_source", item_source)
    assert sync.sync_sources(src) == 1
    data = json.loads((tmp_path / "lib/zotero-sources.json").read_text())
    assert data == {
        "AAAA1111": {
            "zotero": None,
            "title": "T",
            "author": "Doe",
            "year": "2020",
            "url": None,
        },
        "EEEE5555": None,
    }
    # known: not looked up again, unless --refresh (the missing ones)
    calls.clear()
    sync.sync_sources(src)
    assert calls == []
    sync.sync_sources(src, refresh=True)
    assert calls == ["EEEE5555"]


def test_authors():
    def a(*names):
        return [{"creatorType": "author", "lastName": n} for n in names]

    assert zotero._authors(a("Doe")) == "Doe"
    assert zotero._authors(a("Doe", "Roe")) == "Doe & Roe"
    assert zotero._authors(a("Doe", "Roe", "Moe")) == "Doe, Roe & Moe"
    assert zotero._authors(a("Doe", "Roe", "Moe", "Loe")) == "Doe et al."
    assert zotero._authors([]) is None


def test_date_and_archive(course, course_dir):
    """A web page: its date, and its Wayback Machine copy at that date; a
    DOI has none."""
    deck = course_dir / "lectures/demo/dated.typ"
    deck.write_text(
        '#import "/common/course.typ": *\n'
        "#show: course-theme.with(config-info(title: [Dated]))\n"
        "= Part\n=== A slide\n"
        '#source(url: "https://example.org/page", date: "2026-01-02")\n'
        '#source(title: "Undated", url: "https://example.org/other")\n'
        '#source(title: "A paper", url: "https://doi.org/10.1234/abc")\n'
        '#source(title: "Dated", date: datetime(year: 2025, month: 3, day: 4))\n'
    )
    comp = DeckCompiler(course, deck, inputs={"target": "web"}).compile()
    assert comp.ok, comp.diagnostics
    (mark,) = [w for w in comp.query("<interactive>") if w["id"] == "sources"]
    got = {
        s["title"] or s["url"]: (s["date"], s["archive"])
        for s in mark["props"]["sources"]
    }
    assert got == {
        "https://example.org/page": (
            "2026-01-02",
            "https://web.archive.org/web/20260102/https://example.org/page",
        ),
        "Undated": (None, "https://web.archive.org/web/https://example.org/other"),
        "A paper": (None, None),
        "Dated": ("2025-03-04", None),
    }


def test_bad_date(course, course_dir):
    deck = course_dir / "lectures/demo/bad-date.typ"
    deck.write_text(
        '#import "/common/course.typ": *\n#source(url: "https://x.org", date: "4/12/26")\n'
    )
    comp = DeckCompiler(course, deck).compile()
    assert not comp.ok
    assert "YYYY-MM-DD" in str(comp.diagnostics)


def test_web_mark_says_what_and_links(course, course_dir):
    """On the web, each source of a page has the boxes of its images (none:
    the slide); a Zotero figure is a publication, linked to its Zotero item
    in dev, else to its URL."""
    deck = _deck(
        course_dir,
        {
            "AAAA1111": {
                "zotero": "zotero://select/library/items/PPPP0000",
                "title": "A Zotero Paper",
                "author": "Roe & Moe",
                "year": "2021",
                "url": "https://doi.org/10.1234/zzz",
            }
        },
    )
    links = {}
    for dev in ("0", "1"):
        comp = DeckCompiler(
            course, deck, inputs={"target": "web", "dev": dev}
        ).compile()
        assert comp.ok, comp.diagnostics
        got = {
            s["title"] or s["url"]: s
            for w in comp.query("<interactive>")
            if w["id"] == "sources"
            for s in w["props"]["sources"]
        }
        assert got["A Made-Up Course"]["boxes"] == []  # #source: the slide
        ((x, y, w, h),) = got["A Zotero Paper"]["boxes"]  # its image
        assert w > 0 and h > 0
        assert got["A Zotero Paper"]["cite"] and not got["A Made-Up Course"]["cite"]
        links[dev] = got["A Zotero Paper"]["link"]
    assert links == {
        "0": "https://doi.org/10.1234/zzz",
        "1": "zotero://select/library/items/PPPP0000",
    }


def test_sources_slide_with_nested_images(course, course_dir):
    """An image inside components (#frame, #cols) still makes the list of
    sources appear, in a PDF and in a handout."""
    _deck(course_dir)
    deck = course_dir / "lectures/demo/nested.typ"
    deck.write_text(
        '#import "/common/course.typ": *\n'
        "#show: course-theme.with(config-info(title: [Nested]))\n"
        "= Part\n=== A slide\n"
        "#frame[#cols[Text][\n"
        '  #img(path("pixel.png"), origin: "https://example.org/nested.png")\n'
        "]]\n"
    )
    for handout in ("0", "1"):
        comp = DeckCompiler(course, deck, inputs={"handout": handout}).compile()
        assert comp.ok, comp.diagnostics
        titles = [h["body"].get("text") for h in comp.query("heading", None)]
        assert "Sources" in titles, titles


def test_sources_slides_not_timed(course, course_dir):
    """The lists of references and of sources have the type `references`:
    they do not count in the deck's time."""
    from cathedra_slides.outline import compile_outlines, is_timed, plan, stats

    _deck(course_dir)
    deck = course_dir / "lectures/demo/sources.typ"
    [(_, outline)] = compile_outlines(course, [{"id": "demo", "file": deck}])

    slides = []

    def walk(n):
        if n.get("kind") == "slide":
            slides.append(n)
        for c in n.get("children") or []:
            walk(c)

    walk(outline)
    lists = [s for s in slides if s["title"] in ("References", "Sources")]
    assert {s["title"] for s in lists} == {"References", "Sources"}
    for s in slides:
        assert ("references" in s["types"]) == (s in lists), s
        assert is_timed(s) == (s not in lists), s
    talk = len(slides) - len(lists)
    assert stats(outline)["timed"] == talk
    assert plan(outline, 2)["seconds"] == talk * 120
