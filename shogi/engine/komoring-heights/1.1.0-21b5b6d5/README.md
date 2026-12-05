# KomoringHeights 1.1.0 (WebAssembly)

詰将棋を解くエンジン KomoringHeights の WebAssembly 版です。

- 作者: komori-n (KomoringHeights)、やねうらお (土台のやねうら王)
- ライセンス: GNU General Public License v3.0 only。全文は、このフォルダの LICENSE.txt
- 無保証です (LICENSE.txt の 15 条・16 条)

## ソースコード

このフォルダの komoring-heights.js と komoring-heights.wasm に対応するソースコードは、次の場所にあります。

https://github.com/sunfish-shogi/KomoringHeights/tree/21b5b6d5f9d8b4e065fa05cd148949e9de576ce4

元のリポジトリは https://github.com/komori-n/KomoringHeights です。

## ファイル

| ファイル | 中身 | sha256 |
|---|---|---|
| komoring-heights.wasm | エンジンの本体 | 72c875eb7ef42635f8e66ee188a8d153a13b178c2e9c5c33f71a6eca54cb302c |
| komoring-heights.js | 本体を読み込んで起動する JavaScript | ab8ee4a39fdf63c5a1307fbc86f6a0680760b5388ede4cec7c811a1be5593231 |
| usi-worker.js | エンジンを、USI の文字列でやりとりするワーカーとして動かす JavaScript | |
| LICENSE.txt | GNU General Public License v3.0 の全文 | 8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903 |

- komoring-heights.wasm と komoring-heights.js は、ShogiHome (https://github.com/sunfish-shogi/shogihome) のブラウザー版が配っているビルド済みのファイル (https://assets.shogihome.com/komoringheights/20261002.21b5b6d5/) を、手を加えずに置いたものです (2026-12-05 に取得)。
- usi-worker.js は、このサイトのために 2026-12-05 に書いたものです。ライセンスは同じ GPL-3.0-only です。

## 使い方

usi-worker.js の先頭の説明のとおりです。エンジンは SharedArrayBuffer を使うので、使う側のページは cross-origin isolated でなければなりません。
