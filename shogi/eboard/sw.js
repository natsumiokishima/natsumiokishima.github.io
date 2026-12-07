// このページ (shogi/eboard) を cross-origin isolated にする service worker。エンジンが使う SharedArrayBuffer に要る。
// 応答に Cross-Origin-Opener-Policy と Cross-Origin-Embedder-Policy を足すだけで、中身は変えず、保存 (キャッシュ) もしない。
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => {
  const r = e.request;
  if (r.cache === "only-if-cached" && r.mode !== "same-origin") return;
  e.respondWith(fetch(r).then(res => {
    if (res.status === 0) return res;
    const h = new Headers(res.headers);
    h.set("Cross-Origin-Opener-Policy", "same-origin"); h.set("Cross-Origin-Embedder-Policy", "require-corp");
    return new Response(res.body, { status: res.status, statusText: res.statusText, headers: h });
  }));
});
