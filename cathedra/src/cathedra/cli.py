# ruff: noqa: T201
"""The `cathedra` command: its commands come from the plugins
(cathedra.plugins); `cathedra --help` lists them."""

from __future__ import annotations

from typing import Annotated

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
