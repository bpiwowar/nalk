# nalk-typst

The Typst layer of [nalk](../README.md), shared by its plugins:

- `nalk_typst.engine`: the Typst compiler (crates.io `typst`, in the native
  module `nalk_typst._native` built with maturin from `rust/`): SVG pages,
  PDF, PNG, queries, diagnostics, warm incremental compilation;
- `nalk_typst.webfonts`: the fonts of a document as web fonts;
- `nalk_typst.sync`, `nalk_typst.zotero`: references cited by
  identifier (DOI, arXiv, URL), with the optional local Zotero.

Nothing here is specific to slides: font directories and inputs are given by
the caller.
