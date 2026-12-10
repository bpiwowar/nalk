"""Variants: which version of a resource, for whom, in which site.

One model for every kind of resource (see `design/restructuring.md`):

- an **audience**: `student` (what is handed out) or `teacher` (with the
  notes, the solutions in place);
- a **state**: `published` (the production site) or `dev` (the dev site
  only): `dev: true` on an entry of `course.yaml` (a lecture, a practical
  `{id, dev: true}`, any list entry) keeps it out of the production site;
- **release rules**, decided by the course (`course.Course`): e.g. whether a
  practical's solution is handed out.

A plugin says how to build a variant of one of its resources; which entries a
site lists is decided here, once.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class Audience(str, Enum):
    STUDENT = "student"
    TEACHER = "teacher"


class State(str, Enum):
    PUBLISHED = "published"
    DEV = "dev"


@dataclass(frozen=True)
class Variant:
    """A version of the course's resources: for an audience, in a state."""

    audience: Audience = Audience.STUDENT
    state: State = State.PUBLISHED

    @property
    def dev(self) -> bool:
        return self.state is State.DEV

    @classmethod
    def site(cls, dev: bool = False) -> "Variant":
        """What a site shows: the students' version, production or dev."""
        return cls(Audience.STUDENT, State.DEV if dev else State.PUBLISHED)

    def includes(self, entry: Any) -> bool:
        """Whether an entry (a mapping with an optional `dev`, or a bool: the
        entry's own `dev`) is in this variant: `dev` ones in the dev state
        only."""
        dev = entry.get("dev") if isinstance(entry, dict) else entry
        return self.dev or not dev

    def keep(self, x: Any) -> Any:
        """`x` as this variant sees it: as is in the dev state, else without
        its `dev: true` list entries, at any depth (`strip_dev`)."""
        return x if self.dev else strip_dev(x)


PRODUCTION = Variant.site(dev=False)
DEV = Variant.site(dev=True)


def strip_dev(x: Any) -> Any:
    """`x` without the list entries marked `dev: true`, at any depth."""
    if isinstance(x, list):
        return [strip_dev(i) for i in x if not (isinstance(i, dict) and i.get("dev"))]
    if isinstance(x, dict):
        return {k: strip_dev(v) for k, v in x.items()}
    return x
