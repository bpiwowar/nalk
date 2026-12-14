"""The quiz's settings: the course file's `quiz:` block (every key optional)::

    quiz:
      root: quiz              # the question files (<category>.yaml), from the
                              # course file's directory
      url: quiz/              # where the sites serve the practice page
      difficulty: 5           # the scale: an integer n (levels 1..n), or the
                              # levels' names in order ([easy, medium, hard])
      unchecked: dev          # the sites showing unchecked questions (flagged):
                              # dev (the development sites), all, none
      tags: [dev]             # as a lecture's: the sites that have the quiz
                              # (`dev`: the dev site only; default: every site)
      sources:                # where `sources:` entries are looked up
        slides: slides/src    # the Typst sources (labels, #module-meta ids)
        practicals: pratical/sources   # the notebooks' sources (anchor="...")

A lecture may list its categories, as it lists its practicals:
`quiz: [attention, tokens]`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from nalk.course import Course

DEFAULT_LEVELS = 5


@dataclass
class Scale:
    """The difficulty levels: 1..n, each with a name (its number by default)."""

    names: list[str] = field(
        default_factory=lambda: [str(i) for i in range(1, DEFAULT_LEVELS + 1)]
    )

    @property
    def levels(self) -> range:
        return range(1, len(self.names) + 1)

    def name(self, level: int) -> str:
        return self.names[level - 1] if level in self.levels else str(level)

    @classmethod
    def parse(cls, value) -> "Scale":
        if value is None:
            return cls()
        if isinstance(value, bool):
            raise ValueError(f"quiz.difficulty: {value!r} is not a scale")
        if isinstance(value, int):
            if value < 1:
                raise ValueError("quiz.difficulty: at least one level")
            return cls([str(i) for i in range(1, value + 1)])
        if isinstance(value, list) and value:
            return cls([str(v) for v in value])
        raise ValueError(
            f"quiz.difficulty: an integer or a list of names, not {value!r}"
        )


@dataclass
class QuizSettings:
    root: Path
    url: str = "quiz/"
    scale: Scale = field(default_factory=Scale)
    unchecked: str = "dev"
    tags: list[str] = field(default_factory=list)
    slides: Path | None = None
    practicals: Path | None = None

    def in_site(self, site) -> bool:
        """Whether a site has the quiz (its `tags`, as a lecture's)."""
        return site.includes({"id": "quiz", "tags": self.tags})

    def shows_unchecked(self, site) -> bool:
        if self.unchecked == "all":
            return True
        if self.unchecked == "none":
            return False
        return bool(site.dev)


def _first_dir(course: Course, *candidates: str) -> Path | None:
    for c in candidates:
        p = course.resolve(c)
        if p.is_dir():
            return p
    return None


def settings(course: Course) -> QuizSettings | None:
    """The course's quiz settings; None when it has no questions."""
    conf = course.settings("quiz")
    root = course.resolve(conf.get("root", "quiz"))
    if not root.is_dir():
        return None
    unchecked = str(conf.get("unchecked", "dev"))
    if unchecked not in ("dev", "all", "none"):
        raise ValueError(f"quiz.unchecked: dev, all or none, not {unchecked!r}")
    src = conf.get("sources") or {}
    slides_root = course.settings("slides").get("root", "slides")
    slides_src = course.settings("slides").get("src", "src")
    practicals = course.settings("practicals")
    prac_root = practicals.get("root")
    prac_src = practicals.get("sources", "sources")
    return QuizSettings(
        root=root,
        url=str(conf.get("url", "quiz/")).strip("/") + "/",
        scale=Scale.parse(conf.get("difficulty")),
        unchecked=unchecked,
        tags=[str(t) for t in (conf.get("tags") or [])],
        slides=_first_dir(course, src["slides"])
        if "slides" in src
        else _first_dir(course, f"{slides_root}/{slides_src}"),
        practicals=_first_dir(course, src["practicals"])
        if "practicals" in src
        else _first_dir(
            course,
            *(
                [f"{prac_root}/{prac_src}"]
                if prac_root
                else [f"{d}/sources" for d in ("practical", "pratical", "practicals")]
            ),
        ),
    )
