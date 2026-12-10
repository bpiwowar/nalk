"""The slides plugin of `cathedra` (entry point `cathedra.plugins`: slides):
its commands at the top level of `cathedra` (cathedra build, serve, site, ...)
and its kind of resources, `slides` (`SlidesKind`): the decks of the
schedule, and the `lectures` of the course's pages.

The decks are the slides' (paths.Course.of): the directory the course file's
`slides:` block names (`root`, `src`), else the working directory, Typst's
root, as for every slides command."""

from __future__ import annotations

from pathlib import Path

import typer


class SlidesKind:
    """The decks: one resource per lecture of the schedule with a deck."""

    name = "slides"
    # student: the students' decks (no #todo / #to-check notes, no speaker
    # notes); teacher: with them (a teacher's or a development site's)
    variants = ("student", "teacher")

    def _schedule(self, model, slides) -> dict:
        from .site import schedule

        if model.path is None:  # no course file: every deck of lectures/
            return schedule(slides)
        return {**model.data, "lectures": model.data.get("lectures") or []}

    def resources(self, course, site):
        from cathedra.kinds import Link, Resource, Section

        from .paths import Course
        from .site import entries, is_deck

        slides = Course.of(course)
        if not slides.lectures.is_dir():  # no decks there
            return []
        sched = self._schedule(course, slides)
        out = []
        for rec in entries(sched, site):
            if not is_deck(slides, rec):
                continue
            i = rec["id"]
            links = [Link("Slides", f"{i}/")]
            if rec["pdf"]:
                links.append(Link("PDF", f"pdf/{i}.pdf"))
            outline = _built_outline(slides, i)
            sections = [
                Section(c["title"], 1, c.get("id"))
                for c in (outline or {}).get("children") or []
                if c.get("kind") == "section"
            ]
            lec = rec["lecture"]
            out.append(
                Resource(
                    kind=self.name,
                    id=i,
                    title=rec["title"],
                    summary=(outline or {}).get("synopsis") or rec.get("summary"),
                    dev="dev" in course_tags(rec, lec),
                    sections=sections,
                    links=links,
                    variants=self.variants,
                    # (which of them a site shows: site.notes)
                    source=slides.deck_path(i),
                    extra={
                        k: v
                        for k, v in rec.items()
                        if k not in ("id", "title", "summary", "lecture", "externalPdf")
                    }
                    | ({"lecture": lec.get("id")} if lec.get("id") else {}),
                )
            )
        return out

    def site_entries(self, ctx):
        from cathedra.kinds import SiteEntries

        return SiteEntries()  # its part of the pages: lecture_entries

    def lecture_entries(self, ctx, lectures):
        """Each lecture's decks, for the pages (site_pages.deck_views): the
        outlines from what was built (ctx.out, ctx.live_dir), else computed."""
        from .paths import Course
        from .site import deck_ids, outlines
        from .site_pages import deck_views

        slides = Course.of(ctx.course)
        sched = self._schedule(ctx.course, slides)
        ids = deck_ids(slides, sched, ctx.site)
        decks = ctx.decks.strip("/")
        if ctx.live_dir is not None:
            directory = ctx.live_dir
        elif ctx.out is not None:
            directory = ctx.out / decks if decks else ctx.out
        else:
            directory = None
        outline_of = outlines(slides, sched, ids, directory, ctx.fresh_after)
        return deck_views(
            slides, sched, outline_of, ctx.site, decks, lectures, ctx.live
        )

    def build(self, course, variant: str, ids=None) -> bool:
        """The web decks in out/ (`student`: without the #todo / #to-check
        notes, as in the production site)."""
        from .build import DeckBuild
        from .paths import Course
        from .site import deck_ids

        slides = Course.of(course)
        ids = ids or deck_ids(slides, self._schedule(course, slides), site=True)
        out = slides.root / "out"
        notes = variant != "student"
        return all(
            DeckBuild(slides, slides.deck_file(i), out, notes=notes).build_all()
            for i in ids
        )

    def outputs(self, course, variant: str) -> list[Path]:
        from .paths import Course
        from .site import deck_ids

        slides = Course.of(course)
        ids = deck_ids(slides, self._schedule(course, slides), site=True)
        return [slides.root / "out" / i for i in ids]


def _built_outline(slides, deck: str) -> dict | None:
    """A deck's outline, when a build wrote it (out/<id>/outline.json)."""
    import json

    from .outline import OUTLINE_VERSION

    f = slides.root / "out" / deck / "outline.json"
    try:
        data = json.loads(f.read_text())
    except (OSError, ValueError):
        return None
    return data if data.get("version") == OUTLINE_VERSION else None


class SlidesPlugin:
    name = "slides"
    kinds = (SlidesKind(),)

    @property
    def help(self) -> str:
        from .cli import HELP

        return HELP

    def register(self, app: typer.Typer) -> None:
        from . import cli

        app.registered_commands.extend(cli.app.registered_commands)
        app.registered_groups.extend(cli.app.registered_groups)

    def prepare(self, ctx: typer.Context) -> None:
        from .cli import prepare

        prepare()

    def version(self) -> str:
        from .engine import TYPST_VERSION

        return f"Typst {TYPST_VERSION}"


plugin = SlidesPlugin()


def course_tags(rec: dict, lecture: dict) -> frozenset[str]:
    """A slides entry's tags, with its lecture's."""
    from cathedra.sites import tags_of

    return tags_of(rec) | tags_of(lecture)
