"""Measured slide times: recorded while presenting, written back as `#timing`.

While a deck is presented from a nalk server (`make serve`,
`serve-course`), ctrl-alt-T in the viewer turns recording on (or off). The
viewer then posts events to the deck server (POST /timing): `show` (a slide
is on screen), `tick` (it still is, every 15 s) and `stop` (recording off, tab
hidden or closed). The server adds what identifies the slide at that time
(file, line, heading line, title, id) and appends one JSON line per event to
the course's log, `timings.jsonl` (append-only, under an exclusive lock: the
course server runs one deck server per deck, as separate processes).

`apply()` (`nalk timing apply`, or the live index page) turns the log
into durations: per page load (`session`), a `show` lasts until the next
`show` / `stop`, else its last `tick`; a silence of more than GAP seconds ends
it; segments under MIN_SEGMENT seconds (paging through) are dropped. The
durations are summed per deck, day and slide (a slide shown several times
adds up), each slide found again in the current sources (same file and
heading line, else same file and title, nearest line; else the same id),
and written into them as `#timing("<day>", "<duration>")` after the slide's
heading: a slide keeps one per day it was given (one per year, typically).

Once applied, a page load's records leave the log for `timings.applied.jsonl`
(all of them, or none: a session with a slide that could not be placed, or
still being recorded, stays). Only the days with records in the log are
written; a day's value is computed from both files and replaces the one in
the sources, so applying again changes nothing (idempotent), and a day
recorded in several goes adds up. `--date` writes that day again even with
nothing new. Slides that cannot be found are reported, and stay in the log
unless `drop` (deleted slides: their time is lost).
"""

from __future__ import annotations

import fcntl
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from nalk_typst.calls import find_calls

LOG_NAME = "timings.jsonl"
ARCHIVE_NAME = "timings.applied.jsonl"  # the records already applied
TICK = 15  # seconds between the viewer's ticks
GAP = 60  # a longer silence ends the segment
MIN_SEGMENT = 3  # shorter segments are paging through

_HEADING = re.compile(r"^\s*=+(\s|$)")  # `===` alone: a continuation slide
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ------------------------------------------------------------------ the log
def log_path(course) -> Path:
    return course.root / LOG_NAME


def archive_path(course) -> Path:
    return course.root / ARCHIVE_NAME


def _line(r: dict) -> str:
    return json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n"


def session_key(r: dict) -> tuple:
    return (r.get("deck"), r.get("session"))


def append(path: Path, records: list[dict]) -> None:
    """Append `records` to the log, one JSON line each, in one write under
    an exclusive lock."""
    if not records:
        return
    data = "".join(_line(r) for r in records).encode()
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            os.write(fd, data)
            os.fsync(fd)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def read_log(path: Path) -> list[dict]:
    """The log's records (lines that do not parse are skipped)."""
    if not path.exists():
        return []
    with open(path, "rb") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_SH)
        try:
            text = f.read().decode("utf-8", "replace")
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    out = []
    for line in text.splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and "t" in r and "ev" in r:
            out.append(r)
    return out


def read_all(course) -> tuple[list[dict], list[dict]]:
    """(applied records, pending records): the archive and the log, without
    the log's records of sessions already in the archive (left there if
    moving them was interrupted)."""
    applied = read_log(archive_path(course))
    done = {session_key(r) for r in applied}
    pending = [r for r in read_log(log_path(course)) if session_key(r) not in done]
    return applied, pending


def move_to_archive(course, sessions: set[tuple]) -> None:
    """Move the log's records of `sessions` ((deck, session)) to the
    archive: appended there first, then removed from the log (under its
    lock, so that what the servers append meanwhile is kept)."""
    if not sessions:
        return
    path = log_path(course)
    fd = os.open(path, os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            with os.fdopen(os.dup(fd), "rb") as f:
                lines = f.read().decode("utf-8", "replace").splitlines(keepends=True)
            moved, kept = [], []
            for line in lines:
                try:
                    r = json.loads(line)
                except ValueError:
                    r = None
                if isinstance(r, dict) and session_key(r) in sessions:
                    moved.append(r)
                else:
                    kept.append(line if line.endswith("\n") else line + "\n")
            append(archive_path(course), moved)
            data = "".join(kept).encode()
            os.lseek(fd, 0, os.SEEK_SET)
            os.ftruncate(fd, 0)
            os.write(fd, data)
            os.fsync(fd)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def now() -> str:
    """The current time, ISO 8601 with the local offset."""
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


# ------------------------------------------------------------- durations
_DURATION = re.compile(r"^\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?\s*(?:(\d+)\s*s?)?\s*$")


def parse_duration(d) -> int | None:
    """ "4m30s", "1h2m", "45s", "45", 45 -> seconds."""
    if isinstance(d, bool):
        return None
    if isinstance(d, (int, float)):
        return int(d)
    m = _DURATION.match(str(d))
    if not m or not any(m.groups()):
        return None
    h, mi, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + s


def fmt_duration(seconds: float) -> str:
    """Seconds as "4m30s" ("45s", "1h02m00s")."""
    s = int(round(seconds))
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    if h:
        return f"{h}h{m:02d}m{s:02d}s"
    if m:
        return f"{m}m{s:02d}s"
    return f"{s}s"


def _time(r: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(r["t"])
    except (KeyError, TypeError, ValueError):
        return None


@dataclass
class Segment:
    deck: str
    date: str
    rec: dict  # the `show` record: what identified the slide
    seconds: float


def segments(records: list[dict]) -> list[Segment]:
    """The time each `show` was on screen, per page load (`session`)."""
    by_session: dict[tuple, list[tuple[datetime, dict]]] = {}
    for r in records:
        t = _time(r)
        if t is not None:
            by_session.setdefault((r.get("deck"), r.get("session")), []).append((t, r))
    out: list[Segment] = []
    for (deck, _), recs in by_session.items():
        recs.sort(key=lambda x: x[0])
        cur: list | None = None  # [start, last seen, record]

        def close(end: datetime) -> None:
            start, _, rec = cur
            secs = (end - start).total_seconds()
            if secs >= MIN_SEGMENT:
                out.append(Segment(deck, start.date().isoformat(), rec, secs))

        for t, r in recs:
            if cur and (t - cur[1]).total_seconds() > GAP:
                close(cur[1])
                cur = None
            ev = r.get("ev")
            if ev == "show":
                if cur:
                    close(t)
                cur = [t, t, r]
            elif ev == "tick":
                if cur:
                    cur[1] = t
            elif ev == "stop":
                if cur:
                    close(t)
                cur = None
        if cur:
            close(cur[1])
    return out


# ------------------------------------------------------------ resolution
def slide_nodes(outline: dict) -> list[dict]:
    """The outline's slides that have a source location, in order."""
    out: list[dict] = []

    def walk(n: dict) -> None:
        if n.get("kind") == "slide" and n.get("src") and n.get("g") is not None:
            out.append(n)
        for c in n.get("children") or []:
            walk(c)

    walk(outline)
    return out


def heading_line(root: Path, file: str, line: int) -> str:
    try:
        lines = (root / file).read_text().split("\n")
    except OSError:
        return ""
    return lines[line - 1].strip() if 0 < line <= len(lines) else ""


def resolve(rec: dict, nodes: list[dict], heading_of) -> dict | None:
    """The node of `nodes` that is the slide `rec` was recorded on."""
    file, line = rec.get("file"), rec.get("line") or 0

    def nearest(ns: list[dict]) -> dict | None:
        return min(ns, key=lambda n: abs(n["src"]["line"] - line)) if ns else None

    same_file = [n for n in nodes if n["src"]["file"] == file]
    if rec.get("heading"):
        found = nearest([n for n in same_file if heading_of(n) == rec["heading"]])
        if found:
            return found
    if rec.get("title"):
        found = nearest([n for n in same_file if n.get("title") == rec["title"]])
        if found:
            return found
    if rec.get("id"):
        found = [n for n in nodes if n.get("id") == rec["id"]]
        if len(found) == 1:
            return found[0]
    return None


# ---------------------------------------------------------- source edits
@dataclass
class Call:
    start: int  # the `#`
    end: int  # after the `)`
    line: int  # 1-based
    date: str | None


def find_timings(src: str) -> list[Call]:
    out = []
    for c in find_calls(src, ["timing"]):
        if c.close is None:
            continue
        first = c.positional[0] if c.positional else None
        date = first.string if first else None
        out.append(Call(c.hash_start(src), c.end, c.line, date))
    return out


def set_timing(
    src: str, start: int, end: float, date: str, duration: str
) -> tuple[str, int] | str:
    """`src` with the slide of lines [`start`, `end`) (`start` its heading)
    given `#timing("<date>", "<duration>")`: the day's call replaced, else
    a new one among the others (sorted by day), else right after the heading.
    -> (source, line of the call), or an error message."""
    lines = src.split("\n")
    if not (0 < start <= len(lines)) or not _HEADING.match(lines[start - 1]):
        return f"no heading at line {start}"
    call = f'#timing("{date}", "{duration}")'
    calls = [c for c in find_timings(src) if start <= c.line < end]
    same = [c for c in calls if c.date == date]
    if same:
        c = same[0]
        return src[: c.start] + call + src[c.end :], c.line
    indent = re.match(r"\s*", lines[start - 1]).group(0)
    later = [c for c in calls if c.date and c.date > date]
    if later:
        at = later[0].line  # before it, on a line of its own
    elif calls:
        at = calls[-1].line + 1
    else:
        at = start + 1
    lines.insert(at - 1, indent + call)
    return "\n".join(lines), at


# ----------------------------------------------------------------- apply
@dataclass
class DeckReport:
    deck: str
    # {date, title, file, line, duration, seconds}
    written: list[dict] = field(default_factory=list)
    # {date, title, seconds, why}
    skipped: list[dict] = field(default_factory=list)
    # day -> seconds on the title and section pages (no #timing for them)
    pages: dict[str, float] = field(default_factory=dict)
    # the sessions with a slide not written: they stay in the log
    unplaced: set = field(default_factory=set)

    def json(self) -> dict:
        return {"deck": self.deck, "written": self.written, "skipped": self.skipped}


def totals(records: list[dict]) -> dict[tuple[str, str], float]:
    """(deck, day) -> seconds recorded."""
    out: dict[tuple[str, str], float] = {}
    for s in segments(records):
        out[(s.deck, s.date)] = out.get((s.deck, s.date), 0) + s.seconds
    return out


def apply_deck(
    root: Path,
    deck: str,
    outline: dict,
    records: list[dict],
    date: str | None = None,
    dry_run: bool = False,
    days: set[str] | None = None,
) -> DeckReport:
    """Write the recorded times of `deck` (on day `date`, else every day;
    only `days` if given) into its sources, `outline` being its current
    outline."""
    report = DeckReport(deck)
    nodes = slide_nodes(outline)
    headings: dict[int, str] = {}

    def heading_of(n: dict) -> str:
        g = n["g"]
        if g not in headings:
            headings[g] = heading_line(root, n["src"]["file"], n["src"]["line"])
        return headings[g]

    # (day, g) -> seconds; what could not be placed, by day and title
    found: dict[tuple[str, int], float] = {}
    node_of: dict[int, dict] = {}
    lost: dict[tuple[str, str], float] = {}
    sessions_of: dict[tuple[str, int], set] = {}
    for s in segments(records):
        if s.deck != deck or (date and s.date != date):
            continue
        if days is not None and s.date not in days:
            continue
        if not s.rec.get("file"):  # a title or section page
            report.pages[s.date] = report.pages.get(s.date, 0) + s.seconds
            continue
        n = resolve(s.rec, nodes, heading_of)
        if n is None:
            k = (s.date, s.rec.get("title") or s.rec.get("id") or "?")
            lost[k] = lost.get(k, 0) + s.seconds
            report.unplaced.add(session_key(s.rec))
            continue
        sessions_of.setdefault((s.date, n["g"]), set()).add(session_key(s.rec))
        node_of[n["g"]] = n
        found[(s.date, n["g"])] = found.get((s.date, n["g"]), 0) + s.seconds
    for (day, title), secs in sorted(lost.items()):
        report.skipped.append(
            {"date": day, "title": title, "seconds": round(secs), "why": "not found"}
        )

    # one file at a time, from the bottom up: lines inserted do not move
    # the slides still to write
    def bottom_up(item):
        (day, g), _ = item
        n = node_of[g]
        return (n["src"]["file"], -n["src"]["line"], day)

    sources: dict[str, str] = {}
    for (day, g), secs in sorted(found.items(), key=bottom_up):
        n = node_of[g]
        file, line = n["src"]["file"], n["src"]["line"]
        nxt = [
            m["src"]["line"]
            for m in nodes
            if m["src"]["file"] == file and m["src"]["line"] > line
        ]
        end = min(nxt) if nxt else float("inf")
        if file not in sources:
            try:
                sources[file] = (root / file).read_text()
            except OSError as e:
                report.skipped.append(
                    {
                        "date": day,
                        "title": n.get("title"),
                        "seconds": round(secs),
                        "why": str(e),
                    }
                )
                report.unplaced |= sessions_of[(day, g)]
                continue
        before = sources[file]
        r = set_timing(before, line, end, day, fmt_duration(secs))
        if isinstance(r, str):
            report.skipped.append(
                {"date": day, "title": n.get("title"), "seconds": round(secs), "why": r}
            )
            report.unplaced |= sessions_of[(day, g)]
            continue
        sources[file], _ = r
        report.written.append(
            {
                "date": day,
                "title": n.get("title"),
                "file": file,
                "line": line,  # the slide's heading, before the edits
                "duration": fmt_duration(secs),
                "seconds": round(secs),
            }
        )
    if not dry_run:
        for file, text in sources.items():
            path = root / file
            if path.read_text() != text:
                path.write_text(text)
    report.written.sort(key=lambda w: (w["date"], w["file"], w["line"]))
    return report


def recorded_days(records: list[dict], deck: str) -> dict[str, float]:
    """Day -> seconds recorded for `deck`."""
    return {
        day: secs for (d, day), secs in sorted(totals(records).items()) if d == deck
    }


def written_days(outline: dict) -> set[str]:
    """The days some slide of `outline` has a #timing for."""
    return {
        t["date"]
        for n in slide_nodes(outline)
        for t in n.get("timings") or []
        if t.get("date")
    }


def valid_date(d: str | None) -> bool:
    return d is None or bool(_DATE.match(d))


# ------------------------------------------------------- the whole course
def _active(recs: list[dict], at: datetime) -> bool:
    """Whether a session is perhaps still being recorded."""
    ts = [t for t in map(_time, recs) if t is not None]
    return bool(ts) and (at - max(ts)).total_seconds() <= GAP


def apply(
    course,
    decks: list[str] | None = None,
    date: str | None = None,
    dry_run=False,
    drop=False,
) -> list[DeckReport]:
    """Write the recorded times of `decks` (default: every deck in the log)
    into the sources, for the days with records in the log (and `date`, if
    given, even without), then move the sessions applied to the archive
    (with `drop`, those with slides not written too: their time is lost);
    each deck's outline is compiled (as `make outline`)."""
    from .outline import compile_outlines, schedule_decks

    applied, pending = read_all(course)
    records = applied + pending
    todo: dict[str, set[str]] = {}  # deck -> days to write
    for s in segments(pending):
        if s.deck and (not date or s.date == date):
            todo.setdefault(s.deck, set()).add(s.date)
    if date:
        for s in segments(applied):
            if s.deck and s.date == date:
                todo.setdefault(s.deck, set()).add(date)
    by_session: dict[tuple, list[dict]] = {}
    for r in pending:
        by_session.setdefault(session_key(r), []).append(r)
    in_log = sorted(set(todo) | {d for d, _ in by_session if d})
    wanted = [d for d in (decks or in_log) if d in in_log]
    if not wanted:
        return []
    known = {d["id"] for d in schedule_decks(course, [])} | set(course.deck_ids())
    selected = schedule_decks(course, [d for d in wanted if d in known])
    reports = []
    for deck, outline in compile_outlines(course, selected):
        reports.append(
            apply_deck(
                course.root,
                deck["id"],
                outline,
                records,
                date,
                dry_run,
                todo.get(deck["id"], set()),
            )
        )
    if not dry_run:
        at = datetime.now().astimezone()
        done_decks = {r.deck for r in reports}
        unplaced = set() if drop else set().union(*(r.unplaced for r in reports))
        move_to_archive(
            course,
            {
                key
                for key, recs in by_session.items()
                if key[0] in done_decks
                and key not in unplaced
                and not _active(recs, at)
                and (
                    not date
                    or all(s.date == date for s in segments(recs))
                    and (_time(recs[0]) or at).date().isoformat() == date
                )
            },
        )
    return reports


def report_lines(
    reports: list[DeckReport], dry_run: bool = False, drop: bool = False
) -> list[str]:
    out = []
    for r in reports:
        days: dict[str, list[dict]] = {}
        for w in r.written:
            days.setdefault(w["date"], []).append(w)
        verb = "would write" if dry_run else "wrote"
        for day, ws in sorted(days.items()):
            total = sum(w["seconds"] for w in ws)
            out.append(
                f"{r.deck} {day}: {verb} {len(ws)} #timing, {fmt_duration(total)} in all"
            )
        for day, secs in sorted(r.pages.items()):
            out.append(f"{r.deck} {day}: {fmt_duration(secs)} on title / section pages")
        for s in r.skipped:
            out.append(
                f"{r.deck} {s['date']}: {'dropped' if drop else 'NOT written'}:"
                f" {s['title']!r} ({fmt_duration(s['seconds'])}): {s['why']}"
            )
        if not r.written and not r.skipped and not r.pages:
            out.append(f"{r.deck}: nothing recorded")
    return out
