#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""generate_selfplay_mate03.py - GitHub Actions で つようら王11micro 同士を自己対戦させ、詰みで終わった棋譜から三手詰を作る。

置き場所: リポジトリの .github/workflows/ (selfplay-mate03.yml と同じフォルダ)。yml はリポジトリの根をカレントフォルダにして呼ぶ:
    python3 .github/workflows/generate_selfplay_mate03.py --job 1 --out mate03_out
    python3 .github/workflows/generate_selfplay_mate03.py --merge parts --run-started 2026-12-17T05:40:12Z --out result

1 ジョブの流れ (仕様 generate_selfplay_mate03_spec_v0_1_0.md):
  1. 対局: つようら王11micro 同士、平手の初期局面から 1 手 0.1 秒 (go movetime 100)。320 手で終局しなければ破棄。
     千日手・入玉宣言勝ち・反則など、詰み以外の終局も破棄 (投了は、最終局面が実際に詰んでいるときだけ詰みとする)。
  2. 作問: 詰みで終わった棋譜から、generate_floodgate_mate03.py 版 2026-10-26.1 と同じ手順で三手詰を作る
     (判定 1〜11: 基準局面・持駒定理・KomoringHeights・柿木 K1.5 の無駄合・作問・長手数余詰の見なし検査)。一手詰は作らない。
  3. 厳しい条件 a)〜f) (Coralia 指示 2026-12-17) を全て満たす作品だけを残す:
     a) 初形の王手が 2 手以上あり、詰みに至る初手は一手だけ (三手詰の全列挙と KomoringHeights の長手数余詰の検査)。
     b) 初手の後の玉方の応手 (柿木 K1.5 で無駄合を除いた合法手、有効合は駒種ごと) が 2 手以上。
     c) 正解手順の最後の一手に余詰が無い: 本手順の応手の後の詰ます 3 手目がちょうど一手 (成・不成の両方で詰めば却下)。
        KomoringHeights と一手詰の全列挙で確かめる (final_move_check)。変化の最後の一手は問わない。
     d) 駒余りにならない手順がちょうど一つ: 本手順の応手 (詰ます 3 手目が全て駒余りなし) がちょうど一つ。
        変化 (駒余りになる詰ます手が一つ以上ある応手) は、詰ます手が複数あってもよい。
     e) 正解手順の初手が歩でない (歩を打つ手・盤上の歩を動かす手は不可。と金を動かす手は可)。
     f) 初手が捨て駒: 空の升への手 (盤上の駒を動かす手、または打つ手) で、その升の駒を玉方が取る応手 (玉でも他の守備駒でも、
        正解でも変化でもよい) が合法手として存在する。
  4. 残った作品を <job 2 桁>.toml に、作品の SFEN をキーにして solution (正解手順) と variations (変化手順) を USI の手で書く。
     variations の最終手は、駒余りになる手だけ (駒余りになる手とならない手があれば、駒余りになる手だけ)。
  5. 統合 (--merge): 全ジョブの toml を一つの <YYYYMMDD_hhmmss>.toml にまとめる (実行 (run) の開始時刻、日本時間)。
     同じ作品が二つのジョブにあれば一つだけ。作品が 0 問なら書かない。yml はこれを <YYYYMMDD_hhmmss> という名前の
     アーティファクト (ダウンロードすると <YYYYMMDD_hhmmss>.zip) にする。
     toml は作品が 1 問以上あるときだけ書く。0 問なら toml は書かず、対局数・理由ごとの数をこのスクリプトの log (標準出力) に出す。
時間: スクリプトの開始から 330 分 (6 時間の上限の 30 分前) を過ぎたら新しい対局を始めず、対局中・作問中のものを終えて止まる。
      345 分 (上限の 15 分前) になっても終わらなければ、その場で打ち切る (それまでに書いた toml は残る)。
      試走 (--trial-minutes N): N 分を過ぎたら新しい対局を始めず、対局中・作問中のものを終えて止まる。その 15 分後になっても
      終わらなければ打ち切る。N は 0 より大きく 330 以下。yml では実行 (run) のときに分数を入れる (空欄なら上の通常の時間)。

標準ライブラリだけで動く (Python 3.11 以上)。パスはカレントフォルダ (リポジトリの根) からの相対。
将棋ルール (coralia_shogi_rules v0.4.0)、無駄合の判定・作問・検査の関数は generate_floodgate_mate03.py 版 2026-10-26.1 の逐語の写し。
エンジンとの対話と一局の進行は tuyouraou_selfplay.py 0.1.0 の逐語の写し。

版:
  - 2026-12-17.7 [変更] ジョブごとの toml を merge ジョブで一つの <YYYYMMDD_hhmmss>.toml (実行の開始時刻、日本時間) に統合し、
      アーティファクトの名前も <YYYYMMDD_hhmmss> にした (Coralia 指示 2026-12-17 05:37)。--merge / --run-started を追加。
  - 2026-12-17.6 [変更] variations の変化の最終手は、駒余りになる手だけを書く (駒余りにならない手は書かない。攻方は最善を尽くす。
      Coralia 指示 2026-12-17 05:19)。判定は変えない。
  - 2026-12-17.5 [直し] 条件 c) d) を Coralia の説明 (2026-12-17 05:14) のとおりにした。c) の余詰は正解手順の最後の一手だけに当て、
      変化は詰ます手が複数あってもよい。d) は本手順の応手 (詰ます手が全て駒余りなし) がちょうど一つ。それまでは c) を全ての応手に当て、
      d) で変化の中の駒余りにならない詰ます手も数えていた (8k/8g/8+B/… の ▲2三桂 を誤って落としていた)。variations は変化の詰ます手を全て書く。
  - 2026-12-17.4 [変更] toml は作品が 1 問以上あるときだけ書く。0 問なら log だけ (Coralia 指示 2026-12-17 04:30)。
      yml: 作品の無いジョブはアーティファクトを作らず、どのジョブにも作品が無ければ result も作らない。
  - 2026-12-17.3 [追加] 試走のオプション --trial-minutes N (Coralia 指示 2026-12-17 04:08)。yml にも同じ入力を足した。
  - 2026-12-17.2 [変更] 条件 c) で、成・不成の両方で詰む応手があれば却下する (Coralia 指示 2026-12-17 04:01)。
      それまでは成の一手と数えていた。
  - 2026-12-17.1 [追加] 初版。
"""
from __future__ import annotations

import argparse
import collections
import os
import queue
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

SCRIPT_START = time.monotonic()

# ---------------------------------------------------------------- 定数 (この版の設定)
ENGINE_PATH = Path("shogi") / "engine" / "komoring-heights-linux" / "1.1.0-f1627f48" / "komoring-heights"   # KomoringHeights kh-v1.1.0 (Linux)
MICRO_PATH = Path("shogi") / "engine" / "tuyouraou-11micro-linux" / "9.80git-c1b80eaa" / "tuyouraou-11micro"
MOVETIME_MS = 100                # 1 手 0.1 秒
MAX_PLIES = 320                  # この手数で終局しなければ破棄
STOP_MINUTES = 330               # 新しい対局を始めない時刻 (ジョブの上限 6 時間の 30 分前)
ABORT_MINUTES = 345              # 対局・作問の途中でも打ち切る時刻 (上限の 15 分前)
TRIAL_ABORT_AFTER = 15           # 試走 (--trial-minutes N): N 分で新しい対局を止め、その 15 分後に打ち切る

# 以下は generate_floodgate_mate03.py 版 2026-10-26.1 と同じ値
ENGINE_MULTIPV = 2               # 第2解の有無を見る (KomoringHeights の MultiPV は初手についてのみ)
ENGINE_LIMIT_VALUE = 10_000      # go mate の上限 [ミリ秒]
ENGINE_HASH_MB = 64              # USI_Hash の下限。実行時に空きメモリから決め直す (choose_resources)
ENGINE_HASH_MAX_MB = 1024        # USI_Hash の上限
ENGINE_THREADS = 1               # Threads。実行時に論理コア数から決め直す (choose_resources)。
TARGET_PLIES = 3                 # 求める詰み手数
SCRIPT_VERSION = "2026-12-17.7"  # 納品ごとに上げる
PROGRESS_INTERVAL = 1.0          # 進捗表示の更新間隔 [秒] (原則: 沈黙しない)

# 以下は tuyouraou_selfplay.py 0.1.0 と同じ値
HASH_MB = 1024                 # つようら王の USI_Hash
STOP_GRACE = 30.0              # seconds past movetime before `stop` is sent
DEAD_GRACE = 10.0              # seconds after `stop` before the engine counts as dead
START_TIMEOUT = 300.0          # seconds to wait for readyok
MAX_START_FAILURES = 3         # failed engine starts in a row that stop the job

# ==================================================================== generate_floodgate_mate03.py 版 2026-10-26.1 362〜671 行目 (逐語)

# ------------------------------------------------------- 将棋ルール (本体埋め込み)
# coralia_shogi_rules_v0_4_0.py の全文を以下に取り込み、外部依存を完全に排除する。
# 出典: generate_floodgate_mate01.py に埋め込まれているものと同一 (検証済み・変更なしの逐語埋め込み)。
class _RulesNS:
    pass
R = _RulesNS()
_RULES_SRC = '#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\n"""\ncoralia_shogi_rules.py\n\n将棋の局面表現・SFEN解析/生成・合法手判定・合法手生成を行う独立モジュール。\n\n役割分担 (プロジェクト方針):\n    - エンジン側 (coralia_engine_dummy.py / 将来の本物の思考部) は、このモジュールで\n      「そもそも反則になる手を候補に出さない」ために使う。二歩・打ち歩詰め・\n      王手放置などの手を bestmove として返さないのはエンジンの責務。\n    - ホスト側 (coralia_gui_bridge.py = GUIの代役) は、このモジュールで\n      「受け取った手が合法かを独立に検証する」ために使う。指された手の\n      合法性確認と反則の裁定はホストの責務。\n    - 千日手・連続王手の千日手など、対局の「履歴」に基づく裁定はこのモジュールの\n      対象外 (ホストが棋譜履歴を使って行う)。ここでは単一局面に対する指し手の\n      合法性のみを扱う。\n\n判定する内容:\n    - 指し手の形式 (移動 7g7f / 成り 8h2b+ / 打ち P*5e)\n    - 手番・移動元の駒の存在・自駒のあるマスへの移動禁止\n    - 駒の動きの規則と、走り駒 (飛角香) の利きの遮り\n    - 成りの可否 (移動元か移動先が敵陣であること) と、\n      強制成り = 行き所のない駒の禁止 (歩香は最奥段、桂は奥2段に不成で進めない)\n    - 打ちの可否 (持ち駒の有無・空きマス・行き所のない駒・二歩)\n    - 打ち歩詰め\n    - 王手放置・自殺手 (指した後に自玉に相手の利きが残っていないこと)\n\n検証 (自己テスト):\n    python coralia_shogi_rules.py\n        平手初期局面からの perft (深さ1:30, 2:900, 3:25470)、\n        既知の最多合法手局面 (593手)、および個別ルールのテストを実行。\n    python coralia_shogi_rules.py --full\n        さらに perft 深さ4 (719731) も実行 (数分かかる)。\n    基準値の出典: TalkChess の将棋 perft 集計、やねうら王ブログ、\n    merom686 / ak11 両氏の相互一致した計測結果。\n"""\n\nfrom __future__ import annotations\n\nimport sys\nfrom typing import Dict, FrozenSet, List, Optional, Tuple\n\nSTARTPOS_SFEN = "lnsgkgsnl/1r5b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL b - 1"\nHAND_ORDER = ["R", "B", "G", "S", "N", "L", "P"]\n\n\nclass IllegalMoveError(Exception):\n    """合法手判定に失敗したときに送出される。str(e) が日本語の理由になる。"""\n\n\n# ==========================================================================\n# 局面表現\n# --------------------------------------------------------------------------\n# board[row][col] : row0 = a段 (後手陣の端) 〜 row8 = i段。col0 = 9筋 〜 col8 = 1筋。\n#                   マスの値は None または駒コード (\'P\', \'+P\', \'p\', \'+r\' など。\n#                   大文字=先手、小文字=後手、\'+\'接頭辞=成り駒)。\n# turn            : \'b\' = 先手, \'w\' = 後手\n# hands           : {\'b\': {\'P\': 0, ...}, \'w\': {...}} 駒種は大文字キー\n# move_number     : 次に指す手が何手目か (ply)\n# ==========================================================================\nclass Position:\n    __slots__ = ("board", "turn", "hands", "move_number")\n\n    def __init__(self, board, turn, hands, move_number):\n        self.board = board\n        self.turn = turn\n        self.hands = hands\n        self.move_number = move_number\n\n    def clone(self) -> "Position":\n        return Position(\n            [row[:] for row in self.board],\n            self.turn,\n            {"b": dict(self.hands["b"]), "w": dict(self.hands["w"])},\n            self.move_number,\n        )\n\n\ndef _empty_hands() -> Dict[str, Dict[str, int]]:\n    return {\n        "b": {t: 0 for t in HAND_ORDER},\n        "w": {t: 0 for t in HAND_ORDER},\n    }\n\n\n# ==========================================================================\n# SFEN\n# ==========================================================================\ndef parse_sfen(sfen: str) -> Position:\n    parts = sfen.strip().split()\n    if len(parts) < 3:\n        raise ValueError("SFENの形式が不正です (盤面・手番・持ち駒の3フィールドが必要)")\n    board_part, turn_part, hand_part = parts[0], parts[1], parts[2]\n    move_number = int(parts[3]) if len(parts) >= 4 else 1  # 手数フィールドは省略可 (原仕様)\n\n    rows = board_part.split("/")\n    if len(rows) != 9:\n        raise ValueError("SFENの段数が9ではありません")\n    board: List[List[Optional[str]]] = []\n    for row_str in rows:\n        row: List[Optional[str]] = []\n        i = 0\n        while i < len(row_str):\n            ch = row_str[i]\n            if "1" <= ch <= "9":\n                row.extend([None] * int(ch))\n                i += 1\n            elif ch == "+":\n                if i + 1 >= len(row_str):\n                    raise ValueError("SFENの成り駒表記が不完全です: " + row_str)\n                row.append("+" + row_str[i + 1])\n                i += 2\n            else:\n                row.append(ch)\n                i += 1\n        if len(row) != 9:\n            raise ValueError("SFENの筋の数が9ではありません: " + row_str)\n        board.append(row)\n\n    if turn_part not in ("b", "w"):\n        raise ValueError("手番の指定が不正です: " + turn_part)\n\n    hands = _empty_hands()\n    if hand_part != "-":\n        i = 0\n        while i < len(hand_part):\n            num = ""\n            while i < len(hand_part) and hand_part[i].isdigit():\n                num += hand_part[i]\n                i += 1\n            if i >= len(hand_part):\n                raise ValueError("持ち駒表記が不完全です: " + hand_part)\n            letter = hand_part[i]\n            i += 1\n            side = "b" if letter.isupper() else "w"\n            base = letter.upper()\n            if base not in hands[side]:\n                raise ValueError("持ち駒の駒種が不正です: " + letter)\n            hands[side][base] = int(num) if num else 1\n\n    return Position(board, turn_part, hands, move_number)\n\n\ndef serialize_sfen(pos: Position) -> str:\n    rows = []\n    for row in pos.board:\n        s = ""\n        empty = 0\n        for cell in row:\n            if cell is None:\n                empty += 1\n            else:\n                if empty:\n                    s += str(empty)\n                    empty = 0\n                s += cell\n        if empty:\n            s += str(empty)\n        rows.append(s)\n    hand_s = ""\n    for side in ("b", "w"):\n        for t in HAND_ORDER:\n            n = pos.hands[side][t]\n            if n > 0:\n                hand_s += (str(n) if n > 1 else "") + (t if side == "b" else t.lower())\n    return "%s %s %s %d" % ("/".join(rows), pos.turn, hand_s or "-", pos.move_number)\n\n\n# ==========================================================================\n# マス・駒のユーティリティ\n# ==========================================================================\ndef usi_square_to_rc(sq: str) -> Tuple[int, int]:\n    """\'7g\' -> (row, col)。row = 段(a=0..i=8)、col = 9-筋。"""\n    file_n = int(sq[0])\n    rank = ord(sq[1]) - 97\n    return rank, 9 - file_n\n\n\ndef rc_to_usi_square(row: int, col: int) -> str:\n    return "%d%s" % (9 - col, chr(97 + row))\n\n\ndef owner_of(code: str) -> str:\n    base = code[-1]\n    return "b" if base.isupper() else "w"\n\n\ndef base_type(code: str) -> str:\n    """駒コード -> 成りを外した駒種 (大文字)。\'+p\' -> \'P\'"""\n    return code[-1].upper()\n\n\ndef is_promoted(code: str) -> bool:\n    return code.startswith("+")\n\n\n_PROMOTABLE = {"P", "L", "N", "S", "B", "R"}\n\n\n# ==========================================================================\n# 駒の動きの定義\n# --------------------------------------------------------------------------\n# 先手視点で定義 (dr < 0 が敵陣 = a段方向)。後手は dr の符号を反転。\n# steps = 1マスだけ動ける方向 (桂の跳びも含む)、slides = 走れる方向。\n# ==========================================================================\n_ORTH = ((-1, 0), (1, 0), (0, -1), (0, 1))\n_DIAG = ((-1, -1), (-1, 1), (1, -1), (1, 1))\n_GOLD_STEPS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, 0))\n_KING_STEPS = _ORTH + _DIAG\n\n_SENTE_DEF: Dict[str, Tuple[Tuple[Tuple[int, int], ...], Tuple[Tuple[int, int], ...]]] = {\n    "P": (((-1, 0),), ()),\n    "L": ((), ((-1, 0),)),\n    "N": (((-2, -1), (-2, 1)), ()),\n    "S": (((-1, -1), (-1, 0), (-1, 1), (1, -1), (1, 1)), ()),\n    "G": (_GOLD_STEPS, ()),\n    "K": (_KING_STEPS, ()),\n    "B": ((), _DIAG),\n    "R": ((), _ORTH),\n    "+P": (_GOLD_STEPS, ()),\n    "+L": (_GOLD_STEPS, ()),\n    "+N": (_GOLD_STEPS, ()),\n    "+S": (_GOLD_STEPS, ()),\n    "+B": (_ORTH, _DIAG),   # 馬 = 角の走り + 縦横1マス\n    "+R": (_DIAG, _ORTH),   # 龍 = 飛の走り + 斜め1マス\n}\n\n# 全駒コード (両陣営・成り込み) の steps/slides を事前計算\n_STEPS: Dict[str, FrozenSet[Tuple[int, int]]] = {}\n_SLIDES: Dict[str, FrozenSet[Tuple[int, int]]] = {}\nfor _name, (_steps, _slides) in _SENTE_DEF.items():\n    _plain = _name.lstrip("+")\n    for _side in ("b", "w"):\n        _code = (_name if _side == "b" else _name.replace(_plain, _plain.lower()))\n        _sign = 1 if _side == "b" else -1\n        _STEPS[_code] = frozenset((dr * _sign, dc) for dr, dc in _steps)\n        _SLIDES[_code] = frozenset((dr * _sign, dc) for dr, dc in _slides)\n\n\ndef _find_king(board, side: str) -> Optional[Tuple[int, int]]:\n    target = "K" if side == "b" else "k"\n    for r in range(9):\n        row = board[r]\n        for c in range(9):\n            if row[c] == target:\n                return (r, c)\n    return None\n\n\ndef is_square_attacked(board, row: int, col: int, by_side: str) -> bool:\n    """(row,col) が by_side の駒の利きに入っているか (逆引き走査)。"""\n    # 1マス駒 (桂含む): 攻撃元 = 対象マス - 移動ベクトル\n    for dr, dc in _KING_STEPS + ((-2, -1), (-2, 1), (2, -1), (2, 1)):\n        r, c = row - dr, col - dc\n        if 0 <= r < 9 and 0 <= c < 9:\n            p = board[r][c]\n            if p is not None and owner_of(p) == by_side and (dr, dc) in _STEPS[p]:\n                return True\n    # 走り駒: 対象マスから各方向に伸ばし、最初に当たった駒が逆方向へ走れるか\n    for dr, dc in _KING_STEPS:\n        r, c = row + dr, col + dc\n        while 0 <= r < 9 and 0 <= c < 9:\n            p = board[r][c]\n            if p is not None:\n                if owner_of(p) == by_side and (-dr, -dc) in _SLIDES[p]:\n                    return True\n                break\n            r += dr\n            c += dc\n    return False\n\n\ndef is_in_check(pos: Position, side: str) -> bool:\n    king = _find_king(pos.board, side)\n    if king is None:\n        return False  # 玉のないテスト局面では王手なし扱い\n    return is_square_attacked(pos.board, king[0], king[1], "b" if side == "w" else "w")\n\n\n# ==========================================================================\n# 成り・打ちの静的規則\n# ==========================================================================\ndef _in_promo_zone(side: str, row: int) -> bool:\n    return row <= 2 if side == "b" else row >= 6\n\n\ndef _must_promote(side: str, base: str, dst_row: int) -> bool:\n    """不成だと行き所のない駒になる場合 True。"""\n    if base in ("P", "L"):\n        return dst_row == 0 if side == "b" else dst_row == 8\n    if base == "N":\n        return dst_row <= 1 if side == "b" else dst_row >= 7\n    return False\n\n\ndef _drop_forbidden_square(side: str, base: str, row: int) -> bool:\n    """行き所のないマスへの打ちなら True。"""\n    return _must_promote(side, base, row)\n\n\ndef _nifu(board, side: str, col: int) -> bool:\n    """その筋に自分の不成の歩があるか。"""\n    pawn = "P" if side == "b" else "p"\n    for r in range(9):\n        if board[r][col] == pawn:\n            return True\n    return False\n\n\n# ==========================================================================\n# 指し手の解析と make/unmake\n# ==========================================================================\ndef _parse_usi_move(move: str):\n    """\n    戻り値:\n      ("drop", 駒種大文字, (row,col))\n      ("board", (src_row,src_col), (dst_row,dst_col), promote: bool)\n    """\n    n = len(move)\n    if n == 4 and move[1] == "*":\n        piece = move[0]\n        if piece not in _PROMOTABLE and piece != "G":\n            raise IllegalMoveError("打てる駒種ではありません: " + move[0])\n        f, r = move[2], move[3]\n        if not ("1" <= f <= "9" and "a" <= r <= "i"):\n            raise IllegalMoveError("指し手の形式を解釈できません: " + move)\n        return ("drop", piece, usi_square_to_rc(move[2:4]))\n    if n in (4, 5):\n        f1, r1, f2, r2 = move[0], move[1], move[2], move[3]\n        if ("1" <= f1 <= "9" and "a" <= r1 <= "i" and "1" <= f2 <= "9" and "a" <= r2 <= "i"):\n            promote = (n == 5)\n            if promote and move[4] != "+":\n                raise IllegalMoveError("指し手の形式を解釈できません: " + move)\n            return ("board", usi_square_to_rc(move[0:2]), usi_square_to_rc(move[2:4]), promote)\n    raise IllegalMoveError("指し手の形式を解釈できません: " + move)\n\n\ndef _make(pos: Position, parsed):\n    """局面を破壊的に進め、_unmake 用の復元情報を返す。合法性は確認しない。"""\n    board = pos.board\n    side = pos.turn\n    if parsed[0] == "drop":\n        _, piece, (r, c) = parsed\n        board[r][c] = piece if side == "b" else piece.lower()\n        pos.hands[side][piece] -= 1\n        undo = ("drop", piece, (r, c))\n    else:\n        _, (sr, sc), (dr_, dc_), promote = parsed\n        moved = board[sr][sc]\n        captured = board[dr_][dc_]\n        placed = ("+" + moved) if promote else moved\n        board[dr_][dc_] = placed\n        board[sr][sc] = None\n        if captured is not None:\n            pos.hands[side][base_type(captured)] += 1\n        undo = ("board", (sr, sc), (dr_, dc_), moved, captured)\n    pos.turn = "w" if side == "b" else "b"\n    pos.move_number += 1\n    return undo\n\n\ndef _unmake(pos: Position, undo) -> None:\n    pos.turn = "w" if pos.turn == "b" else "b"\n    pos.move_number -= 1\n    side = pos.turn\n    board = pos.board\n    if undo[0] == "drop":\n        _, piece, (r, c) = undo\n        board[r][c] = None\n        pos.hands[side][piece] += 1\n    else:\n        _, (sr, sc), (dr_, dc_), moved, captured = undo\n        board[sr][sc] = moved\n        board[dr_][dc_] = captured\n        if captured is not None:\n            pos.hands[side][base_type(captured)] -= 1\n\n\n# ==========================================================================\n# 疑似合法手生成 (自玉への王手放置と打ち歩詰めは含めて生成し、後段で除外)\n# ==========================================================================\ndef _pseudo_board_moves(pos: Position):\n    board = pos.board\n    side = pos.turn\n    for sr in range(9):\n        for sc in range(9):\n            p = board[sr][sc]\n            if p is None or owner_of(p) != side:\n                continue\n            base = base_type(p)\n            promoted = is_promoted(p)\n            dests: List[Tuple[int, int]] = []\n            for dr, dc in _STEPS[p]:\n                r, c = sr + dr, sc + dc\n                if 0 <= r < 9 and 0 <= c < 9:\n                    q = board[r][c]\n                    # 空きマス、または玉以外の敵駒へのみ動ける (玉は取れない駒:\n                    # 相手玉が取れる局面は直前の手が王手放置だった非正規局面)\n                    if q is None or (owner_of(q) != side and base_type(q) != "K"):\n                        dests.append((r, c))\n            for dr, dc in _SLIDES[p]:\n                r, c = sr + dr, sc + dc\n                while 0 <= r < 9 and 0 <= c < 9:\n                    q = board[r][c]\n                    if q is None:\n                        dests.append((r, c))\n                    else:\n                        if owner_of(q) != side and base_type(q) != "K":\n                            dests.append((r, c))\n                        break\n                    r += dr\n                    c += dc\n            src = rc_to_usi_square(sr, sc)\n            for r, c in dests:\n                dst = rc_to_usi_square(r, c)\n                can_promote = (\n                    not promoted\n                    and base in _PROMOTABLE\n                    and (_in_promo_zone(side, sr) or _in_promo_zone(side, r))\n                )\n                must = (not promoted) and _must_promote(side, base, r)\n                if must:\n                    yield ("board", (sr, sc), (r, c), True), src + dst + "+"\n                else:\n                    yield ("board", (sr, sc), (r, c), False), src + dst\n                    if can_promote:\n                        yield ("board", (sr, sc), (r, c), True), src + dst + "+"\n\n\ndef _pseudo_drop_moves(pos: Position):\n    board = pos.board\n    side = pos.turn\n    for piece in HAND_ORDER:\n        if pos.hands[side][piece] <= 0:\n            continue\n        for r in range(9):\n            if _drop_forbidden_square(side, piece, r):\n                continue\n            for c in range(9):\n                if board[r][c] is not None:\n                    continue\n                if piece == "P" and _nifu(board, side, c):\n                    continue\n                yield ("drop", piece, (r, c)), piece + "*" + rc_to_usi_square(r, c)\n\n\ndef _pawn_drop_is_mate(pos: Position, parsed) -> bool:\n    """\n    歩を打った直後の局面 (pos は打った後・相手番) が詰みかどうか。\n    打った歩による王手は玉に隣接した王手なので、相手は合い駒 (打ち駒) で\n    受けることができない。したがって相手の受けは盤上の手 (玉移動・歩の除去)\n    に限られ、相手側の打ち歩詰め規則を再帰的に考慮する必要はない。\n    """\n    opponent = pos.turn  # _make 後なので手番は相手\n    if not is_in_check(pos, opponent):\n        return False  # 王手ですらなければ詰みではない\n    for parsed2, _ in _pseudo_board_moves(pos):\n        undo2 = _make(pos, parsed2)\n        ok = not is_in_check(pos, opponent)\n        _unmake(pos, undo2)\n        if ok:\n            return False\n    return True\n\n\n# ==========================================================================\n# 公開API\n# ==========================================================================\ndef legal_moves(pos: Position) -> List[str]:\n    """現局面の合法手 (USI表記) を全て返す。打ち歩詰め・王手放置は除外済み。"""\n    work = pos.clone()\n    side = work.turn\n    result: List[str] = []\n    for parsed, usi in _pseudo_board_moves(work):\n        undo = _make(work, parsed)\n        if not is_in_check(work, side):\n            result.append(usi)\n        _unmake(work, undo)\n    for parsed, usi in _pseudo_drop_moves(work):\n        undo = _make(work, parsed)\n        ok = not is_in_check(work, side)\n        if ok and parsed[1] == "P" and _pawn_drop_is_mate(work, parsed):\n            ok = False\n        _unmake(work, undo)\n        if ok:\n            result.append(usi)\n    return result\n\n\ndef validate_move(pos: Position, move: str) -> None:\n    """\n    合法なら何もしない。非合法なら IllegalMoveError (日本語の理由付き) を送出。\n    """\n    parsed = _parse_usi_move(move)\n    board = pos.board\n    side = pos.turn\n\n    if parsed[0] == "drop":\n        _, piece, (r, c) = parsed\n        if pos.hands[side][piece] <= 0:\n            raise IllegalMoveError("持ち駒にありません: " + piece)\n        if board[r][c] is not None:\n            raise IllegalMoveError("打とうとしたマスに既に駒があります")\n        if _drop_forbidden_square(side, piece, r):\n            raise IllegalMoveError("行き所のないマスには打てません")\n        if piece == "P" and _nifu(board, side, c):\n            raise IllegalMoveError("二歩です")\n        work = pos.clone()\n        undo = _make(work, parsed)\n        if is_in_check(work, side):\n            raise IllegalMoveError("王手放置になります (自玉に相手の利きが残ります)")\n        if piece == "P" and _pawn_drop_is_mate(work, parsed):\n            raise IllegalMoveError("打ち歩詰めです")\n        return\n\n    _, (sr, sc), (dr_, dc_), promote = parsed\n    p = board[sr][sc]\n    if p is None:\n        raise IllegalMoveError("移動元(%s)に駒がありません" % rc_to_usi_square(sr, sc))\n    if owner_of(p) != side:\n        raise IllegalMoveError("手番ではない側の駒です")\n    q = board[dr_][dc_]\n    if q is not None and owner_of(q) == side:\n        raise IllegalMoveError("移動先に自分の駒があります")\n    if q is not None and base_type(q) == "K":\n        raise IllegalMoveError(\n            "玉を取る手は指せません (相手玉が取れる局面は、直前の手が王手放置だった非正規局面です)")\n\n    # 動きの規則と経路\n    reachable = False\n    vec = (dr_ - sr, dc_ - sc)\n    if vec in _STEPS[p]:\n        reachable = True\n    else:\n        for ddr, ddc in _SLIDES[p]:\n            # 方向が一致するか (縦横斜めの整数倍)\n            steps_n = None\n            if ddr != 0 and ddc != 0:\n                if vec[0] % ddr == 0 and vec[1] % ddc == 0:\n                    n1, n2 = vec[0] // ddr, vec[1] // ddc\n                    if n1 == n2 and n1 >= 1:\n                        steps_n = n1\n            elif ddr != 0:\n                if vec[1] == 0 and vec[0] % ddr == 0 and vec[0] // ddr >= 1:\n                    steps_n = vec[0] // ddr\n            else:\n                if vec[0] == 0 and vec[1] % ddc == 0 and vec[1] // ddc >= 1:\n                    steps_n = vec[1] // ddc\n            if steps_n is None:\n                continue\n            blocked = False\n            r, c = sr + ddr, sc + ddc\n            for _ in range(steps_n - 1):\n                if board[r][c] is not None:\n                    blocked = True\n                    break\n                r += ddr\n                c += ddc\n            if blocked:\n                raise IllegalMoveError("駒の利きが他の駒に遮られています")\n            reachable = True\n            break\n    if not reachable:\n        raise IllegalMoveError("その駒の動きでは移動できないマスです")\n\n    base = base_type(p)\n    if promote:\n        if is_promoted(p):\n            raise IllegalMoveError("既に成っている駒です")\n        if base not in _PROMOTABLE:\n            raise IllegalMoveError("この駒は成れません")\n        if not (_in_promo_zone(side, sr) or _in_promo_zone(side, dr_)):\n            raise IllegalMoveError("敵陣が絡まない移動では成れません")\n    else:\n        if (not is_promoted(p)) and _must_promote(side, base, dr_):\n            raise IllegalMoveError("行き所のない駒になるため成りが必須です")\n\n    work = pos.clone()\n    _make(work, parsed)\n    if is_in_check(work, side):\n        raise IllegalMoveError("王手放置になります (自玉に相手の利きが残ります)")\n\n\ndef apply_move(pos: Position, move: str, validate: bool = True) -> Position:\n    """合法性を検証した上で、指した後の新しい Position を返す (pos は変更しない)。"""\n    if validate:\n        validate_move(pos, move)\n    parsed = _parse_usi_move(move)\n    new_pos = pos.clone()\n    _make(new_pos, parsed)\n    return new_pos\n\n\ndef is_checkmate(pos: Position) -> bool:\n    """手番側が詰んでいるか (王手されていて合法手なし)。"""\n    return is_in_check(pos, pos.turn) and len(legal_moves(pos)) == 0\n\n\ndef parse_position_command(tokens: List[str]) -> Position:\n    """\n    USI の position コマンドの引数 (positionを除いたトークン列) から局面を作る。\n    例: ["startpos", "moves", "7g7f", "3c3d"]\n        ["sfen", "<盤面>", "b", "-", "1", "moves", "7g7f"]\n    """\n    if not tokens:\n        raise ValueError("position コマンドの引数がありません")\n    idx = 0\n    if tokens[0] == "startpos":\n        pos = parse_sfen(STARTPOS_SFEN)\n        idx = 1\n    elif tokens[0] == "sfen":\n        if "moves" in tokens:\n            m = tokens.index("moves")\n            sfen_tokens, idx = tokens[1:m], m\n        else:\n            sfen_tokens, idx = tokens[1:], len(tokens)\n        pos = parse_sfen(" ".join(sfen_tokens))\n    else:\n        raise ValueError("position の形式が不正です: " + " ".join(tokens))\n    if idx < len(tokens) and tokens[idx] == "moves":\n        for mv in tokens[idx + 1:]:\n            pos = apply_move(pos, mv, validate=True)\n    return pos\n\n\ndef position_repetition_key(pos: Position) -> str:\n    """千日手判定用の局面キー (盤面・手番・持ち駒。手数は含めない)。"""\n    return " ".join(serialize_sfen(pos).split()[0:3])\n\n\ndef is_forbidden_by_repetition(history_keys: List[str],\n                               history_checks: List[bool],\n                               pos: Position, move: str) -> bool:\n    """\n    連続王手の千日手 (指した側の反則負け) を move が完成させるなら\n    True。エンジンの責務「反則になる手をそもそも指さない」の履歴系\n    判定 (仕様 2026-08-27)。\n\n    history_keys   : 開始局面から現局面までの各局面のキー\n                     (position_repetition_key、現局面を含む)\n    history_checks : 各指し手が王手だったか (history_keys より1つ短い:\n                     手 i は局面 i から局面 i+1 への着手)\n    pos, move      : 現局面と、指そうとしている手 (合法前提)\n\n    判定: move 後の局面キーが履歴中に既に3回現れており (=今回で4回目、\n    千日手成立)、かつ最初の出現以降の「指した側の手」がすべて王手で\n    ある場合に True (連続王手の千日手は王手を掛け続けた側の負け)。\n    """\n    nxt = apply_move(pos, move, validate=False)\n    key = position_repetition_key(nxt)\n    occurrences = [i for i, k in enumerate(history_keys) if k == key]\n    if len(occurrences) < 3:\n        return False\n    first = occurrences[0]\n    # 最初の出現局面から今回の move まで、指した側の手は\n    # history_checks[first], [first+2], ... と move 自身。\n    my_checks = history_checks[first::2]\n    if not all(my_checks):\n        return False\n    return is_in_check(nxt, nxt.turn)  # move 自身も王手であること\n\n\ndef perft(pos: Position, depth: int) -> int:\n    """合法手生成の検証用: depth 手先までのゲーム木の葉ノード数。"""\n    if depth == 0:\n        return 1\n    moves = legal_moves(pos)\n    if depth == 1:\n        return len(moves)\n    total = 0\n    for mv in moves:\n        nxt = apply_move(pos, mv, validate=False)\n        total += perft(nxt, depth - 1)\n    return total\n\n\n# ==========================================================================\n# 自己テスト\n# ==========================================================================\ndef _self_test(full: bool = False) -> None:\n    import time\n\n    def check(label, actual, expected):\n        status = "OK " if actual == expected else "FAIL"\n        print("%s %s: %r (期待値 %r)" % (status, label, actual, expected))\n        if actual != expected:\n            raise SystemExit("自己テスト失敗: " + label)\n\n    def expect_illegal(label, sfen, move, reason_part):\n        pos = parse_sfen(sfen)\n        try:\n            validate_move(pos, move)\n        except IllegalMoveError as e:\n            ok = reason_part in str(e)\n            print("%s %s -> %s" % ("OK " if ok else "FAIL", label, e))\n            if not ok:\n                raise SystemExit("自己テスト失敗 (理由が想定と異なる): " + label)\n            return\n        raise SystemExit("自己テスト失敗 (非合法のはずの手が通った): " + label)\n\n    # --- SFEN 往復 ---\n    for sfen in [\n        STARTPOS_SFEN,\n        "R8/2K1S1SSk/4B4/9/9/9/9/9/1L1L1L3 b RBGSNLP3g3n17p 1",\n        "8l/1l+R2P3/p2pBG1pp/kps1p4/Nn1P2G2/P1P1P2PP/1PS6/1KSG3+r1/LN2+p3L w Sbgn3p 124",\n    ]:\n        check("SFEN往復 " + sfen[:24] + "...", serialize_sfen(parse_sfen(sfen)), sfen)\n\n    # --- perft (基準値: TalkChess/やねうら王ブログ/merom686/ak11 の一致値) ---\n    start = parse_sfen(STARTPOS_SFEN)\n    t0 = time.time()\n    check("perft(1)", perft(start, 1), 30)\n    check("perft(2)", perft(start, 2), 900)\n    check("perft(3)", perft(start, 3), 25470)\n    print("    (perft 1-3 所要 %.1f 秒)" % (time.time() - t0))\n    if full:\n        t0 = time.time()\n        check("perft(4)", perft(start, 4), 719731)\n        print("    (perft 4 所要 %.1f 秒)" % (time.time() - t0))\n\n    # --- 最多合法手局面 (証明済みの593手) ---\n    p593 = parse_sfen("R8/2K1S1SSk/4B4/9/9/9/9/9/1L1L1L3 b RBGSNLP3g3n17p 1")\n    check("最多合法手局面", len(legal_moves(p593)), 593)\n\n    # --- 個別ルール ---\n    # 二歩\n    expect_illegal("二歩", "4k4/9/9/9/9/4P4/9/9/4K4 b P 1", "P*5e", "二歩")\n    # 成り歩(と金)は二歩に数えない\n    pos = parse_sfen("4k4/9/9/9/9/4+P4/9/9/4K4 b P 1")\n    validate_move(pos, "P*5e")\n    print("OK と金がある筋への歩打ちは二歩ではない")\n    # 打ち歩詰め (5aの玉、4a/6aは自駒の香でふさがれ、5cの金が5b/4b/6bをカバー)\n    expect_illegal("打ち歩詰め", "3lkl3/9/4G4/9/9/9/9/9/4K4 b P 1", "P*5b", "打ち歩詰め")\n    # 王手になるが詰みではない歩打ちは合法 (4aが空いて逃げられる)\n    pos = parse_sfen("3lk4/9/4G4/9/9/9/9/9/4K4 b P 1")\n    validate_move(pos, "P*5b")\n    print("OK 詰みでない歩打ち王手は合法")\n    # 行き所のない駒 (打ち)\n    expect_illegal("最奥段への歩打ち", "4k4/9/9/9/9/9/9/9/4K4 b P 1", "P*1a", "行き所のない")\n    expect_illegal("奥2段目への桂打ち", "4k4/9/9/9/9/9/9/9/4K4 b N 1", "N*5b", "行き所のない")\n    # 強制成り (移動)\n    expect_illegal("最奥段への歩の不成", "8k/4P4/9/9/9/9/9/9/4K4 b - 1", "5b5a", "成りが必須")\n    pos = parse_sfen("8k/4P4/9/9/9/9/9/9/4K4 b - 1")\n    validate_move(pos, "5b5a+")\n    print("OK 最奥段への歩は成りなら合法")\n    # 敵陣が絡まない成り\n    expect_illegal("敵陣外での成り", STARTPOS_SFEN, "9i9h+", "敵陣")\n    # 駒の動きの規則\n    expect_illegal("歩の2マス移動", STARTPOS_SFEN, "7g7e", "動きでは移動できない")\n    # 走り駒の遮り\n    expect_illegal("飛車の経路遮り", "4k4/9/9/9/4p4/9/4P4/4R4/4K4 b - 1", "5h5d", "遮られて")\n    # 王手放置 (ピン)\n    expect_illegal("ピンされた駒の移動", "4r4/9/9/9/4G4/9/9/9/4K4 b - 1", "5e4e", "王手放置")\n    # ピンの線上の移動は合法\n    pos = parse_sfen("4r4/9/9/9/4G4/9/9/9/4K4 b - 1")\n    validate_move(pos, "5e5d")\n    print("OK ピンの線上の前進は合法")\n    # 王手を放置する無関係な手\n    expect_illegal("王手放置", "4r4/9/9/9/9/9/9/8G/4K4 b - 1", "1h1g", "王手放置")\n    # (桂の跳び越えは perft 値の一致により検証される)\n\n    print("\\n全テスト合格")\n\n\nif __name__ == "__main__":\n    _self_test(full="--full" in sys.argv)\n'
exec(compile(_RULES_SRC, "coralia_shogi_rules_v0_4_0(embedded)", "exec"), R.__dict__)

# ---------------------------------------------------------------- 手の生成の高速化 (結果は元の R.legal_moves と 1 手も違わない。並びも同じ)
# 2026-09-21 実測 (floodgate 2026-09-20 の先頭 40 局): mate03 は 212 秒のうち 198 秒 (94%)、mate01 は 29 秒のうち 26 秒 (90%) が
# 合法手の生成だった。元の生成は、全ての疑似合法手 (持駒を全ての空き升に打つ手を含む) について一手ずつ盤を進めて王手放置を
# 調べる。先例 (やねうら王の CHECKS / EVASIONS、Chessprogramming wiki の Legal Move) のとおり、必要な手だけを候補にし、
# 合法性の確認は非合法になりうる手 (玉の手・ピンされた駒の手・王手を外す手) だけにする。
# TSUME_VERIFY_MOVEGEN=1 で、全ての呼び出しを元の生成と突き合わせる (不一致ならその場で止まる)。
_VERIFY_MOVEGEN = os.environ.get("TSUME_VERIFY_MOVEGEN") == "1"
_KNIGHT_VECS = ((-2, -1), (-2, 1), (2, -1), (2, 1))
_R_LEGAL_MOVES_REF = R.legal_moves           # 元の生成 (突き合わせと、下の生成器の土台に使う)


def _attackers_of(board, row, col, by_side):
    """(row, col) に利いている by_side の駒の升 (R.is_square_attacked と同じ走査で、升を集める)。"""
    out = []
    for dr, dc in tuple(R._KING_STEPS) + _KNIGHT_VECS:
        r, c = row - dr, col - dc
        if 0 <= r < 9 and 0 <= c < 9:
            p = board[r][c]
            if p is not None and R.owner_of(p) == by_side and (dr, dc) in R._STEPS[p]:
                out.append((r, c))
    for dr, dc in R._KING_STEPS:
        r, c = row + dr, col + dc
        while 0 <= r < 9 and 0 <= c < 9:
            p = board[r][c]
            if p is not None:
                if R.owner_of(p) == by_side and (-dr, -dc) in R._SLIDES[p] and (r, c) not in out:
                    out.append((r, c))
                break
            r += dr
            c += dc
    return out


def _evasions_of(pos, work, side, king, att):
    """王手を掛けられている手番側の合法手。候補は玉の移動、王手している駒を取る手、王手の筋の途中の升への合駒だけ。"""
    targets, between = set(), set()
    if len(att) == 1:
        ar, ac = att[0]
        targets.add((ar, ac))
        vr, vc = ar - king[0], ac - king[1]
        if (vr == 0 or vc == 0 or abs(vr) == abs(vc)) and max(abs(vr), abs(vc)) > 1:
            sr, sc = (vr > 0) - (vr < 0), (vc > 0) - (vc < 0)
            r, c = king[0] + sr, king[1] + sc
            while (r, c) != (ar, ac):
                between.add((r, c))
                r, c = r + sr, c + sc
    result = []
    for parsed, usi in R._pseudo_board_moves(work):
        if parsed[1] != king and parsed[2] not in targets and parsed[2] not in between:
            continue
        undo = R._make(work, parsed)
        if not R.is_in_check(work, side):
            result.append(usi)
        R._unmake(work, undo)
    if between:
        for parsed, usi in R._pseudo_drop_moves(work):
            if parsed[2] not in between:
                continue
            undo = R._make(work, parsed)
            ok = not R.is_in_check(work, side)
            if ok and parsed[1] == "P" and R._pawn_drop_is_mate(work, parsed):
                ok = False
            R._unmake(work, undo)
            if ok:
                result.append(usi)
    return result


def _pinned_squares(board, king, side):
    """side の玉に対してピンされうる自駒の升: 玉から 8 方向に見て最初に当たる自駒で、その先の最初の駒が、その向きに走れる敵駒。"""
    opp = 'w' if side == 'b' else 'b'
    out = set()
    for dr, dc in R._KING_STEPS:
        r, c = king[0] + dr, king[1] + dc
        first = None
        while 0 <= r < 9 and 0 <= c < 9:
            p = board[r][c]
            if p is not None:
                if first is None:
                    if R.owner_of(p) != side:
                        break
                    first = (r, c)
                else:
                    if R.owner_of(p) == opp and (-dr, -dc) in R._SLIDES[p]:
                        out.add(first)
                    break
            r += dr
            c += dc
    return out


def fast_legal_moves(pos):
    """R.legal_moves と同じ結果 (同じ手、同じ並び) を速く返す。
    王手を掛けられていれば王手を外す手だけを候補にする。そうでなければ、盤を進めて王手放置を調べるのは玉の手と
    ピンされうる駒の手だけ (それ以外の手は、王手が掛かっていない局面から自玉を王手にさらすことがない)。打つ手は自玉を
    さらさないので、打ち歩詰め (相手玉の頭に歩を打つときだけ起こる) だけを調べる。"""
    side = pos.turn
    opp = 'w' if side == 'b' else 'b'
    work = pos.clone()
    king = R._find_king(work.board, side)
    att = _attackers_of(work.board, king[0], king[1], opp) if king is not None else []
    if att:
        result = _evasions_of(pos, work, side, king, att)
    else:
        pinned = _pinned_squares(work.board, king, side) if king is not None else set()
        result = []
        for parsed, usi in R._pseudo_board_moves(work):
            if king is not None and (parsed[1] == king or parsed[1] in pinned):
                undo = R._make(work, parsed)
                ok = not R.is_in_check(work, side)
                R._unmake(work, undo)
                if not ok:
                    continue
            result.append(usi)
        oking = R._find_king(work.board, opp)
        fwd = -1 if side == 'b' else 1
        for parsed, usi in R._pseudo_drop_moves(work):
            if parsed[1] == "P" and oking is not None and (parsed[2][0] + fwd, parsed[2][1]) == oking:
                undo = R._make(work, parsed)
                mate = R._pawn_drop_is_mate(work, parsed)
                R._unmake(work, undo)
                if mate:
                    continue
            result.append(usi)
    if _VERIFY_MOVEGEN:
        ref = _R_LEGAL_MOVES_REF(pos)
        assert result == ref, ("fast_legal_moves", R.serialize_sfen(pos), result, ref)
    return result


def evasions(pos):
    """王手を掛けられている手番側の合法手の全て (掛けられていなければ、全ての合法手)。"""
    return fast_legal_moves(pos)


def _drop_gives_check(board, piece, r, c, side, kr, kc):
    """side が piece を (r, c) に打つと (kr, kc) の玉に利くか (盤は変えない)。"""
    code = piece if side == 'b' else piece.lower()
    vr, vc = kr - r, kc - c
    if (vr, vc) in R._STEPS[code]:
        return True
    if not (vr == 0 or vc == 0 or abs(vr) == abs(vc)):
        return False
    sr, sc = (vr > 0) - (vr < 0), (vc > 0) - (vc < 0)
    if (sr, sc) not in R._SLIDES[code]:
        return False
    rr, cc = r + sr, c + sc
    while (rr, cc) != (kr, kc):
        if board[rr][cc] is not None:
            return False
        rr, cc = rr + sr, cc + sc
    return True


def checking_moves(pos):
    """手番側の合法手のうち、相手の玉に王手を掛ける手の全て。打つ手は、その升から玉に利く駒種だけを候補にする。"""
    side = pos.turn
    opp = 'w' if side == 'b' else 'b'
    work = pos.clone()
    king = R._find_king(work.board, opp)
    result = []
    if king is not None:
        for parsed, usi in R._pseudo_board_moves(work):
            undo = R._make(work, parsed)
            if R.is_in_check(work, opp) and not R.is_in_check(work, side):
                result.append(usi)
            R._unmake(work, undo)
        for parsed, usi in R._pseudo_drop_moves(work):
            if not _drop_gives_check(work.board, parsed[1], parsed[2][0], parsed[2][1], side, king[0], king[1]):
                continue
            undo = R._make(work, parsed)
            ok = not R.is_in_check(work, side)
            if ok and parsed[1] == "P" and R._pawn_drop_is_mate(work, parsed):
                ok = False
            R._unmake(work, undo)
            if ok:
                result.append(usi)
    if _VERIFY_MOVEGEN:
        ref = [m for m in _R_LEGAL_MOVES_REF(pos) if R.is_in_check(R.apply_move(pos, m, validate=False), opp)]
        assert result == ref, ("checking_moves", R.serialize_sfen(pos), result, ref)
    return result


def moves_to(pos, sq):
    """手番側の合法手のうち、着点が升 sq (USI 表記) の盤上の手の全て (駒を取る手を探すのに使う。打つ手は駒を取れない)。"""
    side = pos.turn
    work = pos.clone()
    dst = R.usi_square_to_rc(sq)
    result = []
    for parsed, usi in R._pseudo_board_moves(work):
        if parsed[2] != dst:
            continue
        undo = R._make(work, parsed)
        if not R.is_in_check(work, side):
            result.append(usi)
        R._unmake(work, undo)
    if _VERIFY_MOVEGEN:
        ref = [m for m in _R_LEGAL_MOVES_REF(pos) if "*" not in m and m[2:4] == sq]
        assert result == ref, ("moves_to", R.serialize_sfen(pos), result, ref)
    return result


R.legal_moves = fast_legal_moves             # 以後、スクリプト内の全ての R.legal_moves の呼び出しが速い生成になる (結果は同じ)


sys.setrecursionlimit(4000)

# ---------------------------------------------------------------- 進捗
# claude_progress_output_technique.md §3 の参照実装 (generate_floodgate_mate01.py と同一)。

import unicodedata

def _dw(text: str) -> int:
    """端末上の表示幅。全角(F/W)を2桁と数える。日本語を含む行の
    上書き・消去の桁数を len() で数えると消し残りが出るための補正。"""
    return sum(2 if unicodedata.east_asian_width(ch) in 'FW' else 1 for ch in text)


def _hms(seconds: float) -> str:
    s = int(max(seconds, 0))
    return f"{s // 3600:d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


class Progress:
    """Single-line, in-place progress on stderr, throttled to ~1 second."""

    def __init__(self, total: int, label: str,
                 interval: float = 1.0, stream=sys.stderr):
        self.total = max(int(total), 0)
        self.label = label
        self.interval = interval
        self.stream = stream
        self.start = time.monotonic()
        self.last_draw = 0.0          # 0.0 forces the first draw immediately
        self.width = 0                # width of the last drawn line, for padding

    def update(self, n: int, note: str = "") -> None:
        now = time.monotonic()
        if n < self.total and (now - self.last_draw) < self.interval:
            return
        self.last_draw = now
        elapsed = now - self.start
        rate = n / elapsed if elapsed > 0 else 0.0
        pct = (n / self.total * 100.0) if self.total else 100.0
        eta = (self.total - n) / rate if rate > 0 else 0.0
        line = (f"{self.label} {n}/{self.total} ({pct:5.1f}%) "
                f"{rate:7.1f}/s  elapsed {_hms(elapsed)}  ETA {_hms(eta)}")
        if note:
            line += f"  {note}"
        pad = max(self.width - _dw(line), 0)      # 表示幅で差分を埋める
        self.width = _dw(line)
        self.stream.write("\r" + line + " " * pad)
        self.stream.flush()

    def done(self) -> None:
        if self.width:
            self.stream.write("\n")
            self.stream.flush()
            self.width = 0

    def clear(self) -> None:
        if self.width:
            self.stream.write("\r" + " " * self.width + "\r")
            self.stream.flush()
            self.width = 0
            self.last_draw = 0.0


_PHASE = None       # (Progress, 現在のn) — 長い単一処理の心拍
_LAST_NOTE = ""

def phase_note(note: str) -> None:
    global _LAST_NOTE
    _LAST_NOTE = note
    if _PHASE is not None:
        _PHASE[0].update(_PHASE[1], note=note)


# ---------------------------------------------------------------- 盤操作
def is_drop(m): return '*' in m

def flip(p):
    q = p.clone()
    for r in range(9):
        for c in range(9):
            x = p.board[8 - r][8 - c]
            q.board[r][c] = None if x is None else x.swapcase()
    q.hands = {'b': dict(p.hands['w']), 'w': dict(p.hands['b'])}
    q.turn = 'w' if p.turn == 'b' else 'b'
    return q

def flip_move(m):
    def fs(sq):
        f, r = int(sq[0]), ord(sq[1]) - 96
        return f"{10 - f}{chr(96 + 10 - r)}"
    if is_drop(m):
        return m[0] + '*' + fs(m[2:4])
    return fs(m[:2]) + fs(m[2:4]) + ('+' if m.endswith('+') else '')



# ==================================================================== generate_floodgate_mate03.py 版 2026-10-26.1 731〜1492 行目 (逐語)

# ---------------------------------------------------------------- 詰み判定 (KomoringHeights)
# generate_floodgate_mate01.py 版 2026-09-07.2 の _MateEngine と同一 (常駐セッション)。
class _MateEngine:
    """常駐 KomoringHeights セッション。最初の検査で起動し、以後は使い回す
    (起動時の isready が 1 秒以上かかるため)。応答は別スレッドで読み、待ち時間の上限を超えたら
    プロセスを止めて次回に再起動する (エンジンが黙っても処理が止まらない)。"""
    def __init__(self):
        self.proc = None
        self.q = None
        self.options = set()      # usi 応答で宣言されたオプション名

    def _send(self, t):
        self.proc.stdin.write((t + "\n").encode()); self.proc.stdin.flush()

    def _read(self, timeout):
        """1行受信。timeout 秒で来なければ None。エンジン終了なら ""。"""
        import queue
        try:
            line = self.q.get(timeout=timeout)
        except queue.Empty:
            return None
        return "" if line is None else line

    def _wait(self, head, guard_sec):
        """先頭語が head の行が来るまで受信して行を集める。来なければ TimeoutError。"""
        got = []
        deadline = time.monotonic() + guard_sec
        while True:
            remain = deadline - time.monotonic()
            if remain <= 0:
                raise TimeoutError(f"{guard_sec:.0f} 秒待っても '{head}' が来ません")
            line = self._read(min(remain, PROGRESS_INTERVAL))
            if line is None:
                phase_note(f"engine 待ち '{head}'")
                continue
            if line == "":
                raise RuntimeError("エンジンが終了しました (出力が閉じられた)")
            got.append(line)
            if line.split(" ", 1)[0] == head:
                return got

    def _start(self):
        import queue, threading
        self.proc = subprocess.Popen([str(ENGINE_PATH)], cwd=str(ENGINE_PATH.parent),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL)
        self.q = queue.Queue()
        proc, q = self.proc, self.q
        def reader():
            for raw in iter(proc.stdout.readline, b""):
                q.put(raw.decode("utf-8", "replace").rstrip("\r\n"))
            q.put(None)
        threading.Thread(target=reader, daemon=True).start()
        self._send("usi")
        lines = self._wait("usiok", 30)
        self.options = {ln.split()[2] for ln in lines
                        if ln.startswith("option name ") and len(ln.split()) >= 3}
        if "Threads" in self.options:
            self._send(f"setoption name Threads value {ENGINE_THREADS}")
        self._send(f"setoption name MultiPV value {ENGINE_MULTIPV}")
        self._send("setoption name RootIsAndNodeIfChecked value false")   # 攻方玉が王手のときも攻方=手番側
        self._send(f"setoption name USI_Hash value {ENGINE_HASH_MB}")
        self._send("isready")
        self._wait("readyok", 120)

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def close(self):
        if self.alive():
            try:
                self._send("quit"); self.proc.wait(timeout=3)
            except Exception:
                self.proc.kill()
        self.proc = None

    def go_mate(self, sfen, limit_ms, moves=None):
        """position → go mate。checkmate 行までの受信行を返す。失敗時は例外 (呼び出し側で記録)。
        moves を与えると、その手を指した後の局面 (玉方の手番) を解かせる (一手ずつ検査用)。"""
        if not self.alive():
            self.close()
            self._start()
        self._send(f"position sfen {sfen}" + (" moves " + " ".join(moves) if moves else ""))
        self._send(f"go mate {limit_ms}")
        try:
            return self._wait("checkmate", limit_ms / 1000.0 + 15.0)
        except Exception:
            self.close()          # 状態が不明になったので次回は再起動
            raise


_ENGINE = _MateEngine()


# ---------------------------------------------------------------- KomoringHeights を各段の詰手数の答え手にする (tsume_maker.py と同一)
class _KhOracle:
    """常駐 KomoringHeights (_ENGINE) に go mate を掛け、tsume_maker.py 版 2026-09-16.12 の Kh.solve と同じ形で結果を返す。
    Threads は 1 (無駄合判定は同じ図に何度も問い合わせるので結果を決定的にする。既定 4 では同じ図で結果が揺れた)。
    最短性の証明が予算内に終わらない結果 (最後の要約が "mate in N(upper_bound:…)"、N > 1) は時間切れとして扱う。"""
    def __init__(self):
        self.calls = 0
        self.limit = None
        self._configured = False

    def _ensure(self):
        if not _ENGINE.alive():
            _ENGINE.close()
            _ENGINE._start()
            self._configured = False
        if not self._configured:
            _ENGINE._send("setoption name Threads value 1")
            _ENGINE._send("isready")
            _ENGINE._wait("readyok", 120)
            self._configured = True

    def solve(self, pos):
        if self.limit is not None:
            if self.calls >= self.limit:
                raise KhBudget()
            self.calls += 1
        self._ensure()
        sfen = " ".join(R.serialize_sfen(pos).split()[:3]) + " 1"
        lines = _ENGINE.go_mate(sfen, ENGINE_LIMIT_VALUE)
        second, pv2, last_result, rest = None, [], "", []
        for line in lines:
            if line.startswith("info") and " multipv 2 " in line + " ":
                m = re.search(r"\bscore mate (-?\d+)", line)
                if m:
                    second = int(m.group(1))
                    pv2 = line.split(" pv ", 1)[1].split() if " pv " in line else []
            elif line.startswith("info") and " result: " in line:
                last_result = line.split(" result: ", 1)[1]
            elif line.startswith("checkmate"):
                rest = line.split()[1:]
        if not rest or rest[0] == "nomate" or rest[0] == "timeout":
            # checkmate nomate の直後に次の position を送るとプロセスが終了することがある (2026-09-16 実測)。後始末を待つ
            _ENGINE._send("isready")
            _ENGINE._wait("readyok", 120)
            if not rest or rest[0] == "nomate":
                return {"kind": "nomate", "pv": [], "second": second, "pv2": pv2}
            return {"kind": "timeout", "pv": [], "second": second, "pv2": pv2}
        m = re.match(r"mate in (\d+)", last_result)
        if m and int(m.group(1)) > 1:
            return {"kind": "timeout", "pv": rest, "second": second, "pv2": pv2, "unproven": True}
        return {"kind": "mate", "pv": rest, "second": second, "pv2": pv2}


KH = _KhOracle()


class KhBudget(Exception):
    """無駄合判定の KH 呼び出し上限超過。"""


class KhTimeout(Exception):
    """無駄合判定の途中で KH が時間切れ (不詰の証明または最短性の証明が予算内に終わらない)。"""


# ---------------------------------------------------------------- 無駄合判定と手数の確定 (§6: 柿木 K1.5 規定 (1)(2))
# 単位は柿木の「詰手数」= 玉方の受けの後に攻方が指す王手の数 (合駒を取る手は数えない)。
# 詰将棋の手数 (奇数) = 2 * 攻方の王手の数 - 1。
#
# 用語: 「KH の手数」= KomoringHeights が判定した詰みの手数 (合駒を全て一手に数える)。「無駄合を除いた手数」= そこから
# 規定 (1)(2) の無駄合 (合駒と取る手の対) を除いた手数。mate-in に記録するのは後者。
# 計算の方針 (版 2026-09-16.5): KH の手数は無駄合を除いた手数の上界である (無駄合は手数を伸ばすだけ)。
# したがって (a) 手順に合駒が無ければ無駄合を除いた手数 = KH の手数で、KH 一回で確定する。(b) 合駒があるときだけ
# その節で受けを調べ、KH の手数がそれまでの最大以下の受けは読まない。無駄合判定 (規定 (2)) は、
# KH の手数が最大を超える合駒にだけ行う (無駄合なら無駄合を除いた手数は N 以下で最大を超えないので読む必要がない)。
def _dest(m):
    return m[-3:-1] if m.endswith('+') else m[-2:]


def _is_interposition(q, d):
    """q (玉方の手番、王手中) での応手 d が合駒 (打合・移動合) か。玉の移動と王手駒を取る手は合駒でない。"""
    if is_drop(d):
        return True
    r0, c0 = R.usi_square_to_rc(d[:2])
    if R.base_type(q.board[r0][c0]) == 'K':
        return False
    r1, c1 = R.usi_square_to_rc(_dest(d))
    return q.board[r1][c1] is None       # 駒を取る手は王手駒を取る手 (合法手なので)


def _capture_without_using(q, cap, sq):
    """q (合駒の後、攻方の手番) で cap を指し、取った駒を攻方の持駒に加えない局面 (規定 (2)「取った駒を使わずに」)。"""
    r0, c0 = R.usi_square_to_rc(sq)
    captured = q.board[r0][c0]
    nxt = R.apply_move(q, cap, validate=False)
    nxt.hands['b'][R.base_type(captured)] -= 1
    return nxt


def _pv_has_interposition(pos, pv):
    """pv (攻方の手から始まる) の玉方の手に合駒があるか。"""
    p = pos
    for i, m in enumerate(pv):
        if i % 2 == 1 and _is_interposition(p, m):
            return True
        p = R.apply_move(p, m, validate=False)
    return False


OWN_SEARCH_CAP = 1          # 上限がこの値以下の問い (「1 手以内に詰むか」) は KH に問わず自前の有界列挙で答える (厳密、KH 不要)


def own_len(kh, pos, cap):
    """攻方の手番の局面 pos で、cap 手 (攻方の王手の数) 以内の詰みの最短の手数。無ければ cap+1。
    王手の全列挙と conv_after_check (上限 cap-1) の再帰。cap <= OWN_SEARCH_CAP の問いに使う。"""
    best = cap + 1
    for m in checking_moves(pos):
        q = R.apply_move(pos, m, validate=False)
        r = conv_after_check(kh, q, (), best - 2)     # 既知の最短より短い詰みだけ探す
        if r is not None and r <= best - 2:
            best = 1 + r
            if best == 1:
                break
    return best


def conv_len(kh, pos, pv=None, cap=None):
    """攻方の手番の局面 pos の無駄合を除いた手数 (攻方の王手の数)。pv は KH の手順 (省略時は KH に問う)。詰みが無ければ None。
    cap を与えると、無駄合を除いた手数が cap を超えると分かった時点で cap+1 以上の値を返して打ち切る (無駄合判定用)。
    cap が OWN_SEARCH_CAP 以下なら KH に問わず自前の有界列挙 (own_len) で答える (2026-09-19)。"""
    if pv is None and cap is not None and cap <= OWN_SEARCH_CAP:
        return own_len(kh, pos, cap)
    if pv is None:
        res = kh.solve(pos)
        if res["kind"] == "timeout":
            raise KhTimeout()
        if res["kind"] != "mate":
            return None
        pv = res["pv"]
    if not _pv_has_interposition(pos, pv):
        return (len(pv) + 1) // 2         # 合駒の無い手順: 無駄合を除いた手数 = KH の手数
    q = R.apply_move(pos, pv[0], validate=False)
    rest = conv_after_check(kh, q, pv[1:], None if cap is None else cap - 1)
    return None if rest is None else 1 + rest


def conv_after_check(kh, q, pv_rest=(), cap=None):
    """王手後の局面 q (玉方の手番) から詰みまでに攻方が指す王手の数。詰み上がりなら 0、詰みが無ければ None。
    規定 (2): 合駒以外の受けの詰手数の最大を N とし、無駄合 (取って王手し、取った駒を使わずに N 手以下で詰む) は
    受けに数えない。有効合は通常の受け。無駄合の判定は打合の地点ごとに一種類 (歩を優先) で行い (取った駒を
    使わないので駒種によらない)、有効合は全駒種を受けとして評価する (取った駒が攻方の持駒に加わる)。
    移動合は一手ごと。KH の手数がそれまでの最大以下の受けは読まない (無駄合を除いた手数はKH の手数を超えない)。"""
    replies = evasions(q)
    if not replies:
        return 0
    pv_reply = pv_rest[0] if pv_rest else None

    def strict_and_pv(d):
        """受け d の後の局面のKH の手数 (攻方の王手の数) と KH の手順。詰みが無ければ (None, None)。"""
        if d == pv_reply and len(pv_rest) >= 2:
            child_pv = list(pv_rest[1:])           # KH の手順をそのまま使う (問い合わせ不要)
            return (len(child_pv) + 1) // 2, child_pv
        child = R.apply_move(q, d, validate=False)
        res = kh.solve(child)
        if res["kind"] == "timeout":
            raise KhTimeout()
        if res["kind"] != "mate":
            return None, None
        return (len(res["pv"]) + 1) // 2, res["pv"]

    best = 0
    nonint = [d for d in replies if not _is_interposition(q, d)]
    if cap is not None and cap < 1 and nonint:
        return 1                              # 受けが一つでもあれば詰手数は 1 以上。上限 0 なら KH に問わずに確定
    for d in nonint:
        if cap is not None and cap <= OWN_SEARCH_CAP:
            L = own_len(kh, R.apply_move(q, d, validate=False), cap)     # 上限 1 以下: KH に問わず自前の有界列挙
        else:
            s, pv = strict_and_pv(d)
            if s is None:
                return None
            if s <= best:
                continue
            L = conv_len(kh, R.apply_move(q, d, validate=False), pv, cap)
        if L is None:
            return None
        best = max(best, L)
        if cap is not None and best > cap:
            return best                       # 上限超え: 呼び出し側は「N より長い」ことだけを使う
    N = best if nonint else None              # 合駒以外の受けの詰手数 (規定 (2) の N)。そういう受けが無ければ比べる相手が無い (None)
    valid_found, muda_reps = bool(nonint), []

    drops, moves = {}, []
    for d in replies:
        if d in nonint:
            continue
        if is_drop(d):
            drops.setdefault(_dest(d), []).append(d)
        else:
            moves.append(d)
    for ds in [ds for ds in drops.values()] + [[d] for d in moves]:
        rep = next((x for x in ds if x[0] == 'P'), ds[0])
        if _is_muda(kh, q, rep, N, deep=False):
            muda_reps.append(rep)
            continue                          # 無駄合: 同じ地点の他の駒種も無駄合 (駒種によらない)。読まない
        # ここまでで無駄合でない。合駒以外の受けが無い局面 (N is None) では、まだ「取った後に取った駒を使わずに詰む」無駄合の
        # 可能性が残る (深い読み)。深い読みは重いので、答えを変えうるときだけ行う (下の changes)
        if cap is not None and cap < 1:
            if N is None and _is_muda(kh, q, rep, N, deep=True):
                muda_reps.append(rep)
                continue
            return 1                          # 有効合が一つでもあれば詰手数は 1 以上
        gmax, nomate = 0, False
        for d in ds:                          # 有効合として全駒種を評価
            if cap is not None and cap <= OWN_SEARCH_CAP:
                L = own_len(kh, R.apply_move(q, d, validate=False), cap)
            else:
                s, pv = strict_and_pv(d)
                if s is None:
                    nomate = True
                    break
                if s <= max(best, gmax):
                    continue                  # 無駄合を除いた手数は KH の手数以下なので最大を超えない
                L = conv_len(kh, R.apply_move(q, d, validate=False), pv, cap)
            if L is None:
                nomate = True
                break
            gmax = max(gmax, L)
            if cap is not None and gmax > cap:
                break
        # 上限つきの問い (「残り cap 手以内に詰むか」) では、この合駒を有効な受けとして読んでも上限に収まるなら、
        # 無駄合として除いても答え (収まる) は同じ。深い読みが要るのは、上限を超える・詰まないときだけ
        changes = nomate or (gmax > cap if cap is not None else gmax > best)
        if N is None and changes and _is_muda(kh, q, rep, N, deep=True):
            muda_reps.append(rep)
            continue
        if nomate:
            return None
        valid_found = True
        best = max(best, gmax)
        if cap is not None and best > cap:
            return best
    if not valid_found and muda_reps:
        # 有効な受けが一つも無く、受けが無駄合だけ: 取って詰み上がり (規定 (1)) なら 0。取った後も受けがあるなら、
        # 無駄合の対を数えずに、取った後の局面から手数を続ける (詰み上がりと数えない)
        for rep in muda_reps:
            c = _muda_continuation(kh, q, rep, cap)
            if c is None:
                return None
            best = max(best, c)
            if cap is not None and best > cap:
                return best
    return best


def _is_muda(kh, q, d, N, deep=True):
    """合駒 d が無駄合か (規定 (2)。N=0 のときは規定 (1))。N が None (合駒以外の受けが無い) のとき、deep=False は
    従来の安い判定 (取って詰み上がり) だけ、deep=True は取った後を攻方の王手 OWN_SEARCH_CAP 回先まで読む。"""
    r = R.apply_move(q, d, validate=False)
    sq = _dest(d)
    for c in moves_to(r, sq):
        nxt = _capture_without_using(r, c, sq)
        if not R.is_in_check(nxt, 'w'):
            continue
        if N is None:
            # 受けが合駒しか無い局面: 規定 (2) の比べる相手 (合駒以外の受けの詰手数 N) が無い。取って王手を掛け、取った駒を
            # 使わずに詰ますことができれば無駄合 (Coralia 2026-09-21。例: ▲９四角への △８三合)。取った後の詰みは自前の有界列挙で
            # 攻方の王手 OWN_SEARCH_CAP 回以内を読む。読みの入れ子は一段まで: この読みの中で出会う同じ形の局面は、従来の
            # 「取って詰み上がり」(上限 0) で判定する。制限が無いと、駒の多い実戦の局面で計算が終わらない
            # (2026-09-21 実測: 一局が 1 秒 → 23 分でも終わらず)
            global _MUDA_NEST
            lim = OWN_SEARCH_CAP if (deep and _MUDA_NEST == 0) else 0
            _MUDA_NEST += 1
            try:
                L = conv_after_check(kh, nxt, (), lim)
            finally:
                _MUDA_NEST -= 1
            if L is not None and L <= lim:
                return True
            continue
        L = conv_after_check(kh, nxt, (), N)  # N を超えた時点で打ち切る
        if L is not None and L <= N:
            return True
    return False


_MUDA_NEST = 0               # 無駄合の判定の読みの入れ子の深さ (0 = 外側)


def _muda_continuation(kh, q, d, cap):
    """無駄合 d の対 (合駒と、それを取る王手) を数えずに、取った後の局面から続く手数 (攻方の王手の数)。
    取る手が複数あれば攻方は最も短いものを選ぶ。取って詰み上がりなら 0。"""
    r = R.apply_move(q, d, validate=False)
    sq = _dest(d)
    best = None
    for c in moves_to(r, sq):
        nxt = _capture_without_using(r, c, sq)
        if not R.is_in_check(nxt, 'w'):
            continue
        L = conv_after_check(kh, nxt, (), cap)
        if L is not None and (best is None or L < best):
            best = L
    return best


# ---- 読みの重複を消す表 (2026-09-19)。一つの判定の中で同じ局面に同じ問いを何千回も繰り返していた
#      (8f7e の一手の判定で conv_after_check 12,649 回中 12,044 回が同じ局面)。結果は局面と上限だけで決まるので覚える。
_MEMO_CONV = {}
_MEMO_MUDA = {}


def memo_clear():
    _MEMO_CONV.clear()
    _MEMO_MUDA.clear()


def _pos_key(pos):
    return " ".join(R.serialize_sfen(pos).split()[:3])


_conv_after_check_raw = conv_after_check
_own_len_raw = own_len
_is_muda_raw = _is_muda


def conv_after_check(kh, q, pv_rest=(), cap=None):
    if pv_rest:
        return _conv_after_check_raw(kh, q, pv_rest, cap)
    key = (_pos_key(q), cap, _MUDA_NEST > 0)
    if key in _MEMO_CONV:
        return _MEMO_CONV[key]
    r = _conv_after_check_raw(kh, q, (), cap)
    _MEMO_CONV[key] = r
    return r


def own_len(kh, pos, cap):
    key = (_pos_key(pos), "own", cap, _MUDA_NEST > 0)
    if key in _MEMO_CONV:
        return _MEMO_CONV[key]
    r = _own_len_raw(kh, pos, cap)
    _MEMO_CONV[key] = r
    return r


def _is_muda(kh, q, d, N, deep=True):
    key = (_pos_key(q), d, N, _MUDA_NEST > 0, deep)
    if key in _MEMO_MUDA:
        return _MEMO_MUDA[key]
    r = _is_muda_raw(kh, q, d, N, deep)
    _MEMO_MUDA[key] = r
    return r


def judge_mate03(sfen: str) -> dict:
    """局面 sfen (攻方=先手番) を KomoringHeights に解かせ、三手詰の候補かどうかを判定する。
    戻り値: dict(candidate: bool, status: str, first_plies, second_mate, checkmate_line, second_pv_line)
    判定:
      第1解 = checkmate 行の指し手の数。3 でなければ候補外
              (無駄合があると手数が伸びて報告されるので、無駄合を含む三手詰はこの段階では拾えない)。
      第2解 = multipv 2 行の最後の score mate。3 なら初手が二種類あるので候補外。
              -9999 (不詰の証明)、行なし、4 以上は候補。"""
    res = {"candidate": False, "status": "未検査", "first_plies": None, "second_mate": None,
           "checkmate_line": None, "second_pv_line": None}
    if not ENGINE_PATH.exists():
        res["status"] = "未検査(エンジン未検出)"
        return res
    try:
        lines = _ENGINE.go_mate(sfen, ENGINE_LIMIT_VALUE)
    except Exception as e:
        res["status"] = f"検査エラー: {e}"
        return res
    for line in lines:
        if line.startswith("info") and " multipv 2 " in line and " score mate " in line:
            res["second_mate"] = int(re.search(r"score mate (-?\d+)", line).group(1))
            res["second_pv_line"] = line
    cm = lines[-1].split() if lines else []
    res["checkmate_line"] = lines[-1] if lines else None
    result = cm[1] if len(cm) >= 2 else ""
    if result == "nomate":
        res["status"] = "不詰"
        return res
    if result == "timeout":
        res["status"] = "未検査(時間切れ)"
        return res
    res["first_plies"] = len(cm) - 1
    # 無駄合を含む手順は KomoringHeights では 3 手より長く報告されるので、手数は問わない (判定は全列挙で行う)
    # 「3 手で詰む初手が一種類」はスクリプト自身の全列挙で確定する (KH の第2解の手数は使わない)
    pos = R.parse_sfen(sfen)
    if mate_in_1_moves(pos):
        res["status"] = f"一手詰あり (KomoringHeights は{res['first_plies']}手と報告)"
        return res
    firsts = mate_in_3_first_moves(pos)
    res["first_moves"] = firsts
    kh_first = cm[1]
    if len(firsts) == 0:
        res["status"] = f"無駄合を除いて3手で詰む初手なし (KomoringHeights は{res['first_plies']}手 初手 {kh_first})"
        return res
    if len(firsts) >= 2:
        res["status"] = f"{TARGET_PLIES}手で詰む初手が{len(firsts)}種類 {firsts}"
        return res
    if firsts[0] != kh_first:
        res["status"] = f"KomoringHeights と初手が異なる (全列挙 {firsts[0]}、KH {kh_first} で{res['first_plies']}手)"
        return res
    res["candidate"] = True
    if res["second_mate"] is None:
        kh2 = "KH第2解の行なし"
    elif res["second_mate"] < 0:
        kh2 = "KH第2解は不詰"
    else:
        kh2 = f"KH第2解は{res['second_mate']}手"
    res["status"] = f"候補 ({TARGET_PLIES}手詰 初手 {firsts[0]} 唯一・KH第1解{res['first_plies']}手・{kh2})"
    return res


# ---------------------------------------------------------------- 実行環境と資源の割り当て
# ---------------------------------------------------------------- 長手数余詰の見なし検査 (仕様 第7章)
# generate_floodgate_mate01.py 版 2026-09-10.3 の engine_check / describe_line / per_move_check と同一。
# 完成図 (作問後の作品) に対して KomoringHeights を MultiPV=2 で掛け、第2解が詰みなら作品を廃棄する。
ENGINE_ACCEPT_PREFIX = "成立(完全"
ENGINE_ACCEPT_EXACT = "エンジン時間切れ→一手ずつ検査→余詰なし"


def engine_accepts(cert: dict) -> bool:
    """検査証明書の status が作品として成立を意味するか (mate01 の受入条件と同じ)。"""
    return cert["status"].startswith(ENGINE_ACCEPT_PREFIX) or cert["status"] == ENGINE_ACCEPT_EXACT


def engine_check(sfen, sol):
    """KomoringHeights に MultiPV=2 で go mate を実行させ、第2解の有無で余詰を判定する。
    戻り値 dict(検査証明書)。status:
      成立(完全)                       第2解が不詰の証明 (score mate -9999)
      成立(完全: 第2解の行なし)        multipv 2 の行が出なかった (王手の候補が一手だけの場合など)
      余詰検出→廃棄                    第2解が詰み (score mate 正)
      エンジンが不詰と判定             checkmate nomate (作問側の詰み判定と矛盾。図を返さない)
      エンジン時間切れ→一手ずつ検査→余詰検出        checkmate timeout 後の一手ずつ検査で詰みが証明された (廃棄・確定名)
      エンジン時間切れ→一手ずつ検査→余詰なし        同、全候補が不詰の証明 (成立)
      エンジン時間切れ→一手ずつ検査→不明あり→断念  同、不明の候補が残った (断念)
      エンジン未検出→断念 / 検査エラー→断念: …
    作品にするのは「成立(完全)」「成立(完全: 第2解の行なし)」「エンジン時間切れ→一手ずつ検査→余詰なし」
    (Coralia 2026-09-07: 予算の中で論理的に成立が確定したものは成立、閾値で止まったものは断念)。
    第1解の手数は照合しない (無駄合を除いた一手詰を KomoringHeights は合駒込みの手数で報告する)。"""
    cert = {"engine": str(ENGINE_PATH), "multipv": ENGINE_MULTIPV,
            "limit": f"go mate={ENGINE_LIMIT_VALUE}",
            "status": "未検査", "nodes": None, "time_ms": None,
            "first_pv_line": None, "second_mate": None, "second_pv_line": None,
            "checkmate_line": None, "position_cmd": f"position sfen {sfen}"}
    if not ENGINE_PATH.exists():
        cert["status"] = "エンジン未検出→断念"                     # 検査できない図は作品にしない
        return cert
    try:
        t0 = time.monotonic()
        lines = _ENGINE.go_mate(sfen, ENGINE_LIMIT_VALUE)
        for line in lines:
            if line.startswith("info"):
                mn = re.search(r"\bnodes (\d+)", line)
                mt = re.search(r"\btime (\d+)", line)
                if mn: cert["nodes"] = int(mn.group(1))
                if mt: cert["time_ms"] = int(mt.group(1))
                if " multipv 1 " in line and " score mate " in line:
                    cert["first_pv_line"] = line
                if " multipv 2 " in line and " score mate " in line:
                    cert["second_mate"] = int(re.search(r"score mate (-?\d+)", line).group(1))
                    cert["second_pv_line"] = line
        cert["checkmate_line"] = lines[-1] if lines else None
        cm = (cert["checkmate_line"] or "").split()
        result = cm[1] if len(cm) >= 2 else ""
        if result == "nomate":
            cert["status"] = "エンジンが不詰と判定"
        elif result == "timeout":
            cert["status"] = "未検査(時間切れ)"
            per_move_check(sfen, sol, cert)
        elif cert["second_mate"] is None:
            cert["status"] = "成立(完全: 第2解の行なし)"
        elif cert["second_mate"] > 0:
            cert["status"] = "余詰検出→廃棄"
            pv = cert["second_pv_line"].split(" pv ", 1)[1].split() if " pv " in cert["second_pv_line"] else []
            if pv:
                cert["dual"] = describe_line(sfen, pv)
        else:
            cert["status"] = "成立(完全)"
        phase_note(f"engine {time.monotonic()-t0:4.1f}s {cert['status']}")
    except Exception as e:
        cert["status"] = f"検査エラー→断念: {e}"
    return cert

def describe_line(sfen, line):
    """詰み手順 (USI の手の列、初手から) を初形から進め、既出の局面に戻る手があれば repeat を付ける。
    戻り値 dict(move, length, line[, repeat = {at, returns_to}])。"""
    d = {"move": line[0], "length": len(line), "line": " ".join(line)}
    try:
        p = R.parse_sfen(sfen)
        seen = [R.position_repetition_key(p)]
        for i, mv in enumerate(line, 1):
            p = R.apply_move(p, mv, validate=False)
            k = R.position_repetition_key(p)
            if k in seen:
                j = seen.index(k)
                d["repeat"] = {"at": i, "returns_to": "initial" if j == 0 else f"ply {j}"}
                break
            seen.append(k)
    except Exception as e:
        d["line_error"] = f"{type(e).__name__}: {e}"
    return d


def per_move_check(sfen, sol, cert):
    """checkmate timeout のときの検査 (Coralia 決定 2026-09-07)。作意 sol 以外の王手を列挙し、
    一手ずつ「その手の後の局面」を KomoringHeights に解かせる。cert を書き換える。
    一つでも詰みが証明されれば「エンジン時間切れ→一手ずつ検査→余詰検出」(確定名)。"""
    p = R.parse_sfen(sfen)
    cands = [m for m in R.legal_moves(p)
             if m != sol and R.is_in_check(R.apply_move(p, m, validate=False), "w" if p.turn == "b" else "b")]
    pm = {"candidates": len(cands), "mate": [], "nomate": 0, "unknown": [], "error": []}
    cert["engine_first"] = "timeout"
    cert["per_move"] = pm
    for i, m in enumerate(cands, 1):
        phase_note(f"一手ずつ検査 {i}/{len(cands)} {m}")
        try:
            lines = _ENGINE.go_mate(sfen, ENGINE_LIMIT_VALUE, moves=[m])
        except Exception as e:
            pm["error"].append(f"{m}: {e}")
            continue
        cm = (lines[-1] if lines else "").split()
        tok = cm[1] if len(cm) >= 2 else ""
        if tok == "nomate":
            pm["nomate"] += 1
        elif tok == "timeout":
            pm["unknown"].append(m)
        elif cm and cm[0] == "checkmate":          # 詰みの証明 (pv は玉方の手から。空なら m 自体が詰み)
            pm["mate"].append(m)
            if "dual" not in cert:
                cert["dual"] = describe_line(sfen, [m] + cm[1:])
        else:
            pm["error"].append(f"{m}: 応答なし")
    # 規則 (Coralia 2026-09-07): 一手ずつ検査で全候補が不詰と証明されれば、予算の中で成立が確定したので作品。
    # 不明が残れば断念。余詰が証明されれば廃棄 (確定名で記録)。
    if pm["mate"]:
        cert["status"] = "エンジン時間切れ→一手ずつ検査→余詰検出"          # 確定名
    elif pm["unknown"] or pm["error"]:
        cert["status"] = "エンジン時間切れ→一手ずつ検査→不明あり→断念"
    else:
        cert["status"] = "エンジン時間切れ→一手ずつ検査→余詰なし"          # 成立


def mate_in_one_moves(p):
    """局面 p (攻方の手番) で、指した後に玉方の合法手が無い (真の一手詰) 手。合駒の効く遠隔王手は含まない。
    無駄合の判定は使わない (最終手の余詰判定は詰将棋の規則そのもので確定できる)。"""
    out = []
    for mv in checking_moves(p):
        q = R.apply_move(p, mv, validate=False)
        if not R.legal_moves(q):
            out.append(mv)
    return out


def promo_twin(a: str, b: str) -> bool:
    """a と b が同じ駒の同じ着点への成・不成の違いだけか (成不成非限定)。打つ手は対象外。"""
    return (not is_drop(a)) and (not is_drop(b)) and a != b and a.rstrip("+") == b.rstrip("+")


def drop_promo_twins(ms):
    """詰ます手のうち、同じ駒の同じ着点への成・不成の両方があれば成の側だけを残す
    (成でも不成でも詰むなら成を作意とする決まり (詰将棋の作法)。Coralia 指示 2026-09-16)。不成でしか詰まない手はそのまま残る。"""
    return [m for m in ms if m.endswith("+") or (m + "+") not in ms]


def final_move_check(sfen, sol):
    """本手順の応手の後の局面 (攻方の手番) について、最終手 (一手で詰ます手) が一種類だけかを KomoringHeights で判定する
    (Coralia 2026-09-15、浦野真彦『3手詰ハンドブック』の規則: 攻方は最短で詰める。一手で詰むのにわざと長い手順を選ぶ
    手は無効なので、作意より長い手数の別の詰みは余詰ではない。最終手が複数ある図だけを不成立とする)。
    MultiPV=2 で go mate させ、第2解が mate 1 なら最終手余詰、mate 2 以上 (合駒込みの遠隔王手など) は長手数の別手段で許容。
    時間切れなら内蔵ルールの全列挙 (mate_in_one_moves) で最終手の数を確定する。status:
      成立(最終手唯一)                     第2解が不詰の証明、または mate 2 以上
      成立(最終手唯一: 第2解の行なし)      multipv 2 の行が出なかった
      最終手余詰→不成立                    第2解が mate 1
      エンジン時間切れ→全列挙→最終手唯一   timeout 後、一手詰の手が一つ
      エンジン時間切れ→全列挙→最終手余詰→不成立
      エンジンが不詰と判定 / エンジン未検出→断念 / 検査エラー→断念: …"""
    cert = {"engine": str(ENGINE_PATH), "multipv": ENGINE_MULTIPV, "limit": f"go mate={ENGINE_LIMIT_VALUE}",
            "status": "未検査", "nodes": None, "time_ms": None, "second_mate": None, "second_pv_line": None,
            "checkmate_line": None, "position_cmd": f"position sfen {sfen}"}
    if not ENGINE_PATH.exists():
        cert["status"] = "エンジン未検出→断念"
        return cert
    try:
        t0 = time.monotonic()
        lines = _ENGINE.go_mate(sfen, ENGINE_LIMIT_VALUE)
        for line in lines:
            if line.startswith("info"):
                mn = re.search(r"\bnodes (\d+)", line)
                mt = re.search(r"\btime (\d+)", line)
                if mn: cert["nodes"] = int(mn.group(1))
                if mt: cert["time_ms"] = int(mt.group(1))
                if " multipv 2 " in line and " score mate " in line:
                    cert["second_mate"] = int(re.search(r"score mate (-?\d+)", line).group(1))
                    cert["second_pv_line"] = line
        cert["checkmate_line"] = lines[-1] if lines else None
        cm = (cert["checkmate_line"] or "").split()
        result = cm[1] if len(cm) >= 2 else ""
        # 判定は KomoringHeights の第2解の手数ではなく、一手詰の初手の全列挙で行う (2026-09-19)。
        # MultiPV 2 の第2解は「次に見つかった詰む手」であって他の手の最短ではないので、「第2解が 2 手以上なら
        # 最終手は唯一」とは言えない (別の一手詰を見逃す)。mate_in_1_moves は無駄合判定込みの一手詰 (統一ロジック)。
        ones = drop_promo_twins(mate_in_1_moves(R.parse_sfen(sfen)))     # 成・不成の両方は成の一つに数える
        cert["mate_in_one"] = ones
        if result == "nomate" and ones:
            cert["status"] = "エンジンが不詰と判定 (全列挙と矛盾、要調査)"
        elif result == "nomate":
            cert["status"] = "エンジンが不詰と判定"
        elif len(ones) == 1:
            cert["status"] = "成立(最終手唯一: 全列挙)"
        else:
            cert["status"] = "最終手余詰→不成立"
            cert["dual"] = {"move": ",".join(m for m in ones if m != sol), "length": 1,
                            "line": " ".join(m for m in ones if m != sol)}
        phase_note(f"engine {time.monotonic()-t0:4.1f}s {cert['status']}")
    except Exception as e:
        cert["status"] = f"検査エラー→断念: {e}"
    return cert


def final_accepts(cert: dict) -> bool:
    """最終手の検査証明書が成立を意味するか。"""
    st = cert.get("status", "")
    return st.startswith("成立(最終手唯一") or st == "エンジン時間切れ→全列挙→最終手唯一"


def reply_dual_checks(wsfen: str, sol: str) -> list:
    """三手詰の完成図について、2 手目の各応手の後の局面 (攻方の手番) を KomoringHeights に MultiPV=2 で解かせ、
    3 手目に作意以外の詰ます手 (手数を問わない) が無いかを応手ごとに検査する (Coralia 指示 2026-09-14。
    KomoringHeights の MultiPV は手番側の初手についてのみ働くので、初形への検査では 3 手目の余詰は見えない)。
    対象は本手順の応手 (詰ます手が全て駒余りなしの応手) だけ。無駄合を除く玉方の全ての合法手 (合駒は全駒種) を
    列挙し、そのうち本手順のものを検査する。変化 (駒余りの詰ます手が残る応手) は検査しない。
    戻り値: [(応手, 検査証明書), …]。証明書の status は engine_check と同じ。"""
    wp = R.parse_sfen(wsfen)
    raw = mate3_lines(wp, sol) or []
    q = R.apply_move(wp, sol, validate=False)
    valid_sq = {d[2:4] for d, _ in raw if is_drop(d)}
    replies = [d for d in R.legal_moves(q)
               if (not is_drop(d) and any(d == d0 for d0, _ in raw)) or (is_drop(d) and d[2:4] in valid_sq)]
    mates = {d: ms for d, ms in raw}
    # 検査するのは本手順の応手 (玉方が最善を尽くした応手 = 詰ます手が全て駒余りなし) だけ (Coralia 2026-09-14)。
    # 玉方が最善を尽くしていない応手 (変化: 駒余りの詰ます手が残る) は、とがめる手が一つあればよく、他にあっても構わない
    mains = []
    for d in replies:
        r2 = R.apply_move(q, d, validate=False)
        ms = mates.get(d) or [m for m in R.legal_moves(r2)
                              if gives_check(r2, m) and conv_mate(R.apply_move(r2, m, validate=False))]
        if ms and all(is_clean_mate(r2, m) for m in ms):
            mains.append((d, r2, ms))
    out = []
    for i, (d, r2, ms) in enumerate(mains, 1):
        phase_note(f"本手順の応手検査 {i}/{len(mains)} {d}")
        cert = final_move_check(R.serialize_sfen(r2), drop_promo_twins(ms)[0])   # 作意は成の側
        out.append((d, cert))
    return out


def reply_summary(d: str, cert: dict) -> dict:
    s = {"reply": d, "status": cert["status"], "second_mate": cert.get("second_mate"),
         "nodes": cert.get("nodes"), "time_ms": cert.get("time_ms")}
    if cert.get("dual"):
        s["dual"] = cert["dual"].get("line", "")
    if cert.get("per_move"):
        pm = cert["per_move"]
        s["per_move"] = f"候補 {pm['candidates']} 不詰 {pm['nomate']} 不明 {len(pm['unknown'])} エラー {len(pm['error'])}"
    return s

# ==================================================================== generate_floodgate_mate03.py 版 2026-10-26.1 1553〜2343 行目 (逐語)
def probe_resources(out_dir: Path) -> dict:
    """CPU の論理コア数、メモリの合計・空き [MB]、出力先ドライブの空き容量 [MB] を取得する。
    psutil があればそれを使い、無ければ標準ライブラリ (Windows は ctypes) で代替。取れない項目は None。"""
    import shutil
    info = {"cpu_logical": os.cpu_count(), "cpu_physical": None, "cpu_percent": None,
            "mem_total_mb": None, "mem_avail_mb": None, "disk_free_mb": None, "source": "標準ライブラリ"}
    try:
        import psutil
        info["cpu_physical"] = psutil.cpu_count(logical=False)
        info["cpu_percent"] = psutil.cpu_percent(interval=0.5)
        vm = psutil.virtual_memory()
        info["mem_total_mb"] = vm.total // (1024 * 1024)
        info["mem_avail_mb"] = vm.available // (1024 * 1024)
        info["source"] = "psutil"
    except ImportError:
        if sys.platform == "win32":
            try:
                import ctypes
                class _MS(ctypes.Structure):
                    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
                ms = _MS(); ms.dwLength = ctypes.sizeof(_MS)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                    info["mem_total_mb"] = ms.ullTotalPhys // (1024 * 1024)
                    info["mem_avail_mb"] = ms.ullAvailPhys // (1024 * 1024)
            except Exception:
                pass
    try:
        probe = out_dir if out_dir.exists() else Path.cwd()
        info["disk_free_mb"] = shutil.disk_usage(probe).free // (1024 * 1024)
    except OSError:
        pass
    return info


def choose_resources(info: dict) -> dict:
    """他の作業に大きな影響を与えない範囲で、エンジンに割り当てる資源を決める。
    Threads: 論理コア数 - 2 (最低 1。claude_teai_ladder_match.py と同じ規則)。
    USI_Hash: 空きメモリの 1/8 を 64〜1024 MB に収める (空きが取れなければ 64 MB)。"""
    logical = info.get("cpu_logical") or 1
    threads = max(1, logical - 2)
    avail = info.get("mem_avail_mb")
    if avail is None:
        hash_mb = ENGINE_HASH_MB
    else:
        hash_mb = max(ENGINE_HASH_MB, min(ENGINE_HASH_MAX_MB, avail // 8))
    return {"threads": threads, "hash_mb": hash_mb}


def format_resources(info: dict, chosen: dict) -> list:
    def mb(x):
        return "不明" if x is None else f"{x / 1024:.1f} GB"
    cpu = f"論理 {info['cpu_logical']}"
    if info.get("cpu_physical"):
        cpu += f" / 物理 {info['cpu_physical']}"
    if info.get("cpu_percent") is not None:
        cpu += f" (使用率 {info['cpu_percent']:.0f}%)"
    return [f"環境: CPU {cpu}, メモリ 合計 {mb(info.get('mem_total_mb'))} 空き {mb(info.get('mem_avail_mb'))}, "
            f"出力先の空き容量 {mb(info.get('disk_free_mb'))} [{info['source']}]",
            f"割当: Threads {chosen['threads']} (エンジンが宣言していれば送る), USI_Hash {chosen['hash_mb']} MB"]


def gives_check(pos, m):
    q = R.apply_move(pos, m, validate=False)
    return R.is_in_check(q, q.turn)


# ---- 無駄合の判定 (詰将棋アルゴリズム仕様 v0.1.29 §1.3〜1.4 の手順に従う。定理 A〜F、計画、記録の再利用)
MUDAAI_MAX_DEPTH = 12


class MudaaiDepth(Exception):
    """無駄合判定の再帰が深すぎる。「詰みでない」と返すと唯一性の検査を誤らせるので例外にする。"""


def _checkers(q):
    """玉方の玉に利いている攻方の駒の位置 [(r, c), …]。"""
    kr, kc = king_pos(q)
    out = []
    for r in range(9):
        for c in range(9):
            x = q.board[r][c]
            if x and R.owner_of(x) == 'b' and x != 'K' and _attacks(q.board, r, c, kr, kc):
                out.append((r, c))
    return out


def _between(a, b):
    """a と b が縦・横・斜めに並ぶとき、その間のマスを a に近い順に返す。並ばなければ []。"""
    dr, dc = b[0] - a[0], b[1] - a[1]
    if not (dr == 0 or dc == 0 or abs(dr) == abs(dc)):
        return []
    n = max(abs(dr), abs(dc))
    sr, sc = (dr > 0) - (dr < 0), (dc > 0) - (dc < 0)
    return [(a[0] + sr * i, a[1] + sc * i) for i in range(1, n)]


def _interposition_squares(q):
    """単独の遠隔王手なら合駒の地点を玉に近い順に返す。それ以外 (両王手・接触王手・桂) は []。"""
    cs = _checkers(q)
    if len(cs) != 1:
        return None, []
    return cs[0], _between(king_pos(q), cs[0])


def _droppable(q, kind, sq):
    """玉方が駒種 kind を sq に合法に打てるか (行き所・二歩・打ち歩詰め)。"""
    try:
        R.validate_move(q, f"{kind}*{R.rc_to_usi_square(*sq)}")
        return True
    except R.IllegalMoveError:
        return False


def _plan(q, squares):
    """定理 D: 地点ごとに判定する駒種を定める。駒種ごとに全地点のうち打てる地点の集合を求め、
    集合が小さい駒種から消費する。歩と桂の集合が包含関係を持たないときはその地点で二種類。"""
    hand = dict(q.hands['w'])
    sets = {k: frozenset(sq for sq in squares if _droppable(q, k, sq)) for k in "RBGSNLP" if hand.get(k, 0) > 0}
    plan = {}
    for sq in squares:
        cands = [k for k in sets if hand.get(k, 0) > 0 and sq in sets[k]]
        if not cands:
            plan[sq] = []
            continue
        cands.sort(key=lambda k: (len(sets[k]), "PLNSGBR".index(k)))
        chosen = [cands[0]]
        if 'P' in cands and 'N' in cands and not (sets['P'] <= sets['N'] or sets['N'] <= sets['P']):
            chosen = [k for k in ('P', 'N') if k in cands]
        plan[sq] = chosen
        hand[chosen[0]] -= 1
    return plan


def _capture_moves(r, sq, checker):
    """sq の合駒を取って王手を掛ける攻方の手。王手駒自身の取りを先に、飛・角は成のみ (定理 E)。
    戻り値: [(手, 王手駒による取りか), …]。"""
    dst = R.rc_to_usi_square(*sq)
    out = []
    seen = set()
    for m in R.legal_moves(r):
        if is_drop(m) or m[2:4] != dst:
            continue
        src = R.usi_square_to_rc(m[:2])
        piece = r.board[src[0]][src[1]]
        if R.base_type(piece) in ('R', 'B') and not piece.startswith('+') and not m.endswith('+'):
            promo = m + '+'
            if promo in R.legal_moves(r):        # 成れるなら成だけ (定理 E)
                continue
        x = R.apply_move(r, m, validate=False)
        if not R.is_in_check(x, 'w'):
            continue
        by_checker = (src == checker)
        out.append((m, by_checker))
    out.sort(key=lambda t: not t[1])
    return out


def _all_interpositions_useless(q, checker, squares, judge, memo, depth):
    """[検算用。2026-09-17 以降は判定に使わない (tsume_solver_recursion_spec §6)]
    遠隔王手の局面 q (玉方の手番) について、合駒の地点 squares (玉に近い順) への合駒が全て無駄合か。
    judge(局面, memo, depth) は「合駒を取った後の局面が目的の構造 (詰0 または三手詰の構造) か」を返す。
    memo は地点ごとの判定結果 (定理 B: 王手駒自身が取る連鎖でだけ再利用する)。"""
    if depth > MUDAAI_MAX_DEPTH:
        raise MudaaiDepth(f"無駄合判定の再帰の深さ {depth} > {MUDAAI_MAX_DEPTH}")
    plan = _plan(q, squares)
    kr, kc = king_pos(q)
    legal = None
    for X in squares:
        if X in memo:
            if not memo[X]:
                return False
        else:
            # 定理 C: 玉以外の守備駒が X に効き、X を取れるのが王手駒だけなら有効合
            defended = any(q.board[r][c] and R.owner_of(q.board[r][c]) == 'w' and q.board[r][c] != 'k'
                           and _attacks(q.board, r, c, X[0], X[1]) for r in range(9) for c in range(9))
            if defended and plan[X]:
                r0 = R.apply_move(q, f"{plan[X][0]}*{R.rc_to_usi_square(*X)}", validate=False)
                if all(by for _, by in _capture_moves(r0, X, checker)):
                    memo[X] = False
                    return False
            # (b) 打合
            for kind in plan[X]:
                r = R.apply_move(q, f"{kind}*{R.rc_to_usi_square(*X)}", validate=False)
                if not _interposition_useless(r, X, kind, checker, judge, memo, depth):
                    memo[X] = False
                    return False
            memo[X] = True                     # 地点の記録は打合についてのもの
        # (c) 移動合。記録の再利用はしない (動いた駒の元の升が空くので局面が一手ごとに異なる)。
        #     2026-09-17 まで、記録のある地点ではここに届かず、また呼び出し元が移動合のある局面を先に
        #     「詰みでない」としていたため、この枝は実際には使われていなかった。
        if legal is None:
            legal = R.legal_moves(q)
        dst = R.rc_to_usi_square(*X)
        for d in legal:
            if is_drop(d) or d[2:4] != dst:
                continue
            r = R.apply_move(q, d, validate=False)
            if not _interposition_useless(r, X, None, checker, judge, {}, depth):
                return False
    return True


def _interposition_useless(r, X, kind, checker, judge, memo, depth):
    """[検算用。2026-09-17 以降は判定に使わない]
    地点 X の合駒 (駒種 kind、移動合なら None) が無駄合か: 取って王手を掛ける手のどれかで judge が真。
    柿木 K1.5 規定 (2)「取った駒を使わずに」: 打合を取ったときは取った駒を攻方の持駒から外す。玉方の持駒には戻さない
    (2026-09-17 まで戻していたが、規定に無い追加だった。tsume_maker.py と同じ扱いに揃えた)。
    移動合を取ったときは apply_move で攻方の持駒に入った駒をそのまま外す。"""
    for m, by_checker in _capture_moves(r, X, checker):
        x = R.apply_move(r, m, validate=False)
        captured = r.board[X[0]][X[1]]
        x.hands['b'][R.base_type(captured)] -= 1
        if judge(x, memo if by_checker else {}, depth + 1):
            return True
    return False


def _judge_mate0(x, memo, depth):
    """x (玉方の手番) が無駄合を除いた詰0 か。tsume_maker.py と同一の再帰 (上限 0: KomoringHeights を呼ばずに確定する)。"""
    if not R.is_in_check(x, 'w'):
        return False
    try:
        return conv_after_check(KH, x, (), 0) == 0
    except (KhBudget, KhTimeout) as e:
        raise MudaaiDepth(f"無駄合判定 (KomoringHeights): {e or type(e).__name__}")


def conv_mate(q, depth=0):
    """王手後の局面 q (玉方の手番) が無駄合を除いた詰みか (§1.3〜1.4)。"""
    return _judge_mate0(q, {}, depth)


def mate_in_1_moves(pos):
    """無駄合を除いた一手詰になる手の全て。"""
    return [m for m in checking_moves(pos) if conv_mate(R.apply_move(pos, m, validate=False))]


def _judge_mate3(x, memo, depth):
    """2 手目の合駒を取った後の局面 x が、(a) 無駄合を除いた詰0 (合駒を取って詰み = mate01 と同じ規定) か、
    (b) 再び三手詰の構造か。どちらでもその合駒は無駄合。"""
    return _judge_mate0(x, {}, depth) or _mate3_struct(x, memo, depth) is not None


def _mate3_struct(q, memo, depth):
    """初手 (王手) の後の局面 q (玉方の手番) が三手詰の構造か: 合駒以外の全ての応手に一手詰があり、
    合駒は全て無駄合か、有効合なら (打合はその地点の全駒種について、移動合は一手ごとに) 一手詰がある。
    無駄合の判定は tsume_maker.py と同一の _is_muda (柿木 K1.5 規定 (2)。N は合駒以外の受けの詰手数 = 1、受けが無ければ 0)。
    戻り値: [(応手, [詰ます手, …]), …] (無駄合は含めない)。構造でなければ None。"""
    if not R.is_in_check(q, 'w'):
        return None
    replies = R.legal_moves(q)
    if not replies:
        return None                        # 一手詰
    try:
        lines = []
        nonint = [d for d in replies if not _is_interposition(q, d)]
        for d in nonint:
            ms = mate_in_1_moves(R.apply_move(q, d, validate=False))
            if not ms:
                return None
            lines.append((d, ms))
        N = 1 if nonint else 0
        drops, moves = {}, []
        for d in replies:
            if d in nonint:
                continue
            if is_drop(d):
                drops.setdefault(d[2:4], []).append(d)
            else:
                moves.append(d)
        for ds in list(drops.values()) + [[d] for d in moves]:
            rep = next((x for x in ds if x[0] == 'P'), ds[0])     # 無駄合の判定は駒種によらない (打合は地点ごとに一種類)
            if _is_muda(KH, q, rep, N):
                continue
            for d in ds:                                          # 有効合: 全駒種 (移動合は一手ごと) に一手詰が要る
                ms = mate_in_1_moves(R.apply_move(q, d, validate=False))
                if not ms:
                    return None
                lines.append((d, ms))
        return lines
    except (KhBudget, KhTimeout) as e:
        raise MudaaiDepth(f"無駄合判定 (KomoringHeights): {e or type(e).__name__}")

def mate3_replies(q, depth=0):
    """初手 (王手) の後の局面 q について、無駄合を除いた応手とその詰ます手を列挙する (無駄合は除く)。
    三手詰の構造でなければ None。"""
    return _mate3_struct(q, {}, depth)


def mate3_lines(pos, first):
    """初手 first に対する有効な応手と詰ます手 (無駄合を除く)。三手詰でなければ None。"""
    q = R.apply_move(pos, first, validate=False)
    if conv_mate(q):
        return None                      # それは一手詰
    return mate3_replies(q)


def mate_in_3_first_moves(pos):
    """無駄合を除いて 3 手で詰む初手の全て (全列挙)。一手詰になる初手は数えない。"""
    out = []
    for m in checking_moves(pos):
        if mate3_lines(pos, m) is not None:
            out.append(m)
    return out


def summary_key(status: str) -> str:
    """最後の内訳で数えるときの鍵。理由の種類ごとに一つになるよう、局ごとに変わる部分 (駒名・手数) を落とす。"""
    if status.startswith(PAWN_CAPTURE_STATUS):
        return PAWN_CAPTURE_STATUS
    if status.startswith("対象外: 詰1で取られる守備駒"):
        return "対象外: 詰1で取られる守備駒を玉方持駒に代えると非合法"
    if status.startswith(FIRST_CAPTURE_STATUS):
        return FIRST_CAPTURE_STATUS
    if status.startswith(THIRD_CAPTURE_STATUS):
        return THIRD_CAPTURE_STATUS
    if status.startswith("1手詰候補"):
        return "1手詰候補"
    if status.startswith("対象外: 総手数"):
        return f"対象外: 総手数が {TARGET_PLIES} 手未満"
    if status.startswith("候補") or status.startswith("3手詰候補"):
        return "3手詰候補"
    if status.startswith("3手で詰む初手が"):
        return "3手で詰む初手が二種類以上"
    if status.startswith("一手詰あり"):
        return "一手詰あり"
    if status.startswith("KomoringHeights と食い違い"):
        return "KomoringHeights と食い違い"
    return status.split(" (")[0]


def mating_capture_repair(moves):
    """判定 6: 詰ます手 (詰1 から詰0 へ指す手) が守備駒を取る手なら、その守備駒を盤上から
    玉方の持駒に代えた詰3 (基準局面) を作り、合法かどうかを返す。
    戻り値: (結果, 説明, 基準局面の SFEN, first_idx, mate_idx)。結果は "none" (取る手でない) / "legal" / "illegal"。
    基準局面は攻方=先手番に正規化。非合法とは、攻方の手番なのに玉方の玉に王手が掛かっている局面
    (直前の玉方の手が王手放置だったことになる)。"none" のときの SFEN は詰3 そのもの。"""
    sfen3, why, fi, mi = position_before_mate(moves)
    if sfen3 is None:
        return "skip", why, None, None, None
    last = moves[mi]
    if is_drop(last):
        return "none", "", sfen3, fi, mi
    p = R.parse_sfen(R.STARTPOS_SFEN)
    hist = [p]
    for m in moves:
        p = R.apply_move(p, m)
        hist.append(p)
    t1 = hist[mi]
    attacker = t1.turn
    defender = 'w' if attacker == 'b' else 'b'
    r, c = R.usi_square_to_rc(last[2:4])
    victim = t1.board[r][c]
    if victim is None:
        return "none", "", sfen3, fi, mi
    q = t1.clone()
    q.board[r][c] = None
    q.hands[defender][R.base_type(victim)] += 1
    sq = last[2:4]
    if attacker == 'w':
        sq = flip_move("P*" + sq)[2:4]
        name = f"{victim.swapcase()}@{sq}"
    else:
        name = f"{victim}@{sq}"
    if R.is_in_check(q, defender):
        return "illegal", f"詰1で取られる守備駒 {name} を玉方持駒に代えると玉方の玉に王手が掛かる", None, fi, mi
    base = hist[fi].clone()
    if base.board[r][c] != victim:
        # 詰3→詰1 の間に動いてきた (取り返した) 駒。詰3 の盤面には手を付けない。3 手目の駒取りは判定 8 が見る
        return "legal", f"詰1で取られる守備駒 {name} は詰3では同じマスに無いので基準局面は詰3のまま", sfen3, fi, mi
    base.board[r][c] = None
    base.hands[defender][R.base_type(victim)] += 1
    if attacker == 'w':
        base = flip(base)
    base.move_number = 1
    return "legal", f"詰1で取られる守備駒 {name} を玉方持駒に代えた基準局面", R.serialize_sfen(base), fi, mi


def captures(pos, m):
    if is_drop(m):
        return False
    r, c = R.usi_square_to_rc(m[2:4])
    return pos.board[r][c] is not None


def mate3_line_check(pos, first):
    """判定 8: 初手 first の後、詰ます手が全て駒余りなしの応手 (本手順) があるか。
    戻り値: (合格, 説明, 駒余りの原因になる守備駒の pos 上のマス)。
    不合格のとき、本手順候補 (駒余りなしの詰ます手がある応手) があれば、そこに残る駒を取る詰ます手の
    取られる駒のマスを返す (応手で動いてきた駒ならその出発点)。候補が無ければ、初手が守備駒を取る手なら
    その着点、そうでなければ最初の応手の駒を取る詰ます手の取られる駒のマス。応手で打たれた駒が取られる
    場合や、駒余りが持駒の残りによるものは盤上から外せないので None。"""
    ana = mate3_analysis(pos, first)
    if ana is None:
        return False, "三手詰の構造でない", None
    if any(t[2] for t in ana):
        return True, "", None
    q = R.apply_move(pos, first)
    def origin_of(d, m):
        t = m[2:4]
        if is_drop(d) and d[2:4] == t:
            return None
        return d[0:2] if d[2:4] == t else t
    cands = [t for t in ana if t[3]] or ana
    d, ms, _, _ = cands[0]
    r2 = R.apply_move(q, d)
    bad = [m for m in ms if not is_clean_mate(r2, m)]
    if (not is_drop(first)) and captures(pos, first) and not any(t[3] for t in ana):
        return False, f"応手 {d} の詰ます手 {ms} に駒余りなしの手がない", first[2:4]
    caps = [m for m in bad if captures(r2, m)]
    if caps:
        return False, f"応手 {d} に駒を取る詰ます手 {caps} が残る (駒余りなし {[m for m in ms if m not in bad]})", origin_of(d, caps[0])
    return False, f"応手 {d} に持駒の残る詰ます手 {bad} が残る", None


MAX_REPAIR = 4
COMPOSE_NOTES = []          # 直近の compose() が残した説明 (最終手余詰の解消など)。status に添える


# ---------------------------------------------------------------- 作問 (判定 10)
TOTALS = {'R': 2, 'B': 2, 'G': 4, 'S': 4, 'N': 4, 'L': 4, 'P': 18}
HAND_ORDER_STR = "RBGSNLP"


def with_full_defender_hand(p):
    """玉方 (後手) の持駒を「残り駒全部」にした局面。駒数が 40 枚を超えるなら None。"""
    q = p.clone()
    onboard = {k: 0 for k in TOTALS}
    for r in range(9):
        for c in range(9):
            x = q.board[r][c]
            if x and R.base_type(x) != 'K':
                onboard[R.base_type(x)] += 1
    q.hands['w'] = {k: 0 for k in TOTALS}
    for k in TOTALS:
        rest = TOTALS[k] - onboard[k] - q.hands['b'].get(k, 0)
        if rest < 0:
            return None
        q.hands['w'][k] = rest
    q.move_number = 1
    return q


def hand_empty_after(p, moves):
    q = p
    for m in moves:
        q = R.apply_move(q, m, validate=False)
    return sum(q.hands['b'].values()) == 0


def solve_mate1(p, strict=True):
    """一手詰作品の検証。成立なら詰ます手、不成立なら None。
    条件: 詰ます手が唯一、駒を取らない、(strict なら) 指した後の攻方の持駒が空。
    strict=False は不要駒を外している途中の検証用 (持駒はまだ減らし切っていない)。"""
    m1 = mate_in_1_moves(p)
    if len(m1) != 1 or captures(p, m1[0]):
        return None
    if strict and not hand_empty_after(p, m1):
        return None
    return m1[0]


def is_clean_mate(r2, m):
    """3 手目 m が駒余りなしか: 駒を取らず、指した後の攻方の持駒が空。"""
    return (not captures(r2, m)) and hand_empty_after(r2, [m])


def mate3_analysis(p, first):
    """初手 first の各応手について (応手, [詰ます手, …], 全て駒余りなしか, 駒余りなしの手があるか) を返す。
    三手詰の構造でなければ None。詰ます手は駒余りなしのものを先に並べる。"""
    raw = mate3_lines(p, first)
    if raw is None:
        return None
    q = R.apply_move(p, first)
    out = []
    for d, mates in raw:
        r2 = R.apply_move(q, d)
        clean = [m for m in mates if is_clean_mate(r2, m)]
        ordered = clean + [m for m in mates if m not in clean]
        out.append((d, ordered, len(clean) == len(mates), bool(clean)))
    return out


def solve_mate3(p, strict=True):
    """三手詰作品の検証 (詰将棋の定義から導かれる条件。Coralia 2026-09-12)。成立なら (初手, [(応手, [3手目, …]), …]) を返し、不成立なら None。
    条件: 一手詰なし、3 手で詰む初手が唯一、初手が歩・とを取らない、全ての応手に詰ます手があり、
    少なくとも一つの応手 (本手順) は詰ます手が全て駒余りなし (持駒が空になり、駒を取らない)。
    他の応手 (変化) は詰みさえすればよい。本手順の応手を先頭に並べる。strict は互換のため残す (同じ判定)。"""
    if mate_in_1_moves(p):
        return None
    f3 = mate_in_3_first_moves(p)
    if len(f3) != 1:
        return None
    first = f3[0]
    if first_move_captures_pawn(R.serialize_sfen(p), f"checkmate {first}"):
        return None
    ana = mate3_analysis(p, first)
    if ana is None:
        return None
    mains = [t for t in ana if t[2]]
    if not mains:
        return None
    others = [t for t in ana if not t[2]]
    return first, [(d, ms) for d, ms, _, _ in mains + others]


DROP_PRIORITY = "PLNSGBR"


def normalize_variations(lines):
    """各応手に 3 手目の詰ます手を全て付ける (切り落とさない)。
    同じマスへの合駒 (打つ応手) は、P→L→N→S→G→B→R の順で打てる最初の駒種の一つだけ記載する (Coralia 指示 2026-09-12)。
    戻り値: [(応手, [3手目, …]), …]"""
    by_sq = {}
    out = []
    lines = [(d, drop_promo_twins(ms)) for d, ms in lines]    # 成・不成の両方が詰むなら成だけを載せる (作意は成)
    for d, ms in lines:
        if is_drop(d):
            by_sq.setdefault(d[2:4], []).append((d, ms))
        else:
            out.append((d, list(ms)))
    for sq, items in by_sq.items():
        items.sort(key=lambda t: DROP_PRIORITY.index(t[0][0]))
        out.append((items[0][0], list(items[0][1])))
    return out


def _dist_units(p):
    """外す候補: ('board', r, c, code) 攻方玉は最初に、次に玉から遠い順。持駒は ('hand', 駒種, i)。"""
    kr, kc = king_pos(p)
    units = []
    for r in range(9):
        for c in range(9):
            x = p.board[r][c]
            if x and x != 'k':
                units.append(('board', r, c, x))
    def key(u):
        if u[3] == 'K':
            return (0, 0)
        return (1, -max(abs(u[1] - kr), abs(u[2] - kc)))
    units.sort(key=key)
    return units          # 持駒は持駒定理で決まるので外す対象にしない


def king_pos(p):
    return next((r, c) for r in range(9) for c in range(9) if p.board[r][c] == 'k')


def _remove_unit(p, u):
    q = p.clone()
    if u[0] == 'board':
        q.board[u[1]][u[2]] = None          # 攻方玉は消える。他の駒は残り駒全部の再計算で玉方の持駒へ
    else:
        q.hands['b'][u[1]] -= 1
    return with_full_defender_hand(q)


def compose(sfen: str, mate_in: int):
    """候補局面から作品を作る。戻り値: (作品 SFEN, 正解, variations) または (None, 理由, None)。
    手順: 玉方の持駒を残り駒全部にして成立を確かめ、攻方玉・玉から遠い駒・持駒の順に一つずつ外して
    成立が保たれるものだけ外す。外せる駒が無くなるまで繰り返す。"""
    p0 = with_full_defender_hand(R.parse_sfen(sfen))
    if p0 is None:
        return None, "駒数が 40 枚を超える", None
    if R.is_in_check(p0, 'w'):
        return None, "玉方の玉に王手が掛かっている", None
    if mate_in == 1:
        # 一手詰: 詰ます手が複数あってもよい。駒を取らない詰ます手を一つずつ正解候補にして、
        # その手の詰みだけを保って不要駒を外し、外し切った図で唯一解になっていれば作品とする。
        targets = [m for m in mate_in_1_moves(p0) if not captures(p0, m)]
        if not targets:
            return None, "玉方の持駒を残り駒全部にすると駒を取らない詰ます手がない", None
        reasons = []
        for target in targets:
            p1 = R.parse_sfen(with_theorem_hand(R.serialize_sfen(p0), None, target))   # 持駒は正解で打つ 1 枚だけ
            def alive(q):
                # 正解が詰むだけでなく唯一のまま (駒を外して別の詰ます手が生まれたらその駒は外せない)
                return solve_mate1(q, strict=False) == target
            cur = _strip_by(p1, alive, target)
            m = solve_mate1(cur, strict=True)
            if m == target:
                return R.serialize_sfen(cur), target, None
            others = [x for x in mate_in_1_moves(cur) if x != target]
            reasons.append(f"{target}: 外し切った図に別の詰ます手 {others}" if others else
                           f"{target}: 持駒が余る {dict((k, v) for k, v in cur.hands['b'].items() if v)}")
        return None, "唯一解に絞れず (" + "; ".join(reasons) + ")", None
    sol0 = solve_mate3(p0, strict=False)
    if sol0 is None:
        return None, "玉方の持駒を残り駒全部にすると成立しない", None
    target = sol0[0]
    # 持駒定理: 本手順 (3 手目の後に持駒が空になる応手) の打つ駒だけを初形の持駒にする
    mains = [(d, good[0]) for d, good in sol0[1] if hand_empty_after(R.apply_move(p0, target), [d, good[0]])]
    if mains:
        p0 = R.parse_sfen(with_theorem_hand(R.serialize_sfen(p0), target, mains[0][1]))
        sol0 = solve_mate3(p0, strict=False)
        if sol0 is None or sol0[0] != target:
            return None, "持駒定理で持駒を決めると成立しない", None
    def alive3(q):
        r = solve_mate3(q, strict=False)
        return r is not None and r[0] == target
    # 大胆に外してから仕上げる: 近傍に利く駒・手順で動く駒だけ残して一回検証
    cut = _bold_cut_mate3(p0, target, sol0[1])
    start = cut if (cut is not None and alive3(cut)) else p0
    cur = _strip_by(start, alive3, target)
    sol = solve_mate3(cur, strict=True)
    if sol is None:
        return None, f"不要駒を外し切っても攻方の持駒が余る (持駒 {dict((k, v) for k, v in cur.hands['b'].items() if v)})", None
    cur, dual_notes = fix_last_move_duals(cur, target)          # 最終手の余詰を玉方の駒で解消
    sol = solve_mate3(cur, strict=True)
    COMPOSE_NOTES[:] = dual_notes
    return R.serialize_sfen(cur), target, normalize_variations(sol[1])


def _attacks(board, r0, c0, r1, c1):
    x = board[r0][c0]
    if (r1 - r0, c1 - c0) in R._STEPS[x]:
        return True
    for sr, sc in R._SLIDES[x]:
        r, c = r0 + sr, c0 + sc
        while 0 <= r < 9 and 0 <= c < 9:
            if (r, c) == (r1, c1):
                return True
            if board[r][c] is not None:
                break
            r += sr; c += sc
    return False


def _bold_cut_mate3(p0, first, lines):
    """構成的な一括除去 (mate01 の minimize_constructive と同じ考え方を三手詰に広げたもの)。
    残す駒: 2 手目の局面と各変化の詰め上がり図で、玉の近傍 9 マスにある駒・近傍に利いている駒 (玉を外して数える)、
    および手順 (初手・応手・3 手目) で動く駒。攻方の持駒は手順で打つ駒種だけ (枚数は必要な最大)。
    他は全て玉方の持駒へ回す。成立するかは呼び出し側が一回検証する。"""
    keep = set()
    def collect(pos):
        kr, kc = king_pos(pos)
        box = [(kr + dr, kc + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)
               if 0 <= kr + dr < 9 and 0 <= kc + dc < 9]
        nk = pos.clone(); nk.board[kr][kc] = None
        for r in range(9):
            for c in range(9):
                x = nk.board[r][c]
                if x and ((r, c) in box or any(_attacks(nk.board, r, c, rr, cc) for rr, cc in box)):
                    keep.add((r, c))
    q = R.apply_move(p0, first)
    collect(q)
    need = {}
    if is_drop(first):
        need[first[0]] = 1
    for d, good in lines:
        m = good[0]
        collect(R.apply_move(R.apply_move(q, d), m))
        if is_drop(m):
            need[m[0]] = max(need.get(m[0], 0), 2 if (is_drop(first) and first[0] == m[0]) else 1)
    for m in [first] + [x for d, good in lines for x in (d, good[0])]:
        if not is_drop(m):
            keep.add(R.usi_square_to_rc(m[:2]))
    cut = p0.clone()
    for r in range(9):
        for c in range(9):
            x = cut.board[r][c]
            if x and x != 'k' and (r, c) not in keep:
                cut.board[r][c] = None
    cut = with_full_defender_hand(cut)
    if cut is None or R.is_in_check(cut, 'w'):
        return None
    return cut


def _dist_to_king(pos, m):
    kr, kc = king_pos(pos)
    r, c = R.usi_square_to_rc(m[2:4])
    return max(abs(r - kr), abs(c - kc))


def _same_ray_groups(r2, mates):
    """同じ駒種が同じ方向 (玉から見た向き) から距離を変えて王手する詰ます手の組。
    戻り値: [[近い順に並べた手, …], …] (2 手以上の組だけ)。"""
    kr, kc = king_pos(r2)
    groups = {}
    for m in mates:
        sq = R.usi_square_to_rc(m[2:4])
        if is_drop(m):
            piece = m[0]
        else:
            src = R.usi_square_to_rc(m[:2])
            piece = r2.board[src[0]][src[1]] + ('+' if m.endswith('+') else '')
        dr, dc = sq[0] - kr, sq[1] - kc
        if not (dr == 0 or dc == 0 or abs(dr) == abs(dc)):
            continue
        direction = ((dr > 0) - (dr < 0), (dc > 0) - (dc < 0))
        groups.setdefault((piece, direction), []).append((max(abs(dr), abs(dc)), m))
    return [[m for _, m in sorted(g)] for g in groups.values() if len(g) >= 2]


def fix_last_move_duals(p, first):
    """同じ駒種が同じ方向から距離を変えて王手する詰ます手が複数ある応手 (例: 角の遠打ち B*8a/B*7b/B*6c) について、
    一番近い手を正解として残し、遠い手の着点とその線上のマス (着点と玉の間) に、玉に近いマスから順に
    玉方の駒を P→L→N→S→G→B→R の順で一枚足して、成立を保ったまま遠い手を消す (Coralia 指示 2026-09-12)。
    駒種や方向が違う最終手の余詰は慣行どおり許容し、手を付けない。
    戻り値: (局面, [説明, …])。解消できない組はそのまま残す。"""
    notes = []
    cur = p
    done = set()
    for _round in range(8):
        sol = solve_mate3(cur, strict=True)
        if sol is None:
            break
        q = R.apply_move(cur, first)
        target = None
        for d, ms in sol[1]:
            r2 = R.apply_move(q, d)
            for grp in _same_ray_groups(r2, ms):
                if (d, tuple(grp)) not in done:
                    target = (d, ms, grp, r2)
                    break
            if target:
                break
        if target is None:
            break
        d, ms, grp, r2 = target
        done.add((d, tuple(grp)))
        keep = grp[0]
        extras = grp[1:]
        kr, kc = king_pos(r2)
        squares = []
        for m in extras:
            sq = R.usi_square_to_rc(m[2:4])
            for s in [sq] + _between((kr, kc), sq):
                if s not in squares and cur.board[s[0]][s[1]] is None and s != (kr, kc):
                    squares.append(s)
        squares.sort(key=lambda s: max(abs(s[0] - kr), abs(s[1] - kc)))     # 玉に近いマスから (人の作問と同じく安い駒・近い位置を優先)
        fixed = False
        for s in squares:
            for kind in "PLNSGBR":
                if cur.hands['w'].get(kind, 0) <= 0:
                    continue
                if R._drop_forbidden_square('w', kind, s[0]) or (kind == 'P' and R._nifu(cur.board, 'w', s[1])):
                    continue
                cand = cur.clone()
                cand.board[s[0]][s[1]] = kind.lower()
                cand.hands['w'][kind] -= 1
                if R.is_in_check(cand, 'w'):
                    continue
                sol2 = solve_mate3(cand, strict=True)
                if sol2 is None or sol2[0] != first:
                    continue
                ms2 = dict(sol2[1]).get(d)
                if ms2 is None or keep not in ms2 or any(m in ms2 for m in extras):
                    continue
                cur = cand
                notes.append(f"応手 {d} の同方向の王手 {grp} を一番近い {keep} だけにするため玉方の {kind} を {R.rc_to_usi_square(*s)} に置く")
                fixed = True
                break
            if fixed:
                break
        if not fixed:
            notes.append(f"応手 {d} の同方向の王手 {grp} は玉方の駒を一枚足しても一つに絞れない")
    return cur, notes


def _strip_by(p0, alive, target):
    """alive(局面) が真のまま保てる駒を、攻方玉・玉から遠い駒・持駒の順に一つずつ外す。
    外せる駒が無くなるまで繰り返す。正解手で打つ駒種の持駒は 1 枚だけ保護する。"""
    cur = p0
    while True:
        changed = False
        protected = False
        for u in _dist_units(cur):
            if u[0] == 'hand' and target.startswith(u[1] + '*') and not protected:
                protected = True
                continue
            q = _remove_unit(cur, u)
            if q is None or R.is_in_check(q, 'w'):
                continue
            if alive(q):
                cur = q
                changed = True
                phase_note(f"作問 {sum(1 for r in range(9) for c in range(9) if cur.board[r][c])}枚")
        if not changed:
            break
    return cur


def _toml_str(v: str) -> str:
    return '"' + v.replace('\\', '\\\\').replace('"', '\\"') + '"'


# ==================================================================== generate_floodgate_mate03.py 版 2026-10-26.1 3459〜3668 行目 (逐語)
def resolve_candidate(sfen: str, depth: int = 0, notes=None):
    """判定 7〜9: 局面 sfen (攻方=先手番、合法) を調べ、(区分, 説明) を返す。区分は
    "mate1" 1手詰候補 / "mate3" 3手詰候補 / "reject_first" 初手の駒取りで作問不可能 /
    "reject_third" 3 手目の駒取りで作問不可能 / "reject_pawn" 初手が歩・と取り / "reject" その他。
    駒余りの原因になる守備駒を玉方の持駒に代えて、最大 MAX_REPAIR 回まで調べ直す。"""
    notes = list(notes or [])
    p = R.parse_sfen(sfen)
    m1 = mate_in_1_moves(p)
    if m1:
        return "mate1", notes + [f"一手詰 {m1} ({sfen})"]
    f3 = mate_in_3_first_moves(p)
    if len(f3) != 1:
        return "reject", notes + [f"3手で詰む初手が{len(f3)}種類 {f3} ({sfen})"]
    first = f3[0]
    if first_move_captures_pawn(sfen, f"checkmate {first}"):
        return "reject_pawn", notes + [f"初手 {first} が歩・とを取る ({sfen})"]
    ok, why, origin = mate3_line_check(p, first)
    if ok:
        return "mate3", notes + [f"三手詰 初手 {first} ({sfen})"]
    first_cap = (not is_drop(first)) and captures(p, first)
    kind_rej = "reject_first" if first_cap else "reject_third"
    if origin is None:
        return kind_rej, notes + [f"初手 {first}: {why}。取られる駒は応手で打たれた駒なので盤上から外せない ({sfen})"]
    if depth >= MAX_REPAIR:
        return kind_rej, notes + [f"初手 {first}: {why}。修復 {MAX_REPAIR} 回を超えた ({sfen})"]
    r, c = R.usi_square_to_rc(origin)
    victim = p.board[r][c]
    if victim is None or R.owner_of(victim) != 'w':
        return kind_rej, notes + [f"初手 {first}: {why}。{origin} に外せる守備駒がない ({sfen})"]
    p2 = p.clone()
    p2.board[r][c] = None
    p2.hands['w'][R.base_type(victim)] += 1
    if R.is_in_check(p2, 'w'):
        return kind_rej, notes + [f"初手 {first}: {why}。{victim}@{origin} を玉方持駒に代えると玉方の玉に王手が掛かる ({sfen})"]
    notes.append(f"初手 {first}: {why} → {victim}@{origin} を玉方持駒に代える")
    return resolve_candidate(R.serialize_sfen(p2), depth + 1, notes)


THIRD_CAPTURE_STATUS = "対象外：３手目で駒を取る手順で作問不可能"


def theorem_hand(p, first, mate):
    """三手詰の持駒定理: 攻方の初形の持駒は、初手で打つ駒と 3 手目で打つ駒だけ。
    初手で守備駒を取り、その駒種を 3 手目に打つなら、その駒は初形では持たない。
    一手詰 (mate だけ) では、打つ手ならその 1 枚、そうでなければ 0 枚。戻り値: {駒種: 枚数}"""
    need = {}
    captured_kind = None
    if first is not None:
        if is_drop(first):
            need[first[0]] = need.get(first[0], 0) + 1
        else:
            r, c = R.usi_square_to_rc(first[2:4])
            x = p.board[r][c]
            if x is not None:
                captured_kind = R.base_type(x)
    if mate is not None and is_drop(mate) and mate[0] != captured_kind:
        need[mate[0]] = need.get(mate[0], 0) + 1
    return need


def with_theorem_hand(sfen, first, mate):
    """攻方の持駒を持駒定理の枚数に固定し、残りの駒を全て玉方の持駒にした局面 (SFEN)。"""
    p = R.parse_sfen(sfen)
    need = theorem_hand(p, first, mate)
    p.hands['b'] = {k: need.get(k, 0) for k in TOTALS}
    q = with_full_defender_hand(p)
    return None if q is None else R.serialize_sfen(q)


def line_moves_normalized(moves, fi, mi):
    """棋譜の初手 (fi) と詰ます手 (mi) を、攻方=先手番の座標系に直して返す。"""
    flipped = fi % 2 == 1               # 詰3 が後手番なら反転している
    return [flip_move(m) if flipped else m for m in (moves[fi], moves[mi])]


def first_capture_rule(base_sfen: str, first: str):
    """判定 7: 基準局面の初手 first が守備駒を取る手のときの場合分け。
    戻り値: (区分, 説明)。区分は
      "none"  取る手でない (判定なし)
      "keep"  ① どの応手にも取った駒を打って詰ます手がある → 3手詰候補
      "illegal" ②-1 / "mate1" ②-2a / "mate3" ②-2b / "illegal_pawn" ②-2b で初手が歩・と取り / "impossible" ②-2c"""
    if is_drop(first):
        return "none", ""
    p = R.parse_sfen(base_sfen)
    r, c = R.usi_square_to_rc(first[2:4])
    victim = p.board[r][c]
    if victim is None:
        return "none", ""
    kind = R.base_type(victim)            # 取った駒は持駒ではこの駒種になる
    name = f"{victim}@{first[2:4]}"
    ok1, why1, _ = mate3_line_check(p, first)
    if ok1:
        return "keep", f"初手で {name} を取り、どの応手にも取った{kind}を打って詰ます手がある"
    b2 = p.clone()
    b2.board[r][c] = None
    b2.hands['w'][kind] += 1
    if R.is_in_check(b2, 'w'):
        return "illegal", f"初手で取る {name} を玉方持駒に代えると玉方の玉に王手が掛かる"
    s2 = R.serialize_sfen(b2)
    m1 = mate_in_1_moves(b2)
    if m1:
        return "mate1", f"初手で取る {name} を玉方持駒に代えると一手詰 {m1} ({s2})"
    f3 = mate_in_3_first_moves(b2)
    if len(f3) == 1:
        if first_move_captures_pawn(s2, f"checkmate {f3[0]}"):
            return "illegal_pawn", f"初手で取る {name} を玉方持駒に代えると三手詰だが初手 {f3[0]} が歩・とを取る ({s2})"
        ok3, why3, _ = mate3_line_check(b2, f3[0])
        if not ok3:
            return "impossible", f"初手で取る {name} を玉方持駒に代えると三手詰 初手 {f3[0]} だが {why3} ({s2})"
        return "mate3", f"初手で取る {name} を玉方持駒に代えると三手詰 初手 {f3[0]} ({s2})"
    if len(f3) >= 2:
        return "impossible", f"初手で取る {name} を玉方持駒に代えると3手で詰む初手が{len(f3)}種類 {f3}"
    return "impossible", f"初手で取る {name} を玉方持駒に代えると5手以上か不詰"


FIRST_CAPTURE_STATUS = "対象外：初手で守備駒を取る手順で作問不可能"


def first_move_captures_pawn(sfen: str, checkmate_line: str) -> bool:
    """KomoringHeights の checkmate 行の初手が、局面 sfen で玉方の歩 (と金を含む) を取る手なら True。
    と金を取っても持駒になるのは歩なので、同じ矛盾 (3 手目の打ち歩詰め) になる。"""
    toks = (checkmate_line or "").split()
    if len(toks) < 2:
        return False
    m = toks[1]
    if is_drop(m):
        return False
    p = R.parse_sfen(sfen)
    r, c = R.usi_square_to_rc(m[2:4])
    return p.board[r][c] in ('p', '+p')


PAWN_CAPTURE_STATUS = "対象外：１手目で歩・とを取る手は創作詰将棋の３手詰作品として不成立"   # Coralia の文言どおり


# ---------------------------------------------------------------- 1局の処理
def find_mate_line(moves):
    """棋譜から、無駄合を除いた三手詰の手順 (初手の指標, 詰ます手の指標) を求める。
    詰0 = 攻方 (最後の手を指した側) の手のうち、無駄合を除いた詰みになる最初の手 (mate01 と同じ)。
    初手 = 詰0 の 2 手前から、(玉方の合駒, 攻方がその合駒を取る手) の対を遡って飛ばした攻方の手。
    戻り値: (first_idx, mate_idx, 理由)。対象外なら first_idx は None。"""
    if len(moves) < TARGET_PLIES:
        return None, None, f"対象外: 総手数 {len(moves)} が {TARGET_PLIES} 手未満"
    p = R.parse_sfen(R.STARTPOS_SFEN)
    hist = [p]
    for m in moves:
        p = R.apply_move(p, m)
        hist.append(p)
    attacker = hist[-2].turn
    e = None
    for i, m in enumerate(moves):
        if hist[i].turn != attacker:
            continue
        q = hist[i + 1]
        if attacker == 'w':
            q = flip(q)
        if conv_mate(q):
            e = i
            break
    if e is None:
        return None, None, "対象外: 最終局面が詰みでない"
    i = e - 2
    if i < 0:
        return None, None, "対象外: 詰0 の 2 手前がない (一手詰)"
    # (玉方の合駒, 攻方がその合駒を取る手) の対を遡って飛ばす。合駒は打合と移動合の両方 (柿木 K1.5 は区別しない)。
    # 対を飛ばすのは、その合駒が K1.5 の規定で無駄合のときだけ (取った後が詰み上がりか三手詰の構造)。
    # 2026-09-17 まで: 打合と同じ升への取りという形だけで飛ばし、移動合の対は飛ばしていなかった。
    while i - 2 >= 0 and _is_muda_pair(hist, moves, i, attacker):
        i -= 2
    return i, e, ""


def _is_muda_pair(hist, moves, i, attacker):
    """moves[i-1] (玉方) が合駒で、moves[i] (攻方) がそれを取る手であり、その合駒が柿木 K1.5 規定 (2) の無駄合か
    (N は合駒以外の受けの詰手数)。局面は攻方=先手番に正規化して判定する (flip)。判定は tsume_maker.py と同一の _is_muda。"""
    d, c = moves[i - 1], moves[i]
    if is_drop(c) or c[2:4] != d[2:4]:
        return False
    q = hist[i - 1]                               # 合駒を指す前 (玉方の手番、王手中)
    if attacker == 'w':
        q, d = flip(q), flip_move(d)
    if not R.is_in_check(q, 'w') or not _is_interposition(q, d):
        return False
    try:
        N = 0
        for d2 in R.legal_moves(q):
            if _is_interposition(q, d2):
                continue
            L = conv_len(KH, R.apply_move(q, d2, validate=False))
            if L is None:
                return False
            N = max(N, L)
        return _is_muda(KH, q, d, N)
    except (KhBudget, KhTimeout):
        return False

def position_before_mate(moves):
    """無駄合を除いた三手詰の初手の直前の局面 (詰3) を攻方=先手番に正規化した SFEN。
    戻り値: (sfen, 理由, first_idx, mate_idx)。対象外なら sfen は None。"""
    fi, mi, why = find_mate_line(moves)
    if fi is None:
        return None, why, None, None
    p = R.parse_sfen(R.STARTPOS_SFEN)
    for m in moves[:fi]:
        p = R.apply_move(p, m)
    if p.turn == 'w':
        p = flip(p)
    p.move_number = 1
    return R.serialize_sfen(p), "", fi, mi


# ==================================================================== tuyouraou_selfplay.py 0.1.0 73〜145 行目 (逐語: Ticker, Heartbeat)
class Ticker:
    """One line, rewritten in place, at most once a second, on stderr.

    The project rule is that nothing runs silent for more than a second.
    stderr rather than stdout so a redirected log keeps only the real output.
    """

    def __init__(self, interval: float = 1.0, stream=sys.stderr):
        self.interval, self.stream = interval, stream
        self.last = 0.0
        self.width = 0

    def update(self, text: str, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self.last < self.interval:
            return
        self.last = now
        # A line wider than the console wraps, and "\r" then returns only to
        # the start of the last screen row, so every update would be appended
        # instead of overwriting (seen in Windows PowerShell with
        # --trial fairy). Cut the line to one column less than the
        # console width.
        cols = shutil.get_terminal_size((80, 24)).columns
        text = text[:max(cols - 1, 1)]
        pad = max(min(self.width, cols - 1) - len(text), 0)
        self.width = len(text)
        self.stream.write("\r" + text + " " * pad)
        self.stream.flush()

    def done(self) -> None:
        if self.width:
            self.stream.write("\r" + " " * self.width + "\r")
            self.stream.flush()
            self.width = 0


class Heartbeat:
    """Show, in place, that a blocking wait is still running.

    Nothing in this script may sit silent for more than a second. Loading an
    evaluation function is the one unavoidable wait -- Gikou2 reads a 259 MB
    params.bin before it answers `readyok` -- so it is shown ticking rather
    than left to look like a hang. stderr, so redirected stdout stays clean.
    """

    def __init__(self, label: str, interval: float = 1.0, stream=sys.stderr):
        self.label, self.interval, self.stream = label, interval, stream
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._width = 0

    def _run(self) -> None:
        start = time.monotonic()
        while not self._stop.wait(self.interval):
            line = f"{self.label} {time.monotonic() - start:5.1f}s"
            self._width = len(line)
            self.stream.write("\r" + line)
            self.stream.flush()

    def __enter__(self) -> "Heartbeat":
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=self.interval)
        if self._width:
            self.stream.write("\r" + " " * self._width + "\r")
            self.stream.flush()
            self._width = 0


# ==================================================================== tuyouraou_selfplay.py 0.1.0 267〜487 行目 (逐語: Engine, 入玉宣言の判定, 一局の進行)
# Engine は tuyouraou_match.py 2026-12-09.1 の Engine から (tuyouraou_selfplay.py 0.1.0 の注記のとおり)。
class EngineDead(Exception):
    pass


class Engine:
    def __init__(self, name: str, path: Path, threads: int, hash_mb: int, draw_ply: int, log_file):
        self.name = name
        self.log = log_file
        # The engine reads eval/ from its own folder, so it is started with that folder as current folder.
        try:
            self.proc = subprocess.Popen([str(path.resolve())], cwd=str(path.parent), stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=self.log, text=True, encoding="utf-8",
                                         errors="replace", bufsize=1)
        except OSError as exc:
            raise EngineDead(f"{self.name}: cannot start {path} ({exc})")
        self.lines: queue.Queue = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()
        self.send("usi")
        options = set()
        for line in self._until(lambda s: s == "usiok", 60.0):
            m = re.match(r"option name (\S+)", line)
            if m:
                options.add(m.group(1))
        settings = {
            "Threads": threads,
            "USI_Hash": hash_mb,
            "USI_Ponder": "false",
            "USI_OwnBook": "false",          # no book
            "BookFile": "no_book",
            "NetworkDelay": 0,               # use the whole go movetime
            "NetworkDelay2": 0,
            "MaxMovesToDraw": draw_ply,      # the engine's draw ply = this script's ply cap
            "EnteringKingRule": "CSARule27",
            "MultiPV": 1,
        }
        self.settings = {}
        for name, value in settings.items():
            if name in options:
                self.send(f"setoption name {name} value {value}")
                self.settings[name] = value
        self.send("isready")
        with Heartbeat(f"  {self.name}: loading ..."):
            list(self._until(lambda s: s == "readyok", START_TIMEOUT))

    def _reader(self):
        for raw in self.proc.stdout:
            self.lines.put(raw.rstrip("\r\n"))
        self.lines.put(None)

    def send(self, cmd: str) -> None:
        try:
            self.proc.stdin.write(cmd + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise EngineDead(f"{self.name}: cannot write ({exc})")

    def _until(self, stop, timeout: float):
        """The lines up to and including the one for which stop(line) is true. EngineDead after timeout s."""
        end = time.monotonic() + timeout
        while True:
            rest = end - time.monotonic()
            if rest <= 0:
                raise EngineDead(f"{self.name}: no answer in {timeout:.0f} s")
            try:
                line = self.lines.get(timeout=rest)
            except queue.Empty:
                continue
            if line is None:
                raise EngineDead(f"{self.name}: exited (exit code {self.proc.poll()})")
            yield line
            if stop(line):
                return

    def think(self, position_cmd: str, movetime_ms: int):
        """Send the position, search, and return (bestmove, seconds used)."""
        self.send(position_cmd)
        start = time.monotonic()
        self.send(f"go movetime {movetime_ms}")
        expect = movetime_ms / 1000.0
        best = None
        stopped = False
        while best is None:
            limit = expect + (DEAD_GRACE if stopped else STOP_GRACE)
            try:
                for line in self._until(lambda s: s.startswith("bestmove"), limit):
                    if line.startswith("bestmove"):
                        best = line.split()[1] if len(line.split()) > 1 else "resign"
            except EngineDead:
                if stopped or self.proc.poll() is not None:
                    raise
                self.send("stop")
                stopped = True
        return best, time.monotonic() - start

    def new_game(self):
        self.send("usinewgame")

    def quit(self):
        try:
            self.send("quit")
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()
            try:
                self.proc.wait(timeout=10)
            except Exception:
                pass


# -----------------------------------------------------------------------------
# Entering-king declaration (27-point method): verbatim from nagisa3_selfplay.py 0.2.0.
# -----------------------------------------------------------------------------

def judge_kachi_declaration(pos, side: str) -> "tuple[bool, str]":
    """side is 'b' (sente) or 'w' (gote). Returns (valid, one-line detail)."""
    enemy_rows = (0, 1, 2) if side == "b" else (6, 7, 8)
    king_in_camp = False
    pieces_in_camp = 0
    board_points = 0
    for r in range(9):
        for c in range(9):
            p = pos.board[r][c]
            if p is None or R.owner_of(p) != side:
                continue
            base = R.base_type(p)
            if base == "K":
                king_in_camp = r in enemy_rows
                continue
            if r not in enemy_rows:
                continue
            pieces_in_camp += 1
            board_points += 5 if base in ("R", "B") else 1
    hand_points = sum((5 if t in ("R", "B") else 1) * n
                      for t, n in pos.hands[side].items())
    points = board_points + hand_points
    in_check = R.is_in_check(pos, side) if pos.turn == side else False
    threshold = 28 if side == "b" else 27
    failed = []
    if pos.turn != side:
        failed.append("not side to move")
    if not king_in_camp:
        failed.append("king not in enemy camp")
    if in_check:
        failed.append("in check")
    if pieces_in_camp < 10:
        failed.append(f"{pieces_in_camp} pieces in camp (10 needed)")
    if points < threshold:
        failed.append(f"{points} points ({threshold} needed)")
    return (not failed), ("; ".join(failed) if failed else
                          f"{pieces_in_camp} pieces in camp, {points} points")


# -----------------------------------------------------------------------------
# One game. The loop and every game end are those of play_one_game() in
# nagisa3_selfplay.py 0.2.0; each end also carries its reason code (1-6).
# -----------------------------------------------------------------------------

SIDE_NAMES = {"b": "Sente", "w": "Gote"}

MATE, REPETITION, DECLARATION, PLY_CAP, PERPETUAL_CHECK, ILLEGAL = 1, 2, 3, 4, 5, 6


def _other(side: str) -> str:
    return "w" if side == "b" else "b"


def play_one_game(eng: Engine, start_sfen: str, movetime_ms: int, max_plies: int, on_ply) -> dict:
    """Returns {"winner": 'b' | 'w' | None (draw), "code": 1-6, "reason": str, "plies": int}."""
    pos = R.parse_sfen(start_sfen)
    base_cmd = "position sfen " + start_sfen
    moves: list[str] = []
    history = [(R.position_repetition_key(pos), None, False)]
    counts: dict = collections.defaultdict(int)
    counts[history[0][0]] = 1

    eng.new_game()
    for ply in range(max_plies):
        side = pos.turn
        pos_cmd = (base_cmd + " moves " + " ".join(moves)) if moves else base_cmd
        best, elapsed = eng.think(pos_cmd, movetime_ms)

        if best is None or best == "resign":
            return {"winner": _other(side), "code": MATE, "plies": ply,
                    "reason": f"{SIDE_NAMES[side]} resigned"}
        if best == "win":
            valid, detail = judge_kachi_declaration(pos, side)
            if valid:
                return {"winner": side, "code": DECLARATION, "plies": ply,
                        "reason": f"{SIDE_NAMES[side]} declared win ({detail})"}
            return {"winner": _other(side), "code": ILLEGAL, "plies": ply,
                    "reason": f"{SIDE_NAMES[side]} declared win, invalid ({detail})"}
        try:
            R.validate_move(pos, best)
        except R.IllegalMoveError as exc:
            return {"winner": _other(side), "code": ILLEGAL, "plies": ply,
                    "reason": f"{SIDE_NAMES[side]} illegal move {best} ({exc})"}

        pos = R.apply_move(pos, best, validate=False)
        moves.append(best)
        on_ply(ply + 1, best, elapsed)

        key = R.position_repetition_key(pos)
        history.append((key, side, R.is_in_check(pos, pos.turn)))
        counts[key] += 1
        if counts[key] >= 4:
            idx = [j for j, (k, _, _) in enumerate(history) if k == key]
            producer = history[idx[-1]][1]
            producer_moves = [j for j in range(idx[0], idx[-1] + 1)
                              if history[j][1] == producer]
            if producer_moves and all(history[j][2] for j in producer_moves):
                return {"winner": _other(producer), "code": PERPETUAL_CHECK, "plies": ply + 1,
                        "reason": f"perpetual check by {SIDE_NAMES[producer]}"}
            return {"winner": None, "code": REPETITION, "plies": ply + 1, "reason": "repetition"}

    # Ply cap reached. A side to move with no legal move has lost (the last
    # move mated it); otherwise the game is a draw.
    if not R.legal_moves(pos):
        return {"winner": _other(pos.turn), "code": MATE, "plies": max_plies,
                "reason": f"{SIDE_NAMES[pos.turn]} has no legal move at the ply cap"}
    return {"winner": None, "code": PLY_CAP, "plies": max_plies, "reason": f"ply cap {max_plies}"}



# ==================================================================== ここから generate_selfplay_mate03.py の新しい部分

def log(text: str) -> None:
    print(text, flush=True)


class ComposeHeartbeat(Heartbeat):
    """作問の間、1 秒ごとに経過時間と作問の工程 (phase_note の最新の文) を出す (沈黙しない)。"""

    def _run(self) -> None:
        start = time.monotonic()
        while not self._stop.wait(self.interval):
            line = f"{self.label} {time.monotonic() - start:5.1f}s  {_LAST_NOTE}"
            cols = shutil.get_terminal_size((160, 24)).columns
            line = line[:max(cols - 1, 1)]
            pad = max(self._width - len(line), 0)
            self._width = len(line)
            self.stream.write("\r" + line + " " * pad)
            self.stream.flush()


# ---------------------------------------------------------------- 作問 (generate_floodgate_mate03.py run_day の一局の処理と同じ順序)
def compose_from_game(moves):
    """棋譜 (平手の初期局面からの USI の手) から三手詰の作品を作る。
    戻り値: (説明, 作品) 。作品は (作品の SFEN, 初手, variations) で、作れなければ None。
    判定 6 (基準局面)、持駒定理、判定 1〜5 (judge_mate03)、判定 7〜9 (resolve_candidate)、判定 10 (compose)、
    判定 11 (engine_check) を generate_floodgate_mate03.py 版 2026-10-26.1 の run_day と同じ順序で行う。
    一手詰候補は作問しない (この yml は三手詰だけを作る)。"""
    verdict, note6, base, fi, mi = mating_capture_repair(moves)
    if verdict == "skip":
        return note6, None
    if verdict != "illegal":
        m2 = line_moves_normalized(moves, fi, mi)
        base = with_theorem_hand(base, m2[0], m2[1])
        if base is None:
            verdict, note6 = "illegal", "持駒定理で持駒を決めると駒数が 40 枚を超える"
    if verdict == "illegal":
        return f"対象外: {note6}", None
    phase_note("KomoringHeights")
    res = judge_mate03(base)
    status = res["status"]
    if verdict == "legal":
        status += f"・{note6}"
    if res["candidate"] and first_move_captures_pawn(base, res["checkmate_line"]):
        return PAWN_CAPTURE_STATUS + (f"・{note6}" if note6 else ""), None
    if not res["candidate"]:
        return status, None
    kind9, notes9 = resolve_candidate(base)
    trail = " → ".join(notes9)
    if kind9 == "mate1":
        return f"1手詰候補 (三手詰でないので作問しない): {status}・{trail}", None
    if kind9 != "mate3":
        head = {"reject_first": FIRST_CAPTURE_STATUS, "reject_third": THIRD_CAPTURE_STATUS,
                "reject_pawn": PAWN_CAPTURE_STATUS}.get(kind9, "対象外: 修復後に3手詰にならない")
        return f"{head}・{trail}", None
    status = f"3手詰候補: {status}・{trail}"
    final_sfen = notes9[-1].rsplit("(", 1)[1].rstrip(")")
    phase_note("作問")
    wsfen, sol, var = compose(final_sfen, 3)
    if wsfen is None:
        return status + f"・作問不成立: {sol}", None
    phase_note("余詰検査")
    cert = engine_check(wsfen, sol)
    if not engine_accepts(cert):
        reason = f"長手数余詰の見なし検査: {cert['status']}"
        if cert.get("dual"):
            reason += f" ({cert['dual'].get('line', '')})"
        return status + f"・作問不成立: {reason}", None
    return status + f"・作品 {wsfen} 初手 {sol}", (wsfen, sol, var)


# ---------------------------------------------------------------- 厳しい条件 a)〜f) (Coralia 指示 2026-12-17)
def strict_check(wsfen: str, sol: str):
    """作品 (wsfen, 初手 sol) が条件 a)〜f) を全て満たすか。
    戻り値: (None, 正解手順 [3 手], 変化手順 [[3 手], …]) または (満たさない理由, None, None)。"""
    p = R.parse_sfen(wsfen)
    # a) 初形の王手が 2 手以上。詰みに至る初手が一手だけなのは solve_mate3 (三手詰の初手の全列挙) と engine_check
    #    (KomoringHeights の第2解 = 長手数の別の詰み) で確かめ済み。ここでは全列挙をもう一度確かめる
    checks = checking_moves(p)
    if len(checks) < 2:
        return f"a) 初形の王手が {len(checks)} 手 {checks}", None, None
    if mate_in_1_moves(p) or mate_in_3_first_moves(p) != [sol]:
        return "a) 詰みに至る初手が一手だけでない", None, None
    # b) 初手の後の玉方の応手 (無駄合を除く合法手。有効合は駒種ごと) が 2 手以上
    raw = mate3_lines(p, sol)
    if raw is None:
        return "b) 初手の後が三手詰の構造でない", None, None
    if len(raw) < 2:
        return f"b) 無駄合を除いた玉方の応手が {len(raw)} 手 {[d for d, _ in raw]}", None, None
    # d) 駒余りにならない手順がちょうど一つ: 本手順の応手 (詰ます 3 手目が全て駒余りなし) がちょうど一つ。
    #    変化 (駒余りになる詰ます手が一つ以上ある応手) は、詰ます手が複数あってもよい (Coralia 指示 2026-12-17 05:14)
    q = R.apply_move(p, sol, validate=False)
    lines = []
    for d, ms in raw:
        r2 = R.apply_move(q, d, validate=False)
        lines.append((d, ms, r2, bool(ms) and all(is_clean_mate(r2, m) for m in ms)))
    mains = [t for t in lines if t[3]]
    if len(mains) != 1:
        return f"d) 駒余りにならない手順の応手が {len(mains)} 通り {[d for d, _, _, _ in mains]}", None, None
    # c) 正解手順の最後の一手に余詰が無い: 本手順の応手の後の詰ます手がちょうど一手 (KomoringHeights と一手詰の全列挙)。
    #    成・不成の両方で詰むときも却下 (Coralia 指示 2026-12-17 04:01)。変化の最後の一手は問わない (Coralia 指示 2026-12-17 05:14)
    d0, ms0, r20, _ = mains[0]
    phase_note(f"c) 本手順の応手 {d0}")
    cert = final_move_check(R.serialize_sfen(r20), drop_promo_twins(ms0)[0])
    ones = cert.get("mate_in_one") or []
    if not final_accepts(cert) or len(ones) != 1:
        return f"c) 本手順の応手 {d0} の 3 手目 {ones} ({cert['status']})", None, None
    if len(ms0) != 1:
        return f"c) 本手順の応手 {d0} の 3 手目 {ms0} (成・不成の両方で詰む)", None, None
    # e) 初手が歩でない (と金は可)
    if is_drop(sol):
        moved = sol[0]
    else:
        r0, c0 = R.usi_square_to_rc(sol[:2])
        moved = p.board[r0][c0]
    if moved == 'P':
        return f"e) 初手 {sol} が歩", None, None
    # f) 初手が捨て駒: 空の升への手で、その駒を取る玉方の合法手がある
    r1, c1 = R.usi_square_to_rc(sol[2:4])
    if p.board[r1][c1] is not None:
        return f"f) 初手 {sol} は駒を取る手 (空の升への手でない)", None, None
    takers = [d for d in R.legal_moves(q) if not is_drop(d) and _dest(d) == sol[2:4]]
    if not takers:
        return f"f) 初手 {sol} の駒を取る玉方の合法手がない", None, None
    solution = [sol, d0, ms0[0]]
    # variations: 本手順以外の全ての応手と、それぞれの詰ます手のうち駒余りになる手の全て (攻方は最善を尽くすので、
    # 駒余りになる手と駒余りにならない手があれば、駒余りになる手だけを残す。Coralia 指示 2026-12-17 05:19)。
    # 同じ升への合駒で詰ます手が全て同じなら P→L→N→S→G→B→R の最初の駒種の一つだけ (generate_floodgate_mate03.py 仕様 判定 10)、
    # 違えば駒種ごと
    variations = []
    by_sq = {}
    for d, ms, r2, main in lines:
        if main:
            continue
        ms = [m for m in ms if not is_clean_mate(r2, m)]
        if is_drop(d):
            by_sq.setdefault(d[2:4], []).append((d, ms))
        else:
            variations.extend([sol, d, m] for m in ms)
    for sq, items in by_sq.items():
        items.sort(key=lambda t: DROP_PRIORITY.index(t[0][0]))
        if len({tuple(sorted(ms)) for _, ms in items}) == 1:
            items = items[:1]
        for d, ms in items:
            variations.extend([sol, d, m] for m in ms)
    return None, solution, variations


# ---------------------------------------------------------------- 出力 (toml)
def write_text_atomically(path: Path, text: str) -> None:
    """tuyouraou_selfplay.py 0.1.0 の逐語の写し (script_coding_style.md 1)。"""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def problems_toml(job: int, problems: dict, stats: dict) -> str:
    out = [f"# generate_selfplay_mate03.py {SCRIPT_VERSION}  job {job:02d}  "
           f"games {stats['games']} (mate {stats['mates']})  problems {len(problems)}", ""]
    for sfen, (solution, variations) in problems.items():
        out.append(f"[{_toml_str(sfen)}]")
        out.append(f"solution = {_toml_str(' '.join(solution))}")
        if variations:
            out.append("variations = [")
            out.extend(f"  {_toml_str(' '.join(v))}," for v in variations)
            out.append("]")
        else:
            out.append("variations = []")
        out.append("")
    return "\n".join(out)


WRITE_LOCK = threading.Lock()


def start_abort_watchdog(abort_s: float, engines: list, final_write) -> None:
    """打ち切りの時刻に達したら、書きかけの toml が無いのを確かめて (WRITE_LOCK)、toml をその時点の数で書き直し、
    エンジンを止めて終了する。"""
    def run():
        rest = abort_s - (time.monotonic() - SCRIPT_START)
        if rest > 0:
            time.sleep(rest)
        WRITE_LOCK.acquire()
        sys.stderr.write("\n")
        log(f"Aborted at {_hms(time.monotonic() - SCRIPT_START)}: {abort_s / 60:g} minutes reached "
            f"while a game or a composition was still running. The problems found so far are kept "
            f"(no toml if there are none).")
        try:
            final_write()
        except Exception as exc:
            log(f"Could not rewrite the toml ({exc}); the last written one is kept.")
        for proc in [e.proc for e in engines if e is not None] + [_ENGINE.proc]:
            try:
                if proc is not None and proc.poll() is None:
                    proc.kill()
            except Exception:
                pass
        os._exit(0)
    threading.Thread(target=run, daemon=True).start()


def ensure_executable(path: Path) -> None:
    mode = path.stat().st_mode
    if not mode & stat.S_IXUSR:
        os.chmod(path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def cmd_run(args) -> int:
    global ENGINE_THREADS, ENGINE_HASH_MB, ENGINE_PATH
    out_dir = Path(args.out)
    toml_path = out_dir / f"{args.job:02d}.toml"
    log_path = out_dir / f"engine_{args.job:02d}.log"        # つようら王の stderr (yml は toml だけをアーティファクトにする)
    if toml_path.exists():
        log(f"Output already exists, nothing written: {toml_path} (resolved: {toml_path.resolve()})")
        return 2
    for path in (MICRO_PATH, ENGINE_PATH):
        if not path.is_file():
            log(f"Engine not found: {path} (resolved: {path.resolve()})")
            return 2
        ensure_executable(path)
    ENGINE_PATH = ENGINE_PATH.resolve()    # _MateEngine は cwd をエンジンのフォルダにして起動するので、絶対パスにする
    stop_s, abort_s = args.stop_minutes * 60.0, args.abort_minutes * 60.0
    threads = os.cpu_count() or 1
    res_info = probe_resources(out_dir)
    chosen = choose_resources(res_info)
    ENGINE_THREADS, ENGINE_HASH_MB = chosen["threads"], chosen["hash_mb"]

    log(f"generate_selfplay_mate03.py {SCRIPT_VERSION}, job {args.job:02d}")
    log(f"Games       : {MICRO_PATH.name} vs itself, initial position of an even game, go movetime {MOVETIME_MS}, "
        f"discarded if not ended in {MAX_PLIES} plies or not ended by mate")
    log(f"Engine      : Threads {threads}, USI_Hash {HASH_MB} MB")
    for line in format_resources(res_info, chosen):
        log(line)
    log(f"Stop        : no new game after {args.stop_minutes:g} minutes; abort at {args.abort_minutes:g} minutes")
    log(f"Output      : {toml_path} (only when 1 problem or more)")

    out_dir.mkdir(parents=True, exist_ok=True)
    problems: dict = {}
    stats = {"games": 0, "mates": 0}

    def save_toml():
        """toml は作品が 1 問以上あるときだけ書く (Coralia 指示 2026-12-17 04:30)。0 問なら何も書かない (結果はこの log に出す)。"""
        if problems:
            write_text_atomically(toml_path, problems_toml(args.job, problems, stats))
    holder = [None]                    # 対局中のエンジン (打ち切りのときに止める)

    class _Holder:
        @property
        def proc(self):
            return holder[0].proc if holder[0] is not None else None
    start_abort_watchdog(abort_s, [_Holder()], save_toml)

    reasons = collections.Counter()
    failures = dropped = 0
    ticker = Ticker()
    with open(log_path, "a", encoding="utf-8") as elog:
        try:
            while time.monotonic() - SCRIPT_START < stop_s:
                if holder[0] is None:
                    try:
                        holder[0] = Engine("micro", MICRO_PATH, threads, HASH_MB, MAX_PLIES, elog)
                    except EngineDead as exc:
                        failures += 1
                        log(f"Engine start failed ({failures} in a row): {exc}")
                        if failures >= MAX_START_FAILURES:
                            log(f"Stopped: {MAX_START_FAILURES} failed starts in a row.")
                            return 1
                        continue
                    failures = 0
                    log(f"Engine ready: {', '.join(f'{k} {v}' for k, v in holder[0].settings.items())}")
                g = stats["games"] + dropped + 1
                t0 = time.monotonic()
                moves: list = []

                def on_ply(ply, usi, elapsed, g=g, t0=t0, moves=moves):
                    moves.append(usi)
                    ticker.update(f"Game {g}  ply {ply}/{MAX_PLIES}  {usi}  {elapsed:.3f}s  "
                                  f"game {time.monotonic() - t0:.0f}s  job {_hms(time.monotonic() - SCRIPT_START)}")

                try:
                    r = play_one_game(holder[0], R.STARTPOS_SFEN, MOVETIME_MS, MAX_PLIES, on_ply)
                except EngineDead as exc:
                    ticker.done()
                    dropped += 1
                    log(f"Game {g}: dropped, engine stopped answering ({exc}). Starting the engine again.")
                    holder[0].quit()
                    holder[0] = None
                    continue
                ticker.done()
                stats["games"] += 1
                head = f"Game {g}: {r['reason']}, {r['plies']} plies, {time.monotonic() - t0:.1f} s"
                final = R.parse_sfen(R.STARTPOS_SFEN)
                for mv in moves:
                    final = R.apply_move(final, mv, validate=False)
                if r["code"] != MATE or not R.is_checkmate(final):
                    reasons["discarded (not ended by mate)"] += 1
                    log(f"{head} -> discarded (not ended by mate), job {_hms(time.monotonic() - SCRIPT_START)}")
                    continue
                stats["mates"] += 1
                memo_clear()                                   # 判定の記憶表は局ごとに空にする (mate03 と同じ)
                t1 = time.monotonic()
                try:
                    with ComposeHeartbeat(f"  Game {g} compose"):
                        status, work = compose_from_game(moves)
                        why, solution, variations = (None, None, None)
                        if work is not None:
                            wsfen, sol, _ = work
                            why, solution, variations = strict_check(wsfen, sol)
                except Exception as exc:
                    status, work = f"処理エラー: {type(exc).__name__}: {exc}", None
                took = f"compose {time.monotonic() - t1:.1f} s, job {_hms(time.monotonic() - SCRIPT_START)}"
                if work is None:
                    reasons["3手詰候補のあと作問不成立" if status.startswith("3手詰候補") else summary_key(status)] += 1
                    log(f"{head} -> {status} ({took})")
                    continue
                if why is not None:
                    reasons["厳しい条件 " + why[:2]] += 1
                    log(f"{head} -> {status} -> 厳しい条件を満たさない: {why} ({took})")
                    continue
                key = R.serialize_sfen(R.parse_sfen(wsfen))
                if key in problems:
                    reasons["同じ作品が既にある"] += 1
                    log(f"{head} -> 同じ作品が既にある: {key} ({took})")
                    continue
                problems[key] = (solution, variations)
                reasons["problem"] += 1
                with WRITE_LOCK:
                    save_toml()
                log(f"{head} -> PROBLEM {key}  solution {' '.join(solution)}  variations {len(variations)} ({took})")
        finally:
            ticker.done()
            with WRITE_LOCK:
                save_toml()
            if holder[0] is not None:
                holder[0].quit()
            _ENGINE.close()
    log(f"Finished: {stats['games']} games ({stats['mates']} ended by mate, {dropped} dropped), "
        + (f"{len(problems)} problems in {toml_path}" if problems else "0 problems, no toml written")
        + f", job {_hms(time.monotonic() - SCRIPT_START)}")
    for k, v in reasons.most_common():
        log(f"  {k}: {v}")
    return 0


# ---------------------------------------------------------------- 統合 (merge ジョブ。Coralia 指示 2026-12-17 05:37)
def run_stamp(started: str) -> str:
    """実行 (run) の開始時刻 (GitHub API の run_started_at、例 2026-12-17T05:40:12Z) を日本時間の YYYYMMDD_hhmmss にする。"""
    from datetime import timezone, timedelta
    t = datetime.fromisoformat(started.strip().replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("time zone missing")
    return t.astimezone(timezone(timedelta(hours=9))).strftime("%Y%m%d_%H%M%S")


def cmd_merge(args) -> int:
    """ジョブごとの <2 桁>.toml を一つの <YYYYMMDD_hhmmss>.toml にまとめる。作品が 0 問なら何も書かない。
    同じ作品 (SFEN) が二つのジョブにあれば、ジョブ番号の小さい方だけを残す。
    GITHUB_OUTPUT があれば stamp=<YYYYMMDD_hhmmss> を書く (yml がアーティファクトの名前に使う)。"""
    import tomllib
    try:
        stamp = run_stamp(args.run_started)
    except ValueError as exc:
        log(f"--run-started {args.run_started!r}: not a time with a time zone ({exc})")
        return 2
    in_dir, out_dir = Path(args.merge), Path(args.out)
    out_path = out_dir / f"{stamp}.toml"
    if out_path.exists():
        log(f"Output already exists, nothing written: {out_path} (resolved: {out_path.resolve()})")
        return 2
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"stamp={stamp}\n")
    log(f"Run started (JST): {stamp}")
    files = sorted(in_dir.rglob("[0-9][0-9].toml")) if in_dir.is_dir() else []
    problems: dict = {}
    per_job = []
    for f in files:
        try:
            data = tomllib.loads(f.read_text(encoding="utf-8"))
        except Exception as exc:
            log(f"{f}: cannot read, skipped ({exc})")
            continue
        added = dup = 0
        for sfen, item in data.items():
            if sfen in problems:
                dup += 1
                continue
            problems[sfen] = (item["solution"].split(), [v.split() for v in item.get("variations", [])])
            added += 1
        per_job.append(f"{f.stem} {added}")
        log(f"{f.name}: {added} problems" + (f", {dup} already in an earlier job (dropped)" if dup else ""))
    if not problems:
        log(f"0 problems in {len(files)} toml file(s): nothing written, no artifact")
        return 0
    out = [f"# generate_selfplay_mate03.py {SCRIPT_VERSION}  run {stamp} (JST)  problems {len(problems)}  "
           f"(jobs: {', '.join(per_job)})", ""]
    for sfen, (solution, variations) in problems.items():
        out.append(f"[{_toml_str(sfen)}]")
        out.append(f"solution = {_toml_str(' '.join(solution))}")
        if variations:
            out.append("variations = [")
            out.extend(f"  {_toml_str(' '.join(v))}," for v in variations)
            out.append("]")
        else:
            out.append("variations = []")
        out.append("")
    out_dir.mkdir(parents=True, exist_ok=True)
    write_text_atomically(out_path, "\n".join(out))
    log(f"{out_path}: {len(problems)} problems")
    return 0


def _natural_int(s: str) -> int:
    """A natural number (1, 2, 3, ...). Verbatim from tuyouraou_selfplay.py 0.1.0."""
    try:
        v = int(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a natural number, got {s!r}")
    if v < 1:
        raise argparse.ArgumentTypeError(f"expected a natural number >= 1, got {v}")
    return v


def main() -> int:
    ap = argparse.ArgumentParser(
        description="tuyouraou-11micro self-play on GitHub Actions; 3-move tsume composed from games ended by mate "
                    "(generate_floodgate_mate03.py logic + conditions a-f), written to <job>.toml.")
    ap.add_argument("--version", action="version", version=f"%(prog)s {SCRIPT_VERSION}")
    ap.add_argument("--job", type=_natural_int, default=None, help="job number (1, 2, ...); output <job 2 digits>.toml")
    ap.add_argument("--out", required=True, help="output folder")
    ap.add_argument("--stop-minutes", type=float, default=STOP_MINUTES,
                    help=f"no new game after this many minutes (default {STOP_MINUTES})")
    ap.add_argument("--abort-minutes", type=float, default=ABORT_MINUTES,
                    help=f"stop even in the middle of a game or a composition (default {ABORT_MINUTES})")
    ap.add_argument("--trial-minutes", type=float, default=None,
                    help="trial run: no new game after this many minutes, and stop even in the middle of a game or "
                         f"a composition {TRIAL_ABORT_AFTER:g} minutes later (default: off, {STOP_MINUTES} / {ABORT_MINUTES})")
    ap.add_argument("--merge", default=None,
                    help="merge mode: folder holding the jobs' <2 digits>.toml; writes <YYYYMMDD_hhmmss>.toml (JST) in --out")
    ap.add_argument("--run-started", default=None,
                    help="merge mode: start time of the run (GitHub API run_started_at, e.g. 2026-12-17T05:40:12Z)")
    args = ap.parse_args()
    if args.merge is not None:
        if args.run_started is None:
            log("--merge needs --run-started")
            return 2
        return cmd_merge(args)
    if args.job is None:
        log("--job is needed (or --merge for the merge mode)")
        return 2
    if args.trial_minutes is not None:
        if not 0 < args.trial_minutes <= STOP_MINUTES:
            log(f"--trial-minutes {args.trial_minutes:g}: give a number of minutes greater than 0 and at most {STOP_MINUTES}")
            return 2
        args.stop_minutes = args.trial_minutes
        args.abort_minutes = args.trial_minutes + TRIAL_ABORT_AFTER
        log(f"Trial run: {args.trial_minutes:g} minutes")
    return cmd_run(args)


if __name__ == "__main__":
    sys.exit(main())
