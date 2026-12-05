// やねうら王 (WebAssembly) + 評価関数 つようら王11mini / micro を、USI の文字列でやりとりするワーカーとして動かす。GPL-3.0-only (このフォルダの LICENSE.txt)。
// 使う側 (ページ) は、このファイルの中身を読んで Blob のワーカー (type は指定しない。classic) にし、最初に { base: このフォルダの URL } を送る。
//   Blob にするのは、ページを cross-origin isolated にする service worker の効く範囲の外にこのフォルダがあっても動くようにするため。
// そのあとは、USI のコマンドの文字列を postMessage で送ると、エンジンの出力が 1 行ずつ文字列で返る。準備ができると { ready: true } が返る。
// 評価関数 (nn.bin、progress.bin、eval_options.txt) は、このワーカーがエンジンの中の /eval に置き、最初に setoption で EvalDir を /eval にする。使う側は EvalDir を送らない。
// yaneuraou.js と yaneuraou.worker.js は書き換えずに置いてある。どちらも Blob にして読み込み、探索のスレッドもその Blob から起動させる。
let engine = null;
const queue = [];
const EVAL = ["nn.bin", "progress.bin", "eval_options.txt"];
self.onmessage = async e => {
  if (typeof e.data === "string") { if (engine) engine.postMessage(e.data); else queue.push(e.data); return; }
  if (!e.data || !e.data.base || engine) return;
  const base = e.data.base;
  try {
    const get = async name => { const r = await fetch(base + name); if (!r.ok) throw new Error(name + " を読み込めない (" + r.status + ")"); return r; };
    const [mainText, threadText, ...evalFiles] = await Promise.all([
      get("yaneuraou.js").then(r => r.text()),
      get("yaneuraou.worker.js").then(r => r.text()),
      ...EVAL.map(n => get(n).then(r => r.arrayBuffer()))]);
    const mainBlob = new Blob([mainText], { type: "text/javascript" });
    const threadUrl = URL.createObjectURL(new Blob([threadText], { type: "text/javascript" }));
    importScripts(URL.createObjectURL(mainBlob));
    const m = await self.YaneuraOu({
      locateFile: name => name.endsWith(".worker.js") ? threadUrl : base + name,
      mainScriptUrlOrBlob: mainBlob });
    m.FS.mkdir("/eval");
    EVAL.forEach((n, i) => m.FS.writeFile("/eval/" + n, new Uint8Array(evalFiles[i])));
    m.addMessageListener(line => self.postMessage(line));
    m.postMessage("setoption name EvalDir value /eval");
    engine = m;
    self.postMessage({ ready: true });
    for (const c of queue.splice(0)) engine.postMessage(c);
  } catch (err) { self.postMessage({ error: String(err && err.message || err) }); }
};
