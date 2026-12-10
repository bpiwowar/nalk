"""The cs-lab contract (docs/release-format.md): what tp.mk publishes —
release.json, the bundle, the notebooks' cell ids — checked against it."""

from __future__ import annotations

import json
import shutil
import zipfile

import pytest

from cathedra_notebooks import contract
from cathedra_notebooks.release import FORMAT, FORMAT_ROOMS, describe
from test_tpmk import SOLUTION_MAKEFILE, _course, _make


def test_the_documented_formats_are_release_py_s():
    assert contract.FORMATS == (FORMAT, FORMAT_ROOMS)


@pytest.mark.skipif(
    shutil.which("make") is None or shutil.which("zip") is None,
    reason="make and zip are needed",
)
def test_a_built_release_follows_the_format(tmp_path):
    course = _course(
        tmp_path,
        names=("tp1", "tp2"),
        makefile_head=SOLUTION_MAKEFILE
        + "RELEASE_NAME := demo\nBUNDLE_EXTRA := extra.py\n"
        "RELEASE_SHARED_ENV := /srv/envs/demo\n",
    )
    (course / "extra.py").write_text("print('extra')\n")
    _make(course, "student")
    release = course / "student" / "release.json"
    assert contract.check(release) == []
    data = json.loads(release.read_text())
    assert data["format"] == 2 and data["rooms"] == [{"shared_env": "/srv/envs/demo"}]
    assert data["bundle"]["path"] == "tp.zip"
    assert sorted(data["files"]) == [
        "README.md",
        "extra.py",
        "notebooks/tp1.ipynb",
        "notebooks/tp2.ipynb",
        "pyproject.toml",
        "uv.lock",
    ]
    # the URL layout next to it: local/, colab/ (solution/ once released)
    for sub in ("local", "colab"):
        assert (course / "student" / sub / "tp1.ipynb").is_file()
    nb = json.loads((course / "student" / "local" / "tp1.ipynb").read_text())
    assert contract.check_notebook(nb) == []


def _zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)
    return path


NB = {
    "nbformat": 4,
    "nbformat_minor": 5,
    "metadata": {},
    "cells": [
        {"cell_type": "code", "source": "x = 1", "metadata": {}},
        {"cell_type": "code", "source": "x = 1", "metadata": {}},
    ],
}


def test_the_checks_catch_a_broken_release(tmp_path):
    nb = dict(NB, cells=[dict(c) for c in NB["cells"]])
    for cell, cid in zip(nb["cells"], contract.cell_ids(nb["cells"])):
        cell["id"] = cid
    assert nb["cells"][1]["id"] == nb["cells"][0]["id"] + "-1"
    files = {
        "pyproject.toml": "[project]\n",
        "uv.lock": "version = 1\n",
        "README.md": "# TP\n",
        "notebooks/a.ipynb": json.dumps(nb),
    }
    bundle = _zip(tmp_path / "tp.zip", files)
    release = describe(bundle, name="demo")
    assert contract.check_release(release) == []
    assert contract.check_bundle(bundle, release) == []

    broken = dict(release, files=dict(release["files"], extra="md5:x"), env=[])
    errors = contract.check_release(broken)
    assert any("files[extra]" in e for e in errors)
    assert any(e.startswith("env:") for e in errors)
    assert any(e.startswith("id:") for e in errors)
    assert contract.check_release(dict(release, format=3))

    nb["cells"][0]["id"] = "random-id"
    files["notebooks/a.ipynb"] = json.dumps(nb)
    files["data/x.csv"] = "1"
    bundle = _zip(tmp_path / "tp2.zip", files)
    errors = contract.check_bundle(bundle)
    assert any("cell ids" in e for e in errors)
    assert any("data/x.csv" in e for e in errors)
