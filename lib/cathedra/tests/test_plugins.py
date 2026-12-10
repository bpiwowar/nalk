"""The `cathedra` command and its plugins (entry points cathedra.plugins)."""

from __future__ import annotations

import pytest
import typer
from typer.testing import CliRunner

from cathedra import cli, plugins


class FakePlugin:
    name = "fake"
    help = "A fake plugin."

    def __init__(self):
        self.prepared = 0

    def register(self, app: typer.Typer) -> None:
        @app.command()
        def hello() -> None:
            """Say hello."""
            typer.echo("hello")

    def prepare(self, ctx) -> None:
        self.prepared += 1

    def version(self) -> str:
        return "fake 1.0"


@pytest.fixture
def fake(monkeypatch):
    plugin = FakePlugin()
    monkeypatch.setattr(plugins, "load_plugins", lambda: [plugin])
    monkeypatch.setattr(cli, "plugins", None)
    app = typer.Typer(**{k: getattr(cli.app.info, k) for k in ("no_args_is_help",)})
    app.registered_callback = cli.app.registered_callback
    monkeypatch.setattr(cli, "app", app)
    return plugin


def test_plugin_commands(fake):
    app = cli.load_plugins()
    runner = CliRunner()
    r = runner.invoke(app, ["hello"])
    assert r.exit_code == 0 and r.output == "hello\n"
    assert fake.prepared == 1
    r = runner.invoke(app, ["--version"])
    assert "(fake 1.0)" in r.output
    assert "A fake plugin." in runner.invoke(app, ["--help"]).output


def test_not_a_plugin(monkeypatch):
    class EP:
        name, value = "bad", "x:y"

        def load(self):
            return object()

    monkeypatch.setattr(plugins, "plugin_entry_points", lambda: [EP()])
    with pytest.raises(TypeError):
        plugins.load_plugins()
