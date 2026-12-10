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


@app.command("resources", rich_help_panel="Course")
def resources(
    kind: Annotated[
        Optional[str], typer.Option("--kind", help="only this kind (slides, ...)")
    ] = None,
    dev: Annotated[
        bool, typer.Option("--dev", help="the dev site's (`dev: true` ones too)")
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="as JSON")] = False,
    course: Annotated[
        Optional[Path],
        typer.Option(
            "--course",
            help="the course file (default: $CATHEDRA_COURSE, $SLIDES_SCHEDULE, "
            "else course.yaml here or above)",
        ),
    ] = None,
) -> None:
    """The course's resources, by kind (each plugin's), with their structure."""
    import json

    from .course import load_course
    from .plugins import kinds
    from .variants import Variant

    c = load_course(course)
    variant = Variant.site(dev)
    found = [k for k in kinds() if kind in (None, k.name)]
    if kind and not found:
        names = ", ".join(k.name for k in kinds()) or "none"
        print(f"no kind {kind} (installed: {names})", file=sys.stderr)
        raise typer.Exit(2)
    out = {k.name: k.resources(c, variant) for k in found}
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
