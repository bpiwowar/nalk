"""Where things are: the engine's files (package data) and the course's.

The commands run from the slides' directory, Typst's root (lib/, .cache/,
out/). Its sources (lectures/, modules/, common/, widgets/) are there or in
$SLIDES_SRC (relative to the root). The course file's `slides:` block says
where that directory is (`root`, from the course file's directory) and its
sources (`src`): what the slides' kind reads from anywhere in the course
(`Course.of`). A deck <id> is lectures/<id>.typ or
lectures/<id>/<id>.typ (a folder of its own, with what only it uses).
"""

from __future__ import annotations

import os
import time
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
# packages/, fonts/, makefile.mk, VERSION (the API)
TYPST = PACKAGE / "typst"
FONTS = TYPST / "fonts"
# cathedra's Typst packages, in the layout of typst's `--package-path`
# (<namespace>/<name>/<version>/): `@local/cathedra:<version>` (the library,
# slides.typ), `@local/cathedra-academic:<version>` (the academic template).
# The engine serves them from here; plain `typst compile --package-path
# <PACKAGES>` too. (Universe, later: the namespace `preview`.)
PACKAGES = TYPST / "packages"
NAMESPACE = "local"
#: their version (the workspace's)
LIBRARY_VERSION = next((PACKAGES / NAMESPACE / "cathedra").iterdir()).name
#: the library's directory (slides.typ, figures.typ, csl/, ...)
LIBRARY = PACKAGES / NAMESPACE / "cathedra" / LIBRARY_VERSION


def package_import(name: str = "cathedra") -> str:
    """How a course imports one of them: `@local/cathedra:0.2.0`."""
    return f"@{NAMESPACE}/{name}:{LIBRARY_VERSION}"


# the built browser viewer (main.js, main.css, img/…), committed
VIEWER = PACKAGE / "data" / "viewer"


# the help pages (H): docs/*.md, with README.md and CHANGELOG.md (links to
# the repository's own in a checkout)
DOCS = PACKAGE / "docs"


def doc_files() -> dict[str, Path]:
    """{"README.md": path, "docs/x.md": path, …}, as the help names them."""
    out = {"README.md": DOCS / "README.md"}
    if (DOCS / "CHANGELOG.md").exists():
        out["CHANGELOG.md"] = DOCS / "CHANGELOG.md"
    for f in sorted(DOCS.glob("*.md")):
        if f.name not in ("README.md", "CHANGELOG.md"):
            out[f"docs/{f.name}"] = f
    return out


# cathedra's checkout, the workspace (lib/cathedra-slides/src/cathedra_slides/../../../..).
# While its `.wip` exists (someone, say a coding agent, is editing cathedra,
# file after file), the dev servers hold back what its changes trigger
# (restart, rebuild) and act on them once, when `.wip` goes away; one older
# than WIP_MAX_AGE is a forgotten one, ignored.
REPO = PACKAGE.parents[3]
WIP = REPO / ".wip"
WIP_MAX_AGE = 15 * 60  # seconds
_stale_wip: float | None = None  # the mtime of the stale .wip already reported


def wip_active(wip: Path = WIP, now: float | None = None) -> bool:
    """Whether cathedra is being edited: a `.wip` there, recent enough."""
    global _stale_wip
    try:
        mtime = wip.stat().st_mtime
    except OSError:
        return False
    if (now if now is not None else time.time()) - mtime <= WIP_MAX_AGE:
        return True
    if _stale_wip != mtime:
        _stale_wip = mtime
        msg = f"cathedra: ignoring {wip}, older than {WIP_MAX_AGE // 60} min"
        print(msg, flush=True)  # noqa: T201
    return False


def wip_gate(paths: set[Path], held: set[Path], active: bool) -> set[Path]:
    """The changed paths to act on now: cathedra's own (under REPO) go to
    `held` while `active` (wip_active()), and come back, all at once, after."""
    if active:
        held |= {p for p in paths if p.is_relative_to(REPO)}
        return {p for p in paths if not p.is_relative_to(REPO)}
    paths = paths | held
    held.clear()
    return paths


class Course:
    """The slides of the course: their root (Typst's: the working directory
    by default) and sources."""

    def __init__(self, root: Path | None = None, src: str | None = None):
        self.root = (root or Path.cwd()).resolve()
        self.src = (self.root / (src or os.environ.get("SLIDES_SRC") or ".")).resolve()
        self.lectures = self.src / "lectures"

    @classmethod
    def of(cls, model) -> "Course":
        """The slides of a course file (cathedra.course.Course): its `slides:`
        block (`root`, `src`), else the working directory."""
        conf = model.settings("slides") if model is not None else {}
        if conf.get("root"):
            return cls(model.resolve(conf["root"]), conf.get("src"))
        return cls(None, conf.get("src"))

    def deck_path(self, deck_id: str) -> Path | None:
        """The deck's file (absolute), or None."""
        for f in (
            self.lectures / deck_id / f"{deck_id}.typ",
            self.lectures / f"{deck_id}.typ",
        ):
            if f.exists():
                return f
        return None

    def deck_file(self, deck_id: str) -> Path:
        """The deck's file, or where it would be."""
        return self.deck_path(deck_id) or self.lectures / f"{deck_id}.typ"

    def deck_ids(self) -> list[str]:
        if not self.lectures.is_dir():
            return []
        out = []
        for e in self.lectures.iterdir():
            if e.is_dir() and (e / f"{e.name}.typ").exists():
                out.append(e.name)
            elif e.is_file() and e.suffix == ".typ":
                out.append(e.stem)
        return sorted(out)

    def rel(self, path: Path | str) -> str:
        return os.path.relpath(Path(path), self.root)

    def rooted(self, path: Path) -> str:
        """A path as Typst sees it: from the root, with a leading /."""
        return "/" + Path(os.path.relpath(path, self.root)).as_posix()

    # the generated data the course's common/course.typ reads when
    # cathedra compiles (`course-setup`, `generated` in slides.typ):
    # written empty when missing, so that a deck compiles before the tools ran
    DATA_FILES = (
        "lib/refs-links.json",
        "lib/zotero-sources.json",
        ".cache/widgets/manifest.json",
    )

    def ensure_data(self) -> None:
        for name in self.DATA_FILES:
            f = self.root / name
            if not f.exists():
                try:
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text("{}\n")
                except OSError:
                    pass

    def resolve_deck(self, arg: str) -> Path:
        """A deck given as an id or a .typ file."""
        if arg.endswith(".typ"):
            return (Path.cwd() / arg).resolve()
        return self.deck_file(arg)


def course_file() -> Path | None:
    """The course file: $CATHEDRA_COURSE, else course.yaml in the working
    directory or above (cathedra.course)."""
    from cathedra.course import find_course_file

    return find_course_file()


def schedule(path: str | Path | None = None) -> dict:
    """The course file (`course_file`): {lectures: [{id, title, …}]}, as the
    core reads it (cathedra.course); empty without one."""
    from cathedra.course import Course as CourseModel

    path = path or course_file()
    if not path:
        return {}
    try:
        return CourseModel.load(path).data
    except OSError:
        return {}


def deck_title(deck_id: str) -> str | None:
    from .site import decks

    for rec in decks(schedule()):
        if rec["id"] == deck_id:
            return rec["title"]
    return None
