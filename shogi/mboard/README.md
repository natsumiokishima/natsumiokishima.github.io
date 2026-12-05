# shogi/mboard

詰将棋の詰み探索のページです。

https://natsumiokishima.github.io/shogi/mboard/

## 使い方

1. 開くと、盤は空で、右にロゴが出ます。「局面入力」を押すと、貼付の札が出ます。KIF・KIFU・CSA・SFEN のどれかを貼って OK を押すと、その開始局面が問題図になります (指し手が入っていても、使うのは開始局面だけです)。
2. 貼った局面は、アドレスバーにも、ブラウザーにも保存しません。読み込み直す・開き直すと、空の盤から始まります。
3. 「詰み探索」を押すと、詰む手と手順が出ます。
   - 「変化」は、いま表示している手数の手の一覧です。攻方の手番なら詰む手、玉方の手番なら受けの手です。行を押すと、その手の手順に替わります。
   - 「手順」は、選んでいる手順です。行を押すと、その手数の局面になります。
4. 手順に合駒があるときは「無駄合除外」が押せます。押すと、無駄合を除いた結果に替わります。
5. 「棋譜出力」で、手順と変化を `tsumeshogi_年月日-時分秒.kifu` の名前で保存します。
6. 別の詰将棋に替えるときは、もう一度「局面入力」を押します。

ボタンの色は、淡い色が「押せない」、白い地が「押せる」、朱の地が「いま働いている」です。

画面は 16:9 です。ブラウザーの窓が 16:9 でないときは、16:9 の範囲に収めて、残りは黒にします。

## URL で局面を指定する

`https://natsumiokishima.github.io/shogi/mboard/#sfen=…` の形で開くと、その問題図が入った状態で始まります。読み込んだあと、`#sfen=…` はアドレスバーから消えます。

## 置いてあるファイル

| ファイル | 中身 |
|---|---|
| index.html | ページの本体 |
| sw.js | ページを cross-origin isolated にする service worker (エンジンが使う SharedArrayBuffer に要る) |
| piece-move.mp3 | 駒音 |
| images/tsumi-island-logo-transparent.png | 局面が無いあいだに出すロゴ |
| fonts/ZenMaruGothic-Bold.woff | 字のフォント Zen Maru Gothic (SIL Open Font License 1.1。fonts/OFL-ZenMaruGothic.txt) |
| fonts/NotoSansCJKjp-Bold-koma.woff | ☗☖ の 2 字だけを取り出した Noto Sans CJK JP (SIL Open Font License 1.1。fonts/OFL-NotoSansCJK.txt) |

## エンジン

詰み探索には、../engine/komoring-heights/1.1.0-21b5b6d5/ の KomoringHeights を使います。エンジンのライセンスとソースコードの場所は、そのフォルダの README.md にあります。
このページは、エンジンと USI の文字列でやりとりします。

無駄合の判定は、柿木義一氏の K1.5 規定 (1)(2) によります。
