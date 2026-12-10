"""The Typst backend, behind a narrow interface.

Everything typst-specific goes through here (the native module,
cathedra_typst._native, built from rust/):

- `Compiler(root, main, inputs, font_dirs, packages).compile()` ->
  `Compilation` (`packages`: a directory of packages served first, in the
  layout of typst's `--package-path`, `<namespace>/<name>/<version>/`): its
  diagnostics (formatted as the typst CLI does), the files it read, and, when
  it succeeded, the document;
- `Compilation.pages()` -> `Pages`: the web pages of the deck, following the
  contract of docs/viewer.md ("SVG pages"): per-page SVG files, a shared
  glyph file, image files;
- `Compilation.pdf()`, `Compilation.query(selector, field)`,
  `Compilation.labels([...])` (several label queries in one pass);
- `font_faces(family, font_dirs)`: the font files of a family, as the
  documents get them.

Compilers are warm: compiling again after an edit only redoes what changed
(typst's memoization is shared by every compiler of the process). The GIL is
released while compiling, so documents compile in parallel in threads.

What is specific to a kind of document (the slides' fonts, inputs, generated
data) is given by its caller: nothing here knows about decks or courses.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from os import PathLike
from pathlib import Path

from . import _native

TYPST_VERSION = _native.typst_version()


@dataclass
class Location:
    name: str  # as printed: relative to the working directory, or @preview/…
    path: Path | None  # on disk (a package's: in its cache)
    line: int  # from 1
    column: int  # from 1
    note: str = ""  # "" for the diagnostic itself, else its trace point

    def json(self) -> dict:
        return {**asdict(self), "path": str(self.path) if self.path else None}


@dataclass
class Diagnostic:
    severity: str  # "error" | "warning"
    message: str
    text: str  # as the typst CLI prints it
    hints: list[str] = field(default_factory=list)
    # where: the diagnostic's span, then its trace (the calls leading to it)
    locations: list[Location] = field(default_factory=list)

    def json(self) -> dict:
        """For the viewer (serve.py `errors` event)."""
        return {
            "message": self.message,
            "text": self.text,
            "hints": self.hints,
            "locations": [loc.json() for loc in self.locations],
        }


@dataclass
class Pages:
    """The web pages of a document (docs/viewer.md, "SVG pages")."""

    width: float
    height: float
    # [(hash, svg)] in page order: svg/<hash>.svg
    pages: list[tuple[str, str]]
    # (file name, content) of the shared glyph definitions
    glyphs: tuple[str, str]
    # file name -> bytes (svg/img-<hash>.<ext>)
    images: dict[str, bytes]


def _clean(text: str) -> str:
    # Touying's warnings go through a font-family trick (uniwarn) that leaves
    # backspaces in the message
    return text.replace("\x08", "")


@dataclass
class Compilation:
    diagnostics: list[Diagnostic]
    dependencies: list[Path]
    _doc: object | None = field(default=None, repr=False)

    @property
    def ok(self) -> bool:
        return self._doc is not None

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "warning"]

    @property
    def num_pages(self) -> int:
        return self._doc.num_pages if self._doc else 0  # type: ignore[attr-defined]

    def pages(self) -> Pages:
        p = self._doc.pages()  # type: ignore[attr-defined]
        return Pages(
            p["width"], p["height"], p["pages"], tuple(p["glyphs"]), p["images"]
        )

    def pdf(self, tagged: bool = True) -> bytes:
        return self._doc.pdf(tagged)  # type: ignore[attr-defined]

    def png(self, ppi: float = 144, pages: list[int] | None = None) -> list[bytes]:
        """PNG pictures of the pages (all, or the 0-based `pages`)."""
        return self._doc.png(ppi, pages)  # type: ignore[attr-defined]

    def query(self, selector: str, field: str | None = "value") -> list:
        """The values (`field`) of the elements matching `selector`."""
        return json.loads(self._doc.query(selector, field))  # type: ignore[attr-defined]

    def labels(self, labels: list[str]) -> dict[str, list]:
        """The values of several labels' metadata, in one pass: {label: [...]}."""
        out: dict[str, list] = {label: [] for label in labels}
        if not labels:
            return out
        selector = "selector(" + ").or(".join(f"<{lab}>" for lab in labels) + ")"
        for el in json.loads(self._doc.query(selector, None)):  # type: ignore[attr-defined]
            label = (el.get("label") or "").strip("<>")
            if label in out:
                out[label].append(el.get("value"))
        return out


class Compiler:
    """A warm compiler for one document (`main`: its .typ file), with `root`
    as Typst's root, the fonts of `font_dirs` (besides the system's and
    Typst's embedded ones) and the packages of `packages` (a directory in the
    layout of typst's `--package-path`, served before the system's)."""

    def __init__(
        self,
        root: str | PathLike,
        main: str | PathLike,
        inputs: dict[str, str] | None = None,
        font_dirs: Iterable[str | PathLike] = (),
        packages: str | PathLike | None = None,
    ):
        self.root = Path(root)
        self.main = Path(main)
        self.inputs = dict(inputs or {})
        self.font_dirs = [str(d) for d in font_dirs]
        self.packages = Path(packages) if packages else None
        self._compiler = _native.Compiler(
            str(self.root),
            str(self.main),
            self.font_dirs,
            self.inputs,
            str(self.packages) if self.packages else None,
        )

    def compile(self) -> Compilation:
        r = self._compiler.compile()
        diags = [
            Diagnostic(
                d.severity,
                _clean(d.message),
                _clean(d.text),
                [_clean(h) for h in d.hints],
                [
                    Location(n, Path(p) if p else None, line, col, note)
                    for n, p, line, col, note in d.locations
                ],
            )
            for d in r.diagnostics
        ]
        return Compilation(diags, [Path(p) for p in r.dependencies], r.document)


def query_file(
    main: Path,
    selector: str,
    inputs: dict[str, str],
    font_dirs: Iterable[str | PathLike] = (),
    packages: str | PathLike | None = None,
) -> list:
    """Compile a standalone Typst file (its directory as the root, packages
    from `packages` first, else downloaded as needed) and return the values
    of `selector`'s metadata. Raises RuntimeError with the errors if it does
    not compile."""
    main = Path(main)
    dirs = [str(d) for d in font_dirs]
    pkgs = str(packages) if packages else None
    r = _native.Compiler(str(main.parent), str(main), dirs, inputs, pkgs).compile()
    if r.document is None:
        raise RuntimeError(
            "\n".join(_clean(d.text) for d in r.diagnostics if d.severity == "error")
        )
    return json.loads(r.document.query(selector, "value"))


@dataclass
class FontFace:
    data: bytes  # a font file, or a collection (`index`: the face in it)
    index: int
    style: str  # "normal" | "italic" | "oblique"
    weight: int  # 100–900
    stretch: float  # 1.0: normal width


def font_faces(family: str, font_dirs: Iterable[str | PathLike] = ()) -> list[FontFace]:
    """The faces of `family` the documents compile with (those of
    `font_dirs`, the system's, Typst's embedded ones)."""
    dirs = [str(d) for d in font_dirs]
    return [FontFace(*f) for f in _native.font_faces(family, dirs)]


def evict_cache(max_age: int = 10) -> None:
    """Drop the memoized results unused for `max_age` compilations."""
    _native.evict_cache(max_age)
