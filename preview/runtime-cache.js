const engine = new URL("runtime-0.27.7/", self.registration.scope).href;
const cacheName = "vocal-runtime-0.27.7";
self.addEventListener("activate", event => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET" || !req.url.startsWith(engine) || req.headers.has("range")) return;
  event.respondWith((async () => {
    const cache = await caches.open(cacheName).catch(() => null);
    const hit = cache && await cache.match(req).catch(() => null);
    if (hit) return hit;
    const response = await fetch(req);
    if (cache && response.status === 200 && !response.redirected) {
      event.waitUntil(cache.put(req,response.clone()).catch(() => {}));
    }
    return response;
  })());
});
