"""Checks of what the notebooks side publishes for cs-lab (`cs-lab course
init / update`), against the documented format: docs/release-format.md.

    python -m cathedra_notebooks.contract student/release.json

checks a release.json, the bundle it names (next to it) and the bundle's
notebooks; it prints the problems and fails when there are some. The tests
run the same checks on a bundle tp.mk builds (tests/test_contract.py), so a
change on this side cannot silently break the students' updates.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Sequence

#: the version of docs/release-format.md
CONTRACT_VERSION = 1
#: the release.json formats it describes (release.py's FORMAT, FORMAT_ROOMS)
FORMATS = (1, 2)
#: the files of the environment, in that order (release.py's ENV_FILES)
ENV_FILES = ("pyproject.toml", "uv.lock")
#: what the root of a bundle always has
BUNDLE_ROOT = ("pyproject.toml", "uv.lock", "README.md")

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
_CREATED = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_CELL_ID = re.compile(r"^[0-9a-f]{12}(-[1-9][0-9]*)?$")


def release_id(files: dict[str, str]) -> str:
    """The id a release of these files has (release.py's `_id`)."""
    listing = "".join(f"{path}\0{digest}\n" for path, digest in files.items())
    return hashlib.sha256(listing.encode()).hexdigest()[:16]


def cell_ids(cells: Sequence[dict]) -> list[str]:
    """The ids the cells must have: sha1 of `<type>\\0<source>`, 12 hex
    digits, `-<n>` for the n-th repeat of the same cell (filter.py)."""
    seen: dict[str, int] = {}
    out = []
    for cell in cells:
        source = cell.get("source", "")
        if not isinstance(source, str):
            source = "".join(source)
        digest = hashlib.sha1(f"{cell['cell_type']}\0{source}".encode()).hexdigest()
        digest = digest[:12]
        n = seen.get(digest, 0)
        seen[digest] = n + 1
        out.append(digest if n == 0 else f"{digest}-{n}")
    return out


def _absolute(path: Any) -> bool:
    return isinstance(path, str) and path.startswith("/")


def _check_files(data: dict) -> list[str]:
    errors = []
    files = data.get("files")
    if not isinstance(files, dict) or not files:
        return ["files: a non-empty object {path: sha256:<hex>} is required"]
    if list(files) != sorted(files):
        errors.append("files: not sorted by path")
    for path, digest in files.items():
        if not _DIGEST.match(str(digest)):
            errors.append(f"files[{path}]: {digest!r}, not sha256:<64 hex>")
        p = PurePosixPath(path)
        if p.is_absolute() or ".." in p.parts:
            errors.append(f"files: {path} is not inside the folder")
    if data.get("id") and data.get("id") != release_id(files):
        errors.append("id: not the hash of `files` (release.py's _id)")
    return errors


def _check_rooms(data: dict) -> list[str]:
    errors = []
    fmt, rooms = data.get("format"), data.get("rooms")
    if rooms is not None:
        if fmt != 2:
            errors.append("rooms: needs format 2 (older cs-lab must refuse it)")
        if not isinstance(rooms, list) or not rooms:
            errors.append("rooms: a non-empty list is required")
            rooms = []
        for i, room in enumerate(rooms):
            paths = [room.get(k) for k in ("shared_env", "shared_cache")]
            if not any(paths) or not all(p is None or _absolute(p) for p in paths):
                errors.append(f"rooms[{i}]: an absolute shared_env / shared_cache")
        first = rooms[0] if rooms else {}
        for key in ("shared_env", "shared_cache"):
            if data.get(key) != first.get(key):
                errors.append(f"{key}: not the first room's (what cs-lab < 2.2 reads)")
    elif fmt == 2:
        errors.append("format 2 without rooms")
    for key in ("shared_env", "shared_cache"):
        if key in data and not _absolute(data[key]):
            errors.append(f"{key}: not an absolute path")
    return errors


def check_release(data: Any) -> list[str]:
    """The problems of a release.json's content (empty: none)."""
    if not isinstance(data, dict):
        return ["not a JSON object"]
    errors = []
    fmt = data.get("format")
    if fmt not in FORMATS:
        errors.append(f"format: {fmt!r}, not one of {FORMATS}")
    for key in ("name", "id"):
        if not isinstance(data.get(key), str) or not data.get(key):
            errors.append(f"{key}: a non-empty string is required")
    if not _CREATED.match(str(data.get("created", ""))):
        errors.append(f"created: {data.get('created')!r}, not YYYY-MM-DDTHH:MM:SSZ")
    bundle = data.get("bundle")
    if not isinstance(bundle, dict):
        errors.append("bundle: an object {path, sha256} is required")
    else:
        path = bundle.get("path")
        if not isinstance(path, str) or not path or path.startswith("/"):
            errors.append(f"bundle.path: {path!r}, not a relative path")
        if not _HEX64.match(str(bundle.get("sha256", ""))):
            errors.append("bundle.sha256: 64 hexadecimal digits required")
    errors += _check_files(data)
    files = data.get("files") if isinstance(data.get("files"), dict) else {}
    env = data.get("env")
    if env != [f for f in ENV_FILES if f in files]:
        errors.append(f"env: {env!r}, not the environment files of `files`")
    if "uv.lock" in files and data.get("lock") != files["uv.lock"]:
        errors.append("lock: not the hash of uv.lock")
    if "uv.lock" not in files and "lock" in data:
        errors.append("lock: without a uv.lock")
    return errors + _check_rooms(data)


def check_notebook(data: dict, name: str = "notebook") -> list[str]:
    """The problems of a bundle's notebook (format, stable cell ids)."""
    errors = []
    if data.get("nbformat") != 4:
        errors.append(f"{name}: nbformat {data.get('nbformat')!r}, not 4")
    cells = data.get("cells") or []
    if [c.get("id") for c in cells] != cell_ids(cells):
        errors.append(f"{name}: cell ids are not the stable ones (filter.py)")
    return errors


def check_bundle(bundle: Path, release: dict | None = None) -> list[str]:
    """The problems of a bundle (the zip), and of the release describing it."""
    errors = []
    with zipfile.ZipFile(bundle) as archive:
        names = [i.filename for i in archive.infolist() if not i.is_dir()]
        for f in BUNDLE_ROOT:
            if f not in names:
                errors.append(f"{bundle.name}: no {f} at its root")
        for f in names:
            parts = PurePosixPath(f).parts
            if len(parts) > 1 and not (
                len(parts) == 2 and parts[0] == "notebooks" and f.endswith(".ipynb")
            ):
                errors.append(
                    f"{bundle.name}: {f}: only notebooks/<name>.ipynb in a directory"
                )
            if parts[0] == "notebooks":
                try:
                    nb = json.loads(archive.read(f))
                except ValueError:
                    errors.append(f"{f}: not JSON")
                    continue
                errors += check_notebook(nb, f)
        if release is not None:
            files = {
                n: "sha256:" + hashlib.sha256(archive.read(n)).hexdigest()
                for n in sorted(names)
            }
            if release.get("files") != files:
                errors.append("release.json: `files` is not the bundle's content")
    if release is not None:
        digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
        if (release.get("bundle") or {}).get("sha256") != digest:
            errors.append("release.json: bundle.sha256 is not the zip's")
    return errors


def check(release_json: Path) -> list[str]:
    """A published release: release.json, its bundle, the notebooks."""
    data = json.loads(release_json.read_text(encoding="utf-8"))
    errors = check_release(data)
    path = (data.get("bundle") or {}).get("path") if isinstance(data, dict) else None
    if isinstance(path, str):
        bundle = release_json.parent / path
        if bundle.is_file():
            errors += check_bundle(bundle, data)
        else:
            errors.append(f"bundle {path}: not next to release.json")
    return errors


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("usage: python -m cathedra_notebooks.contract release.json…")  # noqa: T201
        return 2
    bad = 0
    for a in args:
        errors = check(Path(a))
        for e in errors:
            print(f"{a}: {e}")  # noqa: T201
        if not errors:
            print(f"{a}: follows the release format {CONTRACT_VERSION}")  # noqa: T201
        bad += bool(errors)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
