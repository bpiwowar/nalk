"""cathedra-typst: the Typst layer of cathedra, shared by its plugins.

The Typst compiler (engine, with the native module `_native` built from
rust/), web fonts (webfonts), and the citations by identifier with the
optional local Zotero (sync, zotero). Nothing here is specific to slides:
what a kind of document needs (its fonts, inputs) is given by its caller.
"""

__version__ = "0.2.0"
