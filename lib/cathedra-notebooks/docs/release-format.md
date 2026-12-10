[← README](../README.md)

# What the students' updater reads (the cs-lab contract)

Version **1** of this document (`cathedra_notebooks.contract.CONTRACT_VERSION`).

The students set up and update their copy of the practicals with
[cs-lab](https://github.com/bpiwowar/cs-lab): `cs-lab course init <url>`,
`cs-lab course update`. It reads what this package's make rules (tp.mk)
publish: `release.json`, the bundle it names, the notebooks in it, under a
fixed URL layout. This page is that format; a change here is a change cs-lab
must follow.

`python -m cathedra_notebooks.contract student/release.json` checks a built
release against it (the tests check one tp.mk builds:
`tests/test_contract.py`).

## The URL layout

Under the practicals' URL (`<site>/practical/`, what `make rsync` deploys
from the student tree `DESTDIR_TP`):

| Path | What |
|---|---|
| `release.json` | the release (below): `cs-lab course init <url>` fetches `<url>/release.json` (or the URL itself when it ends in `.json`) |
| `<bundle>` (`bundle.path`, e.g. `tp-llm-uv.zip`) | the students' archive (ZIP) |
| `local/<name>.ipynb` | a student notebook |
| `colab/<name>.ipynb` | the same, installing what it needs (Colab) |
| `solution/local/<name>.ipynb`, `solution/colab/<name>.ipynb` | a released solution (SOLUTION_DIR under the student tree) |
| `exercises/<name>.pdf`, `solution/exercises/<name>.pdf` | a practical's exercise sheet, and its solution |
| `index.html` | a page (or a redirect to the course's page) |

The course's page links to them from the manifest
(`cathedra notebooks manifest`, its `files[].path` relative to the
manifest's `baseUrl`).

## release.json

A JSON object, written by `python -m cathedra_notebooks.release` next to the
bundle:

| Key | Type | |
|---|---|---|
| `format` | int | `1`, or `2` when `rooms` is there (cs-lab refuses a format newer than it knows) |
| `name` | string | the course's release name (RELEASE_NAME): `update` checks a folder belongs to it |
| `id` | string | the release's id: the first 16 hex digits of the SHA-256 of `"<path>\0<digest>\n"` for each entry of `files`, in order; same content, same id |
| `created` | string | `YYYY-MM-DDTHH:MM:SSZ` (UTC), kept while the id is unchanged |
| `bundle` | object | `path`: the zip, relative to release.json; `sha256`: its SHA-256 (hex) |
| `files` | object | every file of the zip (not directories), sorted by path: `"sha256:<hex>"` |
| `env` | list | the environment's files among `files`, in this order: `pyproject.toml`, `uv.lock` (merged by `update`, not copied; left alone with a shared environment) |
| `lock` | string | optional: `files["uv.lock"]`, when there is one |
| `source` | string | optional, informative: the commit it was built from |
| `rooms` | list | optional (format 2): teaching rooms, in order of preference: `{name?, shared_env?, shared_cache?}`, absolute paths, at least one of the two |
| `shared_env`, `shared_cache` | string | optional: the first room's, for cs-lab before 2.2 |

## The bundle

A ZIP whose paths are where the files go in the student's folder:

- at its root: `pyproject.toml`, `uv.lock` (the students' environment,
  generated from the notebooks' imports), `README.md` (the course's
  `STUDENT_README`), and the course's extra files (BUNDLE_EXTRA, e.g.
  `resources.py`, `resources.lock`);
- `notebooks/<name>.ipynb`: the student notebooks (local variant), unless
  the bundle is environment-only (BUNDLE_NOTEBOOKS=no);
- nothing else in a directory.

## The notebooks

nbformat 4, each cell with a stable id: the first 12 hex digits of the
SHA-1 of `"<cell_type>\0<source>"`, and `-<n>` appended for the n-th repeat
(n ≥ 1) of the same cell in the notebook. An unchanged cell keeps its id
across builds: `update` merges a student's notebook cell by cell.

## Changing it

- Adding an optional key that older cs-lab can ignore: a new minor point
  here, no new `format`.
- Anything older cs-lab would get wrong (a key it reads changes meaning, a
  new key it must not ignore, another layout): a new `format` in release.py
  (cs-lab then refuses the release and asks for an update), and a new
  version of this page; update cs-lab first.
