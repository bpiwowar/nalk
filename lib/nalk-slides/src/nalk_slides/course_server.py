"""The dev server of the whole course (`make serve-course` / `make serve-dev`).

`site`: the site it shows (nalk.sites: what it lists, for whom; or the
former `dev` flag: `False` the main site, `True` the dev one).

The site's pages (nalk.site, the core's; the index on /), rendered again
when a source, a template, a data file or a file a kind's entries come from
(say a practical's source) changed (outlines recomputed, the open pages
reloaded via /_events); each deck on /[<decks>/]<id>/, served by its own
dev server (`nalk serve --socket=<out>/<id>.sock`), started on its
first request and proxied; the graph of the course's dependencies on /_deps
(deps_page.py); other files from the static directories, in order.

A deck server this server started is stopped once no request to its deck has
been open for `idle` seconds (0: never), to free its memory: an open deck
page keeps its live-reload stream (/events) open, so this is when no page of
the deck has been open for that long. It starts again on the next request.

When nalk's own code changes, the server restarts (with the deck servers
it started): a long-running server would otherwise keep serving what the old
code computed (say, links in an older format). Not while nalk's `.wip`
exists (it is being edited): once, after.
"""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import time
from functools import cache
from pathlib import Path

import aiohttp
from aiohttp import web

from nalk.site import data_files, kind_files, render_pages

from .paths import Course, course_file, wip_active
from .site import deck_ids, schedule, site_context
from .timing import log_path as timing_log

# nalk's own Python code: the packages of the workspace this server runs
# (the core, the Typst layer, the slides), and those of the other plugins
CODE_MODULES = ("nalk", "nalk_typst", "nalk_slides")


@cache
def code_dirs() -> tuple[Path, ...]:
    """The directories of nalk's Python packages (and its plugins')."""
    import importlib

    from nalk.plugins import plugin_modules

    names = dict.fromkeys([*CODE_MODULES, *plugin_modules()])
    out = []
    for name in names:
        try:
            module = importlib.import_module(name)
        except ImportError:
            continue
        if module.__file__:
            out.append(Path(module.__file__).resolve().parent)
    return tuple(out)


def code_mtime() -> float:
    """When nalk's Python code last changed."""
    return max(
        (f.stat().st_mtime for d in code_dirs() for f in d.rglob("*.py")),
        default=0.0,
    )


def code_ok() -> bool:
    """Whether the (changed) code imports, before restarting on it."""
    r = subprocess.run(
        [
            sys.executable,
            "-c",
            "import nalk.cli, nalk_slides.cli, nalk_slides.course_server;"
            " nalk.cli.load_plugins()",
        ],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        print(  # noqa: T201
            f"[site] nalk's code changed but does not import, not restarting:\n{r.stderr}",
            flush=True,
        )
    return r.returncode == 0


class CourseServer:
    def __init__(
        self,
        course: Course,
        statics: list[Path],
        sockets: Path,
        site=False,
        decks: str = "",
        site_url: str = "",
        idle: float = 300,
    ):
        self.idle = idle
        # requests to each deck being served (its /events streams included)
        self.active: dict[str, int] = {}
        self.idlers: dict[str, asyncio.TimerHandle] = {}
        self.course = course
        # a nalk.sites.Site, or the former `dev` flag
        self.site = site
        self.statics = [s.resolve() for s in statics]
        self.decks = decks.strip("/")
        self.site_url = site_url
        self.sockets = sockets.resolve()
        # the deck servers this server started (one started by hand is left alone)
        self.children: dict[str, subprocess.Popen] = {}
        self.starting: dict[str, asyncio.Task] = {}
        self.cached: tuple[float, dict[str, str]] | None = None
        self.listeners: set[asyncio.Queue] = set()
        self.code = code_mtime()
        self.restart = False
        self.boot = f"{os.getpid()}-{time.time()}"

    def ids(self) -> list[str]:
        sched = schedule(self.course)
        return deck_ids(self.course, sched, site_context(sched, self.site).site)

    def socket_of(self, deck: str) -> Path:
        return self.sockets / f"{deck}.sock"

    async def up(self, socket: Path) -> bool:
        if not socket.exists():
            return False
        try:
            conn = aiohttp.UnixConnector(path=str(socket))
            async with aiohttp.ClientSession(connector=conn) as s:
                async with s.get(
                    "http://deck/", timeout=aiohttp.ClientTimeout(total=5)
                ) as r:
                    return r.status == 200
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
            return False

    async def start(self, deck: str) -> None:
        socket = self.socket_of(deck)
        if await self.up(socket):
            return  # already running (started by hand, or another server)
        print(f"[site] starting the dev server of {deck}", flush=True)  # noqa: T201
        self.sockets.mkdir(parents=True, exist_ok=True)
        child = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "nalk",
                "serve",
                deck,
                f"--socket={socket}",
                f"--out={self.sockets}",
            ],
            cwd=self.course.root,
            start_new_session=True,  # own group: stopped as a whole
        )
        self.children[deck] = child
        for _ in range(600):
            if await self.up(socket):
                return
            if child.poll() is not None:
                raise RuntimeError(f"the dev server of {deck} stopped (see above)")
            await asyncio.sleep(0.2)
        raise RuntimeError(f"the dev server of {deck} did not start")

    def enter(self, deck: str) -> None:
        self.active[deck] = self.active.get(deck, 0) + 1
        if h := self.idlers.pop(deck, None):
            h.cancel()

    def leave(self, deck: str) -> None:
        self.active[deck] -= 1
        if self.active[deck] == 0 and self.idle > 0 and deck in self.children:
            loop = asyncio.get_running_loop()
            self.idlers[deck] = loop.call_later(self.idle, self.reap, deck)

    def reap(self, deck: str) -> None:
        """Stops the server of a deck no longer viewed."""
        self.idlers.pop(deck, None)
        if self.active.get(deck) or deck not in self.children:
            return
        print(  # noqa: T201
            f"[site] {deck} not viewed for {self.idle:g}s: stopping its dev server",
            flush=True,
        )
        self.starting.pop(deck, None)
        self.halt(self.children.pop(deck))

    @staticmethod
    def halt(child: subprocess.Popen) -> None:
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except OSError:
            pass
        # reaped in a thread: the event loop goes on serving
        asyncio.get_running_loop().run_in_executor(None, CourseServer.wait, child)

    @staticmethod
    def wait(child: subprocess.Popen) -> None:
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except OSError:
                pass
            child.wait()

    def newest(self) -> float:
        t = 0.0
        for d in ("lectures", "modules", "common"):
            for root, _, files in os.walk(self.course.src / d):
                for f in files:
                    if f.endswith(".typ"):
                        t = max(t, os.stat(os.path.join(root, f)).st_mtime)
        model = site_context(schedule(self.course), self.site).course
        files = [course_file()]
        files += data_files(model) + kind_files(model)
        for f in files:
            if f and Path(f).exists():
                t = max(t, Path(f).stat().st_mtime)
        return t

    async def pages(self) -> dict[str, str]:
        """The site's pages, by path, rendered again when a source changed."""
        t = self.newest()
        # the recorded slide times (the index lists them) refresh the page
        # when it is loaded, not live: they change every few seconds
        log = timing_log(self.course)
        stamp = max(t, log.stat().st_mtime if log.exists() else 0)
        if not self.cached or stamp > self.cached[0]:
            # the decks' outlines from their dev servers' (in the sockets'
            # directory), when not older than the sources
            ctx = site_context(
                schedule(self.course),
                self.site,
                self.decks,
                self.site_url,
                live=True,
                live_dir=self.sockets,
                fresh_after=t,
            )
            pages = await asyncio.to_thread(render_pages, ctx)
            self.cached = (stamp, pages)
        return self.cached[1]

    async def events(self, request: web.Request) -> web.StreamResponse:
        resp = web.StreamResponse(
            headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache"}
        )
        await resp.prepare(request)
        # the client reloads when it reconnects to a restarted server
        await resp.write(f"data: boot:{self.boot}\n\n".encode())
        q: asyncio.Queue = asyncio.Queue()
        self.listeners.add(q)
        try:
            while True:
                await q.get()
                await resp.write(b"data: reload\n\n")
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            self.listeners.discard(q)
        return resp

    async def poll(self, stop: asyncio.Event) -> None:
        """The open index pages reload when the course's sources change; the
        server restarts when nalk's code does."""
        last = self.newest()
        waiting = False
        while True:
            await asyncio.sleep(1)
            code = code_mtime()
            # self.code is left as is: the restart comes when .wip goes away
            if code > self.code and wip_active():
                if not waiting:
                    msg = "[site] nalk is being edited (.wip): not restarting yet"
                    print(msg, flush=True)  # noqa: T201
                    waiting = True
            elif code > self.code:
                waiting = False
                self.code = code
                if await asyncio.to_thread(code_ok):
                    print("[site] nalk's code changed: restarting", flush=True)  # noqa: T201
                    self.restart = True
                    stop.set()
                    return
            t = self.newest()
            if t > last:
                last = t
                for q in list(self.listeners):
                    q.put_nowait(True)

    async def handle(self, request: web.Request) -> web.StreamResponse:
        path = request.match_info.get("path", "")
        if path == "_events":
            return await self.events(request)
        if path == "_timing/apply" and request.method == "POST":
            return await self.timing_apply(request)
        if path == "_deps":
            return await self.deps(request)
        pages = await self.pages()
        page = path + "index.html" if not path or path.endswith("/") else path
        if page in pages:
            return web.Response(text=pages[page], content_type="text/html")
        # under the decks' directory: a deck, or a file of the decks' site
        prefix = f"{self.decks}/" if self.decks else ""
        if prefix and path == self.decks:
            raise web.HTTPMovedPermanently(f"/{prefix}")
        inner = path[len(prefix) :] if path.startswith(prefix) else None
        deck = inner.split("/", 1)[0] if inner else ""
        if deck and deck in self.ids():
            if inner == deck:
                raise web.HTTPMovedPermanently(f"/{prefix}{deck}/")
            if inner == f"{deck}/_deps":  # shift-D in a deck: all decks are here
                raise web.HTTPFound("/_deps")
            self.enter(deck)
            try:
                return await self.serve_deck(request, deck, prefix)
            finally:
                self.leave(deck)
        # a static directory holds the site (pages, decks' directory) or the
        # decks' directory alone (STATIC)
        for d in self.statics:
            for rel in (path, inner) if inner is not None else (path,):
                f = (d / rel).resolve()
                if f.is_relative_to(d) and f.is_file():
                    return web.FileResponse(f)
        return web.Response(status=404, text="not found\n")

    async def deps(self, request: web.Request) -> web.Response:
        """The graph of what the modules and slides need (deps.py), read in
        the sources each time."""
        from .deps import build
        from .deps_page import render

        prefix = f"/{self.decks}/" if self.decks else "/"
        decks = {i: f"{prefix}{i}/" for i in self.ids()}

        def page() -> str:
            g = build(self.course, schedule(self.course))
            slides = "slides" in request.query
            return render(g, slides, decks, self.sockets, "/_events")

        text = await asyncio.to_thread(page)
        return web.Response(text=text, content_type="text/html")

    async def timing_apply(self, request: web.Request) -> web.Response:
        """The index's "write timings": a deck's recorded slide times into
        its sources (timing.py); the page reloads when they change."""
        from .timing import apply, report_lines

        deck = request.query.get("deck", "")
        if deck not in self.ids():
            return web.json_response({"error": f"no deck {deck!r}"}, status=404)
        try:
            reports = await asyncio.to_thread(apply, self.course, [deck])
        except Exception as e:  # shown on the page
            return web.json_response({"error": repr(e)}, status=500)
        lines = report_lines(reports) or ["nothing recorded"]
        return web.json_response({"lines": lines})

    async def serve_deck(
        self, request: web.Request, deck: str, prefix: str
    ) -> web.StreamResponse:
        """A request to a deck, proxied to its dev server (started if needed)."""
        if (
            deck not in self.starting
            or self.starting[deck].done()
            and self.starting[deck].exception()
        ):
            self.starting[deck] = asyncio.create_task(self.start(deck))
        try:
            await self.starting[deck]
            for _ in range(300):  # a deck server restarting has no socket for a while
                if self.socket_of(deck).exists():
                    break
                await asyncio.sleep(0.2)
        except RuntimeError as e:
            self.starting.pop(deck, None)
            return web.Response(status=502, text=f"{e}\n")
        return await self.proxy(
            request, deck, request.path_qs[len(prefix) + len(deck) + 1 :] or "/"
        )

    async def proxy(
        self, request: web.Request, deck: str, path: str
    ) -> web.StreamResponse:
        conn = aiohttp.UnixConnector(path=str(self.socket_of(deck)))
        session = aiohttp.ClientSession(connector=conn, auto_decompress=False)
        try:
            headers = {
                k: v
                for k, v in request.headers.items()
                if k.lower() not in ("host", "content-length")
            }
            body = await request.read() if request.can_read_body else None
            async with session.request(
                request.method,
                f"http://deck{path}",
                headers=headers,
                data=body,
                timeout=aiohttp.ClientTimeout(total=None),
            ) as r:
                resp = web.StreamResponse(status=r.status)
                for k, v in r.headers.items():
                    if k.lower() not in (
                        "content-length",
                        "transfer-encoding",
                        "connection",
                    ):
                        resp.headers[k] = v
                await resp.prepare(request)
                async for chunk in r.content.iter_any():
                    await resp.write(chunk)
                return resp
        except (aiohttp.ClientError, OSError) as e:
            return web.Response(status=502, text=f"{e}\n")
        except (ConnectionResetError, asyncio.CancelledError):
            return web.Response(status=499)
        finally:
            await session.close()

    def stop(self) -> None:
        for h in self.idlers.values():
            h.cancel()
        self.idlers = {}
        for c in self.children.values():
            try:
                os.killpg(c.pid, signal.SIGTERM)
            except OSError:
                pass
        for c in self.children.values():  # gone (and their sockets) before a restart
            try:
                c.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        self.children = {}


async def _run(server: CourseServer, port: int) -> None:
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", server.handle)
    # handler_cancellation: a closed page ends its proxied /events stream (which
    # sends nothing until a reload), so that its deck can be seen as idle
    runner = web.AppRunner(
        app, handle_signals=False, shutdown_timeout=0.5, handler_cancellation=True
    )
    await runner.setup()
    await web.TCPSite(runner, "localhost", port).start()
    print(  # noqa: T201
        f"course: http://localhost:{port}/ ({len(server.ids())} decks, each started on its first request)",
        flush=True,
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(sig, stop.set)
    poller = asyncio.create_task(server.poll(stop))
    try:
        await stop.wait()
    finally:
        poller.cancel()
        server.stop()
        await runner.cleanup()


def serve_course(
    course: Course,
    port: int,
    statics: list[Path],
    sockets: Path,
    site=False,
    decks: str = "",
    site_url: str = "",
    idle: float = 300,
) -> None:
    """`site`: a nalk.sites.Site, or the former `dev` flag."""
    server = CourseServer(course, statics, sockets, site, decks, site_url, idle)
    try:
        asyncio.run(_run(server, port))
    finally:
        server.stop()
    if server.restart:
        # the same command, on the new code (the deck servers start again on
        # their first request)
        os.execv(sys.executable, sys.orig_argv)
