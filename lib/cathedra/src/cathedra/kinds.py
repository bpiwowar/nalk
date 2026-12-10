"""Resource kinds: what a plugin tells the core about its resources.

A plugin (cathedra.plugins) may give kinds of resources: slides, practicals,
documents. A kind is an object with (see `ResourceKind`):

- `name`: a short name (`slides`, `practicals`);
- `variants`: the variant names it can build (`student`, `teacher`, ...);
- `resources(course, site)`: its resources in a site of the course, with their
  structure (`Resource`): id, title, summary, sections, `dev`, links, extra
  fields; cheap (no build), what the core lists, indexes and shows;
- `site_entries(ctx)`: what the course's pages get from it (`SiteEntries`):
  template variables (the slides: `lectures`), `data.<name>` entries (the
  practicals: `data.practicals`);
- `site_files(course)` (optional): the files those entries are made from,
  cheaply (a live server renders the pages again when one changes);
- `build(course, variant, ids)` (optional): builds a variant (all resources,
  or `ids`); may delegate to the kind's own tools (make) for now;
- `outputs(course, variant)` (optional): what `build` writes.

The course decides which resources a site includes, and what it hands out
(`Course`, cathedra.sites.`Site`): a kind asks it, e.g.
`course.practicals(site)`, `course.released_solutions(site)`,
`site.includes(entry)`, `site.keep(data)`, `site.teacher`.

Everything here is synchronous; a kind computes what it is asked for (no
incremental rebuilds or dependency tracking in the core yet).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from .sites import Site

if TYPE_CHECKING:
    from .course import Course


@dataclass
class Section:
    """A part of a resource (a deck's section, a notebook's heading)."""

    title: str
    level: int = 1
    anchor: str | None = None  # a link to it, from the resource's own URL
    children: list["Section"] = field(default_factory=list)


@dataclass
class Link:
    """A file of a resource, as published: `path` is from the site's root."""

    label: str
    path: str
    variant: str = "student"
    url: str | None = None  # an absolute URL to use instead, if any


@dataclass
class Resource:
    """A resource of the course, as a kind describes it."""

    kind: str
    id: str
    title: str | None = None
    summary: str | None = None
    dev: bool = False
    sections: list[Section] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    variants: tuple[str, ...] = ()
    source: Path | None = None  # its main source file
    extra: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict:
        d = asdict(self)
        d["source"] = str(self.source) if self.source else None
        d["variants"] = list(self.variants)
        return d


@dataclass
class SiteContext:
    """A rendering of the course's pages.

    `out`: the site's directory (where the kinds find what they built);
    `site`: which site (cathedra.sites: what it includes, its audience...);
    `live_dir`: where the live servers keep their outputs (the course
    server), searched instead; outputs there older than `fresh_after` are
    stale. `decks`: the sub-directory of the site holding the decks (the
    pages above it)."""

    course: "Course"
    site: Site
    decks: str = ""
    url: str = ""
    live: bool = False
    out: Path | None = None
    live_dir: Path | None = None
    fresh_after: float = 0.0

    @property
    def dev(self) -> bool:
        return self.site.dev

    @property
    def variant(self) -> Site:
        """The site, by its former name."""
        return self.site


@dataclass
class SiteEntries:
    """What a kind gives the course's pages."""

    #: template variables, e.g. {"lectures": [...]}
    variables: dict[str, Any] = field(default_factory=dict)
    #: `data.<name>` entries, e.g. {"practicals": {...}}; a `pages.data` file
    #: of the same name is an error (cathedra.site)
    data: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class ResourceKind(Protocol):
    name: str
    variants: tuple[str, ...]

    def resources(self, course: "Course", site: Site) -> list[Resource]: ...

    def site_entries(self, ctx: SiteContext) -> SiteEntries: ...

    # optional:
    #   site_files(course) -> list[Path]
    #   build(course, variant: str, ids: list[str] | None = None) -> bool
    #   outputs(course, variant: str) -> list[Path]
