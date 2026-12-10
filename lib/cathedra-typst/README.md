# cathedra-typst

The Typst layer of [cathedra](../README.md), shared by its plugins:

- `cathedra_typst.engine`: the Typst compiler (crates.io `typst`, in the native
  module `cathedra_typst._native` built with maturin from `rust/`): SVG pages,
  PDF, PNG, queries, diagnostics, warm incremental compilation;
- `cathedra_typst.webfonts`: the fonts of a document as web fonts;
- `cathedra_typst.sync`, `cathedra_typst.zotero`: references cited by
  identifier (DOI, arXiv, URL), with the optional local Zotero.

Nothing here is specific to slides: font directories and inputs are given by
the caller.
