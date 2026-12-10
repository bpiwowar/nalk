"""Templates and the engine API; migrations."""

from __future__ import annotations

import re

import tomllib

from cathedra_slides.compat import api_problems, engine_api, satisfies
from cathedra_slides.migrate import (
    academic_package,
    course_data,
    package_imports,
    widget_shot_paths,
)
from cathedra_slides.paths import (
    LIBRARY,
    LIBRARY_VERSION,
    PACKAGES,
    package_import,
)


def test_api_version_matches():
    lib = (LIBRARY / "slides.typ").read_text()
    assert f"#let api-version = {engine_api()}" in lib


def test_packages_are_typst_packages():
    """Each package: <namespace>/<name>/<version>/typst.toml, its version the
    workspace's, and the API it needs the engine's."""
    import importlib.metadata

    assert LIBRARY_VERSION == importlib.metadata.version("cathedra-slides")
    tomls = sorted(PACKAGES.glob("*/*/*/typst.toml"))
    assert [t.parent.parent.name for t in tomls] == ["cathedra", "cathedra-academic"]
    for t in tomls:
        pkg = tomllib.loads(t.read_text())
        assert pkg["package"]["name"] == t.parent.parent.name
        assert pkg["package"]["version"] == t.parent.name == LIBRARY_VERSION
        assert (t.parent / pkg["package"]["entrypoint"]).is_file()
        assert satisfies(engine_api(), pkg["tool"]["cathedra"]["api"])
    assert (
        package_import("cathedra-academic")
        == f"@local/cathedra-academic:{LIBRARY_VERSION}"
    )


def test_the_engine_serves_its_packages(course, course_dir):
    """`@local/cathedra:<version>` from the installed package data: no user
    package directory, no download."""
    from cathedra_slides.engine import DeckCompiler

    doc = course_dir / "pkg.typ"
    doc.write_text(
        f'#import "{package_import("cathedra-academic")}": academic\n'
        f'#import "{package_import()}": api-version\n'
        "#metadata(api-version)<out>\n"
    )
    comp = DeckCompiler(course, doc, plain=True).compile()
    assert comp.ok, comp.diagnostics
    assert comp.query("<out>") == [engine_api()]
    assert any(p.is_relative_to(PACKAGES.resolve()) for p in comp.dependencies)


def test_ranges():
    assert satisfies(3, ">=3, <4")
    assert not satisfies(4, ">=3, <4")
    assert satisfies(3, "3")


def test_template_range(tmp_path):
    t = tmp_path / "tpl"
    t.mkdir()
    (t / "typst.toml").write_text(
        '[package]\nname = "x"\nversion = "1.0.0"\n[tool.cathedra]\napi = ">=1, <2"\n'
    )
    (t / "x.typ").write_text("")
    (problem,) = api_problems([t / "x.typ"])
    assert "x 1.0.0 needs the cathedra API >=1, <2" in problem
    academic = PACKAGES / "local" / "cathedra-academic" / LIBRARY_VERSION
    assert api_problems([academic / "academic.typ"]) == []


def test_migrate_course_data():
    src = (
        '#import "/slide-app/typst/lib/slides.typ": *\n'
        '#import "/slide-app/typst/templates/academic.typ": academic\n\n'
        "#let (theme: course-theme, title-slide: title-slide) = academic(\n"
        "  course: [X],\n"
        ")\n"
    )
    s, n, _ = academic_package(src, None)
    assert n == 1 and "/templates/academic/academic.typ" in s
    s, n, _ = course_data(s, None)
    assert n == 1
    assert re.search(r"course: \[X\],\n  data: course-data,\n\)", s)
    assert s.index("#let course-data") < s.index("= academic(")
    # idempotent
    assert course_data(s, None)[1] == 0


def test_migrate_package_imports():
    src = (
        '#import "/cathedra/typst/lib/slides.typ": *\n'
        '#import "/cathedra/typst/templates/academic/academic.typ": academic\n'
        '#import "/slide-app/lib/slides.typ": cetz\n'
        "#let course-data = (\n"
        '  widget-shots: json("/.cache/widgets/manifest.json"),\n'
        ")\n"
    )
    s, n, _ = package_imports(src, None)
    assert n == 3
    assert f'#import "{package_import()}": *' in s
    assert f'#import "{package_import("cathedra-academic")}": academic' in s
    s, n, _ = widget_shot_paths(s, None)
    assert n == 1 and "(k, path(v))" in s
    # idempotent
    assert package_imports(s, None)[1] == widget_shot_paths(s, None)[1] == 0
