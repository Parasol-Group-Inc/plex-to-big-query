// Last-seen screens while the app starts (since 2026-12-03, docs/PICKING_TRACKER.md "Waking up and loading").
//
// Cloud Run stops the app after a quiet spell; the next visit waits ~6 s on a blank page while it starts. This worker
// keeps the last copy of the three LIST screens this device opened (pick board, Who's picking, Recently picked). When
// the app has not answered within WAIT_MS, or cannot be reached, it shows that copy at once, marked data-cached: the page
// greys it out, blocks every button and says "as of HH:MM", then reloads itself as soon as the app answers.
// Never cached: the picker view, Create pick, pick pages, Admin (an old copy there could show a container another pick
// has taken since). Never cached: anything but a 200 HTML page (sign-in redirects, errors).
const CACHE = "vox-pages-v1";
const WAIT_MS = 1500;
const MAX_PAGES = 20;
const LISTS = ["/", "/tablet", "/recent"];          // exact paths; query strings (area, filters) are kept apart

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k !== CACHE) await caches.delete(k);
  await self.clients.claim();
})()));

function isList(req) {
  if (req.mode !== "navigate" || req.method !== "GET") return false;
  const u = new URL(req.url);
  return u.origin === self.location.origin && LISTS.includes(u.pathname);
}

async function remember(req, res) {
  const type = res.headers.get("content-type") || "";
  if (res.status !== 200 || res.type !== "basic" || !type.includes("text/html")) return;
  const body = await res.clone().text();
  const headers = new Headers(res.headers);
  headers.set("x-vox-cached-at", new Date().toISOString());
  const cache = await caches.open(CACHE);
  await cache.put(req.url, new Response(body, { status: 200, headers }));
  const keys = await cache.keys();
  for (const k of keys.slice(0, Math.max(0, keys.length - MAX_PAGES))) await cache.delete(k);
}

async function lastSeen(req) {
  const hit = await (await caches.open(CACHE)).match(req.url);
  if (!hit) return null;
  const at = hit.headers.get("x-vox-cached-at") || "";
  const html = (await hit.text()).replace("<body ", `<body data-cached="${at}" `);
  return new Response(html, { status: 200, headers: { "content-type": "text/html; charset=utf-8" } });
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (!isList(req)) return;                          // everything else: the browser as usual
  const live = fetch(req);
  event.waitUntil(live.then((res) => remember(req, res)).catch(() => {}));
  event.respondWith((async () => {
    let timer;
    const slow = new Promise((resolve) => { timer = setTimeout(() => resolve("slow"), WAIT_MS); });
    const first = await Promise.race([live.then((r) => r, () => "down"), slow]);
    clearTimeout(timer);
    if (first !== "slow" && first !== "down") return first;
    const copy = await lastSeen(req);
    if (copy) return copy;
    return live;                                     // never seen on this device: wait for the app as before
  })());
});
