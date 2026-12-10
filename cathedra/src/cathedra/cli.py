# ruff: noqa: T201
"""The `cathedra` command: its commands come from the plugins
(cathedra.plugins); `cathedra --help` lists them."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated, Optional

import typer

from . import __version__
from . import plugins as _plugins

HELP = "A course's teaching resources: build, check, serve, publish."

app = typer.Typer(
    help=HELP,
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode="markdown",
    context_settings={"help_option_names": ["-h", "--help"]},
)

# the loaded plugins (load_plugins)
plugins: list[_plugins.Plugin] | None = None


@app.callback(invoke_without_command=True)
def main_callback(
    ctx: typer.Context,
    version: Annotated[
        bool, typer.Option("--version", help="print the version")
    ] = False,
) -> None:
    if version:
        extra = [v for p in plugins or [] if (v := _call(p, "version"))]
        print(f"cathedra {__version__}" + (f" ({', '.join(extra)})" if extra else ""))
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        print(ctx.get_help())
        raise typer.Exit()
    for p in plugins or []:
        _call(p, "prepare", ctx)


# ------------------------------------------------- the site of a command
#: the options choosing a site, for every command that builds one (the
#: plugins' too): `--site NAME`, `--dev` (= `--site dev`), `--today`
SiteName = Annotated[
    Optional[str],
    typer.Option("--site", help="the site (course.yaml's `sites:`; default: main)"),
]
DevFlag = Annotated[bool, typer.Option("--dev", help="the dev site (= --site dev)")]
Today = Annotated[
    Optional[str],
    typer.Option(
        "--today",
        help="the build's date, YYYY-MM-DD, for the solutions released from a "
        "date (default: $CATHEDRA_TODAY, else today)",
    ),
]
CourseFile = Annotated[
    Optional[Path],
    typer.Option(
        "--course",
        help="the course file (default: $CATHEDRA_COURSE, $SLIDES_SCHEDULE, "
        "else course.yaml here or above)",
    ),
]


def site_name(site: str | None, dev: bool) -> str:
    """`--site` and its alias `--dev` as a site's name (main by default)."""
    from .sites import DEV, MAIN

    if dev and site not in (None, DEV):
        print(f"--dev is --site dev: not with --site {site}", file=sys.stderr)
        raise typer.Exit(2)
    return DEV if dev else site or MAIN


def select_site(course, site: str | None = None, dev: bool = False, today=None):
    """The site a command builds (`--site`, `--dev`, `--today`), an error
    (exit 2) when the course has no such site."""
    from .sites import SiteError

    try:
        return course.site(site_name(site, dev), today)
    except SiteError as e:
        print(e, file=sys.stderr)
        raise typer.Exit(2) from None


@app.command("resources", rich_help_panel="Course")
def resources(
    kind: Annotated[
        Optional[str], typer.Option("--kind", help="only this kind (slides, ...)")
    ] = None,
    site: SiteName = None,
    dev: DevFlag = False,
    today: Today = None,
    as_json: Annotated[bool, typer.Option("--json", help="as JSON")] = False,
    course: CourseFile = None,
) -> None:
    """The resources of a site of the course, by kind (each plugin's), with
    their structure."""
    import json

    from .course import load_course
    from .plugins import kinds

    c = load_course(course)
    s = select_site(c, site, dev, today)
    found = [k for k in kinds() if kind in (None, k.name)]
    if kind and not found:
        names = ", ".join(k.name for k in kinds()) or "none"
        print(f"no kind {kind} (installed: {names})", file=sys.stderr)
        raise typer.Exit(2)
    out = {k.name: k.resources(c, s) for k in found}
    if as_json:
        print(
            json.dumps(
                {n: [r.to_json() for r in rs] for n, rs in out.items()},
                indent=2,
                ensure_ascii=False,
            )
        )
        return
    for name, rs in out.items():
        print(f"{name} ({len(rs)})")
        for r in rs:
            flags = " [dev]" if r.dev else ""
            print(f"  {r.id}: {r.title or ''}{flags}")
            for sec in r.sections:
                print(f"    {'  ' * (sec.level - 1)}- {sec.title}")


@app.command("sites", rich_help_panel="Course")
def sites(
    get: Annotated[
        Optional[tuple[str, str]],
        typer.Option(
            "--get",
            metavar="SITE KEY",
            help="print one key of a site (url, deploy, audience, solutions, "
            "dev, include, or any other of its keys; empty when unset): for make",
        ),
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="as JSON")] = False,
    today: Today = None,
    course: CourseFile = None,
) -> None:
    """The course's sites: what each includes, for whom, where it goes."""
    import json

    from .course import load_course
    from .sites import SiteError

    c = load_course(course)
    try:
        all_sites = c.sites(today)
    except SiteError as e:
        print(e, file=sys.stderr)
        raise typer.Exit(2) from None
    if get:
        name, key = get
        if name not in all_sites:
            print(
                f"no site {name!r} in the course (sites: {', '.join(all_sites)})",
                file=sys.stderr,
            )
            raise typer.Exit(2)
        value = all_sites[name].get(key)
        if isinstance(value, bool):
            value = "true" if value else ""
        print("" if value is None else value)
        return
    if as_json:
        print(
            json.dumps(
                {
                    n: {
                        **s.options,
                        "include": s.rule.describe(),
                        "audience": s.audience.value,
                        "solutions": s.solutions.value,
                        "dev": s.dev,
                    }
                    for n, s in all_sites.items()
                },
                indent=2,
                ensure_ascii=False,
                default=str,
            )
        )
        return
    for n, s in all_sites.items():
        print(f"{n}: {s.describe()}")
        for key in ("url", "deploy"):
            if s.options.get(key):
                print(f"  {key}: {s.options[key]}")
        other = {k: v for k, v in s.options.items() if k not in ("url", "deploy")}
        for k, v in other.items():
            print(f"  {k}: {v}")


def _call(plugin, method: str, *args):
    f = getattr(plugin, method, None)
    return f(*args) if f else None


def load_plugins() -> typer.Typer:
    """`app` with the commands of the installed plugins (once)."""
    global plugins
    if plugins is None:
        plugins = _plugins.load_plugins()
        helps = [h for p in plugins if (h := getattr(p, "help", None))]
        if helps:
            app.info.help = "\n\n".join(helps)
        for p in plugins:
            p.register(app)
    return app


def main() -> None:
    load_plugins()
    app()


if __name__ == "__main__":
    main()
