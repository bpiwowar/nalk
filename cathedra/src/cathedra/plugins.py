"""The plugins of cathedra: each kind of resource (slides, ...) is one.

A plugin is an object registered as an entry point of the group
`cathedra.plugins`, e.g. in its pyproject.toml:

    [project.entry-points."cathedra.plugins"]
    slides = "cathedra_slides.plugin:plugin"

with (see `Plugin`):

- `name`: a short name;
- `help` (optional): a line for `cathedra --help`;
- `register(app)`: adds its commands to the `cathedra` command (a Typer);
- `prepare(ctx)` (optional): run before any of the commands;
- `version()` (optional): what to print after cathedra's own version
  (`cathedra --version`), e.g. "Typst 0.15.1".
"""

from __future__ import annotations

from importlib.metadata import EntryPoint, entry_points
from typing import Any, Protocol, runtime_checkable

GROUP = "cathedra.plugins"


@runtime_checkable
class Plugin(Protocol):
    name: str

    def register(self, app: Any) -> None: ...


def plugin_entry_points() -> list[EntryPoint]:
    """The installed plugins' entry points, by name."""
    return sorted(entry_points(group=GROUP), key=lambda ep: ep.name)


def plugin_modules() -> list[str]:
    """The top-level modules of the installed plugins (without importing
    them)."""
    return list(dict.fromkeys(ep.module.split(".")[0] for ep in plugin_entry_points()))


def load_plugins() -> list[Plugin]:
    """The installed plugins, loaded."""
    out = []
    for ep in plugin_entry_points():
        plugin = ep.load()
        if not isinstance(plugin, Plugin):
            raise TypeError(f"cathedra plugin {ep.name} ({ep.value}): not a Plugin")
        out.append(plugin)
    return out
