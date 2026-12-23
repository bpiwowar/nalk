"""The dev server of one deck: build, serve, rebuild on change, live update.

The browser listens on /events (server-sent events): `hello` (the server's
identity: a page that reconnects to another server reloads), `building`
and `built` (around each rebuild: the viewer's spinner), `errors`,
`update` ({version, changed pages, skeleton?, layout, outline}), `goto`
(a slide, from VS Code) and `reload` (new widget code). Other routes:

- POST /annot {page, key, values}: shift-M wrote an annotation's place;
- POST /work {g, state, note?}: a slide's work state (#todo / #to-check /
  none, work.py), from the viewer (click on the note, shift-W, W then S);
- POST /option {overflow}: Touying's overflow check on or off (shift-O),
  then a full rebuild;
- GET /goto?file=<path>&line=<n>: move the open decks to that slide;
- GET /_deps: the graph of the course's dependencies (deps_page.py, shift-D);
- GET /timing: answers, so the viewer knows it can record slide times
  (ctrl-alt-T); POST /timing {session, events: [{ev, g?, f?}]}: appended
  to the course's timings.jsonl (timing.py);
- everything else: the files of out/<deck>/ (no caching).

Files are watched with watchfiles: a change to a .typ file, or to any file
the last compilation read, rebuilds the deck (in a thread: the compiler
releases the GIL); widgets/ rebuilds the widgets; the docs, the help.
Changes to nalk itself wait while its `.wip` exists (paths.wip_active).
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import uuid
from pathlib import Path

from aiohttp import web
from watchfiles import awatch

from nalk_typst import sync, zotero

from . import images, timing
from .build import DeckBuild, warn
from .paths import DOCS, TYPST, Course, wip_active, wip_gate

IGNORED_DIRS = {".git", "node_modules", ".cache", "out", "dist", "__pycache__", ".venv"}


class DevServer:
    def __init__(
        self, course: Course, deck: Path, out: Path, zotero_bib: str | None = None
    ):
        self.course = course
        # with the local Zotero: the .bib the references cited since start
        # are fetched into, on each change of the sources (`make serve`, ZOTERO)
        self.zotero_bib = zotero_bib
        self.not_in_zotero: set[str] = set()
        # images that could not be fetched: path -> origin (retried when the
        # origin changes)
        self.images_failed: dict[str, str] = {}
        self.deck = DeckBuild(course, deck, out, dev=True, serve=True)
        # Touying's overflow check, costly: on with OVERFLOW (the Makefile),
        # then shift-O in the viewer (POST /option)
        self.deck.set_touying_overflow(os.environ.get("NALK_OVERFLOW") == "1")
        self.boot = str(uuid.uuid4())
        self.clients: set[asyncio.Queue] = set()
        self.last_errors: dict | None = None
        self.lock = asyncio.Lock()

    # ---------------------------------------------------------------- events
    def send(self, msg: dict) -> None:
        for q in list(self.clients):
            q.put_nowait(msg)

    async def events(self, request: web.Request) -> web.StreamResponse:
        # no-transform: a proxy that compresses (serve-course) would
        # otherwise hold the events back
        resp = web.StreamResponse(
            headers={
                "Content-Type": "text/event-stream",
                "Cache-Control": "no-cache, no-transform",
            }
        )
        await resp.prepare(request)
        q: asyncio.Queue = asyncio.Queue()
        self.clients.add(q)
        try:
            await self._write(
                resp,
                {
                    "type": "hello",
                    "boot": self.boot,
                    "overflow": self.deck.touying_overflow,
                },
            )
            if self.last_errors:
                await self._write(resp, self.last_errors)
            while True:
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=25)
                except asyncio.TimeoutError:
                    await resp.write(b": keep-alive\n\n")
                    continue
                await self._write(resp, msg)
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            self.clients.discard(q)
        return resp

    @staticmethod
    async def _write(resp: web.StreamResponse, msg: dict) -> None:
        await resp.write(f"data: {json.dumps(msg)}\n\n".encode())

    # ---------------------------------------------------------------- routes
    async def annot(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
            r = self.deck.move_annot(
                body.get("page"), body.get("key"), body.get("values")
            )
        except Exception as e:  # the editor shows the message
            r = {"error": str(e)}
        return web.json_response(r, status=400 if "error" in r else 200)

    async def work(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
            r = self.deck.set_work(body.get("g"), body.get("state"), body.get("note"))
        except Exception as e:  # the viewer shows the message
            r = {"error": str(e)}
        return web.json_response(r, status=400 if "error" in r else 200)

    async def option(self, request: web.Request) -> web.Response:
        """Shift-O in the viewer: Touying's overflow check on or off
        (`{"overflow": bool}`), then a (full) rebuild."""
        try:
            on = bool((await request.json())["overflow"])
        except Exception as e:
            return web.json_response({"error": str(e)}, status=400)
        async with self.lock:  # not during a build
            self.deck.set_touying_overflow(on)
        self.send({"type": "option", "overflow": on})
        asyncio.create_task(self.rebuild())
        return web.json_response({"overflow": on})

    def _zotero_state(self) -> dict:
        assert self.zotero_bib
        return {
            "zotero": zotero.available(),
            "missing": sync.unresolved(self.zotero_bib, self.course.src),
        }

    async def zotero_get(self, request: web.Request) -> web.Response:
        """Z in the viewer: the references cited and not in the .bib, and
        whether Zotero is running. `{"off": true}` without ZOTERO."""
        if not self.zotero_bib:
            return web.json_response({"off": True})
        return web.json_response(await asyncio.to_thread(self._zotero_state))

    async def zotero_recheck(self, request: web.Request) -> web.Response:
        """Z, recheck: look the missing references up in Zotero again (those
        not found before too: added to Zotero since), then rebuild if any
        was added to the .bib. `{"added": n, "missing": […], "zotero": bool}`."""
        if not self.zotero_bib:
            return web.json_response({"off": True})
        self.not_in_zotero.clear()
        try:
            added = await asyncio.to_thread(
                sync.fetch_new, self.zotero_bib, self.course.src, self.not_in_zotero
            )
            state = await asyncio.to_thread(self._zotero_state)
        except Exception as e:  # the viewer shows the message
            return web.json_response({"error": repr(e)}, status=500)
        if added:
            asyncio.create_task(self.rebuild())
        return web.json_response({"added": added, **state})

    async def timing_probe(self, request: web.Request) -> web.Response:
        return web.json_response({"ok": True, "deck": self.deck.id})

    async def timing(self, request: web.Request) -> web.Response:
        """The viewer's slide-time events, appended to the log with what
        identifies their slide now (timing.py)."""
        try:
            body = json.loads(await request.text())
            session = str(body["session"])[:64]
            events = body["events"]
            if not isinstance(events, list):
                raise ValueError("events: a list")
        except Exception as e:
            return web.json_response({"error": str(e)}, status=400)
        t = timing.now()
        records = []
        for e in events[:100]:
            if not isinstance(e, dict) or e.get("ev") not in ("show", "tick", "stop"):
                continue
            r = {"t": t, "deck": self.deck.id, "session": session, "ev": e["ev"]}
            if e["ev"] == "show":
                g = e.get("g")
                r["g"] = g
                if isinstance(e.get("f"), int):
                    r["f"] = e["f"]
                r.update(self.deck.slide_identity(g))
                r["version"] = self.deck.version
            records.append(r)
        try:
            await asyncio.to_thread(
                timing.append, timing.log_path(self.course), records
            )
        except OSError as e:
            warn(f"timing: {e}")
            return web.json_response({"error": str(e)}, status=500)
        return web.json_response({"ok": True, "n": len(records)})

    async def goto(self, request: web.Request) -> web.Response:
        file = request.query.get("file", "")
        line = int(request.query.get("line", "0") or 0)
        rel = os.path.relpath((self.course.root / file).resolve(), self.course.root)
        g = self.deck.slide_at(rel, line)
        if g is None:
            return web.Response(status=404, text="no slide at that line\n")
        self.send({"type": "goto", "g": g})
        return web.Response(text=f"slide {g}\n")

    async def deps(self, request: web.Request) -> web.Response:
        """shift-D in the viewer: the graph of what the course's modules and
        slides need (deps.py); only this deck's slides can be opened here."""
        from .deps import build
        from .deps_page import render
        from .site import schedule

        def page() -> str:
            g = build(self.course, schedule(self.course))
            slides = "slides" in request.query
            return render(
                g, slides, {self.deck.id: "./"}, self.deck.out.parent, "events"
            )

        text = await asyncio.to_thread(page)
        return web.Response(text=text, content_type="text/html")

    async def static(self, request: web.Request) -> web.StreamResponse:
        rel = request.match_info.get("path", "")
        if rel == "" or rel.endswith("/"):
            rel += "index.html"
        f = (self.deck.out / rel).resolve()
        if not f.is_relative_to(self.deck.out) or not f.is_file():
            return web.Response(status=404)
        return web.FileResponse(f, headers={"Cache-Control": "no-store"})

    # --------------------------------------------------------------- rebuild
    async def rebuild(self) -> None:
        self.send({"type": "building"})
        try:
            await self._rebuild()
        finally:  # after its errors / update: always, even when nothing changed
            self.send({"type": "built"})

    async def _rebuild(self) -> None:
        async with self.lock:
            try:
                r = await asyncio.to_thread(self.deck.build)
            except Exception as e:  # keep serving
                warn(f"build failed: {e!r}")
                return
        d = self.deck
        if not r.ok:
            self.last_errors = {"type": "errors", "errors": r.errors}
            self.send(self.last_errors)
            return
        if self.last_errors:
            self.last_errors = None
            self.send({"type": "errors", "errors": []})
        if r.changed or r.skeleton or r.layout or r.outline:
            self.send(
                {
                    "type": "update",
                    "version": d.version,
                    "changed": r.changed,
                    "skeleton": r.skeleton,
                    "layout": json.loads(d.layout) if r.layout else None,
                    "outline": json.loads(d.outline_json) if r.outline else None,
                }
            )

    async def watch(self) -> None:
        roots = {self.course.root}
        engine = TYPST.resolve()
        if not engine.is_relative_to(self.course.root):
            roots.add(engine)
        roots.add(DOCS.resolve())
        widgets = (self.course.src / "widgets").resolve()

        def interesting(_change, path: str) -> bool:
            parts = Path(path).parts
            return not any(p in IGNORED_DIRS for p in parts)

        held: set[Path] = set()  # nalk's changes, while it is edited (.wip)
        # yield_on_timeout: a .wip going stale (no event) releases them too
        async for changes in awatch(
            *roots,
            watch_filter=interesting,
            debounce=50,
            step=20,
            rust_timeout=2000,
            yield_on_timeout=True,
        ):
            had = bool(held)
            paths = wip_gate(
                {Path(p).resolve() for _, p in changes}, held, wip_active()
            )
            if held and not had:
                print("nalk is being edited (.wip): waiting", flush=True)  # noqa: T201
            elif had and not held:
                print("nalk edited (.wip gone): applying its changes", flush=True)  # noqa: T201
            if not paths:
                continue
            deps = {p.resolve() for p in self.deck.dependencies}
            if any(p.is_relative_to(widgets) for p in paths):
                try:
                    if await asyncio.to_thread(self.deck.write_widgets):
                        self.send({"type": "reload"})
                except RuntimeError as e:
                    warn(f"widgets: {e}")
            if any(
                p.is_relative_to(DOCS.resolve()) or p.suffix == ".md" for p in paths
            ) or any(p.suffix == ".typ" and p.is_relative_to(engine) for p in paths):
                await asyncio.to_thread(self.deck.write_docs)
            if self.zotero_bib and any(
                p.suffix == ".typ" and p.is_relative_to(self.course.src) for p in paths
            ):
                try:
                    await asyncio.to_thread(
                        sync.fetch_new,
                        self.zotero_bib,
                        self.course.src,
                        self.not_in_zotero,
                    )
                except Exception as e:  # keep serving
                    warn(f"references: {e!r}")
            # images given by an origin and missing: fetched as they are
            # written, as `make images` does at start
            if any(
                p.suffix == ".typ" and p.is_relative_to(self.course.src) for p in paths
            ):
                try:
                    await asyncio.to_thread(
                        images.fetch_new, self.course, self.images_failed
                    )
                except Exception as e:  # keep serving
                    warn(f"images: {e!r}")
            if any(p.suffix == ".typ" or p in deps for p in paths):
                await self.rebuild()


async def _serve(server: DevServer, port: int | None, socket: str | None) -> None:
    app = web.Application(client_max_size=4 * 1024**2)
    app.router.add_get("/events", server.events)
    app.router.add_post("/annot", server.annot)
    app.router.add_post("/work", server.work)
    app.router.add_post("/option", server.option)
    app.router.add_get("/goto", server.goto)
    app.router.add_get("/_deps", server.deps)
    app.router.add_get("/timing", server.timing_probe)
    app.router.add_get("/zotero", server.zotero_get)
    app.router.add_post("/zotero", server.zotero_recheck)
    app.router.add_post("/timing", server.timing)
    app.router.add_get("/{path:.*}", server.static)
    runner = web.AppRunner(app, handle_signals=False, shutdown_timeout=0.5)
    await runner.setup()
    if socket:
        Path(socket).unlink(
            missing_ok=True
        )  # left by a server that did not stop cleanly
        site: web.BaseSite = web.UnixSite(runner, socket)
    else:
        site = web.TCPSite(runner, "localhost", port)
    await site.start()
    where = f"listening on {socket}" if socket else f"http://localhost:{port}"
    print(where, flush=True)  # noqa: T201
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(sig, stop.set)
    watcher = asyncio.create_task(server.watch())
    try:
        await stop.wait()
    finally:
        watcher.cancel()
        await runner.cleanup()
        if socket:
            Path(socket).unlink(missing_ok=True)


def serve(
    course: Course,
    deck: Path,
    out: Path,
    port: int = 8000,
    socket: str | None = None,
    zotero_bib: str | None = None,
) -> None:
    server = DevServer(course, deck, out, zotero_bib)
    server.deck.build_all()
    asyncio.run(_serve(server, port, socket))
