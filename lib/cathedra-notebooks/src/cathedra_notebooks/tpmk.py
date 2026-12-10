# ruff: noqa: T201
"""Print the path to the bundled tp.mk make fragment.

Usage in a project Makefile:

    include $(shell uv run python -m cathedra_notebooks.tpmk)
"""

import pathlib

print(pathlib.Path(__file__).parent / "tp.mk")
