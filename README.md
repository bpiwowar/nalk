# cathedra

Teaching tools for a course, as a [uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/)
of several Python packages, released together (same version):

| Package | Directory | What |
|---|---|---|
| `cathedra` | [`cathedra/`](cathedra/README.md) | the core: the `cathedra` command, which loads its plugins (entry points `cathedra.plugins`) |
| `cathedra-typst` | [`cathedra-typst/`](cathedra-typst/README.md) | the Typst layer: a Typst compiler in Rust (maturin), web fonts, citations by identifier and Zotero |
| `cathedra-slides` | [`cathedra-slides/`](cathedra-slides/README.md) | lecture slides in Typst (Touying): web decks with a Reveal.js viewer, PDFs, course sites; a plugin of `cathedra` |
| `cathedra-documents` | [`cathedra-documents/`](cathedra-documents/README.md) | documents with several versions (subject / corrigé): a plugin, empty for now |

For the slides (the engine of a course, its make targets, the Typst
components), see **[cathedra-slides' README](cathedra-slides/README.md)**
and the pages in [`docs/`](docs/README.md). `typst/` and `docs/` are links
into `cathedra-slides/` (courses with cathedra as a submodule import
`/cathedra/typst/lib/slides.typ` and include `cathedra/typst/makefile.mk`).

```bash
uvx --from cathedra-slides cathedra --help   # the released packages

uv sync --all-packages --all-extras          # a checkout: every package,
uv run pytest                                # the Rust extension built
uv run cathedra --help
```

Where this is going: [`design/restructuring.md`](design/restructuring.md).
Changes: [CHANGELOG.md](CHANGELOG.md).
