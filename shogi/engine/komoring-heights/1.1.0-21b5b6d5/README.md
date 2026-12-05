# KomoringHeights 1.1.0 (WebAssembly)

詰将棋を解くエンジン KomoringHeights の WebAssembly 版です。

- 作者: komori-n (KomoringHeights)、やねうらお (土台のやねうら王)
- ライセンス: GNU General Public License v3.0 only。全文は、このフォルダの LICENSE.txt
- 無保証です (LICENSE.txt の 15 条・16 条)

## ソースコード

このフォルダの komoring-heights.js と komoring-heights.wasm は、次のソースコードからビルドしたものです。

https://github.com/sunfish-shogi/KomoringHeights/tree/21b5b6d5f9d8b4e065fa05cd148949e9de576ce4

- 元のリポジトリは https://github.com/komori-n/KomoringHeights です。
- 上のリポジトリは、ShogiHome (https://github.com/sunfish-shogi/shogihome) の作者が、KomoringHeights をブラウザーで動かすために手を加えたものです。ソースコードには手を加えずにビルドしました。

## ビルドの方法

2026-12-06 に、上のソースコードのリポジトリにあるビルド用のスクリプト script/wasm_build_in_docker.sh と同じ手順でビルドしました。

- Emscripten 6.0.6 (emsdk の版の識別子 833aa203ba2283fc2b6adb504a79a3a0d692df81 の Linux 用の一式)
- Node.js 22、GNU Make 4.3、Python 3

source フォルダで次のコマンドを実行し、

```
make clean COMPILER=em++ TARGET_CPU=WASM YANEURAOU_EDITION=USER_ENGINE
make -j2 normal COMPILER=em++ TARGET_CPU=WASM YANEURAOU_EDITION=USER_ENGINE
```

リポジトリの一番上のフォルダで、次のコマンドを実行しました。

```
node script/wasm_package.mjs source/komoring-heights.js build/wasm/komoring-heights
```

## ファイル

| ファイル | 中身 | sha256 |
|---|---|---|
| komoring-heights.wasm | エンジンの本体 | 6e98f88eef8098d6c4aaf615fcc864e3aaaa75f54312f52f910593e13f010f17 |
| komoring-heights.js | 本体を読み込んで起動する JavaScript | ab8ee4a39fdf63c5a1307fbc86f6a0680760b5388ede4cec7c811a1be5593231 |
| usi-worker.js | エンジンを、USI の文字列でやりとりするワーカーとして動かす JavaScript | d3492e8fcee1475893d7135be4b864ff43b3593bbd75d2f3d0e835ec1ff14a8d |
| LICENSE.txt | GNU General Public License v3.0 の全文 | 8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903 |

- usi-worker.js は、このサイトのために 2026-12-05 に書いたものです。ライセンスは同じ GPL-3.0-only です。

## 使い方

usi-worker.js の先頭の説明のとおりです。エンジンは SharedArrayBuffer を使うので、使う側のページは cross-origin isolated でなければなりません。
