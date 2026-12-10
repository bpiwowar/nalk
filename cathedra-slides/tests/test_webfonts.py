"""The deck's fonts as web fonts, for the widgets (webfonts.py)."""

from __future__ import annotations

from cathedra_slides.build import DeckBuild


def test_deck_fonts(course, course_dir):
    deck = DeckBuild(course, course.deck_file("demo"), course_dir / "out")
    assert deck.build()
    out = course_dir / "out" / "demo"
    css = (out / "fonts.css").read_text()
    # the academic template's fonts, Typst's embedded ones
    assert '--deck-font: "libertinus serif", serif;' in css.lower()
    assert '"New Computer Modern Math"' in css and '"DejaVu Sans Mono"' in css
    files = list((out / "fonts").iterdir())
    assert files and all(f'fonts/{f.name}"' in css for f in files)
    assert 'href="fonts.css?v=' in (out / "index.html").read_text()
