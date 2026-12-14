# ruff: noqa: T201
"""Space out the slides of Typst deck/module files for human readers.

Two blank lines before a slide (`===`), three before a section or sub-section
(`=`, `==`), one after any heading. `//` comment lines right above a heading
move with it. Raw blocks (```) are left alone. Idempotent.

    nalk space modules/*/*.typ lectures/*.typ

Also used by `nalk convert` on its output.
"""

import sys
from pathlib import Path

from nalk_typst.calls import find_nodes

BEFORE = {1: 3, 2: 3, 3: 2}


def space_slides(typ: str) -> str:
    # the headings at the start of a line (Typst's parser: not in raw blocks,
    # comments or strings): line index -> level
    starts = [0] + [i + 1 for i, c in enumerate(typ) if c == "\n"]
    level = {
        n.line - 1: n.level
        for n in find_nodes(typ)
        if n.kind == "heading" and n.start == starts[n.line - 1]
    }
    out: list[str] = []
    after_heading = False
    for i, line in enumerate(typ.split("\n")):
        if i not in level:
            # one blank line after a heading
            if after_heading and line.strip():
                out.append("")
            out.append(line)
            after_heading = False
            continue
        # the heading's attached comments, then the blank lines before them
        attached = []
        while out and out[-1].startswith("//"):
            attached.insert(0, out.pop())
        while out and not out[-1].strip():
            out.pop()
        if out:  # not at the start of the file
            out.extend([""] * BEFORE.get(level[i], 2))
        out.extend(attached)
        out.append(line)
        after_heading = True
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    for name in sys.argv[1:] if argv is None else argv:
        path = Path(name)
        src = path.read_text()
        new = space_slides(src)
        if new != src:
            path.write_text(new)
            print(f"spaced {path}")


if __name__ == "__main__":
    main()
