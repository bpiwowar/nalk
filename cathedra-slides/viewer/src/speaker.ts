// The speaker view (Reveal's notes plugin, S): its window, and a panel in it
// that says whether the talk is late (docs/timing.md).
//
// The build shares the #target budgets down to the slides (outline.py
// `allocate`: `budget` on the deck and its (sub)sections, `plan` on the
// slides, in proportion to the slides' times). For the talk and for each
// (sub)section around the current slide, the panel compares the time spent
// with the time planned for what has been covered:
//
//   late = spent − (plan of the slides before this one + min(time on this
//          slide, its plan))
//
// The talk's time is the speaker view's timer (its reset counts); a
// section's, the time it was on screen since the speaker view was opened.

type Node = {
  kind?: string;
  title?: string | null;
  g?: number;
  plan?: number;
  budget?: number;
  target?: number;
  children?: Node[];
};

/** Slide-time recording (timing.ts fills it in): the panel's button. */
export const recorder = {
  available: () => false,
  on: () => false,
  toggle: () => {},
  changed: () => {}, // set here: the panel follows a toggle at once
};

const hooks: ((w: Window) => void)[] = [];
let speaker: Window | null = null;

/** Run `f` on the speaker window once it is open (or reconnected). */
export function onSpeakerWindow(f: (w: Window) => void) {
  hooks.push(f);
  if (speaker && !speaker.closed) f(speaker);
}

function adopt(w: Window) {
  if (speaker === w && !w.closed) return;
  speaker = w;
  // its document is written right after window.open, which drops what was
  // added before: once that is done
  setTimeout(() => hooks.forEach((f) => f(w)), 500);
}

const fmt = (s: number) => {
  s = Math.round(Math.abs(s));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
};

export function initSpeaker(deck: any, outline: () => Node) {
  const open = window.open.bind(window);
  window.open = ((...args: Parameters<typeof window.open>) => {
    const w = open(...args);
    if (w && args[1] === "reveal.js - Notes") adopt(w);
    return w;
  }) as typeof window.open;
  // after a reload of this page, the speaker window reconnects (heartbeats)
  window.addEventListener("message", (e) => {
    if (typeof e.data !== "string" || !e.data.includes('"reveal-notes"')) return;
    try {
      if (JSON.parse(e.data).type === "heartbeat" && e.source) adopt(e.source as Window);
    } catch {
      /* not JSON */
    }
  });

  let onSlideSince = Date.now();
  deck.on("slidechanged", () => (onSlideSince = Date.now()));
  // time on screen per (sub)section (outline node), since the speaker view opened
  let spent = new Map<Node, number>();
  let lastTick = Date.now();
  let lastElapsed = -1;
  onSpeakerWindow(() => {
    spent = new Map();
    lastElapsed = -1;
  });

  // the outline's containers around each slide, and the slides' plans
  let indexed: Node | null = null;
  let around = new Map<number, Node[]>();
  let planOf = new Map<number, number>();
  function index(root: Node) {
    if (root === indexed) return;
    indexed = root;
    around = new Map();
    planOf = new Map();
    const walk = (n: Node, path: Node[]) => {
      if (n.kind === "slide" && n.g != null) {
        around.set(n.g, path);
        planOf.set(n.g, n.plan ?? 0);
      }
      const p = n.kind === "slide" ? path : [...path, n];
      for (const c of n.children ?? []) walk(c, p);
    };
    walk(root, []);
  }
  const slidesOf = (c: Node): Set<number> => {
    const out = new Set<number>();
    const walk = (n: Node) => {
      if (n.kind === "slide" && n.g != null) out.add(n.g);
      (n.children ?? []).forEach(walk);
    };
    walk(c);
    return out;
  };

  function elapsedOf(w: Window): number | null {
    const text = w.document.querySelector(".speaker-controls-time .timer")?.textContent ?? "";
    const m = text.match(/(-?)(\d+):(\d+):(\d+)/);
    return m ? (m[1] ? -1 : 1) * (Number(m[2]) * 3600 + Number(m[3]) * 60 + Number(m[4])) : null;
  }

  // the panel: the record button (made once: re-rendered, it would lose
  // clicks), then the rows
  function panel(w: Window): HTMLElement | null {
    const doc = w.document;
    let el = doc.getElementById("cathedra-pace");
    if (!el) {
      const host = doc.getElementById("speaker-controls");
      if (!host) return null;
      el = doc.createElement("div");
      el.id = "cathedra-pace";
      el.style.cssText = "padding:6px 10px 10px;font:16px/1.5 system-ui,sans-serif;border-bottom:1px solid #ddd;";
      const button = doc.createElement("button");
      button.id = "cathedra-record";
      button.title = "Record the time spent on each slide (ctrl-alt-T)";
      button.style.cssText =
        "float:right;margin:2px 0 6px 12px;padding:3px 10px;border-radius:4px;cursor:pointer;" +
        "font:14px system-ui,sans-serif;border:1px solid #c00;";
      button.addEventListener("click", () => recorder.toggle());
      const rows = doc.createElement("div");
      rows.id = "cathedra-pace-rows";
      el.append(button, rows);
      host.insertBefore(el, host.firstChild);
    }
    return el;
  }

  function showRecorder(w: Window) {
    const button = panel(w)?.querySelector<HTMLButtonElement>("#cathedra-record");
    if (!button) return;
    button.style.display = recorder.available() ? "" : "none";
    const on = recorder.on();
    button.textContent = on ? "■ Stop recording" : "● Record time";
    button.style.background = on ? "#c00" : "#fff";
    button.style.color = on ? "#fff" : "#c00";
  }
  recorder.changed = () => speaker && !speaker.closed && showRecorder(speaker);

  function row(label: string, spentS: number, budget: number | undefined, late: number): string {
    const state =
      late > 30
        ? `<b style="color:#c00">late ${fmt(late)}</b>`
        : late < -30
          ? `<b style="color:#1a7f37">ahead ${fmt(late)}</b>`
          : `<span style="color:#777">on time</span>`;
    const of = budget ? ` / ${fmt(budget)}` : "";
    const esc = label.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]!);
    return (
      `<div style="display:flex;gap:12px;align-items:baseline">` +
      `<span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc}</span>` +
      `<span style="font-variant-numeric:tabular-nums;color:#444">${fmt(spentS)}${of}</span>` +
      `<span style="min-width:9em;text-align:right">${state}</span></div>`
    );
  }

  setInterval(() => {
    const now = Date.now();
    const dt = (now - lastTick) / 1000;
    lastTick = now;
    const w = speaker;
    if (!w || w.closed) return;
    showRecorder(w);
    const root = outline();
    index(root);
    const elapsed = elapsedOf(w);
    if (elapsed == null) return;
    // the speaker view's timer was reset: so are the sections'
    if (elapsed < lastElapsed - 2) spent = new Map();
    lastElapsed = elapsed;

    const current = Number((deck.getCurrentSlide() as HTMLElement)?.dataset.g);
    const path = around.get(current) ?? [];
    for (const c of path) spent.set(c, (spent.get(c) ?? 0) + dt);
    const order: number[] = deck.getSlides().map((s: HTMLElement) => Number(s.dataset.g));
    const at = order.indexOf(current);
    const onSlide = (now - onSlideSince) / 1000;
    const planCur = planOf.get(current) ?? 0;

    const containers = path.length ? path : [root];
    const rows = containers.map((c, i) => {
      const mine = slidesOf(c);
      let before = 0;
      for (const g of order.slice(0, Math.max(at, 0))) if (mine.has(g)) before += planOf.get(g) ?? 0;
      const expected = before + (mine.has(current) ? Math.min(onSlide, planCur) : 0);
      const spentS = i === 0 ? elapsed : (spent.get(c) ?? 0);
      const label = i === 0 ? "Talk" : `${"·".repeat(i)} ${c.title ?? ""}`;
      return row(label, spentS, c.budget, spentS - expected);
    });
    const el = panel(w)?.querySelector("#cathedra-pace-rows");
    if (el) el.innerHTML = rows.join("");
  }, 1000);
}
