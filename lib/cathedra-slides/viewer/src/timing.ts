// Slide times, recorded while presenting (docs/timing.md; the server side in
// lib/cathedra-slides/src/cathedra_slides/timing.py).
//
// Only when a cathedra server serves the deck (GET timing answers: `make
// serve`, `serve-course`, `make dev`); never on a static site. Ctrl-alt-T
// (⌃⌥T) turns recording on or off: a chord far from the viewer's keys, on
// purpose. Off by default; the state survives reloads (sessionStorage).
// While on, a small clock shows bottom right (dim: hardly seen on the
// projector), and the viewer posts `show` (the slide on screen), `tick` (every
// 15 s) and `stop` (off, tab hidden, page closed) to the server.
//
// The speaker view (Reveal's notes plugin, S) loads the deck in iframes
// (`?receiver`): those never record; they show the clock, larger, when the
// main window records (BroadcastChannel), and the chord pressed in the
// speaker window toggles recording in the main window.

import { onSpeakerWindow, recorder } from "./speaker";

const KEY = "cathedra-timing";
const TICK_MS = 15_000;
export const isReceiver = /receiver/i.test(location.search);

type Msg = { type: "state"; on: boolean } | { type: "query" } | { type: "toggle" };

const isChord = (e: KeyboardEvent) => e.code === "KeyT" && e.ctrlKey && e.altKey && !e.metaKey && !e.shiftKey;

function clock(big: boolean): HTMLElement {
  const el = document.createElement("div");
  el.id = "timing-clock";
  el.title = "Recording slide times (ctrl-alt-T)";
  el.innerHTML =
    '<svg viewBox="0 0 16 16" width="100%" height="100%" fill="none" stroke="currentColor" stroke-width="1.6">' +
    '<circle cx="8" cy="8" r="6.5"/><path d="M8 4v4l2.5 1.5" stroke-linecap="round"/></svg>';
  el.style.cssText =
    "position:fixed;right:6px;bottom:6px;z-index:40;pointer-events:none;display:none;" +
    (big ? "width:28px;height:28px;color:#c00;opacity:.9" : "width:12px;height:12px;color:#888;opacity:.35");
  document.body.appendChild(el);
  return el;
}

export function initTiming(deck: any) {
  const channel = "BroadcastChannel" in window ? new BroadcastChannel(KEY) : null;
  const post = (m: Msg) => channel?.postMessage(m);

  if (isReceiver) {
    // a preview of the speaker view: shows the main window's state
    const el = clock(true);
    if (channel)
      channel.onmessage = (e: MessageEvent<Msg>) => {
        if (e.data.type === "state") el.style.display = e.data.on ? "" : "none";
      };
    post({ type: "query" });
    window.addEventListener("keydown", (e) => {
      if (!isChord(e)) return;
      e.preventDefault();
      post({ type: "toggle" });
    });
    return;
  }

  let enabled = false; // a server records the events
  let on = false;
  let el: HTMLElement | null = null;
  let timer = 0;
  const session = Math.random().toString(36).slice(2) + Date.now().toString(36);

  const send = (events: object[], beacon = false) => {
    if (!enabled) return;
    const body = JSON.stringify({ session, events });
    if (beacon && navigator.sendBeacon) navigator.sendBeacon("timing", new Blob([body], { type: "application/json" }));
    else
      fetch("timing", { method: "POST", headers: { "Content-Type": "application/json" }, body, keepalive: true }).catch((err) =>
        console.warn("[timing]", err),
      );
  };
  const show = () => {
    const slide = deck.getCurrentSlide() as HTMLElement | undefined;
    const g = Number(slide?.dataset.g);
    if (!Number.isFinite(g)) return;
    send([{ ev: "show", g, f: deck.getIndices().f ?? -1 }]);
  };
  const recording = () => on && document.visibilityState === "visible";

  function set(next: boolean) {
    if (!enabled) return;
    on = next;
    sessionStorage.setItem(KEY, on ? "1" : "0");
    el ??= clock(false);
    el.style.display = on ? "" : "none";
    window.clearInterval(timer);
    if (on) {
      if (document.visibilityState === "visible") show();
      timer = window.setInterval(() => recording() && send([{ ev: "tick" }]), TICK_MS);
    } else send([{ ev: "stop" }]);
    post({ type: "state", on });
    recorder.changed();
  }

  deck.on("slidechanged", () => recording() && show());
  document.addEventListener("visibilitychange", () => {
    if (!on) return;
    if (document.visibilityState === "visible") show();
    else send([{ ev: "stop" }], true);
  });
  window.addEventListener("pagehide", () => on && send([{ ev: "stop" }], true));

  const onKey = (e: KeyboardEvent) => {
    if (!enabled || !isChord(e)) return;
    e.preventDefault();
    set(!on);
  };
  window.addEventListener("keydown", onKey);
  if (channel)
    channel.onmessage = (e: MessageEvent<Msg>) => {
      if (e.data.type === "query") post({ type: "state", on });
      else if (e.data.type === "toggle") set(!on);
    };

  // the speaker window (Reveal's notes plugin) forwards only key codes to
  // its preview: the chord is listened for there directly
  onSpeakerWindow((w) => w.addEventListener("keydown", onKey));
  // the speaker view's "record time" button
  recorder.available = () => enabled;
  recorder.on = () => on;
  recorder.toggle = () => set(!on);

  fetch("timing", { cache: "no-store" })
    .then((r) => (r.ok ? r.json() : null))
    .then((r) => {
      if (!r?.ok) return;
      enabled = true;
      // in Reveal's list of keys (?): not a binding of its own (Reveal
      // drops the keys with a modifier)
      deck.registerKeyboardShortcut("Ctrl-Alt-T", "Record the time spent on each slide (on / off)");
      recorder.changed();
      if (sessionStorage.getItem(KEY) === "1") set(true);
    })
    .catch(() => {});
}
