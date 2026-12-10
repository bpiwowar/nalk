"""The course: its schedule (`course.yaml`), read once for every plugin.

    lang: en                    # the pages' language (en, fr)
    sites: {...}                # where it is published, for whom (cathedra.sites)
    pages: {...}                # the course's pages (cathedra.site)
    slides: {...}               # the slides' settings (cathedra-slides)
    practicals:                 # the practicals' settings (cathedra-notebooks)
      solution: false           # their solutions handed out, by default
    lectures:
      - id: lecture-1           # a session of the course
        title: "Introduction"
        summary: ...
        tags: [dev]             # in the dev site only
        slides:                 # each kind's entries (cathedra-slides)
          - {deck: lecture-1, pdf: true}
        practicals:             # (cathedra-notebooks), in order
          - tokens              # a name, or a mapping:
          - {id: attention, optional: true, tags: [extra], solution: true}

A lecture is a neutral session (`id`, `title`, `summary`, `tags`); each kind
lists its entries under its own key (`slides:`, `practicals:`, ...:
`Lecture.items(kind)`), and its course-wide settings in the block of the same
name at the top (`Course.settings(kind)`). Any other key, on a lecture or at
the top, belongs to a plugin or to the course's templates, and is kept as is (`Course.data`, `Lecture.data`).

Paths in the file are relative to its directory, `Course.root`.

What a site includes, as the core decides it (the plugins ask, not read;
see cathedra.sites):

- entries have tags (`tags: [...]`); a site's rule includes lectures, and
  their entries of every kind, by their tags and ids (`main`, without a
  `sites:` block: all but the ones tagged `dev`, and the entries of a `dev`
  lecture; `dev`: all); an entry follows its lecture unless its own tags
  decide;
- a practical's solution is handed out when it says `solution: true` (or a
  date that has come), or, saying nothing, when the course says so
  (`practicals: {solution: ...}`): the practical's own setting wins; a site
  may hand them all out or none (`solutions: all | none`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from .sites import MAIN, Site, SiteError, parse_sites, tags_of

#: the name of the course file, looked for by `find_course_file`
COURSE_FILE = "course.yaml"
#: the environment variable naming it (makefile.mk and tp.mk export
#: COURSE_YAML as it, when set)
COURSE_ENV = "CATHEDRA_COURSE"


@dataclass
class PracticalRef:
    """A practical, as a lecture of the schedule lists it."""

    id: str
    lecture: "Lecture | None" = None
    optional: bool = False
    # its own `solution:` (None: it says nothing)
    solution_flag: Any = None
    data: Any = None  # the entry as written: a name or a mapping
    #: its own tags (`tags`)
    own_tags: frozenset[str] = frozenset()

    @property
    def tags(self) -> frozenset[str]:
        """Its tags and its lecture's."""
        return self.own_tags | (self.lecture.tags if self.lecture else frozenset())

    @property
    def dev(self) -> bool:
        """Tagged `dev`, or introduced by a dev lecture."""
        return "dev" in self.tags


@dataclass
class Lecture:
    """An entry of `lectures:`: a session, with each kind's entries."""

    id: str | None
    title: str | None
    dev: bool
    practicals: list[PracticalRef]
    data: dict
    #: its tags
    tags: frozenset[str] = frozenset()

    def items(self, kind: str, name: str = "id") -> list[dict]:
        """A kind's entries (`slides:`, `practicals:`...), as mappings (a
        name alone stands for `{name: ...}`)."""
        out = []
        for e in self.data.get(kind) or []:
            if isinstance(e, dict):
                out.append(e)
            elif e is not None:
                out.append({name: str(e)})
        return out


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
            tags = tags_of(raw)
            lec = Lecture(
                id=raw.get("id"),
                title=raw.get("title"),
                dev="dev" in tags,
                practicals=[],
                data=raw,
                tags=tags,
            )
            for p in raw.get("practicals") or []:
                if isinstance(p, dict):
                    ref = PracticalRef(
                        id=str(p["id"]),
                        lecture=lec,
                        optional=bool(p.get("optional")),
                        solution_flag=p.get("solution"),
                        data=p,
                        own_tags=tags_of(p),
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
    def pages(self) -> dict:
        """The `pages:` block (the course's pages: templates, data, render);
        the sites themselves: `sites()`, `site(name)`."""
        return self.settings("pages")

    def settings(self, section: str) -> dict:
        """A block of the file, e.g. a plugin's (`slides:`, `practicals:`):
        empty when absent."""
        value = self.data.get(section)
        return value if isinstance(value, dict) else {}

    def resolve(self, rel: str | Path) -> Path:
        """A path of the file (relative to its directory)."""
        return (self.root / rel).resolve()

    # ------------------------------------------------------------ sites
    def sites(self, today=None) -> dict[str, Site]:
        """The course's sites, by name: `main` and `dev` (the defaults, unless
        `sites:` gives them), then those of `sites:`. `today`: the build's
        date (default: $CATHEDRA_TODAY, else today)."""
        return {n: s.on(today) for n, s in parse_sites(self.data.get("sites")).items()}

    def site(self, name: str | None = None, today=None) -> Site:
        """A site of the course (`main` by default); SiteError if unknown."""
        name = name or MAIN
        sites = self.sites(today)
        if name not in sites:
            raise SiteError(
                f"no site {name!r} in the course (sites: {', '.join(sites)})"
            )
        return sites[name]

    def lectures_in(self, site: Site) -> list[Lecture]:
        """The lectures a site lists."""
        return [lec for lec in self.lectures if site.includes_lecture(lec)]

    def practicals(self, site: Site | None = None) -> list[PracticalRef]:
        """The practicals of the schedule, in its order (all of them, or those
        in `site`)."""
        return [
            p
            for lec in self.lectures
            for p in lec.practicals
            if site is None or site.includes_item(p)
        ]

    def practical_order(self) -> list[str]:
        """The practicals' names, in the schedule's order."""
        return [p.id for p in self.practicals()]

    def dev_practicals(self) -> list[str]:
        """The practicals tagged `dev` (or introduced by a dev lecture)."""
        return [p.id for p in self.practicals() if p.dev]

    def held_back(self, site: Site | None = None) -> list[str]:
        """The practicals a site leaves out (main: the dev ones)."""
        site = site or self.site()
        return [p.id for p in self.practicals() if not site.includes_item(p)]

    @property
    def solution_default(self) -> Any:
        """What a practical saying nothing says of its solution (the course's
        `practicals: {solution: ...}`: a boolean or a date)."""
        return self.settings("practicals").get("solution", False)

    def solution_released(self, ref: PracticalRef, site: Site | None = None) -> bool:
        """Whether a practical's solution is handed out in a site (main by
        default): its own `solution:`, else the course's; a date once it has
        come; the site's `solutions:` policy first."""
        site = site or self.site()
        if isinstance(ref.data, dict) and "solution" in ref.data:
            return site.releases(ref.data["solution"])
        return site.releases(self.solution_default)

    def released_solutions(self, site: Site | None = None) -> list[str]:
        """The practicals whose solution a site (main by default) hands out
        (whether the site includes them or not: see `held_back`)."""
        site = site or self.site()
        return [p.id for p in self.practicals() if self.solution_released(p, site)]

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
    """The course file the environment names ($CATHEDRA_COURSE), if any."""
    if os.environ.get(COURSE_ENV):
        return Path(os.environ[COURSE_ENV]).resolve()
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
