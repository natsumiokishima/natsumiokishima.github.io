# shtsume (Linux)

詰将棋解答プログラム shtsume を、Linux x86-64 用にコンパイルしたものです。

- 原作者: 棋人(Hkijin)
- ソース: https://github.com/hkijin/shtsume
- 版: 1.2.7e（コミット c48a8fa9233df0ec9c0b3b382378d6d9a52974c9、2026-02-11、`git describe` = v1.2.6-37-gc48a8fa。1.2.7e のタグ・リリースはありません）
- ライセンス: MIT（全文は LICENSE.txt）

## ファイル

| ファイル | 中身 |
|---|---|
| shtsume | 実行ファイル（ELF 64-bit x86-64、動的リンク、libc のみに依存、GLIBC 2.34 以上が必要） |
| LICENSE.txt | shtsume の LICENSE（MIT）の全文 |
| build.log | コンパイル時の全出力 |

sha256: d12946bce272244e87a9c51857950502339645f1326b8eeab6c6e5fb835f7b96

## コンパイルの方法

ソースにも Makefile にも手を加えていません。リポジトリ同梱の Makefile をそのまま使いました。

```
git clone https://github.com/hkijin/shtsume.git
cd shtsume
git checkout c48a8fa9233df0ec9c0b3b382378d6d9a52974c9
make -j4
```

- 環境: Ubuntu 24.04、gcc 13.3.0（Makefile の既定 `-std=c11 -Wall -O3`、`-lpthread`）
- 結果: エラー 0、警告 319 行（`-Wall` による sprintf の長さの警告など。build.log に全文）

## 使い方

ダウンロード後に実行の許可を付けます。

```
chmod +x shtsume
./shtsume -m 256 "3sks3/9/4S4/9/9/B8/9/9/9 b S2rb4g4n4l18p 1"
```

USI で使うときは、`usinewgame` を送ってから `position` と `go mate` を送ります（`usinewgame` の前の `go mate` は受け付けません。usi.c の作りによる）。

```
usi
isready
usinewgame
position sfen 3sks3/9/4S4/9/9/B8/9/9/9 b S2rb4g4n4l18p 1
go mate infinite
```

→ `checkmate 9f5b+ 4a5b S*4b`
