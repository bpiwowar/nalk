"""`nalk fix-refs`: the diagnosis, the .bib, the changes to a Zotero item.
All data made up; no Zotero, no network."""

from __future__ import annotations

from pathlib import Path

import pytest
from nalk_typst import fixrefs, sync, zotero
from nalk_slides import fix_refs

OLD = """@article{doeFirst2024,
\ttitle = {A First Paper},
\turl = {http://arxiv.org/abs/2401.00001},
\teprinttype = {arxiv},
\teprint = {2401.00001},
}

@misc{roeOther2020,
\ttitle = {Another Paper},
\tdoi = {10.1234/other},
}
"""
NEW = """@inproceedings{doeFirst2024,
\ttitle = {A First Paper},
\tdoi = {10.1234/first},
\tfile = {/home/someone/a.pdf},
}"""
CITED = '#reference("doi://10.1234/first Doe 2024, A First Paper")'
PREPRINT = {
    "key": "AAAA1111",
    "version": 3,
    "itemType": "preprint",
    "title": "A First Paper",
    "DOI": "10.48550/arXiv.2401.00001",
    "repository": "arXiv",
    "date": "2024-01-01",
    "tags": [{"tag": "x"}],
}
CSL = {
    "type": "proceedings-article",
    "title": "A first paper",
    "DOI": "10.1234/first",
    "container-title": ["Proceedings of Nothing"],
    "issued": {"date-parts": [[2024, 7]]},
    "page": "1-9",
}


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("main.bib").write_text(OLD)
    Path("src").mkdir()
    Path("src/a.typ").write_text(CITED)
    monkeypatch.setattr(zotero, "available", lambda: True)
    monkeypatch.setattr(zotero, "find", lambda *a: "user:42/AAAA1111")
    monkeypatch.setattr(zotero, "find_title", lambda *a: "user:42/AAAA1111")
    monkeypatch.setattr(zotero, "biblatex", lambda ref: NEW)
    return tmp_path


def _problem():
    (cited,) = fixrefs.unresolved("main.bib", Path("src"))
    return fixrefs.diagnose(cited, Path("main.bib").read_text())


def test_stale_entry_replaced_in_place(here):
    p = _problem()
    assert p.kind == "stale" and [k for k, _ in p.clashes] == ["doeFirst2024"]
    fixrefs.write_entry("main.bib", p)
    text = Path("main.bib").read_text()
    assert [k for k, _ in sync.entries(text)] == ["doeFirst2024", "roeOther2020"]
    assert "someone" not in text and "arxiv" not in text
    assert not fixrefs.unresolved("main.bib", Path("src"))


def test_key_of_another_work(here, monkeypatch):
    entry = NEW.replace("doeFirst2024", "roeOther2020")
    monkeypatch.setattr(zotero, "biblatex", lambda ref: entry)
    assert _problem().kind == "clash"


def test_other_identifier(here, monkeypatch):
    monkeypatch.setattr(zotero, "find", lambda *a: None)
    assert _problem().kind == "identifier"
    monkeypatch.setattr(zotero, "find_title", lambda *a: None)
    assert _problem().kind == "absent"


def test_published():
    new = fixrefs.published(PREPRINT, CSL)
    assert new["itemType"] == "conferencePaper"
    assert new["proceedingsTitle"] == "Proceedings of Nothing"
    assert new["date"] == "2024-07" and new["DOI"] == "10.1234/first"
    assert new["extra"] == "arXiv: 2401.00001"
    assert "title" not in new and "volume" not in new
    assert fixrefs.same_title(PREPRINT, CSL)
    assert fixrefs.published(PREPRINT, {**CSL, "type": "dataset"}) == {}


def test_update_asks_again_after_a_one_time_key(monkeypatch):
    sent, keys = [], iter(["k1", "k2"])
    monkeypatch.setattr(zotero, "_write_key", "spent")
    monkeypatch.setattr(zotero, "_authorize", lambda server: next(keys))
    monkeypatch.setattr(zotero, "_server_id", lambda: "S")
    monkeypatch.setattr(zotero, "type_fields", lambda t: {"title", "DOI"})

    def send(method, path, body, headers, timeout):
        sent.append((method, path, body))
        return (401, "") if headers["Zotero-API-Key"] == "spent" else (204, "")

    monkeypatch.setattr(zotero, "_send", send)
    zotero.update(
        "user:42/AAAA1111", PREPRINT, {"itemType": "conferencePaper", "DOI": "10.1/x"}
    )
    method, path, body = sent[-1]
    assert (len(sent), method, path) == (2, "PUT", "/users/0/items/AAAA1111")
    assert "repository" not in body  # not a field of the new type
    assert body["version"] == 3 and body["tags"] == [{"tag": "x"}]


def test_run(here, monkeypatch):
    # the preprint in Zotero, then (once updated there) the old entry
    done = []
    monkeypatch.setattr(zotero, "find", lambda *a: "user:42/AAAA1111" if done else None)
    monkeypatch.setattr(zotero, "item", lambda ref: PREPRINT)
    monkeypatch.setattr(zotero, "update", lambda *a: done.append(a))
    monkeypatch.setattr(fixrefs, "doi_metadata", lambda doi: CSL)
    monkeypatch.setattr(fix_refs.typer, "confirm", lambda *a, **k: True)
    assert fix_refs.run(Path("main.bib"), Path("src"), dry=True) == 1
    assert not done and Path("main.bib").read_text() == OLD
    assert fix_refs.run(Path("main.bib"), Path("src")) == 0
    assert len(done) == 1 and "10.1234/first" in Path("main.bib").read_text()


def test_entry_still_cited_by_its_key(here, monkeypatch):
    entry = NEW.replace("doeFirst2024", "doeRenamed2024").replace(
        "\tfile", "\turl = {http://arxiv.org/abs/2401.00001},\n\tfile"
    )
    monkeypatch.setattr(zotero, "biblatex", lambda ref: entry)
    monkeypatch.setattr(fix_refs, "_by_hand", lambda p: False)
    monkeypatch.setattr(fix_refs.typer, "confirm", lambda *a, **k: True)
    Path("src/b.typ").write_text("#cite(<doeFirst2024>)")
    assert fix_refs.run(Path("main.bib"), Path("src")) == 1
    assert Path("main.bib").read_text() == OLD
