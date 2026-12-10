"""The deck's fonts as web fonts, for the widgets (docs/widgets.md, "Fonts").

The SVG pages draw the glyphs as outlines: the browser does not have the
fonts Typst uses (it embeds its own). The template's `web-fonts`
(lib/slides.typ) names them; their files, as the compiler finds them, are
written to <out>/fonts/ with <out>/fonts.css: their @font-face rules and the
variables --deck-font, --deck-math-font and --deck-mono-font (font-family
lists, ending with a generic family).
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Iterable
from os import PathLike
from pathlib import Path

from .engine import font_faces

# role in <web-fonts> -> (CSS variable, generic fallback)
ROLES = {
    "body": ("--deck-font", "serif"),
    "math": ("--deck-math-font", "math, serif"),
    "mono": ("--deck-mono-font", "monospace"),
}


def families(value) -> list[str]:
    """A family, or a list of them (`text.font`: names or {name, covers})."""
    items = value if isinstance(value, list) else [value]
    out = [x["name"] if isinstance(x, dict) else x for x in items if x]
    return [x for x in out if isinstance(x, str)]


def _face_file(data: bytes, index: int) -> bytes:
    """A single font file: browsers do not take collections (.ttc)."""
    if data[:4] != b"ttcf":
        return data
    from fontTools.ttLib import TTCollection

    buf = io.BytesIO()
    TTCollection(io.BytesIO(data)).fonts[index].save(buf)
    return buf.getvalue()


def font_css(
    fonts: dict | None, out: Path, font_dirs: Iterable[str | PathLike] = ()
) -> str:
    """fonts.css for `fonts` (the <web-fonts> metadata), writing the font
    files it refers to into out/fonts/ (named by their hash; the others are
    removed). `font_dirs`: the font directories the documents compile with."""
    font_dirs = list(font_dirs)
    files: set[str] = set()
    rules: list[str] = []
    done: set[str] = set()
    variables: list[str] = []
    for role, (var, generic) in ROLES.items():
        names = families((fonts or {}).get(role))
        for name in names:
            if name.lower() in done:
                continue
            done.add(name.lower())
            seen: set[tuple] = set()
            # the first face of each variant: the one the compiler finds first
            for f in font_faces(name, font_dirs):
                variant = (f.style, f.weight, f.stretch)
                if variant in seen:
                    continue
                seen.add(variant)
                data = _face_file(f.data, f.index)
                otf = data[:4] == b"OTTO"
                file = (
                    f"{hashlib.sha1(data).hexdigest()[:16]}.{'otf' if otf else 'ttf'}"
                )
                files.add(file)
                path = out / "fonts" / file
                if not path.exists():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                fmt = "opentype" if otf else "truetype"
                rules.append(
                    f'@font-face {{ font-family: "{name}"; src: url("fonts/{file}") format("{fmt}");'
                    f" font-style: {f.style}; font-weight: {f.weight};"
                    f" font-stretch: {f.stretch * 100:g}%; font-display: swap; }}"
                )
        stack = ", ".join([*(f'"{n}"' for n in names), generic])
        variables.append(f"{var}: {stack};")
    for old in (out / "fonts").glob("*.*"):
        if old.name not in files:
            old.unlink()
    return "\n".join(rules) + "\n:root { " + " ".join(variables) + " }\n"
