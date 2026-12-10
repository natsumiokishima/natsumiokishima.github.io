# shogi/engine

natsumiokishima.github.io の将棋のページが、ブラウザーの中で動かす将棋エンジンと、Linux で動かす将棋エンジンの置き場です。

エンジンごとにフォルダを分け、その下を版ごとに分けています。

```
engine/
  <エンジン名>/
    <版>/
      README.md    そのエンジンの出どころ、ソースの場所、ライセンス
      LICENSE.txt  ライセンスの全文
      ...          エンジンのファイル
```

| エンジン | 説明 | 版 | フォルダ | ライセンス |
|---|---|---|---|---|
| KomoringHeights | 局面の詰み・不詰を df-pn+ で判定するエンジン。検討（`go`）と詰将棋解答（`go mate`）に対応。ブラウザー（WebAssembly）用 | 1.1.0 (21b5b6d5) | komoring-heights/1.1.0-21b5b6d5/ | GPL-3.0-only |
| やねうら王 + つようら王11mini | 対局・検討用の将棋エンジン（やねうら王に評価関数を組み合わせたもの）。ブラウザー（WebAssembly）用 | 9.80git (c1b80eaa) | tuyouraou-11mini/9.80git-c1b80eaa/ | GPL-3.0 (エンジン)、MIT (評価関数) |
| やねうら王 + つようら王11micro | 対局・検討用の将棋エンジン（やねうら王に評価関数を組み合わせたもの）。ブラウザー（WebAssembly）用 | 9.80git (c1b80eaa) | tuyouraou-11micro/9.80git-c1b80eaa/ | GPL-3.0 (エンジン)、MIT (評価関数) |
| やねうら王 + つようら王11mini (Linux) | 対局・検討用の将棋エンジン（やねうら王に評価関数を組み合わせたもの）。Linux x86-64（AVX2）用 | 9.80git (c1b80eaa) | tuyouraou-11mini-linux/9.80git-c1b80eaa/ | GPL-3.0 (エンジン)、MIT (評価関数) |
| やねうら王 + つようら王11micro (Linux) | 対局・検討用の将棋エンジン（やねうら王に評価関数を組み合わせたもの）。Linux x86-64（AVX2）用 | 9.80git (c1b80eaa) | tuyouraou-11micro-linux/9.80git-c1b80eaa/ | GPL-3.0 (エンジン)、MIT (評価関数) |
| KomoringHeights (Linux) | 局面の詰み・不詰を df-pn+ で判定するエンジン。検討（`go`）と詰将棋解答（`go mate`）に対応。Linux x86-64（AVX2）用 | 1.1.0 (f1627f48) | komoring-heights-linux/1.1.0-f1627f48/ | GPL-3.0-only |
| shtsume (Linux) | 詰将棋を解き、作意手順を推定する詰将棋解答プログラム。コマンドラインと USI（`go mate`）に対応。Linux x86-64 用 | 1.2.7e (c48a8fa9) | shtsume-linux/1.2.7e-c48a8fa9/ | MIT |
