// Behaviour of deploy/picking_tracker/sw.js with a fake browser (cache, network, timers). Run by
// tests/test_picking_tracker.py::test_service_worker_behaviour (needs node 18+), or: node tests/picking_sw_test.mjs
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";

const src = readFileSync(new URL("../deploy/picking_tracker/sw.js", import.meta.url), "utf8").replace("WAIT_MS = 1500", "WAIT_MS = 50");
const ORIGIN = "https://picking.example";

function world(network) {
  const store = new Map(), listeners = {};
  const cache = {
    async put(k, r) { store.set(k, r); }, async match(k) { const r = store.get(k); return r ? r.clone() : undefined; },
    async keys() { return [...store.keys()]; }, async delete(k) { return store.delete(k); },
  };
  const self = { location: { origin: ORIGIN }, addEventListener: (t, f) => (listeners[t] = f), skipWaiting() {},
                 clients: { claim: async () => {} } };
  const g = { self, caches: { open: async () => cache, keys: async () => ["vox-pages-v1"], delete: async () => true },
              fetch: network, URL, Headers, Response, setTimeout, clearTimeout, Promise };
  new Function(...Object.keys(g), src)(...Object.values(g));
  async function go(path, mode = "navigate") {
    const req = { url: ORIGIN + path, mode, method: "GET" };
    let responded = null; const waits = [];
    listeners.fetch({ request: req, respondWith: (p) => (responded = p), waitUntil: (p) => waits.push(p) });
    const res = responded ? await responded.catch((e) => e) : "passed-through";
    await Promise.all(waits);
    return res;
  }
  return { go, store };
}
const html = (t) => new Response(`<html><body data-version="1">${t}</body></html>`, { status: 200, headers: { "content-type": "text/html" } });
const basic = (r) => Object.defineProperty(r, "type", { value: "basic" });
const delay = (ms, v) => new Promise((res) => setTimeout(() => res(v), ms));

// 1. fast app: the live page is shown and remembered
let net = async () => basic(html("live board"));
let w = world((...a) => net(...a));
let r = await w.go("/");
assert.match(await r.text(), /live board/);
assert.ok(w.store.has(ORIGIN + "/"), "a list page is remembered");

// 2. slow app (cold start): the remembered copy at once, marked data-cached
net = async () => delay(300, basic(html("fresh board")));
r = await w.go("/");
let body = await r.text();
assert.match(body, /<body data-cached="\d{4}-\d\d-\d\dT/);
assert.match(body, /live board/);
assert.match(await (await w.store.get(ORIGIN + "/")).clone().text(), /fresh board/, "the slow live page still refreshes the copy");

// 3. app unreachable: the copy
net = async () => { throw new TypeError("offline"); };
r = await w.go("/");
assert.match(await r.text(), /data-cached=/);

// 4. never seen on this device and slow: wait for the app as before
net = async () => delay(120, basic(html("recent live")));
r = await w.go("/recent");
assert.match(await r.text(), /recent live/);

// 5. working screens are never handled or remembered
for (const p of ["/tablet/abc?pick=1", "/new?job=127", "/picks/123", "/admin"]) {
  assert.equal(await w.go(p), "passed-through", p);
  assert.ok(!w.store.has(ORIGIN + p), p);
}
// 6. not a page load (fetch from a script): not handled
assert.equal(await w.go("/", "cors"), "passed-through");
// 7. a sign-in redirect or an error is never remembered
const w2 = world(async () => Object.defineProperty(new Response("", { status: 200, headers: { "content-type": "text/html" } }), "type", { value: "opaqueredirect" }));
await w2.go("/tablet");
assert.ok(!w2.store.has(ORIGIN + "/tablet"));
const w3 = world(async () => basic(new Response("oops", { status: 500, headers: { "content-type": "text/html" } })));
await w3.go("/tablet");
assert.ok(!w3.store.has(ORIGIN + "/tablet"));
console.log("sw ok");
