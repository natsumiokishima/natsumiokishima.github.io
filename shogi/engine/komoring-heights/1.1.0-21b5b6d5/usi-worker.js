// KomoringHeights (WebAssembly) を、USI の文字列でやりとりするワーカーとして動かす。GPL-3.0-only (このフォルダの LICENSE.txt)。
// 使う側 (ページ) は、このファイルの中身を読んで Blob のワーカー (type: "module") にし、最初に { base: このフォルダの URL } を送る。
//   Blob にするのは、ページを cross-origin isolated にする service worker の効く範囲の外にこのフォルダがあっても動くようにするため。
// そのあとは、USI のコマンドの文字列を postMessage で送ると、エンジンの出力が 1 行ずつ文字列で返る。準備ができると { ready: true } が返る。
// komoring-heights.js は書き換えずに置いてある。読み込むときに、スレッド用のワーカーの作り方だけを Blob 用に置き換える。
let engine = null;
const queue = [];
self.onmessage = async e => {
  if (typeof e.data === "string") { if (engine) engine.postMessage(e.data); else queue.push(e.data); return; }
  if (!e.data || !e.data.base || engine) return;
  const base = e.data.base;
  try {
    let text = await (await fetch(base + "komoring-heights.js")).text();
    const from = 'new Worker(new URL("komoring-heights.js",import.meta.url),', to = 'new Worker(import.meta.url,';
    if (!text.includes(from)) throw new Error("komoring-heights.js の中に、スレッド用のワーカーを作る箇所が見つからない");
    text = text.replace(from, to);
    const url = URL.createObjectURL(new Blob([text], { type: "text/javascript" }));
    const create = (await import(url)).default;
    const m = await create({ locateFile: name => base + name });
    m.addMessageListener(line => self.postMessage(line));
    engine = m;
    self.postMessage({ ready: true });
    for (const c of queue.splice(0)) engine.postMessage(c);
  } catch (err) { self.postMessage({ error: String(err && err.message || err) }); }
};
