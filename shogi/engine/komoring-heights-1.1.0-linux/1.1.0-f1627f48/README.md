# KomoringHeights 1.1.0（Linux x86-64 版）

KomoringHeights（作者 komori-n）の原作者のリポジトリの commit `f1627f48`（タグ kh-v1.1.0）を Linux 用にビルドした実行ファイルです。

## 中身

| ファイル | 大きさ（バイト） | sha256 |
|---|---|---|
| `komoring-heights` | 412,856 | `89077b015c7faaf08540606218f0b26d562f6ea119cc7c2ef6165d0db66256e1` |
| `KomoringHeights-source-f1627f48.zip` | 1,063,157 | `62196dcfe81304372f82f91993cff4bdf8993b1d47cbb2317948a8143bfec992` |
| `LICENSE-GPL-3.0.txt` | — | KomoringHeights のライセンス（原作者のリポジトリの Copying.txt） |

## エンジン

- ソース：https://github.com/komori-n/KomoringHeights の commit `f1627f48eb5ea47f60eddf525d3e006a73a6e5cb`（2023-12-28、タグ kh-v1.1.0）。同じソースを `KomoringHeights-source-f1627f48.zip` に入れてあります。
- ビルド（Ubuntu 24.04、Ubuntu clang 18.1.3）：

```
git clone https://github.com/komori-n/KomoringHeights.git
cd KomoringHeights && git checkout f1627f48 && cd source
make -j2 normal TARGET_CPU=AVX2 COMPILER=clang++ YANEURAOU_EDITION=USER_ENGINE
cp KomoringHeights-by-gcc komoring-heights
```

- AVX2 に対応した x86-64 の CPU 用です。glibc 2.39（Ubuntu 24.04）の上で、1手詰を解けることを確かめました。
- `usi` に対する応答：`KomoringHeights  1.1.0 64AVX2` 

## ライセンス

- 実行ファイル `komoring-heights` と `KomoringHeights-source-f1627f48.zip`：GNU General Public License v3.0（`LICENSE-GPL-3.0.txt`）
