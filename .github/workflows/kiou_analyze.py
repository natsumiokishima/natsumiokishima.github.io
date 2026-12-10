#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kiou_analyze.py - 棋桜の KIF を、GitHub Actions の上でつようら王に 1 局面ずつ解析させ、レポートにまとめる。

置き場所: リポジトリの .github/workflows/ (kiou-analysis.yml と同じフォルダ)。
実行: GitHub Actions のワークフロー kiou-analysis.yml が、リポジトリのルートをカレントフォルダにして呼ぶ。

KIF は環境変数 KIF_TEXT で受け取る (ワークフローの入力欄に貼り付けた文字列)。

使い方 (ワークフローの中で):
  python3 .github/workflows/kiou_analyze.py check --shards 10
  python3 .github/workflows/kiou_analyze.py analyze --shard 3 --engine micro --seconds 1 --out kiou_out
  python3 .github/workflows/kiou_analyze.py report --in result --out result/report.md

check: KIF を読み、対局者名と指し手を確かめる。解析はしない。
  - 対局者名の欄 (先手・後手・下手・上手・先手省略名・後手省略名) の値は、Coralia か 対戦相手 だけを受け付ける。
    それ以外の名前が残っていれば、その名前は表示せずに止まる。Coralia が先手か後手のどちらかにいなければ止まる。
  - 手合割は平手だけを受け付ける。
  - 指し手は、柿木の KIF 形式 (kif_format.html) の指し手の書き方 (移動先、駒、装飾子「打」「成」、移動元 (xy)、
    「同　」) から読み、プロジェクトの規則処理 (coralia_shogi_rules v0.4.0) で 1 手ずつ合法かを確かめる。
  - 貼り付けで改行が消えて 1 行になっていても読めるように、指し手は「手数 指し手」の並びを、1 から順に手数が
    続くものだけ拾う。最初の「変化：」より後は読まない。
  - --shards が 1〜20 の整数なら、GITHUB_OUTPUT に shards=[1, 2, ...] を書く (ワークフローの matrix に使う)。
analyze: 平手の初期局面と、各手を指した後の局面を、1 局面ずつ go movetime (--seconds 秒) で解析し、
  --out に shardNN.json を書く。エンジンは --engine (micro / mini)。詰んでいる局面はエンジンに渡さない。
report: --in の下の shard*.json を全部読み、本ごとの結果と、それを平均した結果を --out (Markdown) に書く。
  環境変数 GITHUB_STEP_SUMMARY があれば、同じ内容を実行結果のページの要約にも書く。
  評価値は先手から見た値。詰みは ±(32000 − 詰みまでの手数) (tuyouraou_match.py の CSA と同じ)。
  平均の評価値は、本ごとの評価値の算術平均 (小数点以下は四捨五入)。平均の最善手は、いちばん多くの本が
  選んだ手と、その本数。

指し手の表記は KI2 (usi_to_ki2.py の usi_to_ki2 / line_to_ki2 を逐語で写したもの。先後の記号は ☗☖)。
必要なパッケージは無い (Python の標準ライブラリだけ)。パスはすべてカレントフォルダからの相対パス。

版:
  - 2026-12-10.1 [追加] 初版。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import queue
import re
import statistics
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

SCRIPT_VERSION = "2026-12-10.1"

ENGINE_DIR = Path("shogi") / "engine"
ENGINES = {
    "micro": {"name": "tuyouraou-11micro",
              "path": ENGINE_DIR / "tuyouraou-11micro-linux" / "9.80git-c1b80eaa" / "tuyouraou-11micro"},
    "mini": {"name": "tuyouraou-11mini",
             "path": ENGINE_DIR / "tuyouraou-11mini-linux" / "9.80git-c1b80eaa" / "tuyouraou-11mini"},
}
HASH_MB = 1024                        # エンジンの既定値と同じ (tuyouraou_match.py と同じ)
MATE_VALUE = 32000                    # やねうら王の詰みの値
STOP_GRACE = 30.0                     # 指定の時間を過ぎても bestmove が来ないとき、stop を送るまでの秒数
DEAD_GRACE = 10.0                     # stop を送ってから、エンジンが止まったとみなすまでの秒数
SLOW_NPS = 100_000                    # tuyouraou_match.py と同じ (go nodes の待ち時間の見積もり。ここでは使わない)
MARKS = ("☗", "☖")
ALLOWED_NAMES = ("Coralia", "対戦相手")
OWN_NAME = "Coralia"
JST = timezone(timedelta(hours=9))


# ================================================================ usi_to_ki2.py (受け取った版の 16 行目から最後までの逐語)
import re

# ---------------------------------------------------------------- 将棋ルール (generate_floodgate_mate03.py から逐語)
# coralia_shogi_rules_v0_4_0.py の全文を以下に取り込み、外部依存を完全に排除する。
class _RulesNS:
    pass
R = _RulesNS()
_RULES_SRC = '#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\n"""\ncoralia_shogi_rules.py\n\n将棋の局面表現・SFEN解析/生成・合法手判定・合法手生成を行う独立モジュール。\n\n役割分担 (プロジェクト方針):\n    - エンジン側 (coralia_engine_dummy.py / 将来の本物の思考部) は、このモジュールで\n      「そもそも反則になる手を候補に出さない」ために使う。二歩・打ち歩詰め・\n      王手放置などの手を bestmove として返さないのはエンジンの責務。\n    - ホスト側 (coralia_gui_bridge.py = GUIの代役) は、このモジュールで\n      「受け取った手が合法かを独立に検証する」ために使う。指された手の\n      合法性確認と反則の裁定はホストの責務。\n    - 千日手・連続王手の千日手など、対局の「履歴」に基づく裁定はこのモジュールの\n      対象外 (ホストが棋譜履歴を使って行う)。ここでは単一局面に対する指し手の\n      合法性のみを扱う。\n\n判定する内容:\n    - 指し手の形式 (移動 7g7f / 成り 8h2b+ / 打ち P*5e)\n    - 手番・移動元の駒の存在・自駒のあるマスへの移動禁止\n    - 駒の動きの規則と、走り駒 (飛角香) の利きの遮り\n    - 成りの可否 (移動元か移動先が敵陣であること) と、\n      強制成り = 行き所のない駒の禁止 (歩香は最奥段、桂は奥2段に不成で進めない)\n    - 打ちの可否 (持ち駒の有無・空きマス・行き所のない駒・二歩)\n    - 打ち歩詰め\n    - 王手放置・自殺手 (指した後に自玉に相手の利きが残っていないこと)\n\n検証 (自己テスト):\n    python coralia_shogi_rules.py\n        平手初期局面からの perft (深さ1:30, 2:900, 3:25470)、\n        既知の最多合法手局面 (593手)、および個別ルールのテストを実行。\n    python coralia_shogi_rules.py --full\n        さらに perft 深さ4 (719731) も実行 (数分かかる)。\n    基準値の出典: TalkChess の将棋 perft 集計、やねうら王ブログ、\n    merom686 / ak11 両氏の相互一致した計測結果。\n"""\n\nfrom __future__ import annotations\n\nimport sys\nfrom typing import Dict, FrozenSet, List, Optional, Tuple\n\nSTARTPOS_SFEN = "lnsgkgsnl/1r5b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL b - 1"\nHAND_ORDER = ["R", "B", "G", "S", "N", "L", "P"]\n\n\nclass IllegalMoveError(Exception):\n    """合法手判定に失敗したときに送出される。str(e) が日本語の理由になる。"""\n\n\n# ==========================================================================\n# 局面表現\n# --------------------------------------------------------------------------\n# board[row][col] : row0 = a段 (後手陣の端) 〜 row8 = i段。col0 = 9筋 〜 col8 = 1筋。\n#                   マスの値は None または駒コード (\'P\', \'+P\', \'p\', \'+r\' など。\n#                   大文字=先手、小文字=後手、\'+\'接頭辞=成り駒)。\n# turn            : \'b\' = 先手, \'w\' = 後手\n# hands           : {\'b\': {\'P\': 0, ...}, \'w\': {...}} 駒種は大文字キー\n# move_number     : 次に指す手が何手目か (ply)\n# ==========================================================================\nclass Position:\n    __slots__ = ("board", "turn", "hands", "move_number")\n\n    def __init__(self, board, turn, hands, move_number):\n        self.board = board\n        self.turn = turn\n        self.hands = hands\n        self.move_number = move_number\n\n    def clone(self) -> "Position":\n        return Position(\n            [row[:] for row in self.board],\n            self.turn,\n            {"b": dict(self.hands["b"]), "w": dict(self.hands["w"])},\n            self.move_number,\n        )\n\n\ndef _empty_hands() -> Dict[str, Dict[str, int]]:\n    return {\n        "b": {t: 0 for t in HAND_ORDER},\n        "w": {t: 0 for t in HAND_ORDER},\n    }\n\n\n# ==========================================================================\n# SFEN\n# ==========================================================================\ndef parse_sfen(sfen: str) -> Position:\n    parts = sfen.strip().split()\n    if len(parts) < 3:\n        raise ValueError("SFENの形式が不正です (盤面・手番・持ち駒の3フィールドが必要)")\n    board_part, turn_part, hand_part = parts[0], parts[1], parts[2]\n    move_number = int(parts[3]) if len(parts) >= 4 else 1  # 手数フィールドは省略可 (原仕様)\n\n    rows = board_part.split("/")\n    if len(rows) != 9:\n        raise ValueError("SFENの段数が9ではありません")\n    board: List[List[Optional[str]]] = []\n    for row_str in rows:\n        row: List[Optional[str]] = []\n        i = 0\n        while i < len(row_str):\n            ch = row_str[i]\n            if "1" <= ch <= "9":\n                row.extend([None] * int(ch))\n                i += 1\n            elif ch == "+":\n                if i + 1 >= len(row_str):\n                    raise ValueError("SFENの成り駒表記が不完全です: " + row_str)\n                row.append("+" + row_str[i + 1])\n                i += 2\n            else:\n                row.append(ch)\n                i += 1\n        if len(row) != 9:\n            raise ValueError("SFENの筋の数が9ではありません: " + row_str)\n        board.append(row)\n\n    if turn_part not in ("b", "w"):\n        raise ValueError("手番の指定が不正です: " + turn_part)\n\n    hands = _empty_hands()\n    if hand_part != "-":\n        i = 0\n        while i < len(hand_part):\n            num = ""\n            while i < len(hand_part) and hand_part[i].isdigit():\n                num += hand_part[i]\n                i += 1\n            if i >= len(hand_part):\n                raise ValueError("持ち駒表記が不完全です: " + hand_part)\n            letter = hand_part[i]\n            i += 1\n            side = "b" if letter.isupper() else "w"\n            base = letter.upper()\n            if base not in hands[side]:\n                raise ValueError("持ち駒の駒種が不正です: " + letter)\n            hands[side][base] = int(num) if num else 1\n\n    return Position(board, turn_part, hands, move_number)\n\n\ndef serialize_sfen(pos: Position) -> str:\n    rows = []\n    for row in pos.board:\n        s = ""\n        empty = 0\n        for cell in row:\n            if cell is None:\n                empty += 1\n            else:\n                if empty:\n                    s += str(empty)\n                    empty = 0\n                s += cell\n        if empty:\n            s += str(empty)\n        rows.append(s)\n    hand_s = ""\n    for side in ("b", "w"):\n        for t in HAND_ORDER:\n            n = pos.hands[side][t]\n            if n > 0:\n                hand_s += (str(n) if n > 1 else "") + (t if side == "b" else t.lower())\n    return "%s %s %s %d" % ("/".join(rows), pos.turn, hand_s or "-", pos.move_number)\n\n\n# ==========================================================================\n# マス・駒のユーティリティ\n# ==========================================================================\ndef usi_square_to_rc(sq: str) -> Tuple[int, int]:\n    """\'7g\' -> (row, col)。row = 段(a=0..i=8)、col = 9-筋。"""\n    file_n = int(sq[0])\n    rank = ord(sq[1]) - 97\n    return rank, 9 - file_n\n\n\ndef rc_to_usi_square(row: int, col: int) -> str:\n    return "%d%s" % (9 - col, chr(97 + row))\n\n\ndef owner_of(code: str) -> str:\n    base = code[-1]\n    return "b" if base.isupper() else "w"\n\n\ndef base_type(code: str) -> str:\n    """駒コード -> 成りを外した駒種 (大文字)。\'+p\' -> \'P\'"""\n    return code[-1].upper()\n\n\ndef is_promoted(code: str) -> bool:\n    return code.startswith("+")\n\n\n_PROMOTABLE = {"P", "L", "N", "S", "B", "R"}\n\n\n# ==========================================================================\n# 駒の動きの定義\n# --------------------------------------------------------------------------\n# 先手視点で定義 (dr < 0 が敵陣 = a段方向)。後手は dr の符号を反転。\n# steps = 1マスだけ動ける方向 (桂の跳びも含む)、slides = 走れる方向。\n# ==========================================================================\n_ORTH = ((-1, 0), (1, 0), (0, -1), (0, 1))\n_DIAG = ((-1, -1), (-1, 1), (1, -1), (1, 1))\n_GOLD_STEPS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, 0))\n_KING_STEPS = _ORTH + _DIAG\n\n_SENTE_DEF: Dict[str, Tuple[Tuple[Tuple[int, int], ...], Tuple[Tuple[int, int], ...]]] = {\n    "P": (((-1, 0),), ()),\n    "L": ((), ((-1, 0),)),\n    "N": (((-2, -1), (-2, 1)), ()),\n    "S": (((-1, -1), (-1, 0), (-1, 1), (1, -1), (1, 1)), ()),\n    "G": (_GOLD_STEPS, ()),\n    "K": (_KING_STEPS, ()),\n    "B": ((), _DIAG),\n    "R": ((), _ORTH),\n    "+P": (_GOLD_STEPS, ()),\n    "+L": (_GOLD_STEPS, ()),\n    "+N": (_GOLD_STEPS, ()),\n    "+S": (_GOLD_STEPS, ()),\n    "+B": (_ORTH, _DIAG),   # 馬 = 角の走り + 縦横1マス\n    "+R": (_DIAG, _ORTH),   # 龍 = 飛の走り + 斜め1マス\n}\n\n# 全駒コード (両陣営・成り込み) の steps/slides を事前計算\n_STEPS: Dict[str, FrozenSet[Tuple[int, int]]] = {}\n_SLIDES: Dict[str, FrozenSet[Tuple[int, int]]] = {}\nfor _name, (_steps, _slides) in _SENTE_DEF.items():\n    _plain = _name.lstrip("+")\n    for _side in ("b", "w"):\n        _code = (_name if _side == "b" else _name.replace(_plain, _plain.lower()))\n        _sign = 1 if _side == "b" else -1\n        _STEPS[_code] = frozenset((dr * _sign, dc) for dr, dc in _steps)\n        _SLIDES[_code] = frozenset((dr * _sign, dc) for dr, dc in _slides)\n\n\ndef _find_king(board, side: str) -> Optional[Tuple[int, int]]:\n    target = "K" if side == "b" else "k"\n    for r in range(9):\n        row = board[r]\n        for c in range(9):\n            if row[c] == target:\n                return (r, c)\n    return None\n\n\ndef is_square_attacked(board, row: int, col: int, by_side: str) -> bool:\n    """(row,col) が by_side の駒の利きに入っているか (逆引き走査)。"""\n    # 1マス駒 (桂含む): 攻撃元 = 対象マス - 移動ベクトル\n    for dr, dc in _KING_STEPS + ((-2, -1), (-2, 1), (2, -1), (2, 1)):\n        r, c = row - dr, col - dc\n        if 0 <= r < 9 and 0 <= c < 9:\n            p = board[r][c]\n            if p is not None and owner_of(p) == by_side and (dr, dc) in _STEPS[p]:\n                return True\n    # 走り駒: 対象マスから各方向に伸ばし、最初に当たった駒が逆方向へ走れるか\n    for dr, dc in _KING_STEPS:\n        r, c = row + dr, col + dc\n        while 0 <= r < 9 and 0 <= c < 9:\n            p = board[r][c]\n            if p is not None:\n                if owner_of(p) == by_side and (-dr, -dc) in _SLIDES[p]:\n                    return True\n                break\n            r += dr\n            c += dc\n    return False\n\n\ndef is_in_check(pos: Position, side: str) -> bool:\n    king = _find_king(pos.board, side)\n    if king is None:\n        return False  # 玉のないテスト局面では王手なし扱い\n    return is_square_attacked(pos.board, king[0], king[1], "b" if side == "w" else "w")\n\n\n# ==========================================================================\n# 成り・打ちの静的規則\n# ==========================================================================\ndef _in_promo_zone(side: str, row: int) -> bool:\n    return row <= 2 if side == "b" else row >= 6\n\n\ndef _must_promote(side: str, base: str, dst_row: int) -> bool:\n    """不成だと行き所のない駒になる場合 True。"""\n    if base in ("P", "L"):\n        return dst_row == 0 if side == "b" else dst_row == 8\n    if base == "N":\n        return dst_row <= 1 if side == "b" else dst_row >= 7\n    return False\n\n\ndef _drop_forbidden_square(side: str, base: str, row: int) -> bool:\n    """行き所のないマスへの打ちなら True。"""\n    return _must_promote(side, base, row)\n\n\ndef _nifu(board, side: str, col: int) -> bool:\n    """その筋に自分の不成の歩があるか。"""\n    pawn = "P" if side == "b" else "p"\n    for r in range(9):\n        if board[r][col] == pawn:\n            return True\n    return False\n\n\n# ==========================================================================\n# 指し手の解析と make/unmake\n# ==========================================================================\ndef _parse_usi_move(move: str):\n    """\n    戻り値:\n      ("drop", 駒種大文字, (row,col))\n      ("board", (src_row,src_col), (dst_row,dst_col), promote: bool)\n    """\n    n = len(move)\n    if n == 4 and move[1] == "*":\n        piece = move[0]\n        if piece not in _PROMOTABLE and piece != "G":\n            raise IllegalMoveError("打てる駒種ではありません: " + move[0])\n        f, r = move[2], move[3]\n        if not ("1" <= f <= "9" and "a" <= r <= "i"):\n            raise IllegalMoveError("指し手の形式を解釈できません: " + move)\n        return ("drop", piece, usi_square_to_rc(move[2:4]))\n    if n in (4, 5):\n        f1, r1, f2, r2 = move[0], move[1], move[2], move[3]\n        if ("1" <= f1 <= "9" and "a" <= r1 <= "i" and "1" <= f2 <= "9" and "a" <= r2 <= "i"):\n            promote = (n == 5)\n            if promote and move[4] != "+":\n                raise IllegalMoveError("指し手の形式を解釈できません: " + move)\n            return ("board", usi_square_to_rc(move[0:2]), usi_square_to_rc(move[2:4]), promote)\n    raise IllegalMoveError("指し手の形式を解釈できません: " + move)\n\n\ndef _make(pos: Position, parsed):\n    """局面を破壊的に進め、_unmake 用の復元情報を返す。合法性は確認しない。"""\n    board = pos.board\n    side = pos.turn\n    if parsed[0] == "drop":\n        _, piece, (r, c) = parsed\n        board[r][c] = piece if side == "b" else piece.lower()\n        pos.hands[side][piece] -= 1\n        undo = ("drop", piece, (r, c))\n    else:\n        _, (sr, sc), (dr_, dc_), promote = parsed\n        moved = board[sr][sc]\n        captured = board[dr_][dc_]\n        placed = ("+" + moved) if promote else moved\n        board[dr_][dc_] = placed\n        board[sr][sc] = None\n        if captured is not None:\n            pos.hands[side][base_type(captured)] += 1\n        undo = ("board", (sr, sc), (dr_, dc_), moved, captured)\n    pos.turn = "w" if side == "b" else "b"\n    pos.move_number += 1\n    return undo\n\n\ndef _unmake(pos: Position, undo) -> None:\n    pos.turn = "w" if pos.turn == "b" else "b"\n    pos.move_number -= 1\n    side = pos.turn\n    board = pos.board\n    if undo[0] == "drop":\n        _, piece, (r, c) = undo\n        board[r][c] = None\n        pos.hands[side][piece] += 1\n    else:\n        _, (sr, sc), (dr_, dc_), moved, captured = undo\n        board[sr][sc] = moved\n        board[dr_][dc_] = captured\n        if captured is not None:\n            pos.hands[side][base_type(captured)] -= 1\n\n\n# ==========================================================================\n# 疑似合法手生成 (自玉への王手放置と打ち歩詰めは含めて生成し、後段で除外)\n# ==========================================================================\ndef _pseudo_board_moves(pos: Position):\n    board = pos.board\n    side = pos.turn\n    for sr in range(9):\n        for sc in range(9):\n            p = board[sr][sc]\n            if p is None or owner_of(p) != side:\n                continue\n            base = base_type(p)\n            promoted = is_promoted(p)\n            dests: List[Tuple[int, int]] = []\n            for dr, dc in _STEPS[p]:\n                r, c = sr + dr, sc + dc\n                if 0 <= r < 9 and 0 <= c < 9:\n                    q = board[r][c]\n                    # 空きマス、または玉以外の敵駒へのみ動ける (玉は取れない駒:\n                    # 相手玉が取れる局面は直前の手が王手放置だった非正規局面)\n                    if q is None or (owner_of(q) != side and base_type(q) != "K"):\n                        dests.append((r, c))\n            for dr, dc in _SLIDES[p]:\n                r, c = sr + dr, sc + dc\n                while 0 <= r < 9 and 0 <= c < 9:\n                    q = board[r][c]\n                    if q is None:\n                        dests.append((r, c))\n                    else:\n                        if owner_of(q) != side and base_type(q) != "K":\n                            dests.append((r, c))\n                        break\n                    r += dr\n                    c += dc\n            src = rc_to_usi_square(sr, sc)\n            for r, c in dests:\n                dst = rc_to_usi_square(r, c)\n                can_promote = (\n                    not promoted\n                    and base in _PROMOTABLE\n                    and (_in_promo_zone(side, sr) or _in_promo_zone(side, r))\n                )\n                must = (not promoted) and _must_promote(side, base, r)\n                if must:\n                    yield ("board", (sr, sc), (r, c), True), src + dst + "+"\n                else:\n                    yield ("board", (sr, sc), (r, c), False), src + dst\n                    if can_promote:\n                        yield ("board", (sr, sc), (r, c), True), src + dst + "+"\n\n\ndef _pseudo_drop_moves(pos: Position):\n    board = pos.board\n    side = pos.turn\n    for piece in HAND_ORDER:\n        if pos.hands[side][piece] <= 0:\n            continue\n        for r in range(9):\n            if _drop_forbidden_square(side, piece, r):\n                continue\n            for c in range(9):\n                if board[r][c] is not None:\n                    continue\n                if piece == "P" and _nifu(board, side, c):\n                    continue\n                yield ("drop", piece, (r, c)), piece + "*" + rc_to_usi_square(r, c)\n\n\ndef _pawn_drop_is_mate(pos: Position, parsed) -> bool:\n    """\n    歩を打った直後の局面 (pos は打った後・相手番) が詰みかどうか。\n    打った歩による王手は玉に隣接した王手なので、相手は合い駒 (打ち駒) で\n    受けることができない。したがって相手の受けは盤上の手 (玉移動・歩の除去)\n    に限られ、相手側の打ち歩詰め規則を再帰的に考慮する必要はない。\n    """\n    opponent = pos.turn  # _make 後なので手番は相手\n    if not is_in_check(pos, opponent):\n        return False  # 王手ですらなければ詰みではない\n    for parsed2, _ in _pseudo_board_moves(pos):\n        undo2 = _make(pos, parsed2)\n        ok = not is_in_check(pos, opponent)\n        _unmake(pos, undo2)\n        if ok:\n            return False\n    return True\n\n\n# ==========================================================================\n# 公開API\n# ==========================================================================\ndef legal_moves(pos: Position) -> List[str]:\n    """現局面の合法手 (USI表記) を全て返す。打ち歩詰め・王手放置は除外済み。"""\n    work = pos.clone()\n    side = work.turn\n    result: List[str] = []\n    for parsed, usi in _pseudo_board_moves(work):\n        undo = _make(work, parsed)\n        if not is_in_check(work, side):\n            result.append(usi)\n        _unmake(work, undo)\n    for parsed, usi in _pseudo_drop_moves(work):\n        undo = _make(work, parsed)\n        ok = not is_in_check(work, side)\n        if ok and parsed[1] == "P" and _pawn_drop_is_mate(work, parsed):\n            ok = False\n        _unmake(work, undo)\n        if ok:\n            result.append(usi)\n    return result\n\n\ndef validate_move(pos: Position, move: str) -> None:\n    """\n    合法なら何もしない。非合法なら IllegalMoveError (日本語の理由付き) を送出。\n    """\n    parsed = _parse_usi_move(move)\n    board = pos.board\n    side = pos.turn\n\n    if parsed[0] == "drop":\n        _, piece, (r, c) = parsed\n        if pos.hands[side][piece] <= 0:\n            raise IllegalMoveError("持ち駒にありません: " + piece)\n        if board[r][c] is not None:\n            raise IllegalMoveError("打とうとしたマスに既に駒があります")\n        if _drop_forbidden_square(side, piece, r):\n            raise IllegalMoveError("行き所のないマスには打てません")\n        if piece == "P" and _nifu(board, side, c):\n            raise IllegalMoveError("二歩です")\n        work = pos.clone()\n        undo = _make(work, parsed)\n        if is_in_check(work, side):\n            raise IllegalMoveError("王手放置になります (自玉に相手の利きが残ります)")\n        if piece == "P" and _pawn_drop_is_mate(work, parsed):\n            raise IllegalMoveError("打ち歩詰めです")\n        return\n\n    _, (sr, sc), (dr_, dc_), promote = parsed\n    p = board[sr][sc]\n    if p is None:\n        raise IllegalMoveError("移動元(%s)に駒がありません" % rc_to_usi_square(sr, sc))\n    if owner_of(p) != side:\n        raise IllegalMoveError("手番ではない側の駒です")\n    q = board[dr_][dc_]\n    if q is not None and owner_of(q) == side:\n        raise IllegalMoveError("移動先に自分の駒があります")\n    if q is not None and base_type(q) == "K":\n        raise IllegalMoveError(\n            "玉を取る手は指せません (相手玉が取れる局面は、直前の手が王手放置だった非正規局面です)")\n\n    # 動きの規則と経路\n    reachable = False\n    vec = (dr_ - sr, dc_ - sc)\n    if vec in _STEPS[p]:\n        reachable = True\n    else:\n        for ddr, ddc in _SLIDES[p]:\n            # 方向が一致するか (縦横斜めの整数倍)\n            steps_n = None\n            if ddr != 0 and ddc != 0:\n                if vec[0] % ddr == 0 and vec[1] % ddc == 0:\n                    n1, n2 = vec[0] // ddr, vec[1] // ddc\n                    if n1 == n2 and n1 >= 1:\n                        steps_n = n1\n            elif ddr != 0:\n                if vec[1] == 0 and vec[0] % ddr == 0 and vec[0] // ddr >= 1:\n                    steps_n = vec[0] // ddr\n            else:\n                if vec[0] == 0 and vec[1] % ddc == 0 and vec[1] // ddc >= 1:\n                    steps_n = vec[1] // ddc\n            if steps_n is None:\n                continue\n            blocked = False\n            r, c = sr + ddr, sc + ddc\n            for _ in range(steps_n - 1):\n                if board[r][c] is not None:\n                    blocked = True\n                    break\n                r += ddr\n                c += ddc\n            if blocked:\n                raise IllegalMoveError("駒の利きが他の駒に遮られています")\n            reachable = True\n            break\n    if not reachable:\n        raise IllegalMoveError("その駒の動きでは移動できないマスです")\n\n    base = base_type(p)\n    if promote:\n        if is_promoted(p):\n            raise IllegalMoveError("既に成っている駒です")\n        if base not in _PROMOTABLE:\n            raise IllegalMoveError("この駒は成れません")\n        if not (_in_promo_zone(side, sr) or _in_promo_zone(side, dr_)):\n            raise IllegalMoveError("敵陣が絡まない移動では成れません")\n    else:\n        if (not is_promoted(p)) and _must_promote(side, base, dr_):\n            raise IllegalMoveError("行き所のない駒になるため成りが必須です")\n\n    work = pos.clone()\n    _make(work, parsed)\n    if is_in_check(work, side):\n        raise IllegalMoveError("王手放置になります (自玉に相手の利きが残ります)")\n\n\ndef apply_move(pos: Position, move: str, validate: bool = True) -> Position:\n    """合法性を検証した上で、指した後の新しい Position を返す (pos は変更しない)。"""\n    if validate:\n        validate_move(pos, move)\n    parsed = _parse_usi_move(move)\n    new_pos = pos.clone()\n    _make(new_pos, parsed)\n    return new_pos\n\n\ndef is_checkmate(pos: Position) -> bool:\n    """手番側が詰んでいるか (王手されていて合法手なし)。"""\n    return is_in_check(pos, pos.turn) and len(legal_moves(pos)) == 0\n\n\ndef parse_position_command(tokens: List[str]) -> Position:\n    """\n    USI の position コマンドの引数 (positionを除いたトークン列) から局面を作る。\n    例: ["startpos", "moves", "7g7f", "3c3d"]\n        ["sfen", "<盤面>", "b", "-", "1", "moves", "7g7f"]\n    """\n    if not tokens:\n        raise ValueError("position コマンドの引数がありません")\n    idx = 0\n    if tokens[0] == "startpos":\n        pos = parse_sfen(STARTPOS_SFEN)\n        idx = 1\n    elif tokens[0] == "sfen":\n        if "moves" in tokens:\n            m = tokens.index("moves")\n            sfen_tokens, idx = tokens[1:m], m\n        else:\n            sfen_tokens, idx = tokens[1:], len(tokens)\n        pos = parse_sfen(" ".join(sfen_tokens))\n    else:\n        raise ValueError("position の形式が不正です: " + " ".join(tokens))\n    if idx < len(tokens) and tokens[idx] == "moves":\n        for mv in tokens[idx + 1:]:\n            pos = apply_move(pos, mv, validate=True)\n    return pos\n\n\ndef position_repetition_key(pos: Position) -> str:\n    """千日手判定用の局面キー (盤面・手番・持ち駒。手数は含めない)。"""\n    return " ".join(serialize_sfen(pos).split()[0:3])\n\n\ndef is_forbidden_by_repetition(history_keys: List[str],\n                               history_checks: List[bool],\n                               pos: Position, move: str) -> bool:\n    """\n    連続王手の千日手 (指した側の反則負け) を move が完成させるなら\n    True。エンジンの責務「反則になる手をそもそも指さない」の履歴系\n    判定 (仕様 2026-08-27)。\n\n    history_keys   : 開始局面から現局面までの各局面のキー\n                     (position_repetition_key、現局面を含む)\n    history_checks : 各指し手が王手だったか (history_keys より1つ短い:\n                     手 i は局面 i から局面 i+1 への着手)\n    pos, move      : 現局面と、指そうとしている手 (合法前提)\n\n    判定: move 後の局面キーが履歴中に既に3回現れており (=今回で4回目、\n    千日手成立)、かつ最初の出現以降の「指した側の手」がすべて王手で\n    ある場合に True (連続王手の千日手は王手を掛け続けた側の負け)。\n    """\n    nxt = apply_move(pos, move, validate=False)\n    key = position_repetition_key(nxt)\n    occurrences = [i for i, k in enumerate(history_keys) if k == key]\n    if len(occurrences) < 3:\n        return False\n    first = occurrences[0]\n    # 最初の出現局面から今回の move まで、指した側の手は\n    # history_checks[first], [first+2], ... と move 自身。\n    my_checks = history_checks[first::2]\n    if not all(my_checks):\n        return False\n    return is_in_check(nxt, nxt.turn)  # move 自身も王手であること\n\n\ndef perft(pos: Position, depth: int) -> int:\n    """合法手生成の検証用: depth 手先までのゲーム木の葉ノード数。"""\n    if depth == 0:\n        return 1\n    moves = legal_moves(pos)\n    if depth == 1:\n        return len(moves)\n    total = 0\n    for mv in moves:\n        nxt = apply_move(pos, mv, validate=False)\n        total += perft(nxt, depth - 1)\n    return total\n\n\n# ==========================================================================\n# 自己テスト\n# ==========================================================================\ndef _self_test(full: bool = False) -> None:\n    import time\n\n    def check(label, actual, expected):\n        status = "OK " if actual == expected else "FAIL"\n        print("%s %s: %r (期待値 %r)" % (status, label, actual, expected))\n        if actual != expected:\n            raise SystemExit("自己テスト失敗: " + label)\n\n    def expect_illegal(label, sfen, move, reason_part):\n        pos = parse_sfen(sfen)\n        try:\n            validate_move(pos, move)\n        except IllegalMoveError as e:\n            ok = reason_part in str(e)\n            print("%s %s -> %s" % ("OK " if ok else "FAIL", label, e))\n            if not ok:\n                raise SystemExit("自己テスト失敗 (理由が想定と異なる): " + label)\n            return\n        raise SystemExit("自己テスト失敗 (非合法のはずの手が通った): " + label)\n\n    # --- SFEN 往復 ---\n    for sfen in [\n        STARTPOS_SFEN,\n        "R8/2K1S1SSk/4B4/9/9/9/9/9/1L1L1L3 b RBGSNLP3g3n17p 1",\n        "8l/1l+R2P3/p2pBG1pp/kps1p4/Nn1P2G2/P1P1P2PP/1PS6/1KSG3+r1/LN2+p3L w Sbgn3p 124",\n    ]:\n        check("SFEN往復 " + sfen[:24] + "...", serialize_sfen(parse_sfen(sfen)), sfen)\n\n    # --- perft (基準値: TalkChess/やねうら王ブログ/merom686/ak11 の一致値) ---\n    start = parse_sfen(STARTPOS_SFEN)\n    t0 = time.time()\n    check("perft(1)", perft(start, 1), 30)\n    check("perft(2)", perft(start, 2), 900)\n    check("perft(3)", perft(start, 3), 25470)\n    print("    (perft 1-3 所要 %.1f 秒)" % (time.time() - t0))\n    if full:\n        t0 = time.time()\n        check("perft(4)", perft(start, 4), 719731)\n        print("    (perft 4 所要 %.1f 秒)" % (time.time() - t0))\n\n    # --- 最多合法手局面 (証明済みの593手) ---\n    p593 = parse_sfen("R8/2K1S1SSk/4B4/9/9/9/9/9/1L1L1L3 b RBGSNLP3g3n17p 1")\n    check("最多合法手局面", len(legal_moves(p593)), 593)\n\n    # --- 個別ルール ---\n    # 二歩\n    expect_illegal("二歩", "4k4/9/9/9/9/4P4/9/9/4K4 b P 1", "P*5e", "二歩")\n    # 成り歩(と金)は二歩に数えない\n    pos = parse_sfen("4k4/9/9/9/9/4+P4/9/9/4K4 b P 1")\n    validate_move(pos, "P*5e")\n    print("OK と金がある筋への歩打ちは二歩ではない")\n    # 打ち歩詰め (5aの玉、4a/6aは自駒の香でふさがれ、5cの金が5b/4b/6bをカバー)\n    expect_illegal("打ち歩詰め", "3lkl3/9/4G4/9/9/9/9/9/4K4 b P 1", "P*5b", "打ち歩詰め")\n    # 王手になるが詰みではない歩打ちは合法 (4aが空いて逃げられる)\n    pos = parse_sfen("3lk4/9/4G4/9/9/9/9/9/4K4 b P 1")\n    validate_move(pos, "P*5b")\n    print("OK 詰みでない歩打ち王手は合法")\n    # 行き所のない駒 (打ち)\n    expect_illegal("最奥段への歩打ち", "4k4/9/9/9/9/9/9/9/4K4 b P 1", "P*1a", "行き所のない")\n    expect_illegal("奥2段目への桂打ち", "4k4/9/9/9/9/9/9/9/4K4 b N 1", "N*5b", "行き所のない")\n    # 強制成り (移動)\n    expect_illegal("最奥段への歩の不成", "8k/4P4/9/9/9/9/9/9/4K4 b - 1", "5b5a", "成りが必須")\n    pos = parse_sfen("8k/4P4/9/9/9/9/9/9/4K4 b - 1")\n    validate_move(pos, "5b5a+")\n    print("OK 最奥段への歩は成りなら合法")\n    # 敵陣が絡まない成り\n    expect_illegal("敵陣外での成り", STARTPOS_SFEN, "9i9h+", "敵陣")\n    # 駒の動きの規則\n    expect_illegal("歩の2マス移動", STARTPOS_SFEN, "7g7e", "動きでは移動できない")\n    # 走り駒の遮り\n    expect_illegal("飛車の経路遮り", "4k4/9/9/9/4p4/9/4P4/4R4/4K4 b - 1", "5h5d", "遮られて")\n    # 王手放置 (ピン)\n    expect_illegal("ピンされた駒の移動", "4r4/9/9/9/4G4/9/9/9/4K4 b - 1", "5e4e", "王手放置")\n    # ピンの線上の移動は合法\n    pos = parse_sfen("4r4/9/9/9/4G4/9/9/9/4K4 b - 1")\n    validate_move(pos, "5e5d")\n    print("OK ピンの線上の前進は合法")\n    # 王手を放置する無関係な手\n    expect_illegal("王手放置", "4r4/9/9/9/9/9/9/8G/4K4 b - 1", "1h1g", "王手放置")\n    # (桂の跳び越えは perft 値の一致により検証される)\n\n    print("\\n全テスト合格")\n\n\nif __name__ == "__main__":\n    _self_test(full="--full" in sys.argv)\n'
exec(compile(_RULES_SRC, "coralia_shogi_rules_v0_4_0(embedded)", "exec"), R.__dict__)


# ==================================================================== KI2 の一手表記 (x_blindfold_tsume.py 2026-10-23.1 の逐語。先後の記号は呼び出し側が選ぶ)
_USI_MOVE_RE = re.compile(r"^(?:[1-9][a-i][1-9][a-i]\+?|[RBGSNLP]\*[1-9][a-i])$")
_KI2_FILES = "９８７６５４３２１"          # col 0 (9筋) → col 8 (1筋)
_KI2_RANKS = "一二三四五六七八九"          # row 0 (一段目) → row 8
_KI2_NAMES = {"K": "玉", "R": "飛", "B": "角", "G": "金", "S": "銀", "N": "桂", "L": "香", "P": "歩",
              "+R": "竜", "+B": "馬", "+S": "成銀", "+N": "成桂", "+L": "成香", "+P": "と"}
_KI2_PROMOTABLE = set("PLNSBR")


def _ki2_name(code):
    return _KI2_NAMES[("+" + code[-1].upper()) if code.startswith("+") else code.upper()]


def _ki2_reaches(board, sr, sc, dr, dc, code):
    vec = (dr - sr, dc - sc)
    if vec in R._STEPS[code]:
        return True
    for ddr, ddc in R._SLIDES[code]:
        r, c = sr + ddr, sc + ddc
        while 0 <= r < 9 and 0 <= c < 9:
            if (r, c) == (dr, dc):
                return True
            if board[r][c] is not None:
                break
            r += ddr
            c += ddc
    return False


def _ki2_others(board, code, dr, dc, exclude):
    return [(r, c) for r in range(9) for c in range(9)
            if board[r][c] == code and (r, c) != exclude and _ki2_reaches(board, r, c, dr, dc, code)]


def _ki2_modifier(board, code, sr, sc, dr, dc, side):
    others = _ki2_others(board, code, dr, dc, (sr, sc))
    if not others:
        return ""
    sign = 1 if side == "b" else -1

    def vdir(r, c):
        d = (dr - r) * sign
        return -1 if d < 0 else (1 if d > 0 else 0)

    def hdir(r, c):
        d = (dc - c) * sign
        return 1 if d > 0 else (-1 if d < 0 else 0)
    my_v, my_h = vdir(sr, sc), hdir(sr, sc)
    h_same = [hdir(r, c) for r, c in others if vdir(r, c) == my_v]
    v_same = [vdir(r, c) for r, c in others if hdir(r, c) == my_h]
    ret = ""
    used_straight = False
    if h_same:
        if code.upper() in ("+R", "+B"):
            if my_h == -1 or (my_h == 0 and h_same[0] == 1):
                ret += "右"
            elif my_h == 1 or (my_h == 0 and h_same[0] == -1):
                ret += "左"
        else:
            if my_h == -1:
                ret += "右"
            elif my_h == 0:
                ret += "直"
                used_straight = True
            else:
                ret += "左"
    if not used_straight and (v_same or (not h_same and others)):
        ret += {1: "引", 0: "寄", -1: "上"}[my_v]
    return ret


def usi_to_ki2(pos, usi: str, prev_dest=None, marks=("▲", "△")) -> str:
    """手番側の一手 (USI) を KI2 表記にする。marks は (先手, 後手) の記号。"""
    board = pos.board
    side = pos.turn
    if not _USI_MOVE_RE.match(usi):
        raise ValueError("USI の指し手ではありません: " + usi)
    mark = marks[0] if side == "b" else marks[1]
    if "*" in usi:
        piece = usi[0] if side == "b" else usi[0].lower()
        dr, dc = R.usi_square_to_rc(usi[2:4])
        if board[dr][dc] is not None:
            raise ValueError("打つ地点に駒があります: " + usi)
        text = mark + _KI2_FILES[dc] + _KI2_RANKS[dr] + _ki2_name(piece)
        if _ki2_others(board, piece, dr, dc, None):
            text += "打"
        return text
    sr, sc = R.usi_square_to_rc(usi[0:2])
    dr, dc = R.usi_square_to_rc(usi[2:4])
    promote = usi.endswith("+")
    code = board[sr][sc]
    if code is None or R.owner_of(code) != side:
        raise ValueError("移動元に手番側の駒がありません: " + usi)
    if not _ki2_reaches(board, sr, sc, dr, dc, code):
        raise ValueError("その駒は到達地点に動けません: " + usi)
    if prev_dest is not None and usi[2:4] == prev_dest:
        text = mark + "同　" + _ki2_name(code)
    else:
        text = mark + _KI2_FILES[dc] + _KI2_RANKS[dr] + _ki2_name(code)
    text += _ki2_modifier(board, code, sr, sc, dr, dc, side)
    base = R.base_type(code)
    in_zone = (sr <= 2 or dr <= 2) if side == "b" else (sr >= 6 or dr >= 6)
    if promote:
        text += "成"
    elif not R.is_promoted(code) and base in _KI2_PROMOTABLE and in_zone:
        text += "不成"
    return text


def line_to_ki2(pos, pv, marks):
    """手順 pv を KI2 表記の一覧にする。"""
    out = []
    prev = None
    p = pos
    for mv in pv:
        out.append(usi_to_ki2(p, mv, prev, marks))
        prev = mv[2:4]
        p = R.apply_move(p, mv, validate=False)
    return out




# ================================================================ tuyouraou_match.py 2026-12-09.1 から逐語 (進捗、エンジン)
# ---------------------------------------------------------------- 進捗
# 進捗の表示。1 秒ごとに 1 行を書き換える。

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
        self.n = 0
        self.note = ""
        self.note_since = time.monotonic()
        self.active = True
        import threading
        self._lock = threading.Lock()
        # 長い処理の途中でも経過時間が進んで見えるように、別スレッドで 1 秒ごとに描き直す
        threading.Thread(target=self._heartbeat, daemon=True).start()

    def _heartbeat(self):
        while self.active:
            time.sleep(1.0)
            if self.active and self.width:
                with self._lock:
                    self._draw()

    def set_note(self, note: str) -> None:
        if note != self.note:
            self.note = note
            self.note_since = time.monotonic()

    def _draw(self) -> None:
        now = time.monotonic()
        self.last_draw = now
        elapsed = now - self.start
        rate = self.n / elapsed if elapsed > 0 else 0.0
        pct = (self.n / self.total * 100.0) if self.total else 100.0
        eta = (self.total - self.n) / rate if rate > 0 else 0.0
        line = (f"{self.label} {self.n}/{self.total} ({pct:5.1f}%) "
                f"{rate:7.1f}/s  elapsed {_hms(elapsed)}  ETA {_hms(eta)}")
        if self.note:
            line += f"  {self.note} ({int(now - self.note_since)}s)"
        pad = max(self.width - _dw(line), 0)      # 表示幅で差分を埋める
        self.width = _dw(line)
        self.stream.write("\r" + line + " " * pad)
        self.stream.flush()

    def update(self, n: int, note: str = "") -> None:
        with self._lock:
            self.n = n
            self.set_note(note)
            now = time.monotonic()
            if n < self.total and (now - self.last_draw) < self.interval:
                return
            self._draw()

    def done(self) -> None:
        self.active = False
        with self._lock:
            if self.width:
                self.stream.write("\n")
                self.stream.flush()
                self.width = 0

    def clear(self) -> None:
        with self._lock:
            if self.width:
                self.stream.write("\r" + " " * self.width + "\r")
                self.stream.flush()
                self.width = 0
                self.last_draw = 0.0


def say(progress, text: str) -> None:
    """進捗の行を消してから 1 行を出す (進捗の行と混ざらないように)。"""
    if progress is not None:
        progress.clear()
    print(text, flush=True)


# ---------------------------------------------------------------- エンジン (USI)

class EngineDead(Exception):
    pass


class Engine:
    def __init__(self, key: str, threads: int, hash_mb: int, max_plies: int, log_path: Path):
        self.key = key
        self.name = ENGINES[key]["name"]
        path = ENGINES[key]["path"]
        self.log = open(log_path, "a", encoding="utf-8")
        # エンジンは自分のフォルダの eval/ を読むので、カレントフォルダをエンジンのフォルダにして起動する
        self.proc = subprocess.Popen([str(path.resolve())], cwd=str(path.parent), stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=self.log, text=True, encoding="utf-8",
                                     errors="replace", bufsize=1)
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
            "USI_OwnBook": "false",          # 定跡を使わない
            "BookFile": "no_book",
            "NetworkDelay": 0,               # go movetime の時間をそのまま使わせる (通信の遅れの見込みを引かせない)
            "NetworkDelay2": 0,
            "MaxMovesToDraw": max_plies,     # 引き分けの手数を、このスクリプトと同じにする
            "EnteringKingRule": "CSARule27",
            "MultiPV": 1,
        }
        self.settings = {}
        for name, value in settings.items():
            if name in options:
                self.send(f"setoption name {name} value {value}")
                self.settings[name] = value
        self.send("isready")
        list(self._until(lambda s: s == "readyok", 300.0))

    def _reader(self):
        for raw in self.proc.stdout:
            self.lines.put(raw.rstrip("\r\n"))
        self.lines.put(None)

    def send(self, cmd: str) -> None:
        try:
            self.proc.stdin.write(cmd + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise EngineDead(f"{self.name}: 書き込めない ({exc})")

    def _until(self, stop, timeout: float):
        """stop(行) が真になるまでの行を返す (その行も含む)。timeout 秒で EngineDead。"""
        end = time.monotonic() + timeout
        while True:
            rest = end - time.monotonic()
            if rest <= 0:
                raise EngineDead(f"{self.name}: {timeout:.0f} 秒待っても応答が無い")
            try:
                line = self.lines.get(timeout=rest)
            except queue.Empty:
                continue
            if line is None:
                raise EngineDead(f"{self.name}: 終了した (終了コード {self.proc.poll()})")
            yield line
            if stop(line):
                return

    def think(self, moves: list, go: dict):
        """局面を送って考えさせ、(bestmove, 最後の info の辞書, かかった秒数) を返す。
        go は {"movetime": ミリ秒} か {"nodes": ノード数}。"""
        self.send("position startpos" + (" moves " + " ".join(moves) if moves else ""))
        start = time.monotonic()
        if "nodes" in go:
            self.send(f"go nodes {go['nodes']}")
            expect = go["nodes"] / SLOW_NPS          # 考え終わるはずの秒数の、遅めの見積もり
        else:
            self.send(f"go movetime {go['movetime']}")
            expect = go["movetime"] / 1000.0
        info = {}
        best = None
        stopped = False
        while best is None:
            limit = expect + (DEAD_GRACE if stopped else STOP_GRACE)
            try:
                for line in self._until(lambda s: s.startswith("bestmove"), limit):
                    if line.startswith("info ") and " pv " in line and " score " in line:
                        info = parse_info(line)
                    elif line.startswith("bestmove"):
                        best = line.split()[1] if len(line.split()) > 1 else "resign"
            except EngineDead:
                if stopped or self.proc.poll() is not None:
                    raise
                self.send("stop")
                stopped = True
        return best, info, time.monotonic() - start

    def new_game(self):
        self.send("usinewgame")

    def game_over(self, result: str):
        self.send(f"gameover {result}")

    def quit(self):
        try:
            self.send("quit")
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()
        self.log.close()


def parse_info(line: str) -> dict:
    tk = line.split()
    out = {}
    i = 1
    while i < len(tk):
        t = tk[i]
        if t == "score" and i + 2 < len(tk):
            out["kind"], out["value"] = tk[i + 1], tk[i + 2]
            i += 3
        elif t == "nodes" and i + 1 < len(tk):
            out["nodes"] = tk[i + 1]
            i += 2
        elif t == "pv":
            out["pv"] = tk[i + 1:]
            break
        else:
            i += 1
    return out


def csa_eval(info: dict, mover_is_black: bool):
    """info の評価値を、先手から見た整数にする。評価値が無ければ None。"""
    if "kind" not in info:
        return None
    try:
        if info["kind"] == "cp":
            v = int(info["value"])
        elif info["kind"] == "mate":
            raw = info["value"]
            n = int(raw.lstrip("+-")) if raw.lstrip("+-").isdigit() else 0
            v = (MATE_VALUE - n) * (-1 if raw.startswith("-") else 1)
        else:
            return None
    except ValueError:
        return None
    return v if mover_is_black else -v




# ---------------------------------------------------------------- KIF (柿木の kif_format.html の書き方)

NAME_KEYS = ("先手", "後手", "下手", "上手", "先手省略名", "後手省略名")
# 仕様の見出しの語 (対局者名と対局の情報)。1 行にまとまった貼り付けで、値の終わりを見つけるのに使う
HEADER_KEYS = ("開始日時", "対局日", "終了日時", "棋戦", "戦型", "表題", "持ち時間", "秒読み", "消費時間",
               "場所", "掲載", "備考", "記録係", "手合割") + NAME_KEYS
ZEN_FILES = "１２３４５６７８９"
KAN_RANKS = "一二三四五六七八九"
DROP_LETTER = {"歩": "P", "香": "L", "桂": "N", "銀": "S", "金": "G", "角": "B", "飛": "R"}
MOVE_RE = re.compile(
    r"(?<![0-9])([0-9]{1,4})[ 　\t]+"
    r"(?:(同)[ 　]*|([１-９])([一二三四五六七八九]))"
    r"(成香|成桂|成銀|[歩香桂銀金角飛玉王と杏圭全馬龍竜])"
    r"(不成|打|成)?"
    r"(?:\(([1-9])([1-9])\))?")


class KifError(Exception):
    pass


def header_values(text: str, key: str) -> list:
    """見出し「key：値」の値を全部返す。改行があれば行末まで、無ければ次の空白か次の見出しまで。"""
    keys = sorted(HEADER_KEYS, key=len, reverse=True)
    out = []
    for m in re.finditer(re.escape(key) + r"：", text):
        rest = text[m.end():]
        end = len(rest)
        nl = rest.find("\n")
        if nl >= 0:
            end = nl
        else:
            sp = re.search(r"[ 　\t]", rest)
            if sp:
                end = sp.start()
        for k in keys:
            pos = rest.find(k + "：", 0, end)
            if pos >= 0:
                end = min(end, pos)
        cut = rest.find("手数----", 0, end)
        if cut >= 0:
            end = cut
        out.append(rest[:end].strip())
    return out


def check_names(text: str) -> dict:
    """対局者名を確かめる。Coralia と 対戦相手 以外があれば KifError (名前そのものは出さない)。"""
    names = {}
    for key in NAME_KEYS:
        values = header_values(text, key)
        for v in values:
            if v not in ALLOWED_NAMES:
                raise KifError(f"「{key}：」の名前が {' / '.join(ALLOWED_NAMES)} のどちらでもありません。"
                               f"相手の名前を「対戦相手」に直してから貼り付けてください。")
        if values:
            names[key] = values[0]
    black = names.get("先手", names.get("下手"))
    white = names.get("後手", names.get("上手"))
    if black is None or white is None:
        raise KifError("「先手：」と「後手：」の行が見つかりません。")
    if OWN_NAME not in (black, white):
        raise KifError(f"先手にも後手にも {OWN_NAME} がいません。")
    return {"black": black, "white": white}


def parse_kif(text: str) -> dict:
    """KIF の文字列から、見出しと指し手 (USI) を読む。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    names = check_names(text)
    handicap = header_values(text, "手合割")
    if handicap and handicap[0] != "平手":
        raise KifError(f"手合割が平手ではありません ({handicap[0]})。平手の対局だけを解析します。")
    cut = text.find("変化：")
    body = text if cut < 0 else text[:cut]
    pos = R.parse_sfen(R.STARTPOS_SFEN)
    moves = []
    prev_dest = None
    expect = 1
    for m in MOVE_RE.finditer(body):
        if int(m.group(1)) != expect:
            continue
        same, zf, kr, piece, deco, sf, sr = m.groups()[1:]
        if same:
            if prev_dest is None:
                raise KifError(f"{expect} 手目: 「同」の前の手がありません。")
            dest = prev_dest
        else:
            dest = f"{ZEN_FILES.index(zf) + 1}{chr(ord('a') + KAN_RANKS.index(kr))}"
        if deco == "打":
            if piece not in DROP_LETTER:
                raise KifError(f"{expect} 手目: 打てない駒です ({piece})。")
            usi = f"{DROP_LETTER[piece]}*{dest}"
        else:
            if sf is None:
                raise KifError(f"{expect} 手目: 移動元 (xy) が書かれていません。")
            usi = f"{sf}{chr(ord('a') + int(sr) - 1)}{dest}" + ("+" if deco == "成" else "")
        try:
            pos = R.apply_move(pos, usi, validate=True)
        except R.IllegalMoveError as exc:
            raise KifError(f"{expect} 手目 ({m.group(0).strip()}) が指せません: {exc}")
        moves.append(usi)
        prev_dest = dest
        expect += 1
    if not moves:
        raise KifError("指し手が 1 手も読めません。")
    info = {k: (header_values(text, k) or [""])[0] for k in ("開始日時", "持ち時間")}
    return {"names": names, "moves": moves, "info": info}


def read_kif_env() -> dict:
    text = os.environ.get("KIF_TEXT", "")
    if not text.strip():
        raise KifError("KIF が空です (環境変数 KIF_TEXT)。")
    return parse_kif(text)


# ---------------------------------------------------------------- check

def cmd_check(args) -> int:
    print(f"kiou_analyze.py 版 {SCRIPT_VERSION}  check", flush=True)
    try:
        kif = read_kif_env()
    except KifError as exc:
        print(f"止めました: {exc}", flush=True)
        return 1
    n = kif["names"]
    print(f"先手 {n['black']}、後手 {n['white']}、{len(kif['moves'])} 手 (すべて合法手)", flush=True)
    if args.shards is not None:
        if not 1 <= args.shards <= 20:
            print(f"止めました: 本数は 1〜20 (渡された値: {args.shards})", flush=True)
            return 1
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a", encoding="utf-8") as f:
                f.write("shards=" + json.dumps(list(range(1, args.shards + 1))) + "\n")
        print(f"本数: {args.shards}", flush=True)
    return 0


# ---------------------------------------------------------------- analyze

def machine_info() -> dict:
    cpu = ""
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {"cpu": cpu, "cpus": os.cpu_count() or 1}


def info_value(info: dict, black_to_move: bool):
    """(先手から見た評価値, 詰みか)。評価値が無ければ (None, False)。"""
    v = csa_eval(info, black_to_move)
    return v, info.get("kind") == "mate" and v is not None


def cmd_analyze(args) -> int:
    started = time.monotonic()
    print(f"kiou_analyze.py 版 {SCRIPT_VERSION}  analyze", flush=True)
    try:
        kif = read_kif_env()
    except KifError as exc:
        print(f"止めました: {exc}", flush=True)
        return 1
    key = args.engine
    path = ENGINES[key]["path"]
    if not path.is_file():
        raise SystemExit(f"エンジンが見つからない: {path} (リポジトリのルートで実行してください)")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    out_file = out / f"shard{args.shard:02d}.json"
    if out_file.exists():
        raise SystemExit(f"{out_file} がもうあります。上書きはしません。")
    moves = kif["moves"]
    mach = machine_info()
    threads = args.threads or mach["cpus"]
    movetime_ms = max(1, int(round(args.seconds * 1000)))
    total = len(moves) + 1
    print(f"本 {args.shard}: {total} 局面 (平手の初期局面と {len(moves)} 手)、1 局面 {args.seconds:g} 秒、"
          f"エンジン {ENGINES[key]['name']}、Threads {threads}、USI_Hash {args.hash} MB、CPU {mach['cpu']}",
          flush=True)
    progress = Progress(total=total, label="解析")
    progress.update(0, "エンジンの起動")
    records = []
    eng = None
    try:
        eng = Engine(key, threads, args.hash, 0, out / f"shard{args.shard:02d}_{ENGINES[key]['name']}.stderr.log")
        eng.new_game()
        pos = R.parse_sfen(R.STARTPOS_SFEN)
        prev_dest = None
        for k in range(total):
            if k > 0:
                pos = R.apply_move(pos, moves[k - 1], validate=False)
                prev_dest = moves[k - 1][2:4]          # 移動先 (打つ手も 3〜4 文字目)
            black = pos.turn == "b"
            rec = {"ply": k}
            if R.is_checkmate(pos):
                rec.update({"value": -MATE_VALUE if black else MATE_VALUE, "mate": True,
                            "best": None, "best_ki2": "", "pv_ki2": [], "nodes": None,
                            "seconds": 0.0, "checkmated": True})
            else:
                progress.update(k, f"{k} 手目の後の局面")
                best, info, spent = eng.think(moves[:k], {"movetime": movetime_ms})
                value, mate = info_value(info, black)
                if best == "resign":
                    best_ki2 = "投了"
                elif best == "win":
                    best_ki2 = "入玉勝ち"
                else:
                    try:
                        best_ki2 = usi_to_ki2(pos, best, prev_dest, MARKS)
                    except ValueError:
                        best_ki2 = best
                pv = info.get("pv", [])
                try:
                    pv_ki2 = line_to_ki2(pos, pv, MARKS) if pv and pv[0] == best else []
                except (ValueError, R.IllegalMoveError, IndexError, KeyError):
                    pv_ki2 = []
                rec.update({"value": value, "mate": mate, "best": best, "best_ki2": best_ki2,
                            "pv_ki2": pv_ki2,
                            "nodes": int(info["nodes"]) if str(info.get("nodes", "")).isdigit() else None,
                            "seconds": round(spent, 3), "checkmated": False})
            records.append(rec)
            progress.update(k + 1, f"{k} 手目の後の局面")
    finally:
        progress.done()
        if eng is not None:
            eng.quit()
    # 指し手の KI2 (レポートの「指し手」の列。1 手目から)
    kif_ki2 = line_to_ki2(R.parse_sfen(R.STARTPOS_SFEN), moves, MARKS)
    data = {"version": SCRIPT_VERSION, "shard": args.shard, "engine": ENGINES[key]["name"],
            "seconds": args.seconds, "threads": threads, "hash": args.hash, "machine": mach,
            "names": kif["names"], "info": kif["info"], "moves": moves, "moves_ki2": kif_ki2,
            "elapsed": round(time.monotonic() - started, 1), "positions": records}
    out_file.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"本 {args.shard}: {len(records)} 局面を書いた → {out_file}  所要時間 {_hms(time.monotonic() - started)}",
          flush=True)
    return 0


# ---------------------------------------------------------------- report

def fmt_value(v) -> str:
    return "" if v is None else f"{v:+d}"


def cmd_report(args) -> int:
    print(f"kiou_analyze.py 版 {SCRIPT_VERSION}  report", flush=True)
    files = sorted(Path(args.inp).rglob("shard*.json"))
    if not files:
        raise SystemExit(f"{Path(args.inp).resolve()} に shard*.json が一つも無い")
    progress = Progress(total=len(files), label="JSON")
    shards = []
    try:
        for i, f in enumerate(files, 1):
            shards.append(json.loads(f.read_text(encoding="utf-8")))
            progress.update(i, f.name)
    finally:
        progress.done()
    shards.sort(key=lambda d: d["shard"])
    first = shards[0]
    for d in shards[1:]:
        if d["moves"] != first["moves"]:
            raise SystemExit(f"本 {d['shard']} の棋譜が本 {first['shard']} と違う")
    n_moves = len(first["moves"])
    names = first["names"]
    lines = [f"# 棋譜の解析 (kiou_analyze.py 版 {SCRIPT_VERSION})", ""]
    lines.append(f"- 先手 {names['black']}、後手 {names['white']}、{n_moves} 手"
                 + (f"、開始日時 {first['info'].get('開始日時')}" if first["info"].get("開始日時") else "")
                 + (f"、持ち時間 {first['info'].get('持ち時間')}" if first["info"].get("持ち時間") else ""))
    lines.append(f"- エンジン {first['engine']}、1 局面 {first['seconds']:g} 秒、{len(shards)} 本")
    lines.append("- 評価値は先手から見た値。詰みは ±(32000 − 詰みまでの手数)。最善手は、その手を指す前の局面での最善手")
    lines.append("")
    lines.append("## 本ごとのマシン")
    lines.append("")
    lines.append("| 本 | CPU | Threads | nps (中央値) | 所要時間 |")
    lines.append("|---|---|---|---|---|")
    for d in shards:
        nps = [p["nodes"] / p["seconds"] for p in d["positions"]
               if p.get("nodes") and p.get("seconds") and p["seconds"] >= 0.9 * d["seconds"]]
        nps_text = f"{statistics.median(nps):,.0f}" if nps else ""
        lines.append(f"| {d['shard']} | {d['machine'].get('cpu', '')} | {d['threads']} | {nps_text} | "
                     f"{_hms(d['elapsed'])} |")
    lines.append("")
    lines.append("## 平均")
    lines.append("")
    lines.append("| 手数 | 指し手 | 評価値 (平均) | 最善手 (いちばん多い手と本数) |")
    lines.append("|---|---|---|---|")
    for k in range(1, n_moves + 1):
        vals = [d["positions"][k]["value"] for d in shards if d["positions"][k]["value"] is not None]
        avg = fmt_value(int(round(sum(vals) / len(vals)))) if vals else ""
        bests = Counter(d["positions"][k - 1]["best_ki2"] for d in shards if d["positions"][k - 1]["best_ki2"])
        best_text = ""
        if bests:
            mv, cnt = bests.most_common(1)[0]
            best_text = f"{mv} ({cnt}/{len(shards)})"
        lines.append(f"| {k} | {first['moves_ki2'][k - 1]} | {avg} | {best_text} |")
    lines.append("")
    lines.append("## 本ごとの結果")
    for d in shards:
        lines.append("")
        lines.append(f"<details><summary>本 {d['shard']} ({d['machine'].get('cpu', '')})</summary>")
        lines.append("")
        lines.append("| 手数 | 指し手 | 評価値 | 最善手 | ノード数 |")
        lines.append("|---|---|---|---|---|")
        for k in range(1, n_moves + 1):
            after, before = d["positions"][k], d["positions"][k - 1]
            nodes = f"{after['nodes']:,}" if after.get("nodes") else ""
            lines.append(f"| {k} | {first['moves_ki2'][k - 1]} | {fmt_value(after['value'])} | "
                         f"{before['best_ki2']} | {nodes} |")
        lines.append("")
        lines.append("</details>")
    text = "\n".join(lines) + "\n"
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and not args.overwrite:
        raise SystemExit(f"{out} がもうあります。--overwrite のときだけ書き直します。")
    out.write_text(text, encoding="utf-8", newline="\n")
    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as f:
            f.write(text)
    print(f"保存: {out}  ({len(shards)} 本、{n_moves} 手)", flush=True)
    return 0


# ---------------------------------------------------------------- main

def parse_args(argv):
    ap = argparse.ArgumentParser(prog="kiou_analyze.py",
                                 description="棋桜の KIF (環境変数 KIF_TEXT) をつようら王で解析し、レポートにまとめる。")
    ap.add_argument("--version", action="version", version="kiou_analyze.py " + SCRIPT_VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="KIF の対局者名と指し手を確かめる (解析はしない)")
    c.add_argument("--shards", type=int, help="本数 (1〜20)。指定すると GITHUB_OUTPUT に本の番号の並びを書く")
    a = sub.add_parser("analyze", help="1 本の分の解析をする (全部の局面)")
    a.add_argument("--shard", type=int, required=True, help="この本の番号 (1 から)")
    a.add_argument("--engine", choices=sorted(ENGINES), default="micro", help="エンジン (既定 micro)")
    a.add_argument("--seconds", type=float, default=1.0, help="1 局面の秒数 (go movetime。既定 1)")
    a.add_argument("--out", required=True, help="JSON を書くフォルダ")
    a.add_argument("--threads", type=int, default=0, help="エンジンの Threads (既定: CPU の数)")
    a.add_argument("--hash", type=int, default=HASH_MB, help=f"エンジンの USI_Hash (MB。既定 {HASH_MB})")
    r = sub.add_parser("report", help="本ごとの JSON からレポートを作る")
    r.add_argument("--in", dest="inp", required=True, help="JSON があるフォルダ (下のフォルダも読む)")
    r.add_argument("--out", required=True, help="レポート (Markdown) を書くファイル")
    r.add_argument("--overwrite", action="store_true", help="レポートが既にあれば書き直す")
    args = ap.parse_args(argv)
    if args.cmd == "analyze" and not args.seconds > 0:
        ap.error(f"--seconds は 0 より大きい数 (渡された値: {args.seconds})")
    return args


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    return {"check": cmd_check, "analyze": cmd_analyze, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
