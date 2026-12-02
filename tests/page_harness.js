// Test harness: runs the tracker page's answering script against a tiny DOM and a stand-in store.
// usage: node page_harness.js page.html scenario   (owner | viewer | nostore | nohost | refused)
// Prints what the page shows afterwards, as JSON. Used by tests/test_tracker_answers.py when node exists.
const fs = require("fs");
const vm = require("vm");
const [, , pagePath, scenario] = process.argv;
const html = fs.readFileSync(pagePath, "utf8");
const VOID = new Set(["meta", "br", "link", "img", "input", "hr"]);

class El {
  constructor(tag, attrs) { this.tagName = tag; this.attrs = attrs || {}; this.children = []; this.parent = null; this._text = ""; this.listeners = {}; this.value = ""; }
  get hidden() { return "hidden" in this.attrs; }
  set hidden(v) { if (v) this.attrs.hidden = ""; else delete this.attrs.hidden; }
  get className() { return this.attrs.class || ""; }
  set className(v) { this.attrs.class = v; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  removeAttribute(k) { delete this.attrs[k]; }
  get firstChild() { return this.children[0] || null; }
  removeChild(c) { this.children = this.children.filter((x) => x !== c); }
  appendChild(c) { c.parent = this; this.children.push(c); return c; }
  set textContent(s) { this.children = []; const t = new El("#text"); t._text = String(s); this.appendChild(t); }
  get textContent() { return this.tagName === "#text" ? this._text : this.children.map((c) => c.textContent).join(""); }
  addEventListener(ev, fn) { (this.listeners[ev] = this.listeners[ev] || []).push(fn); }
  click() { (this.listeners.click || []).forEach((f) => f()); }
  matches(sel) {
    const m = sel.match(/^([a-z]*)(#[\w-]+)?((?:\.[\w-]+)*)$/);
    if (!m) throw new Error("selector " + sel);
    if (m[1] && this.tagName !== m[1]) return false;
    if (m[2] && this.attrs.id !== m[2].slice(1)) return false;
    const cls = (this.attrs.class || "").split(/\s+/);
    return m[3].split(".").filter(Boolean).every((c) => cls.includes(c));
  }
  walk(fn) { this.children.forEach((c) => { if (c.tagName !== "#text") { fn(c); c.walk(fn); } }); }
  querySelectorAll(sel) { const out = []; this.walk((e) => { if (e.matches(sel)) out.push(e); }); return out; }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

function parse(src) {
  const root = new El("#root");
  let cur = root;
  const re = /<!--[\s\S]*?-->|<!doctype[^>]*>|<\/([a-z0-9]+)\s*>|<([a-z0-9]+)((?:\s+[a-z-]+(?:="[^"]*")?)*)\s*>|([^<]+)/gi;
  let m;
  let raw = null;
  while ((m = re.exec(src))) {
    if (raw) {  // inside script/style: take text up to the closing tag
      const end = src.indexOf("</" + raw + ">", m.index);
      const t = new El("#text"); t._text = src.slice(m.index, end); cur.appendChild(t);
      re.lastIndex = end + raw.length + 3; cur = cur.parent; raw = null; continue;
    }
    if (m[1]) { cur = cur.parent || root; continue; }
    if (m[2]) {
      const attrs = {};
      (m[3] || "").replace(/([a-z-]+)(?:="([^"]*)")?/gi, (_, k, v) => { attrs[k] = v === undefined ? "" : v.replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&"); });
      const el = new El(m[2].toLowerCase(), attrs);
      cur.appendChild(el);
      if (!VOID.has(el.tagName)) { cur = el; if (el.tagName === "script" || el.tagName === "style") raw = el.tagName; }
      continue;
    }
    if (m[4]) { const t = new El("#text"); t._text = m[4]; cur.appendChild(t); }
  }
  return root;
}

const doc = parse(html);
const document = {
  querySelectorAll: (s) => doc.querySelectorAll(s),
  querySelector: (s) => doc.querySelector(s),
  getElementById: (id) => doc.querySelector("#" + id),
  createElement: (t) => new El(t),
};

// fake store
const store = {};
const writes = [];
let listener = null;
function snap() {
  return { metadata: { fromCache: false }, docs: Object.keys(store).sort().map((id) => ({ id, data: () => store[id] })) };
}
const failWith = scenario === "refused" ? "invalid_argument" : null;
const db = {
  collection: (name) => ({
    onSnapshot: (next) => { listener = next; setTimeout(() => next(snap()), 0); return () => {}; },
    doc: (id) => ({
      set: (body) => {
        writes.push([name + "/" + id, body]);
        if (failWith) return Promise.reject({ code: failWith });
        store[id] = body; setTimeout(() => listener && listener(snap()), 0); return Promise.resolve();
      },
    }),
  }),
};
const HOSTILE = '<script>alert(1)</script> "q" \u0007 ' + "x".repeat(3000);
if (scenario !== "empty") {
  store["d-D2"] = { kind: "decision", item: "D2", choice: "B", note: HOSTILE, at: "2026-12-02T13:03:27.120Z", v: 1 };
  store["t-R4"] = { kind: "test", item: "R4", choice: "so-so", note: "two results, one wrong", at: "2026-12-02T13:05:00.000Z", v: 1 };
  store["m-abc-1"] = { kind: "message", item: "", choice: "", note: "<img src=x onerror=y> can we add ISBN search?", at: "2026-12-02T13:06:00.000Z", v: 1 };
  store["m-old-2"] = { kind: "message", item: "", choice: "", note: "already answered", at: "2026-12-01T09:00:00.000Z", v: 1 };
}
const owner = scenario === "viewer" ? false : true;
const claude = scenario === "nohost" ? undefined : {
  use: (n) => Promise.resolve(scenario === "nostore" && n === "db" ? null : n === "db" ? db : { isOwner: () => Promise.resolve(owner) }),
};
const ctx = { window: { claude }, document, Promise, setTimeout, clearTimeout, Date, Math, JSON, String, Object, Array, isNaN, console };
const script = doc.querySelectorAll("script").find((s) => !s.attrs.type);
vm.runInNewContext(script.textContent, ctx);

setTimeout(async () => {
  const q = (s) => doc.querySelector(s);
  const box = (key) => doc.querySelectorAll(".ans").find((e) => e.getAttribute("data-key") === key);
  const out = {};
  out.hint = q("#answer-hint").textContent.slice(0, 60);
  out.ansHidden = doc.querySelectorAll(".ans").map((e) => e.hidden);
  out.msgHidden = q("#message") ? q("#message").hidden : null;
  out.editHidden = doc.querySelectorAll(".edit").map((e) => e.hidden);
  out.savedD2 = q(".ans").querySelector(".saved").textContent;
  out.savedR4 = box("t-R4") ? box("t-R4").querySelector(".saved").textContent : null;
  out.pressed = doc.querySelectorAll("button.opt").map((b) => b.getAttribute("data-choice") + "=" + b.getAttribute("aria-pressed"));
  out.pending = q("#msg-pending") ? q("#msg-pending").children.map((li) => li.textContent) : null;
  out.elements = []; doc.walk((e) => out.elements.push(e.tagName));
  if (scenario === "owner" || scenario === "refused") {
    const r4 = box("t-R4");
    r4.querySelector("button.opt").click();               // ok
    r4.querySelector("textarea").value = "  works now  ";
    r4.querySelector("button.save").click();
    q("#msg-new").value = "please also export to JSON";
    await new Promise((r) => setTimeout(r, 5));
    q("button.send").click();
    await new Promise((r) => setTimeout(r, 20));
    out.writes = writes.map(([k, b]) => k.replace(/m-[a-z0-9]+-[a-z0-9]+/, "m-<new>") + " " + b.kind + " " + b.choice + " [" + b.note + "] v" + b.v + " at:" + /^\d{4}-\d\d-\d\dT/.test(b.at));
    out.stateR4 = r4.querySelector(".state").textContent;
    out.editHiddenAfter = doc.querySelectorAll(".edit").map((e) => e.hidden);
    out.hintAfter = q("#answer-hint").textContent.slice(0, 40);
  }
  console.log(JSON.stringify(out, null, 1));
}, 30);
