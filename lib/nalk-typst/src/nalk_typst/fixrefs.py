"""The references `nalk sync --zotero` cannot complete, and their repair
(`nalk fix-refs`, which asks before each change).

A reference cited in the sources, that no entry of the .bib answers to, is
(`diagnose`) one of:

- `new`: Zotero has it: its entry only has to be added;
- `stale`: Zotero has it, but the .bib holds an older export of the item;
- `clash`: Zotero has it, but its key is another work's in the .bib;
- `identifier`: Zotero has the title, under another identifier than the one
  cited (typically the preprint of the published version cited);
- `key`: cited by a key that is not the one Zotero gives it;
- `absent`: not in Zotero (or several items with this title).
"""

from __future__ import annotations

import json
import pathlib
import re
import urllib.request
from dataclasses import dataclass, field

from . import sync, zotero


@dataclass
class Problem:
    """An unresolved reference (`cited`, as `sync.cited` gives it)."""

    cited: dict
    kind: str
    ref: str | None = None  # the Zotero item
    entry: str | None = None  # its biblatex entry, without the private fields
    clashes: list[tuple[str, str]] = field(default_factory=list)  # in the .bib

    @property
    def written(self) -> str:
        return sync.written(self.cited)

    @property
    def key(self) -> str | None:
        found = sync.entries(self.entry or "")
        return found[0][0] if found else None


def _title(chunk: str) -> str:
    return sync.norm_title(sync.detex(sync.bfield(chunk, "title") or ""))


def answers(cited: dict, text: str) -> bool:
    """Whether the .bib `text` has the cited reference."""
    return sync._in_bib(cited, *sync._bib_index(text))


def unresolved(bib: str, src: pathlib.Path) -> list[dict]:
    text = pathlib.Path(bib).read_text()
    return [r for r in sync.cited(src) if not answers(r, text)]


def diagnose(cited: dict, text: str) -> Problem:
    """What is wrong with a reference missing from the .bib `text`."""
    title, year = sync.title_part(cited["text"])
    ident = cited["ident"]
    ref = zotero.find(ident, sync.canonical, cited["raw"]) if ident else None
    by_ident = ref is not None
    if not ref and title:
        ref = zotero.find_title(title, year, sync.norm_title)
    entry = zotero.biblatex(ref) if ref else None
    if not entry:
        return Problem(cited, "absent")
    p = Problem(cited, "new", ref, sync.drop_fields(entry).strip() + "\n")
    ids = set(sync.entry_ids(p.entry))
    p.clashes = [
        (k, c)
        for k, c in sync.entries(text)
        if k == p.key or ids & set(sync.entry_ids(c))
    ]
    if ident and not by_ident:
        p.kind = "identifier"
    elif cited["key"] and cited["key"] != p.key:
        p.kind = "key"
    elif p.clashes:
        same = all(
            ids & set(sync.entry_ids(c)) or _title(c) == _title(p.entry)
            for _, c in p.clashes
        )
        p.kind = "stale" if same else "clash"
    return p


# ---------------------------------------------------------------- the .bib
FIELD = re.compile(r"(?m)^\s*(\w+)\s*=\s*\{")


def differences(old: str, new: str) -> list[tuple[str, str, str]]:
    """(field, old value, new value) of the fields that differ between two
    entries; "" for none. `type`: the entry's."""

    def values(chunk: str) -> dict[str, str]:
        kind = re.match(r"@(\w+)\{([^,\s]+)", chunk)
        out = {"type": kind[1], "key": kind[2]} if kind else {}
        for name in FIELD.findall(chunk):
            out[name.lower()] = sync.detex(sync.bfield(chunk, name) or "")
        return out

    a, b = values(sync.drop_fields(old)), values(new)
    return [
        (k, a.get(k, ""), b.get(k, ""))
        for k in dict.fromkeys([*a, *b])
        if a.get(k, "") != b.get(k, "")
    ]


def uses(key: str, src: pathlib.Path) -> list[str]:
    """Where the sources name this key (`file:line`). The key as a word,
    whatever it is used for: an entry is only removed when there is none."""
    word = re.compile(rf"(?<![\w-]){re.escape(key)}(?![\w-])")
    return [
        f"{f}:{n}"
        for f in sorted(src.rglob("*.typ"))
        for n, line in enumerate(f.read_text(errors="replace").splitlines(), 1)
        if word.search(line)
    ]


def write_entry(bib: str, p: Problem) -> None:
    """The item's entry in the .bib: in place of the first of the entries it
    replaces (`clashes`, the others removed), else at the end. Raises
    RuntimeError if git is committing, or the .bib has changed meanwhile."""
    if sync._git_busy(bib):
        raise RuntimeError("a git commit is running: try again after it")
    path = pathlib.Path(bib)
    with sync._locked(bib):
        text = path.read_text()
        for i, (_, chunk) in enumerate(p.clashes):
            if text.count(chunk) != 1:
                raise RuntimeError(f"{bib} has changed: try again")
            # the blank lines after the entry stay with the new one
            tail = chunk[len(chunk.rstrip()) :]
            text = text.replace(chunk, "" if i else p.entry.rstrip() + tail)
        if not p.clashes:
            text = text.rstrip("\n") + f"\n\n{p.entry}"
        path.write_text(text)


# ------------------------------------------------------------------ Zotero
# CSL's type -> Zotero's, and the field for what contains the work
TYPES = {
    "paper-conference": ("conferencePaper", "proceedingsTitle"),
    "proceedings-article": ("conferencePaper", "proceedingsTitle"),
    "article-journal": ("journalArticle", "publicationTitle"),
    "journal-article": ("journalArticle", "publicationTitle"),
    "chapter": ("bookSection", "bookTitle"),
    "book-chapter": ("bookSection", "bookTitle"),
}


def doi_metadata(doi: str) -> dict | None:
    """What doi.org says of a DOI (CSL JSON); None: nothing."""
    request = urllib.request.Request(
        f"https://doi.org/{doi}",
        headers={
            "Accept": "application/vnd.citationstyles.csl+json",
            "User-Agent": "nalk",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as r:
            found = json.loads(r.read())
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def _first(v) -> str:
    if isinstance(v, list):
        v = v[0] if v else ""
    return str(v or "")


def published(data: dict, csl: dict) -> dict:
    """The changes that turn a Zotero item (`data`) into the published work
    doi.org describes (`csl`): its type, venue, date, pages, DOI and link.
    Its title, authors, tags, collections and notes are kept, and its arXiv
    id goes to Extra. Empty: a type of work not handled."""
    if csl.get("type") not in TYPES or not csl.get("DOI"):
        return {}
    kind, container = TYPES[csl["type"]]
    parts = ((csl.get("issued") or {}).get("date-parts") or [[]])[0] or []
    new = {
        "itemType": kind,
        container: _first(csl.get("container-title")),
        "date": "-".join(f"{int(x):02}" for x in parts if x),
        "pages": _first(csl.get("page")),
        "volume": _first(csl.get("volume")),
        "issue": _first(csl.get("issue")),
        "publisher": _first(csl.get("publisher")) if kind != "journalArticle" else "",
        "DOI": csl["DOI"],
        "url": f"https://doi.org/{csl['DOI']}",
    }
    extra = data.get("extra") or ""
    arxiv = next(
        (
            c.split(":", 1)[1]
            for f in ("DOI", "archiveID", "url")
            if (c := sync.canonical(data.get(f) or "")) and c.startswith("arxiv:")
        ),
        None,
    )
    if arxiv and not re.search(r"(?im)^arXiv:", extra):
        new["extra"] = f"{extra}\narXiv: {arxiv}".strip()
    return {k: v for k, v in new.items() if v and v != data.get(k)}


def same_title(data: dict, csl: dict) -> bool:
    a = sync.norm_title(data.get("title") or "")
    return a == sync.norm_title(_first(csl.get("title")))
