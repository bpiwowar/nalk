# ruff: noqa: T201
"""The course's references: lib/refs-links.json, and (optional) Zotero.

    nalk sync <main.bib> [--zotero] [--src DIR] [--refresh]
    nalk sync <main.bib> --migrate

run from the course directory. Writes lib/refs-links.json (generated,
gitignored): bib key -> {zotero, doi, url, ids}, read by `#reference` (its
link: the Zotero item in dev builds, else the DOI, else the URL; `ids`: the
entry's identifiers, so that `#reference("doi://…")` finds it); and
lib/zotero-sources.json (an empty one without --zotero).

A reference is cited by its bib key or by a portable identifier: a DOI
(`doi://10.…`, `10.…`, `https://doi.org/…`), an arXiv id or link, a URL.
`canonical()` normalises them; `#reference` (lib/slides.typ) does the same.

With --zotero (the course's ZOTERO option), the local Zotero app:
- the identifiers cited in the sources (--src) that no entry of the .bib has
  are looked up in Zotero (every library) and their entry appended to the
  .bib (a file of the course: committed, so that others have it);
- the dev links to the Zotero items, user specific, are kept in
  lib/zotero.json (gitignored): bib key -> ref (`user:ID/KEY`), found from
  the entries' identifiers; null: not found (looked up again with --refresh).
- the sources of the figures taken from Zotero (`#img(origin:
  "zotero://…/items/KEY…")`): lib/zotero-sources.json (gitignored, the same
  way): item key -> {title, author, year, url}, for the decks' lists of
  sources (`sync_sources`).

--migrate moves the slide-app `zotero = {…}` fields of the .bib into
lib/zotero.json, and drops the `file = {…}` fields (local paths).

Typst refuses a .bib with a duplicate key: so does this command (exit 1,
the duplicates listed). Fix them in Zotero (merge the items, or give them
distinct citation keys).
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import pathlib
import re
import sys

from . import zotero
from .calls import Arg, find_calls

# the fields an appended entry loses: user specific (local paths, tags)
PRIVATE_FIELDS = ("file", "keywords", "zotero")


# ------------------------------------------------------------- identifiers
def _arxiv(i: str) -> str:
    return "arxiv:" + re.sub(r"v\d+$", "", i.strip().lower())


def canonical(s: str) -> str | None:
    """`doi:<lower case DOI>`, `arxiv:<id without version>`,
    `isbn:<digits>` (`isbn:978-…`: no hyphen, no space) or
    `url:<host/path, no scheme, www. or final />`; None: not an identifier.
    Mirrored by `_canonical` in lib/slides.typ."""
    s = s.strip().lower()
    m = re.fullmatch(r"(?:doi:(?://)?\s*|https?://(?:dx\.)?doi\.org/)(\S+)", s)
    doi = m[1] if m else (s if re.fullmatch(r"10\.\d{4,}/\S+|10/\w+", s) else None)
    if doi:
        if a := re.fullmatch(r"10\.48550/arxiv\.(\S+)", doi):
            return _arxiv(a[1])
        return "doi:" + doi
    if m := re.fullmatch(r"arxiv:\s*(\S+)", s):
        return _arxiv(m[1])
    if m := re.fullmatch(r"isbn:\s*([0-9x][0-9x -]*)", s):
        return "isbn:" + re.sub(r"[ -]", "", m[1])
    if m := re.fullmatch(
        r"https?://(?:www\.|export\.)?arxiv\.org/(?:abs|pdf)/(.+?)(?:\.pdf)?/?", s
    ):
        return _arxiv(m[1])
    if m := re.fullmatch(r"https?://(?:www\.)?(\S+?)/?", s):
        return "url:" + m[1]
    return None


# --------------------------------------------------------------------- bib
def field(chunk: str, name: str) -> str | None:
    m = re.search(rf"(?im)^\s*{name}\s*=\s*\{{([^}}]+)\}}", chunk)
    return m.group(1).strip() if m else None


def bfield(chunk: str, name: str) -> str | None:
    """A field with nested braces (`title = {{RoFormer}}: …}`), raw."""
    m = re.search(rf"(?im)^\s*{name}\s*=\s*\{{", chunk)
    if not m:
        return None
    depth, i = 1, m.end()
    while i < len(chunk) and depth:
        depth += {"{": 1, "}": -1}.get(chunk[i], 0)
        i += 1
    return chunk[m.end() : i - 1].strip() if depth == 0 else None


def detex(s: str) -> str:
    """Braces and the common escapes of a BibTeX value out."""
    s = re.sub(r"\\(textbackslash|[&%$#_])", lambda m: m[1][-1:], s)
    return re.sub(r"\s+", " ", s.replace("{", "").replace("}", "")).strip()


def norm_title(s: str) -> str:
    """A title for comparison: lower case, letters and digits only.
    Mirrored by `_norm-title` in lib/slides.typ."""
    return re.sub(r"[\W_]+", "", s.lower())


def label(chunk: str) -> str:
    """`Author et al. 2024, Title`: what a `#reference` keeps next to its
    identifier (as the Zotero action copies it)."""
    names = [
        detex(a).split(",")[0].strip()
        for a in re.split(
            r"\s+and\s+", bfield(chunk, "author") or bfield(chunk, "editor") or ""
        )
        if a.strip()
    ]
    who = f"{names[0]} et al." if len(names) > 2 else " and ".join(names)
    date = field(chunk, "date") or field(chunk, "year") or ""
    year = m[0] if (m := re.search(r"\d{4}", date)) else ""
    head = " ".join(x for x in (who, year) if x)
    title = detex(bfield(chunk, "title") or "")
    return f"{head}, {title}" if head else title


def title_part(text: str) -> tuple[str, str | None]:
    """(title, year) of a reference's text `Author et al. 2024, Title`;
    the whole text is the title when it has no `year, `."""
    if m := re.fullmatch(r".*?\b(\d{4})[a-z]?,\s*(.+)", text.strip()):
        return m[2], m[1]
    return text.strip(), None


def entries(text: str) -> list[tuple[str, str]]:
    """(key, chunk) of each entry."""
    out = []
    for chunk in re.split(r"(?m)^(?=@)", text):
        if m := re.match(r"@\w+\{([^,\s]+),", chunk):
            out.append((m.group(1), chunk))
    return out


def isbns(value: str) -> list[str]:
    """The ISBNs of a field (Zotero: several, separated by spaces or commas)."""
    return re.findall(r"[0-9][0-9-]{8,}[0-9xX]", value)


BOOK_TYPES = ("book", "mvbook", "collection", "mvcollection", "reference")


def is_book(chunk: str) -> bool:
    """An entry that is a book: its ISBN identifies it (an article or a
    chapter shares the ISBN of its proceedings / book)."""
    m = re.match(r"@(\w+)\{", chunk)
    return bool(m) and m[1].lower() in BOOK_TYPES


def entry_ids(chunk: str) -> list[str]:
    ids = []
    if doi := field(chunk, "doi"):
        ids.append(canonical(doi) or "doi:" + doi.lower())
    if url := field(chunk, "url"):
        if c := canonical(url):
            ids.append(c)
    kind = field(chunk, "eprinttype") or field(chunk, "archiveprefix") or ""
    if (e := field(chunk, "eprint")) and kind.lower() == "arxiv":
        ids.append(_arxiv(e))
    if is_book(chunk):  # a paper's ISBN is its proceedings': shared
        for isbn in isbns(field(chunk, "isbn") or ""):
            ids.append(canonical("isbn:" + isbn))
    return list(dict.fromkeys(ids))


def duplicates(text: str) -> dict[str, list[int]]:
    """The keys defined more than once: key -> the lines of its entries."""
    lines: dict[str, list[int]] = {}
    for m in re.finditer(r"(?m)^@\w+\{([^,\s]+),", text):
        lines.setdefault(m.group(1), []).append(text.count("\n", 0, m.start()) + 1)
    return {k: v for k, v in lines.items() if len(v) > 1}


def drop_fields(chunk: str, names=PRIVATE_FIELDS) -> str:
    """The entry without these fields (one line each, as Zotero writes them)."""
    alt = "|".join(names)
    return re.sub(rf"(?im)^[ \t]*(?:{alt})\s*=\s*\{{.*\}},?[ \t]*\n", "", chunk)


# -------------------------------------------------------------- the cache
CACHE = pathlib.Path("lib/zotero.json")


def load_cache() -> dict[str, str | None]:
    try:
        return json.loads(CACHE.read_text()).get("items", {})
    except (OSError, ValueError):
        return {}


def save_cache(items: dict[str, str | None]) -> None:
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps({"items": dict(sorted(items.items()))}, indent=0))


def migrate(bib: str) -> int:
    """The slide-app `zotero = {…}` fields -> lib/zotero.json; the `file`
    fields dropped. Returns the number of entries changed."""
    path = pathlib.Path(bib)
    text = path.read_text()
    items = load_cache()
    out, changed = [], 0
    for chunk in re.split(r"(?m)^(?=@)", text):
        m = re.match(r"@\w+\{([^,\s]+),", chunk)
        if m and (z := field(chunk, "zotero")) and (ref := zotero.parse_ref(z)):
            items.setdefault(m.group(1), ref)
        new = drop_fields(chunk, ("file", "zotero")) if m else chunk
        changed += new != chunk
        out.append(new)
    if changed:
        path.write_text("".join(out))
    save_cache(items)
    print(
        f"{bib}: {changed} entries cleaned; {CACHE}: {len(items)} items",
        file=sys.stderr,
    )
    return changed


# ------------------------------------------------------- cited references
def reference_args(text: str) -> list[Arg]:
    """The string and label arguments of the `#reference(…)` calls of a
    Typst source, read by Typst's parser (`find_calls`: comments, escapes,
    named arguments), in source order: their `kind` "string" or "label",
    `value`, `start` and `end` (the argument as written)."""
    return [
        a
        for call in find_calls(text, ["reference"])
        for a in call.args
        if a.name is None and a.kind in ("string", "label")
    ]


def quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def parse(s: str) -> dict:
    """A `#reference` string: `<key> text`, `<identifier> text` or a text
    (a title): {key, ident (canonical), raw (as written), text}. Mirrored by
    `_parse` in lib/slides.typ."""
    s = s.strip()
    if m := re.fullmatch(r"<([^>]+)>\s*(.*)", s, re.S):
        return {"key": m[1], "ident": None, "raw": None, "text": m[2]}
    tok, _, rest = s.partition(" ")
    if c := canonical(tok):
        return {"key": None, "ident": c, "raw": tok, "text": rest.strip()}
    return {"key": None, "ident": None, "raw": None, "text": s}


def cited(src: pathlib.Path) -> list[dict]:
    """The references of the sources' `#reference(…)` strings (a label
    `<key>` alone: in the .bib already)."""
    out = {}
    for f in sorted(src.rglob("*.typ")):
        for a in reference_args(f.read_text(errors="replace")):
            if a.kind == "string":
                r = parse(a.value)
                out.setdefault((r["key"], r["ident"], r["text"]), r)
    return list(out.values())


@contextlib.contextmanager
def _locked(bib: str):
    """One fetch at a time on the .bib (the dev servers fetch on each save,
    `make` too): the second reads the .bib once the first has appended."""
    # the .bib itself is locked: a lock file in the temp directory was not
    # shared by processes with another $TMPDIR (started from a launcher,
    # not the terminal), which then appended the same entries twice
    with open(bib, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def fetch(
    bib: str, src: pathlib.Path, items: dict, missing: set[str] | None = None
) -> int:
    """Append the cited references missing from the .bib, from Zotero: by
    identifier, else by title (the text of the reference). Returns the
    number appended. `missing`: the references already looked up in vain
    (not looked up again, not reported again), updated."""
    if _git_busy(bib):
        print(
            f"{bib}: a git commit is running: references not fetched",
            file=sys.stderr,
        )
        return 0
    with _locked(bib):
        dedupe(bib)
        return _fetch(bib, src, items, missing)


def _git_busy(bib: str) -> bool:
    """Whether git holds the index of the .bib's repository (a commit: its
    hooks run then; pre-commit stashes the unstaged changes, the .bib back
    to HEAD's, and puts them back after: an entry fetched meanwhile would be
    there twice). The dev server fetches again on the next change (the
    restored files)."""
    for d in pathlib.Path(bib).resolve().parents:
        if (g := d / ".git").exists():
            if g.is_file():  # a submodule, a worktree: `gitdir: <path>`
                m = re.match(r"gitdir:\s*(.+)", g.read_text().strip())
                g = (d / m[1]).resolve() if m else g
            return (g / "index.lock").exists()
    return False


def dedupe(bib: str) -> int:
    """Drop the entries that repeat an earlier one exactly (same key, same
    text: appended twice); returns the number dropped. Duplicate keys with
    different entries are left (`main` reports them: fix them in Zotero)."""
    path = pathlib.Path(bib)
    text = path.read_text()
    if not duplicates(text):
        return 0
    seen, out, dropped = set(), [], 0
    for chunk in re.split(r"(?m)^(?=@)", text):
        sig = chunk.strip()
        if re.match(r"@\w+\{", chunk) and sig in seen:
            dropped += 1
            continue
        seen.add(sig)
        out.append(chunk)
    if dropped:
        path.write_text("".join(out))
        print(
            f"{bib}: {dropped} repeated entr{'y' if dropped == 1 else 'ies'} dropped",
            file=sys.stderr,
        )
    return dropped


def _in_bib(r: dict, keys: set, known: set, titles: set) -> bool:
    """Whether the cited reference `r` is in the .bib (its key, an
    identifier, else its title), or has nothing to look it up by."""
    title, _ = title_part(r["text"])
    return bool(
        (r["key"] and r["key"] in keys)
        or (r["ident"] and r["ident"] in known)
        or (not r["key"] and not r["ident"] and norm_title(title) in titles)
        or not (r["ident"] or title)
    )


def _bib_index(text: str) -> tuple[set, set, set]:
    """The keys, identifiers and (normalised) titles of a .bib."""
    return (
        {k for k, _ in entries(text)},
        {i for _, c in entries(text) for i in entry_ids(c)},
        {norm_title(detex(bfield(c, "title") or "")) for _, c in entries(text)},
    )


def written(r: dict) -> str:
    """A cited reference as written in the sources."""
    return r["raw"] or r["text"] or f"<{r['key']}>"


def unresolved(bib: str, src: pathlib.Path) -> list[str]:
    """The references cited in the sources and missing from the .bib, as
    written (no Zotero lookup)."""
    keys, known, titles = _bib_index(pathlib.Path(bib).read_text())
    return [written(r) for r in cited(src) if not _in_bib(r, keys, known, titles)]


def _fetch(bib: str, src: pathlib.Path, items: dict, missing: set[str] | None) -> int:
    path = pathlib.Path(bib)
    text = path.read_text()
    keys, known, titles = _bib_index(text)
    added = []
    for r in cited(src):
        if _in_bib(r, keys, known, titles):
            continue
        title, year = title_part(r["text"])
        written = r["raw"] or r["text"] or f"<{r['key']}>"
        if missing is not None and written in missing:
            continue
        ref = zotero.find(r["ident"], canonical, r["raw"]) if r["ident"] else None
        by_ident = ref is not None
        if not ref and title:
            ref = zotero.find_title(title, year, norm_title)
        entry = zotero.biblatex(ref) if ref else None
        if not entry:
            print(f"reference not in Zotero: {written}", file=sys.stderr)
            if missing is not None:
                missing.add(written)
            continue
        key = re.match(r"@\w+\{([^,\s]+),", entry).group(1)
        if key in keys or set(entry_ids(entry)) & known:
            print(
                f"reference {written}: "
                + (
                    f"{bib} has an older entry of Zotero's {key}, without this "
                    "identifier: replace it"
                    if by_ident or not r["ident"]
                    else f"Zotero has it as {key}, under another identifier (a "
                    "preprint?): set the cited one in Zotero, then replace the "
                    f"entry in {bib}"
                )
                + " (`nalk fix-refs` does it)",
                file=sys.stderr,
            )
            # not looked up again on each change (a Zotero lookup takes
            # seconds): until a recheck (Z in the dev server)
            if missing is not None:
                missing.add(written)
            continue
        keys.add(key)
        known.update(entry_ids(entry))
        titles.add(norm_title(detex(bfield(entry, "title") or "")))
        items[key] = ref
        added.append(drop_fields(entry))
        print(f"{bib}: added {key} ({written})", file=sys.stderr)
    if added:
        with path.open("a") as f:
            f.write("".join(f"\n{e}\n" for e in added))
    return len(added)


def link_items(text: str, items: dict, refresh: bool) -> None:
    """Find in Zotero the entries not in the cache (by their identifiers)."""
    for key, chunk in entries(text):
        if key in items and (items[key] or not refresh):
            continue
        # the ISBNs as written (hyphens): Zotero's search is textual
        written = {canonical("isbn:" + x): x for x in isbns(field(chunk, "isbn") or "")}
        items[key] = next(
            (
                r
                for i in entry_ids(chunk)
                if (r := zotero.find(i, canonical, written.get(i)))
            ),
            None,
        ) or zotero.find_title(*title_part(label(chunk)), norm_title)


def fetch_new(bib: str, src: pathlib.Path, missing: set[str]) -> int:
    """For the dev server, on a change of the sources: the references cited
    since and missing from the .bib, fetched from the local Zotero (if
    running), and lib/refs-links.json refreshed when any was added. Returns
    the number added; `missing` as in `fetch`."""
    if not zotero.available():
        return 0
    items = load_cache()
    added = fetch(bib, src, items, missing)
    if added:
        save_cache(items)
        main(bib, use_zotero=True)
    # the figures taken from Zotero since (their sources)
    known = load_sources()
    if any(
        k not in known or (known[k] and "zotero" not in known[k])
        for k in figure_items(src)
    ):
        sync_sources(src)
    return added


# ---------------------------------------------------------------- annotate
def annotate(bib: str, src: pathlib.Path) -> int:
    """Give the `#reference` of the sources their text (`Author et al.
    year, Title`, from the .bib): `<key>` -> `"<key> text"`, `"doi://…"` ->
    `"doi://… text"`; a reference with a text, or not in the .bib, is left
    alone. Returns the number of references changed."""
    text = pathlib.Path(bib).read_text()
    labels = {k: label(c) for k, c in entries(text)}
    by_id = {i: k for k, c in entries(text) for i in entry_ids(c)}
    count = 0

    def arg(a: Arg, tok: str) -> str:
        nonlocal count
        if a.kind == "label":
            key = a.value
            new = quote(f"<{key}> {labels[key]}") if labels.get(key) else tok
        else:
            r = parse(a.value)
            key = by_id.get(r["ident"]) if r["ident"] and not r["text"] else None
            new = quote(f"{r['raw']} {labels[key]}") if labels.get(key) else tok
        count += new != tok
        return new

    for f in sorted(src.rglob("*.typ")):
        old = f.read_text()
        new = old
        # from the end: the offsets before a replacement stay right
        for a in reversed(reference_args(old)):
            s, e = a.start, a.end
            new = new[:s] + arg(a, old[s:e]) + new[e:]
        if new != old:
            f.write_text(new)
    print(f"annotate: {count} reference(s) given their title", file=sys.stderr)
    return count


# ------------------------------------------------------- figure sources
SOURCES = pathlib.Path("lib/zotero-sources.json")
# a Zotero link in the sources (`#img(…, origin: "zotero://open-pdf/…")`)
ZOTERO_LINK = re.compile(r"zotero://[^\"\s]*?/items/(\w+)")


def load_sources() -> dict[str, dict | None]:
    try:
        return json.loads(SOURCES.read_text())
    except (OSError, ValueError):
        return {}


def figure_items(src: pathlib.Path) -> set[str]:
    """The Zotero item keys of the figures' origins in the sources."""
    return {
        k
        for f in sorted(src.rglob("*.typ"))
        for k in ZOTERO_LINK.findall(f.read_text(errors="replace"))
    }


def sync_sources(src: pathlib.Path, refresh: bool = False) -> int:
    """lib/zotero-sources.json (gitignored, user specific as lib/zotero.json):
    Zotero item key -> {zotero, title, author, year, url}, the source of
    each figure
    taken from Zotero (`#img(origin: "zotero://…")`), read by `#img` for the
    deck's list of sources; null: not found (looked up again with
    --refresh). Looks up, in the running Zotero, the keys of the sources (src)
    not known yet. Returns the number found."""
    known = load_sources()
    found = 0
    for key in sorted(figure_items(src)):
        if key in known and (
            # (found before nalk kept the Zotero link: looked up again)
            (known[key] and "zotero" in known[key]) or (not known[key] and not refresh)
        ):
            continue
        known[key] = zotero.item_source(key)
        found += known[key] is not None
        if known[key] is None:
            print(f"figure source not in Zotero: {key}", file=sys.stderr)
    SOURCES.parent.mkdir(exist_ok=True)
    SOURCES.write_text(json.dumps(dict(sorted(known.items())), indent=0))
    return found


# -------------------------------------------------------------------- main
def main(
    bib: str,
    use_zotero: bool = False,
    src: str | None = None,
    refresh: bool = False,
) -> int:
    here = pathlib.Path.cwd()
    with _locked(bib):
        dedupe(bib)
        text = pathlib.Path(bib).read_text()
    dups = duplicates(text)
    if dups:
        for k, at in dups.items():
            where = ", ".join(f"{bib}:{n}" for n in at)
            print(f"error: duplicate bib key {k} ({where})", file=sys.stderr)
        print(
            f"sync: {len(dups)} duplicate key(s): Typst refuses the bibliography; "
            "fix them in Zotero (merge the items or change their citation keys)",
            file=sys.stderr,
        )
        return 1
    (here / "lib").mkdir(exist_ok=True)
    items = load_cache()
    online = use_zotero and zotero.available()
    if use_zotero and not online:
        print("sync: Zotero is not running: no reference fetched", file=sys.stderr)
    if online:
        if src and fetch(bib, pathlib.Path(src), items):
            text = pathlib.Path(bib).read_text()
        link_items(text, items, refresh)
        save_cache(items)
        if src:
            sync_sources(pathlib.Path(src), refresh)
    if not (here / SOURCES).exists():
        (here / SOURCES).write_text("{}\n")
    links = {}
    for key, chunk in entries(text):
        ref = items.get(key) if use_zotero else None
        doi = field(chunk, "doi")
        links[key] = {
            "zotero": zotero.select_url(ref) if ref else None,
            # Better BibTeX short DOIs (10/abcd) resolve on doi.org as well
            "doi": f"https://doi.org/{doi}" if doi else None,
            "url": field(chunk, "url"),
            "ids": entry_ids(chunk),
            "title": norm_title(detex(bfield(chunk, "title") or "")),
        }
    (here / "lib/refs-links.json").write_text(json.dumps(links, indent=0))
    zlinks = sum(bool(v["zotero"]) for v in links.values())
    print(
        f"lib/refs-links.json: {len(links)} entries, {zlinks} Zotero links",
        file=sys.stderr,
    )
    return 0
