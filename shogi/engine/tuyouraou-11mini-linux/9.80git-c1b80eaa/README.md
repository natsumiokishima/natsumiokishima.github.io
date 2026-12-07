# つようら王11mini（Linux x86-64 版）

やねうら王 9.80git（commit `c1b80eaa`）を Linux 用にビルドした実行ファイルと、つようら王11mini の評価関数の一式です。

## 中身

| ファイル | 大きさ（バイト） | sha256 |
|---|---|---|
| `tuyouraou-11mini` | 948,816 | `c0dd4ed84d1e66cfce7e193364ff50f1a7715412d5b50271124f5e686519d209` |
| `eval/nn.bin` | 7,711,372 | `45323c65135da65d6c2c364eea93a5af6a285c27ebfb07eab4afbe737ef74508` |
| `eval/progress.bin` | 1,003,104 | `a2d18f0564639c945b5d6469e9b437cd64a526ad4fbcef02ab1d8f547d08e5f1` |
| `eval/eval_options.txt` | 12 | `7c34b2222d30e2dae828d583dce5973b4a96dc4af427ec2ff174e1df63a57ed7` |
| `YaneuraOu-source-c1b80eaa.zip` | 1,152,792 | `8c61250b81b6e589ef8302f19cd6b5c6751154ba5fbed32daa12104369085632` |
| `LICENSE-GPL-3.0.txt` | — | やねうら王のライセンス |
| `LICENSE-MIT-eval.txt` | — | 評価関数のライセンス |

## エンジン

- ソース：https://github.com/yaneurao/YaneuraOu の commit `c1b80eaa`（2026-09-14）。同じソースを `YaneuraOu-source-c1b80eaa.zip` に入れてあります。
- ビルド（Ubuntu 24.04、Ubuntu clang 18.1.3）：

```
git clone https://github.com/yaneurao/YaneuraOu.git
cd YaneuraOu && git checkout c1b80eaa && cd source
make -j2 normal TARGET_CPU=AVX2 COMPILER=clang++ YANEURAOU_EDITION=YANEURAOU_ENGINE_SFNN_ka2_4096_8_64_progress8
cp YaneuraOu-by-gcc tuyouraou-11mini
```

- AVX2 に対応した x86-64 の CPU 用です。使うライブラリは libstdc++、libm、libgcc_s、libc だけで、glibc 2.39（Ubuntu 24.04）の上で動作を確かめました。
- `usi` に対する応答：`id name YaneuraOu NNUE 9.80git 64AVX2`

## 評価関数

- つようら王11mini（形 `SFNN_ka2_4096_8_64_progress8`、作者 やねうら王プロジェクト）。作者が配布する `YaneuraOuV990-win64-forTuyo11` の `SFNN_ka2_4096_8_64_progress8/eval` にある nn.bin・progress.bin・eval_options.txt を、変更せずに入れてあります。
- 配布元：https://yaneurao.fanbox.cc/posts/12761272
- ライセンス：MIT。作者の記事 https://yaneuraou.yaneu.com/2026/10/14/tsuyou-11-mini-micro-released-under-mit-license/ による。配布物にライセンスの文書が入っていないため、`LICENSE-MIT-eval.txt` の著作権者の名前は、配布物の tag.json の作者の欄から取りました。

## 使い方

実行ファイルのあるフォルダを作業フォルダにして起動します。評価関数のフォルダは既定で `eval` です。起動すると `eval/eval_options.txt` を読み、`FV_SCALE` を 24 にします。

```
(printf 'usi\nisready\nposition startpos\ngo byoyomi 3000\n'; sleep 5; printf 'quit\n') | ./tuyouraou-11mini
```

## ライセンス

- 実行ファイル `tuyouraou-11mini` と `YaneuraOu-source-c1b80eaa.zip`：GNU General Public License v3.0（`LICENSE-GPL-3.0.txt`）
- `eval/` の nn.bin・progress.bin・eval_options.txt：MIT License（`LICENSE-MIT-eval.txt`）
