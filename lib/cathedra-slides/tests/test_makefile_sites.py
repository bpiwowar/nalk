"""makefile.mk's sites: the site targets of each site of the course file
(`site-<site>`, `deploy-<site>`..., SITE=<site>), the URL and deploy
destination from `sites:` (else the make variables). Dry runs (make -n):
nothing is built."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from cathedra_slides.paths import TYPST

pytestmark = pytest.mark.skipif(shutil.which("make") is None, reason="no make")

CATHEDRA = Path(sys.executable).parent / "cathedra"

MAKEFILE = f"""
COURSE_YAML := course.yaml
BIB := main.bib
DESTDIR := dist/production
DESTDIR_DEV := dist/dev
SITE_URL := https://x.org/c/
DEPLOY_DEST := host:www/c/
DEPLOY_DEST_DEV := host:www/c-dev/
CATHEDRA := {CATHEDRA}
include {TYPST}/makefile.mk
"""


@pytest.fixture
def course(tmp_path):
    (tmp_path / "Makefile").write_text(MAKEFILE)
    (tmp_path / "main.bib").write_text("")
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "refs-links.json").write_text("{}")
    (tmp_path / "cathedra").symlink_to(TYPST)
    return tmp_path


def dry(course: Path, *args: str) -> str:
    r = subprocess.run(
        ["make", "-n", *args], cwd=course, capture_output=True, text=True
    )
    assert r.returncode == 0, r.stdout + r.stderr
    # (blanks collapsed: options left empty leave theirs)
    return "\n".join(" ".join(line.split()) for line in r.stdout.splitlines())


def test_make_variables_without_sites(course):
    (course / "course.yaml").write_text("lectures: []\n")
    out = dry(course, "site")
    assert "site build --site=main --out=dist/production --url=https://x.org/c/" in out
    out = dry(course, "site-dev")
    assert out.endswith("site build --site=dev --out=dist/dev")  # no URL
    assert "host:www/c-dev/" in dry(course, "deploy-dev", "DRY=1")
    assert "--site=dev" in dry(course, "serve-dev")


def test_a_site_of_the_course_file(course):
    (course / "course.yaml").write_text(
        "lectures: []\n"
        "sites:\n"
        "  main: {deploy: 'other:www/'}\n"
        "  ta: {include: all, url: 'https://x.org/ta/', deploy: 'host:www/ta/'}\n"
    )
    out = dry(course, "site-ta")
    assert "SITE=ta site" in out
    out = dry(course, "site", "SITE=ta")
    assert "site build --site=ta --out=dist/ta --url=https://x.org/ta/" in out
    out = dry(course, "deploy", "SITE=ta", "DRY=1")
    assert "dist/ta/ host:www/ta/" in out
    assert "SITE=ta deploy" in dry(course, "deploy-ta", "DRY=1")
    assert "SITE=ta serve-course" in dry(course, "serve-ta")
    assert "SITE=ta site-pdf" in dry(course, "site-pdf-ta")
    assert (course / "out" / ".sites").read_text().split() == ["main", "dev", "ta"]
    r = subprocess.run(["make", "-n", "site-nope"], cwd=course, capture_output=True)
    assert r.returncode != 0
    # the course file's `deploy` wins over DEPLOY_DEST; SITE_URL stays
    out = dry(course, "deploy", "DRY=1")
    assert "dist/production/ other:www/" in out
    assert "--url=https://x.org/c/" in out
    out = dry(course, "serve-course", "SITE=ta")
    assert "--static=dist/ta --static=dist/production" in out


def test_a_site_without_a_destination(course):
    (course / "course.yaml").write_text("lectures: []\nsites: {ta: {include: all}}\n")
    r = subprocess.run(
        ["make", "deploy", "SITE=ta"], cwd=course, capture_output=True, text=True
    )
    assert r.returncode != 0
    assert "the site ta has no deploy destination" in r.stdout
    assert "DEPLOY_DEST" not in r.stdout  # only main's and dev's
