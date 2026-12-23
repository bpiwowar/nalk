# ruff: noqa: T201
"""`nalk fix-refs`: the references `nalk sync` could not complete, one by
one: what is wrong, what would change, and the fix once accepted (the .bib,
or the item in the local Zotero). The diagnosis: nalk_typst.fixrefs."""

from __future__ import annotations

from pathlib import Path

import typer
from nalk_typst import fixrefs, zotero
from nalk_typst.fixrefs import Problem

LONG = 90


def _short(s: str) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= LONG else s[: LONG - 1] + "…"


def _changes(rows: list[tuple[str, str, str]]) -> None:
    for name, old, new in rows:
        print(f"    {name}")
        if old:
            typer.secho(f"      - {_short(old)}", fg="red")
        if new:
            typer.secho(f"      + {_short(new)}", fg="green")


def explain(p: Problem, bib: str) -> str:
    """The problem, in a sentence or two."""
    return {
        "new": f"Zotero has it ({p.key}); {bib} does not yet.",
        "stale": f"{bib} has an older entry of this work, without the identifier "
        "cited; Zotero has the right one.",
        "clash": f"Zotero gives it the key {p.key}, which is another work's in {bib}. "
        "Change its citation key in Zotero.",
        "identifier": f"Zotero has this title ({p.key}), but not with the identifier "
        "cited: probably the preprint, when the slide cites the published version.",
        "key": f"The slide cites it by a key; its key in Zotero is {p.key}. Cite that "
        "one, or change the key in Zotero.",
        "absent": "Not in Zotero, or several items have this title. Add it, or merge "
        "them.",
    }[p.kind]


def _blocked(p: Problem, src: Path) -> bool:
    """Whether an entry to replace is still cited by a key that would go."""
    used = {
        k: where for k, _ in p.clashes if k != p.key and (where := fixrefs.uses(k, src))
    }
    for k, where in used.items():
        typer.secho(
            f"  {k} would become {p.key}, but is still cited: {', '.join(where)}. "
            "Change these first.",
            fg="yellow",
        )
    return bool(used)


def _fix_bib(p: Problem, bib: str, src: Path, dry: bool) -> bool:
    """Add or replace the entry in the .bib, once accepted."""
    if p.clashes:
        print(f"  Replace the entry in {bib}:")
        for _, old in p.clashes:
            _changes(fixrefs.differences(old, p.entry or ""))
    else:
        print(f"  Add {p.key} to {bib}.")
    if _blocked(p, src) or dry or not typer.confirm("  Do it?", default=True):
        return False
    try:
        fixrefs.write_entry(bib, p)
    except RuntimeError as e:
        typer.secho(f"  not done: {e}", fg="red")
        return False
    return True


def _fix_zotero(p: Problem, dry: bool) -> bool:
    """Turn the Zotero item into the published work cited, once accepted."""
    ident = p.cited["ident"] or ""
    data = zotero.item(p.ref) if p.ref else None
    csl = fixrefs.doi_metadata(ident[4:]) if ident.startswith("doi:") else None
    changes = fixrefs.published(data, csl) if data and csl else {}
    if not data or not csl or not changes:
        print("  No description of it on doi.org: change the item in Zotero.")
        return False
    print("  Update the item in Zotero (title, authors, tags, files are kept):")
    _changes([(k, str(data.get(k) or ""), str(v)) for k, v in changes.items()])
    same = fixrefs.same_title(data, csl)
    if not same:
        typer.secho(
            f"  Careful, the title there is: {fixrefs._first(csl.get('title'))}",
            fg="yellow",
        )
    if dry or not typer.confirm("  Do it? (Zotero will ask you too)", default=same):
        return False
    try:
        zotero.update(p.ref or "", data, changes)
    except zotero.WriteError as e:
        typer.secho(f"  not done: {e}", fg="red")
        return False
    return True


def _by_hand(p: Problem) -> bool:
    """Let the user change things in Zotero; whether to look again."""
    link = zotero.select_url(p.ref) if p.ref else None
    ident = p.cited["ident"] or ""
    page = f"https://doi.org/{ident[4:]}" if ident.startswith("doi:") else None
    choices = {
        **({"o": "open the item in Zotero"} if link else {}),
        **({"w": "open its web page"} if page else {}),
        "r": "look again",
        "s": "skip",
    }
    print("  " + ", ".join(f"[{k}] {v}" for k, v in choices.items()))
    while True:
        c = typer.prompt("  ", default="s", prompt_suffix="> ").strip().lower()
        if c == "o" and link:
            typer.launch(link)
        elif c == "w" and page:
            typer.launch(page)
        elif c == "r":
            return True
        elif c == "s":
            return False


def _one(cited: dict, bib: str, src: Path, dry: bool) -> bool:
    """One reference, until it is in the .bib (True) or skipped."""
    while True:
        text = Path(bib).read_text()
        if fixrefs.answers(cited, text):
            typer.secho("  ✓ fixed", fg="green")
            return True
        p = fixrefs.diagnose(cited, text)
        print(f"  {explain(p, bib)}")
        if p.kind in ("new", "stale"):
            if _fix_bib(p, bib, src, dry):
                if fixrefs.answers(cited, Path(bib).read_text()):
                    continue
                typer.secho(
                    "  The new entry still lacks what the slide cites: see the item "
                    "in Zotero.",
                    fg="yellow",
                )
        elif p.kind == "identifier" and _fix_zotero(p, dry):
            continue
        if dry or not _by_hand(p):
            return False


def run(bib: Path, src: Path, dry: bool = False) -> int:
    """Every unresolved reference; the number left."""
    if not zotero.available():
        typer.secho(
            "Zotero is not running, or does not let other applications talk to it "
            "(Settings → Advanced).",
            fg="red",
            err=True,
        )
        raise typer.Exit(2)
    todo = fixrefs.unresolved(str(bib), src)
    if not todo:
        print("Every reference cited is in the bibliography.")
        return 0
    left = 0
    for n, cited in enumerate(todo, 1):
        typer.secho(
            f"\n[{n}/{len(todo)}] {_short(fixrefs.sync.written(cited))}", bold=True
        )
        if cited["text"] and cited["raw"]:
            print(f"  {_short(cited['text'])}")
        left += not _one(cited, str(bib), src, dry)
    print(f"\n{len(todo) - left} fixed, {left} left.")
    return left
