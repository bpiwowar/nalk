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
  (`cathedra --version`), e.g. "Typst 0.15.1";
- `kinds` (optional): the kinds of resources it gives the core
  (cathedra.kinds.ResourceKind), e.g. the slides' `slides`, the notebooks'
  `practicals`: the course's pages and `cathedra resources` ask them.

Loading a plugin must stay cheap (it happens on every `cathedra` command):
its module imports the heavy parts when a command or a kind needs them.
"""

from __future__ import annotations

from importlib.metadata import EntryPoint, entry_points
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from .kinds import ResourceKind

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


#: True while the entry points are being loaded: a plugin's package may skip
#: set-up meant for its other uses (cathedra-notebooks' notebook runtime)
loading = False


def load_plugins() -> list[Plugin]:
    """The installed plugins, loaded."""
    global loading
    out = []
    loading = True
    try:
        for ep in plugin_entry_points():
            plugin = ep.load()
            if not isinstance(plugin, Plugin):
                raise TypeError(f"cathedra plugin {ep.name} ({ep.value}): not a Plugin")
            out.append(plugin)
    finally:
        loading = False
    return out


_installed: list[Plugin] | None = None


def installed() -> list[Plugin]:
    """The installed plugins (loaded once; the command's own, when it loaded
    them)."""
    global _installed
    if _installed is None:
        from . import cli

        _installed = cli.plugins if cli.plugins is not None else load_plugins()
    return _installed


def kinds(plugins: list[Plugin] | None = None) -> list["ResourceKind"]:
    """The resource kinds of the (installed) plugins, by plugin name."""
    return [k for p in plugins or installed() for k in getattr(p, "kinds", None) or ()]


def kind(name: str) -> "ResourceKind | None":
    return next((k for k in kinds() if k.name == name), None)
