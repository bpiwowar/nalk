"""The slides plugin of `cathedra` (entry point `cathedra.plugins`: slides):
its commands at the top level of `cathedra` (cathedra build, serve, site, ...)."""

from __future__ import annotations

import typer


class SlidesPlugin:
    name = "slides"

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
