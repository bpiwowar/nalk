# Upgrading a course

The engine's API changes are numbered: `VERSION` (`lib/cathedra-slides/src/cathedra_slides/typst/VERSION`) is the current
API version, [`CHANGELOG.md`](CHANGELOG.md) lists what changed in each.
A course records the version its `.typ` files are migrated to in
`.cathedra-version` (a single integer, at the root of the course's typst
directory; a missing file means 1). Commit it.

## Upgrade = four steps

```bash
uvx --from cathedra-slides@latest cathedra --version   # 1. update the engine (or the cathedra submodule:
                                   #    git -C lib/cathedra pull)
make migrate DRY=1                 # 2. what would change: a diff, nothing written
make migrate                       # 3. rewrite the sources, write .cathedra-version
make check                         # 4. every deck compiles; look at the slides, commit
```

(When cathedra is a submodule of the course repository, commit the new
pointer with the migrated files.)

`make migrate` applies every migration between the course's version and the
engine's to each `.typ` file of the course (`modules/`, `lectures/`,
`common/`, …; not `cathedra/`, `out/`, `.cache/`), prints what it changed per
file, then the cases it **skipped**, with `file:line`: patterns it does not
know how to rewrite. They are left as is (deprecated aliases still work) and
are fixed by hand, using the CHANGELOG's *Migration* notes. It is idempotent:
running it again changes nothing.

## To API 5: the Typst packages

The decks imported the engine's Typst files by path, through a `cathedra`
link or submodule in the course (`/cathedra/typst/lib/slides.typ`,
`/cathedra/lib/slides.typ`, `/cathedra/templates/academic/academic.typ`).
They are now Typst packages the engine serves, and nothing of the engine
lives in the course any more (`cathedra setup` makes no link):

- `make migrate` rewrites those imports to `@local/cathedra:0.2.0` and
  `@local/cathedra-academic:0.2.0`, and gives the widgets' pictures as paths
  in `common/course.typ`
  (`json(…).pairs().map(((k, v)) => (k, path(v))).to-dict()`);
- the Makefile includes `makefile.mk` from its real path (a submodule:
  `include <submodule>/typst/makefile.mk`; the released package: `include
  $(shell uvx --from cathedra-slides cathedra paths makefile)`); remove the
  `cathedra` link (gitignored), or move the submodule out of the slides'
  directory if you like (e.g. `lib/cathedra` at the repository's root);
- plain typst needs `--package-path` (see
  [building](building.md#without-cathedra)), and Tinymist the same
  (`make install-vscode` sets `tinymist.typstExtraArgs`).

## From typst-slides / slide-app

The engine was called `typst-slides` (the command, the Python package) and
lived in a course as `slide-app` (a link or a submodule). Still read:
`.slide-app-version` (`make migrate` writes `.cathedra-version` and removes
it), the Makefile's `TYPST_SLIDES` (the command), its `# --- slide-app: …`
block (refreshed by `make update-makefile`), templates'
`[tool.typst-slides]`, and `--input typst-slides=1` (`generated`). The
imports by path go with the migration to API 5 (above).

`make serve`, `html`, `site` and `pdf` print a warning, without failing, while
the course is behind the engine.

## Adding a migration (engine side)

Bump `VERSION`, add a section to the CHANGELOG, and register the functions in
`MIGRATIONS` of `lib/cathedra-slides/src/cathedra_slides/migrate.py`: `{to_version: [(name, fn)]}` with
`fn(text, path) -> (new_text, count, skipped)`, `skipped` being
`(offset, message)` pairs. `cathedra migrate --check` tells whether a course
is behind (exit status 1).
