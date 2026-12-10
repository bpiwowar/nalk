"""The course: its schedule (`course.yaml`), read once for every plugin.

    lang: en                    # the pages' language (en, fr)
    site: {...}                 # the course's pages (cathedra.site)
    practical:                  # the practicals' settings (cathedra-notebooks)
      solution: false           # their solutions handed out, by default
    lectures:
      - id: lecture-1           # a deck (cathedra-slides), or only a PDF
        title: "Introduction"
        dev: false              # true: in the dev site only
        practicals:             # the practicals it introduces, in order
          - tokens              # a name, or a mapping:
          - {id: attention, optional: true, dev: true, solution: true}

Any other key, on a lecture or at the top, belongs to a plugin or to the
course's templates, and is kept as is (`Course.data`, `Lecture.data`).

Paths in the file are relative to its directory, `Course.root`.

The variant flags, as the core reads them (the plugins ask, not read):

- a lecture with `dev: true` is in the dev site only, and so are the
  practicals it introduces; a practical `{id, dev: true}` alone too;
- a practical's solution is handed out when it says `solution: true`, or,
  saying nothing, when the course says so (`practical: {solution: true}`):
  the practical's own setting wins.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from .variants import Variant

#: the name of the course file, looked for by `find_course_file`
COURSE_FILE = "course.yaml"
#: environment variables naming it, in order: cathedra's, then the slides'
#: (makefile.mk exports SLIDES_SCHEDULE)
COURSE_ENV = ("CATHEDRA_COURSE", "SLIDES_SCHEDULE")


@dataclass
class PracticalRef:
    """A practical, as a lecture of the schedule lists it."""

    id: str
    lecture: "Lecture | None" = None
    optional: bool = False
    # its own flags (None: it says nothing)
    dev_flag: Any = None
    solution_flag: Any = None
    data: Any = None  # the entry as written: a name or a mapping

    @property
    def dev(self) -> bool:
        """In the dev site only: marked so, or introduced by a dev lecture."""
        return bool(self.dev_flag) or bool(self.lecture and self.lecture.dev)


@dataclass
class Lecture:
    """An entry of `lectures:`."""

    id: str | None
    title: str | None
    dev: bool
    practicals: list[PracticalRef]
    data: dict


@dataclass
class Course:
    """The schedule of a course: `course.yaml`, or a mapping in its shape."""

    data: dict
    root: Path
    path: Path | None = None
    lectures: list[Lecture] = field(default_factory=list)

    # ---------------------------------------------------------- loading
    @classmethod
    def from_dict(
        cls, data: dict | None, root: Path | None = None, path: Path | None = None
    ) -> "Course":
        data = data or {}
        root = (root or (path.parent if path else Path.cwd())).resolve()
        lectures = []
        for raw in data.get("lectures") or []:
            if not isinstance(raw, dict):
                continue
            lec = Lecture(
                id=raw.get("id"),
                title=raw.get("title"),
                dev=bool(raw.get("dev")),
                practicals=[],
                data=raw,
            )
            for p in raw.get("practicals") or []:
                if isinstance(p, dict):
                    ref = PracticalRef(
                        id=str(p["id"]),
                        lecture=lec,
                        optional=bool(p.get("optional")),
                        dev_flag=p.get("dev"),
                        solution_flag=p.get("solution"),
                        data=p,
                    )
                else:
                    ref = PracticalRef(id=str(p), lecture=lec, data=p)
                lec.practicals.append(ref)
            lectures.append(lec)
        return cls(data=data, root=root, path=path, lectures=lectures)

    @classmethod
    def load(cls, path: Path | str) -> "Course":
        """The course of a file (cached while the file is unchanged)."""
        p = Path(path).resolve()
        return cls.from_dict(_read_yaml(str(p), p.stat().st_mtime), path=p)

    # ---------------------------------------------------------- settings
    @property
    def lang(self) -> str:
        return str(self.data.get("lang") or "en").lower().split("-")[0]

    @property
    def site(self) -> dict:
        """The `site:` block (the course's pages)."""
        return self.data.get("site") or {}

    def settings(self, section: str) -> dict:
        """A plugin's block, e.g. `practical:` (empty when absent)."""
        value = self.data.get(section)
        return value if isinstance(value, dict) else {}

    def resolve(self, rel: str | Path) -> Path:
        """A path of the file (relative to its directory)."""
        return (self.root / rel).resolve()

    # --------------------------------------------------------- variants
    def lectures_in(self, variant: Variant) -> list[Lecture]:
        """The lectures a variant lists (`dev` ones in the dev state only)."""
        return [lec for lec in self.lectures if variant.includes(lec.dev)]

    def practicals(self, variant: Variant | None = None) -> list[PracticalRef]:
        """The practicals of the schedule, in its order (all of them, or those
        in `variant`)."""
        return [
            p
            for lec in self.lectures
            for p in lec.practicals
            if variant is None or variant.includes(p.dev)
        ]

    def practical_order(self) -> list[str]:
        """The practicals' names, in the schedule's order."""
        return [p.id for p in self.practicals()]

    def dev_practicals(self) -> list[str]:
        """The practicals in the dev site only."""
        return [p.id for p in self.practicals() if p.dev]

    @property
    def solution_default(self) -> bool:
        """Whether a practical saying nothing hands its solution out."""
        return bool(self.settings("practical").get("solution", False))

    def solution_released(self, ref: PracticalRef) -> bool:
        """Whether a practical's solution is handed out: its own `solution:`,
        else the course's (`practical: {solution: ...}`)."""
        if isinstance(ref.data, dict) and "solution" in ref.data:
            return bool(ref.data["solution"])
        return self.solution_default

    def released_solutions(self) -> list[str]:
        """The practicals whose solution is handed out."""
        return [p.id for p in self.practicals() if self.solution_released(p)]

    def practical_groups(self) -> list[dict]:
        """The practicals by lecture: `[{title, names}]`, `names` as written
        (a name or a mapping), for the lectures that have some."""
        return [
            {"title": lec.title, "names": lec.data["practicals"]}
            for lec in self.lectures
            if lec.data.get("practicals")
        ]


@cache
def _read_yaml(path: str, mtime: float) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def course_file_from_env() -> Path | None:
    """The course file the environment names ($CATHEDRA_COURSE, else
    $SLIDES_SCHEDULE), if any."""
    for name in COURSE_ENV:
        if os.environ.get(name):
            return Path(os.environ[name]).resolve()
    return None


def find_course_file(start: Path | None = None) -> Path | None:
    """The course file: the one the environment names, else `course.yaml` in
    `start` (the working directory) or the nearest directory above it."""
    env = course_file_from_env()
    if env:
        return env
    d = (start or Path.cwd()).resolve()
    for parent in (d, *d.parents):
        f = parent / COURSE_FILE
        if f.is_file():
            return f
    return None


def load_course(path: Path | str | None = None, search: bool = True) -> Course:
    """The course of `path`, else of the file `find_course_file` finds (or
    only the one the environment names: `search=False`); an empty course
    (in the working directory) when there is none."""
    f = Path(path) if path else find_course_file() if search else course_file_from_env()
    if f and f.is_file():
        return Course.load(f)
    return Course.from_dict({}, root=Path.cwd())
