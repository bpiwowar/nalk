"""Writing the question files back (the editor), keeping what the teacher
wrote: comments, the order of keys, the quoting and the style (flow or block)
of what does not change. Only what changed is rewritten, so the diffs stay
small.

The files' layout (ruamel.yaml's indentation, the same for every file)::

    questions:
      - id: ...          # a list indented by 2, its items' keys by 4
        answers:
          - {text: ..., correct: true}
"""

from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import LiteralScalarString


def _yaml() -> YAML:
    y = YAML(typ="rt")
    y.preserve_quotes = True
    y.width = 4096  # no folding of long lines
    y.indent(mapping=2, sequence=4, offset=2)
    return y


def read(path: Path) -> CommentedMap:
    data = _yaml().load(path.read_text(encoding="utf-8")) or CommentedMap()
    if "questions" not in data or data["questions"] is None:
        data["questions"] = CommentedSeq()
    return data


def dump(data: Any) -> str:
    buf = io.StringIO()
    _yaml().dump(data, buf)
    return buf.getvalue()


def write(path: Path, data: CommentedMap) -> None:
    """Atomically (a temporary file, then a rename)."""
    text = dump(data)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# ------------------------------------------------------------- merging
def _scalar(old: Any, new: Any) -> Any:
    """`new`, in `old`'s style when it is the same value (its quotes); a
    multi-line string as a literal block (|)."""
    if isinstance(old, str) and isinstance(new, str) and old.strip() == new.strip():
        return old  # same text: the original scalar (quotes, |)
    if old == new and type(old) is type(new):
        return old
    if isinstance(new, str) and "\n" in new.strip("\n"):
        return LiteralScalarString(new.rstrip("\n") + "\n")
    return new


def _new_node(value: Any, flow: bool | None = None) -> Any:
    if isinstance(value, dict):
        m = CommentedMap()
        for k, v in value.items():
            m[k] = _new_node(v)
        if flow is None:
            flow = (
                all(
                    not isinstance(v, (dict, list))
                    and not (isinstance(v, str) and ("\n" in v or len(v) > 60))
                    for v in value.values()
                )
                and len(value) <= 3
            )
        if flow:
            m.fa.set_flow_style()
        return m
    if isinstance(value, list):
        s = CommentedSeq()
        for v in value:
            s.append(_new_node(v))
        return s
    return _scalar(None, value)


def merge(old: Any, new: Any) -> Any:
    """`old` (a ruamel node) updated in place to the value `new` (plain
    Python data), keeping what is unchanged as it was."""
    if isinstance(old, CommentedMap) and isinstance(new, dict):
        for k in [k for k in old if k not in new]:
            del old[k]
        pos = 0
        for k, v in new.items():
            if k in old:
                old[k] = merge(old[k], v)
            else:
                old.insert(min(pos, len(old)), k, _new_node(v))
            pos = list(old).index(k) + 1
        return old
    if isinstance(old, CommentedSeq) and isinstance(new, list):
        flow = None
        for i, v in enumerate(new):
            if i < len(old):
                old[i] = merge(old[i], v)
            else:
                # a new item: as its siblings (flow or not)
                if flow is None and len(old) and isinstance(old[0], CommentedMap):
                    flow = old[0].fa.flow_style()
                old.append(_new_node(v, flow if isinstance(v, dict) else None))
        del old[len(new) :]
        return old
    if isinstance(new, (dict, list)):
        return _new_node(new)
    return _scalar(old, new)


# ------------------------------------------------------- operations
def _find(data: CommentedMap, qid: str) -> int:
    for i, q in enumerate(data["questions"]):
        if isinstance(q, dict) and str(q.get("id")) == qid:
            return i
    raise KeyError(qid)


def update_question(path: Path, qid: str, value: dict) -> None:
    data = read(path)
    i = _find(data, qid)
    data["questions"][i] = merge(data["questions"][i], value)
    write(path, data)


def add_question(path: Path, value: dict, after: str | None = None) -> None:
    data = read(path)
    qs = data["questions"]
    node = _new_node(value, flow=False)
    # each answer / source on a line of its own, in flow style
    for key in ("answers", "sources"):
        if key in node:
            node[key] = CommentedSeq(_new_node(a) for a in value[key])
    i = _find(data, after) + 1 if after else len(qs)
    qs.insert(i, node)
    write(path, data)


def delete_question(path: Path, qid: str) -> dict:
    """Removes it; returns its value (plain data)."""
    data = read(path)
    i = _find(data, qid)
    value = _plain(data["questions"][i])
    del data["questions"][i]
    write(path, data)
    return value


def new_file(path: Path, cid: str, title: str, lecture: str | None) -> None:
    data = CommentedMap()
    cat = CommentedMap(id=cid, title=title)
    if lecture:
        cat["lecture"] = lecture
    cat.fa.set_flow_style()
    data["category"] = cat
    data["questions"] = CommentedSeq()
    write(path, data)


def _plain(node: Any) -> Any:
    if isinstance(node, dict):
        return {str(k): _plain(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_plain(v) for v in node]
    if isinstance(node, str):
        return str(node)
    return node
