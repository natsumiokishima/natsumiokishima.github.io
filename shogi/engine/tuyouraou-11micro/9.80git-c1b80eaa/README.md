# やねうら王 9.80git + つようら王11micro (WebAssembly)

将棋エンジン やねうら王 の WebAssembly 版と、評価関数 つようら王11micro の組です。

| | 作者 | ライセンス | 全文 |
|---|---|---|---|
| やねうら王 (エンジン) | やねうらお | GNU General Public License v3.0 | このフォルダの LICENSE.txt |
| つようら王11micro (評価関数) | やねうらお | MIT License | このフォルダの MIT.txt |

どちらも無保証です (LICENSE.txt の 15 条・16 条、MIT.txt)。

## ソースコード

このフォルダの yaneuraou.js、yaneuraou.wasm、yaneuraou.worker.js は、次のソースコードから、手を加えずにビルドしたものです。

https://github.com/yaneurao/YaneuraOu/tree/c1b80eaa09fe13d5f12b1599d1ae4d53c224de30

## ビルドの方法

2026-12-06 にビルドしました。

- Emscripten 3.1.43 (emsdk の版の識別子 bf3c159888633d232c0507f4c76cc156a43c32dc の Linux 用の一式。やねうら王の WebAssembly 版の自動ビルドの設定 .github/workflows/make-wasm.yml が使っている版)
- Node.js 22、GNU Make 4.3、Python 3

source フォルダで、次のコマンドを実行しました。

```
make clean COMPILER=em++ TARGET_CPU=WASM YANEURAOU_EDITION=YANEURAOU_ENGINE_SFNN_ka2_2048_8_64_progress8 TARGET=<出力先>/yaneuraou.js
make -j2 normal COMPILER=em++ TARGET_CPU=WASM YANEURAOU_EDITION=YANEURAOU_ENGINE_SFNN_ka2_2048_8_64_progress8 TARGET=<出力先>/yaneuraou.js
```

## 評価関数

nn.bin、progress.bin、eval_options.txt は、作者が配布している TuyouraOu11micro-SFNN_ka2_2048_8_64_progress8-epoch0010-20261001.7z に入っているファイルを、手を加えずに置いたものです。

- 配布のお知らせ: https://yaneurao.fanbox.cc/posts/12761272 、https://yaneuraou.yaneu.com/2026/10/14/tsuyou-11-mini-micro-released-under-mit-license/

## ファイル

| ファイル | 中身 | sha256 |
|---|---|---|
| yaneuraou.wasm | エンジンの本体 | 74415db32920e95401ae58b73762847919452cd4d90b0ee061043aea7b9e9f77 |
| yaneuraou.js | 本体を読み込んで起動する JavaScript | eb6625bcc48435d5c8c07a92ef6fd76446b8be8f0ab205b019156c81b98bd1d6 |
| yaneuraou.worker.js | 探索のスレッドを動かす JavaScript | 2445b862fcabcf08b4d6ba0f1cc08b8657acf26ff8e6cfee1aed719f556f4b79 |
| nn.bin | 評価関数 | 7f9545dbf73b87acf312146daabf59c4f17d0845c87d587fa19caed51707dddb |
| progress.bin | 評価関数の進行度のパラメーター | a2d18f0564639c945b5d6469e9b437cd64a526ad4fbcef02ab1d8f547d08e5f1 |
| eval_options.txt | 評価関数に合わせたエンジンの設定 (FV_SCALE) | 7c34b2222d30e2dae828d583dce5973b4a96dc4af427ec2ff174e1df63a57ed7 |
| usi-worker.js | エンジンを、USI の文字列でやりとりするワーカーとして動かす JavaScript | 4840c6fb607bae8a3c730b0f78810c8ca0e8f8b47be2a4b514ab28b30fa251d7 |
| LICENSE.txt | GNU General Public License v3.0 の全文 | 8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903 |
| MIT.txt | つようら王11micro の MIT License の全文 | 6794c5e9fc292c8100e98806f99a1bbebb48801b51add07a3ac933ac5970120e |

- usi-worker.js は、このサイトのために 2026-12-06 に書いたものです。ライセンスは GPL-3.0-only です。

## 使い方

usi-worker.js の先頭の説明のとおりです。エンジンは SharedArrayBuffer を使うので、使う側のページは cross-origin isolated でなければなりません。
