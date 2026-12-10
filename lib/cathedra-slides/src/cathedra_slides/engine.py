"""The Typst engine (cathedra_typst.engine) as the decks use it.

The decks compile with the engine's fonts (paths.FONTS), its Typst packages
(paths.PACKAGES: `@local/cathedra:<version>`...) and, unless `plain`,
with the course's generated data (the `cathedra` input: slides.typ
`generated`). The rest is cathedra_typst's, re-exported here.
"""

from __future__ import annotations

from pathlib import Path

from cathedra_typst import engine as _engine
from cathedra_typst.engine import (  # noqa: F401 (re-exported)
    TYPST_VERSION,
    Compilation,
    Compiler,
    Diagnostic,
    FontFace,
    Location,
    Pages,
    evict_cache,
)

from .paths import FONTS, PACKAGES, Course

FONT_DIRS = (FONTS,)


class DeckCompiler(Compiler):
    """A warm compiler for one deck (`deck`: its .typ file)."""

    def __init__(
        self,
        course: Course,
        deck: Path,
        inputs: dict[str, str] | None = None,
        plain: bool = False,
    ):
        """`plain`: as plain `typst compile` would, without the course's
        generated files (no `cathedra` input: slides.typ `generated`)."""
        self.course = course
        self.deck = Path(deck)
        inputs = dict(inputs or {})
        if not plain:
            inputs.setdefault("cathedra", "1")
            course.ensure_data()
        super().__init__(course.root, self.deck, inputs, FONT_DIRS, PACKAGES)


def query_file(main: Path, selector: str, inputs: dict[str, str]) -> list:
    """cathedra_typst.engine.query_file, with the engine's fonts."""
    return _engine.query_file(main, selector, inputs, FONT_DIRS, PACKAGES)


def font_faces(family: str) -> list[FontFace]:
    """The faces of `family` the decks compile with (the engine's fonts, the
    system's, Typst's embedded ones)."""
    return _engine.font_faces(family, FONT_DIRS)
