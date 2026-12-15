#!/usr/bin/env python3
r"""tuyouraou_selfplay.py - self-play of tuyouraou-11mini / tuyouraou-11micro on GitHub Actions.

Place: .github/workflows/ of the repository (with tuyouraou-selfplay.yml and tuyouraou_selfplay.toml).
The yml calls it with the repository root as the current folder:

    python3 .github/workflows/tuyouraou_selfplay.py setup --sfen "$SFEN"
    python3 .github/workflows/tuyouraou_selfplay.py play --engine mini --job 3 --sfen "$SFEN" --out selfplay_out
    python3 .github/workflows/tuyouraou_selfplay.py merge --in lines --sfen "$SFEN" --out result

setup: reads the toml, checks the start SFEN (empty = initial position of an even game) and writes
       the job list (matrix) and the checked SFEN to GITHUB_OUTPUT.
play : one engine process plays both sides, game after game. No new game is started once
       stop_minutes (toml) have passed since the script started. One line per game, e.g. 2W1:
       engine number (toml), result from sente's view (W sente wins / L gote wins / D draw),
       reason (1 mate, 2 repetition, 3 entering-king declaration, 4 ply cap,
       5 perpetual check, 6 illegal). No game record is kept.
       If the engine stops answering or exits, it is started again, that game is dropped
       and a new game starts.
merge: joins the lines of all jobs (engine number order, then job order) into result.txt
       and writes the start SFEN to sfen.txt.

Python 3.11+ standard library only (tomllib). Paths are relative to the current folder.

Versions:
  - 0.1.0 [added] 2026-12-15. First version.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import queue
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

SCRIPT_VERSION = "0.1.0"
SCRIPT_START = time.monotonic()

DEFAULT_CONFIG = Path(".github") / "workflows" / "tuyouraou_selfplay.toml"
HASH_MB = 1024                 # as tuyouraou_match.py
STOP_GRACE = 30.0              # as tuyouraou_match.py: seconds past movetime before `stop` is sent
DEAD_GRACE = 10.0              # as tuyouraou_match.py: seconds after `stop` before the engine counts as dead
START_TIMEOUT = 300.0          # as tuyouraou_match.py: seconds to wait for readyok
MAX_START_FAILURES = 3         # failed engine starts in a row that stop the job
LINE_RE_TAIL = re.compile(r"^[WLD][1-6]$")

_RULES_SRC = '#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\n"""\ncoralia_shogi_rules.py\n\n将棋の局面表現・SFEN解析/生成・合法手判定・合法手生成を行う独立モジュール。\n\n役割分担 (プロジェクト方針):\n    - エンジン側 (coralia_engine_dummy.py / 将来の本物の思考部) は、このモジュールで\n      「そもそも反則になる手を候補に出さない」ために使う。二歩・打ち歩詰め・\n      王手放置などの手を bestmove として返さないのはエンジンの責務。\n    - ホスト側 (coralia_gui_bridge.py = GUIの代役) は、このモジュールで\n      「受け取った手が合法かを独立に検証する」ために使う。指された手の\n      合法性確認と反則の裁定はホストの責務。\n    - 千日手・連続王手の千日手など、対局の「履歴」に基づく裁定はこのモジュールの\n      対象外 (ホストが棋譜履歴を使って行う)。ここでは単一局面に対する指し手の\n      合法性のみを扱う。\n\n判定する内容:\n    - 指し手の形式 (移動 7g7f / 成り 8h2b+ / 打ち P*5e)\n    - 手番・移動元の駒の存在・自駒のあるマスへの移動禁止\n    - 駒の動きの規則と、走り駒 (飛角香) の利きの遮り\n    - 成りの可否 (移動元か移動先が敵陣であること) と、\n      強制成り = 行き所のない駒の禁止 (歩香は最奥段、桂は奥2段に不成で進めない)\n    - 打ちの可否 (持ち駒の有無・空きマス・行き所のない駒・二歩)\n    - 打ち歩詰め\n    - 王手放置・自殺手 (指した後に自玉に相手の利きが残っていないこと)\n\n検証 (自己テスト):\n    python coralia_shogi_rules.py\n        平手初期局面からの perft (深さ1:30, 2:900, 3:25470)、\n        既知の最多合法手局面 (593手)、および個別ルールのテストを実行。\n    python coralia_shogi_rules.py --full\n        さらに perft 深さ4 (719731) も実行 (数分かかる)。\n    基準値の出典: TalkChess の将棋 perft 集計、やねうら王ブログ、\n    merom686 / ak11 両氏の相互一致した計測結果。\n"""\n\nfrom __future__ import annotations\n\nimport sys\nfrom typing import Dict, FrozenSet, List, Optional, Tuple\n\nSTARTPOS_SFEN = "lnsgkgsnl/1r5b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL b - 1"\nHAND_ORDER = ["R", "B", "G", "S", "N", "L", "P"]\n\n\nclass IllegalMoveError(Exception):\n    """合法手判定に失敗したときに送出される。str(e) が日本語の理由になる。"""\n\n\n# ==========================================================================\n# 局面表現\n# --------------------------------------------------------------------------\n# board[row][col] : row0 = a段 (後手陣の端) 〜 row8 = i段。col0 = 9筋 〜 col8 = 1筋。\n#                   マスの値は None または駒コード (\'P\', \'+P\', \'p\', \'+r\' など。\n#                   大文字=先手、小文字=後手、\'+\'接頭辞=成り駒)。\n# turn            : \'b\' = 先手, \'w\' = 後手\n# hands           : {\'b\': {\'P\': 0, ...}, \'w\': {...}} 駒種は大文字キー\n# move_number     : 次に指す手が何手目か (ply)\n# ==========================================================================\nclass Position:\n    __slots__ = ("board", "turn", "hands", "move_number")\n\n    def __init__(self, board, turn, hands, move_number):\n        self.board = board\n        self.turn = turn\n        self.hands = hands\n        self.move_number = move_number\n\n    def clone(self) -> "Position":\n        return Position(\n            [row[:] for row in self.board],\n            self.turn,\n            {"b": dict(self.hands["b"]), "w": dict(self.hands["w"])},\n            self.move_number,\n        )\n\n\ndef _empty_hands() -> Dict[str, Dict[str, int]]:\n    return {\n        "b": {t: 0 for t in HAND_ORDER},\n        "w": {t: 0 for t in HAND_ORDER},\n    }\n\n\n# ==========================================================================\n# SFEN\n# ==========================================================================\ndef parse_sfen(sfen: str) -> Position:\n    parts = sfen.strip().split()\n    if len(parts) < 3:\n        raise ValueError("SFENの形式が不正です (盤面・手番・持ち駒の3フィールドが必要)")\n    board_part, turn_part, hand_part = parts[0], parts[1], parts[2]\n    move_number = int(parts[3]) if len(parts) >= 4 else 1  # 手数フィールドは省略可 (原仕様)\n\n    rows = board_part.split("/")\n    if len(rows) != 9:\n        raise ValueError("SFENの段数が9ではありません")\n    board: List[List[Optional[str]]] = []\n    for row_str in rows:\n        row: List[Optional[str]] = []\n        i = 0\n        while i < len(row_str):\n            ch = row_str[i]\n            if "1" <= ch <= "9":\n                row.extend([None] * int(ch))\n                i += 1\n            elif ch == "+":\n                if i + 1 >= len(row_str):\n                    raise ValueError("SFENの成り駒表記が不完全です: " + row_str)\n                row.append("+" + row_str[i + 1])\n                i += 2\n            else:\n                row.append(ch)\n                i += 1\n        if len(row) != 9:\n            raise ValueError("SFENの筋の数が9ではありません: " + row_str)\n        board.append(row)\n\n    if turn_part not in ("b", "w"):\n        raise ValueError("手番の指定が不正です: " + turn_part)\n\n    hands = _empty_hands()\n    if hand_part != "-":\n        i = 0\n        while i < len(hand_part):\n            num = ""\n            while i < len(hand_part) and hand_part[i].isdigit():\n                num += hand_part[i]\n                i += 1\n            if i >= len(hand_part):\n                raise ValueError("持ち駒表記が不完全です: " + hand_part)\n            letter = hand_part[i]\n            i += 1\n            side = "b" if letter.isupper() else "w"\n            base = letter.upper()\n            if base not in hands[side]:\n                raise ValueError("持ち駒の駒種が不正です: " + letter)\n            hands[side][base] = int(num) if num else 1\n\n    return Position(board, turn_part, hands, move_number)\n\n\ndef serialize_sfen(pos: Position) -> str:\n    rows = []\n    for row in pos.board:\n        s = ""\n        empty = 0\n        for cell in row:\n            if cell is None:\n                empty += 1\n            else:\n                if empty:\n                    s += str(empty)\n                    empty = 0\n                s += cell\n        if empty:\n            s += str(empty)\n        rows.append(s)\n    hand_s = ""\n    for side in ("b", "w"):\n        for t in HAND_ORDER:\n            n = pos.hands[side][t]\n            if n > 0:\n                hand_s += (str(n) if n > 1 else "") + (t if side == "b" else t.lower())\n    return "%s %s %s %d" % ("/".join(rows), pos.turn, hand_s or "-", pos.move_number)\n\n\n# ==========================================================================\n# マス・駒のユーティリティ\n# ==========================================================================\ndef usi_square_to_rc(sq: str) -> Tuple[int, int]:\n    """\'7g\' -> (row, col)。row = 段(a=0..i=8)、col = 9-筋。"""\n    file_n = int(sq[0])\n    rank = ord(sq[1]) - 97\n    return rank, 9 - file_n\n\n\ndef rc_to_usi_square(row: int, col: int) -> str:\n    return "%d%s" % (9 - col, chr(97 + row))\n\n\ndef owner_of(code: str) -> str:\n    base = code[-1]\n    return "b" if base.isupper() else "w"\n\n\ndef base_type(code: str) -> str:\n    """駒コード -> 成りを外した駒種 (大文字)。\'+p\' -> \'P\'"""\n    return code[-1].upper()\n\n\ndef is_promoted(code: str) -> bool:\n    return code.startswith("+")\n\n\n_PROMOTABLE = {"P", "L", "N", "S", "B", "R"}\n\n\n# ==========================================================================\n# 駒の動きの定義\n# --------------------------------------------------------------------------\n# 先手視点で定義 (dr < 0 が敵陣 = a段方向)。後手は dr の符号を反転。\n# steps = 1マスだけ動ける方向 (桂の跳びも含む)、slides = 走れる方向。\n# ==========================================================================\n_ORTH = ((-1, 0), (1, 0), (0, -1), (0, 1))\n_DIAG = ((-1, -1), (-1, 1), (1, -1), (1, 1))\n_GOLD_STEPS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, 0))\n_KING_STEPS = _ORTH + _DIAG\n\n_SENTE_DEF: Dict[str, Tuple[Tuple[Tuple[int, int], ...], Tuple[Tuple[int, int], ...]]] = {\n    "P": (((-1, 0),), ()),\n    "L": ((), ((-1, 0),)),\n    "N": (((-2, -1), (-2, 1)), ()),\n    "S": (((-1, -1), (-1, 0), (-1, 1), (1, -1), (1, 1)), ()),\n    "G": (_GOLD_STEPS, ()),\n    "K": (_KING_STEPS, ()),\n    "B": ((), _DIAG),\n    "R": ((), _ORTH),\n    "+P": (_GOLD_STEPS, ()),\n    "+L": (_GOLD_STEPS, ()),\n    "+N": (_GOLD_STEPS, ()),\n    "+S": (_GOLD_STEPS, ()),\n    "+B": (_ORTH, _DIAG),   # 馬 = 角の走り + 縦横1マス\n    "+R": (_DIAG, _ORTH),   # 龍 = 飛の走り + 斜め1マス\n}\n\n# 全駒コード (両陣営・成り込み) の steps/slides を事前計算\n_STEPS: Dict[str, FrozenSet[Tuple[int, int]]] = {}\n_SLIDES: Dict[str, FrozenSet[Tuple[int, int]]] = {}\nfor _name, (_steps, _slides) in _SENTE_DEF.items():\n    _plain = _name.lstrip("+")\n    for _side in ("b", "w"):\n        _code = (_name if _side == "b" else _name.replace(_plain, _plain.lower()))\n        _sign = 1 if _side == "b" else -1\n        _STEPS[_code] = frozenset((dr * _sign, dc) for dr, dc in _steps)\n        _SLIDES[_code] = frozenset((dr * _sign, dc) for dr, dc in _slides)\n\n\ndef _find_king(board, side: str) -> Optional[Tuple[int, int]]:\n    target = "K" if side == "b" else "k"\n    for r in range(9):\n        row = board[r]\n        for c in range(9):\n            if row[c] == target:\n                return (r, c)\n    return None\n\n\ndef is_square_attacked(board, row: int, col: int, by_side: str) -> bool:\n    """(row,col) が by_side の駒の利きに入っているか (逆引き走査)。"""\n    # 1マス駒 (桂含む): 攻撃元 = 対象マス - 移動ベクトル\n    for dr, dc in _KING_STEPS + ((-2, -1), (-2, 1), (2, -1), (2, 1)):\n        r, c = row - dr, col - dc\n        if 0 <= r < 9 and 0 <= c < 9:\n            p = board[r][c]\n            if p is not None and owner_of(p) == by_side and (dr, dc) in _STEPS[p]:\n                return True\n    # 走り駒: 対象マスから各方向に伸ばし、最初に当たった駒が逆方向へ走れるか\n    for dr, dc in _KING_STEPS:\n        r, c = row + dr, col + dc\n        while 0 <= r < 9 and 0 <= c < 9:\n            p = board[r][c]\n            if p is not None:\n                if owner_of(p) == by_side and (-dr, -dc) in _SLIDES[p]:\n                    return True\n                break\n            r += dr\n            c += dc\n    return False\n\n\ndef is_in_check(pos: Position, side: str) -> bool:\n    king = _find_king(pos.board, side)\n    if king is None:\n        return False  # 玉のないテスト局面では王手なし扱い\n    return is_square_attacked(pos.board, king[0], king[1], "b" if side == "w" else "w")\n\n\n# ==========================================================================\n# 成り・打ちの静的規則\n# ==========================================================================\ndef _in_promo_zone(side: str, row: int) -> bool:\n    return row <= 2 if side == "b" else row >= 6\n\n\ndef _must_promote(side: str, base: str, dst_row: int) -> bool:\n    """不成だと行き所のない駒になる場合 True。"""\n    if base in ("P", "L"):\n        return dst_row == 0 if side == "b" else dst_row == 8\n    if base == "N":\n        return dst_row <= 1 if side == "b" else dst_row >= 7\n    return False\n\n\ndef _drop_forbidden_square(side: str, base: str, row: int) -> bool:\n    """行き所のないマスへの打ちなら True。"""\n    return _must_promote(side, base, row)\n\n\ndef _nifu(board, side: str, col: int) -> bool:\n    """その筋に自分の不成の歩があるか。"""\n    pawn = "P" if side == "b" else "p"\n    for r in range(9):\n        if board[r][col] == pawn:\n            return True\n    return False\n\n\n# ==========================================================================\n# 指し手の解析と make/unmake\n# ==========================================================================\ndef _parse_usi_move(move: str):\n    """\n    戻り値:\n      ("drop", 駒種大文字, (row,col))\n      ("board", (src_row,src_col), (dst_row,dst_col), promote: bool)\n    """\n    n = len(move)\n    if n == 4 and move[1] == "*":\n        piece = move[0]\n        if piece not in _PROMOTABLE and piece != "G":\n            raise IllegalMoveError("打てる駒種ではありません: " + move[0])\n        f, r = move[2], move[3]\n        if not ("1" <= f <= "9" and "a" <= r <= "i"):\n            raise IllegalMoveError("指し手の形式を解釈できません: " + move)\n        return ("drop", piece, usi_square_to_rc(move[2:4]))\n    if n in (4, 5):\n        f1, r1, f2, r2 = move[0], move[1], move[2], move[3]\n        if ("1" <= f1 <= "9" and "a" <= r1 <= "i" and "1" <= f2 <= "9" and "a" <= r2 <= "i"):\n            promote = (n == 5)\n            if promote and move[4] != "+":\n                raise IllegalMoveError("指し手の形式を解釈できません: " + move)\n            return ("board", usi_square_to_rc(move[0:2]), usi_square_to_rc(move[2:4]), promote)\n    raise IllegalMoveError("指し手の形式を解釈できません: " + move)\n\n\ndef _make(pos: Position, parsed):\n    """局面を破壊的に進め、_unmake 用の復元情報を返す。合法性は確認しない。"""\n    board = pos.board\n    side = pos.turn\n    if parsed[0] == "drop":\n        _, piece, (r, c) = parsed\n        board[r][c] = piece if side == "b" else piece.lower()\n        pos.hands[side][piece] -= 1\n        undo = ("drop", piece, (r, c))\n    else:\n        _, (sr, sc), (dr_, dc_), promote = parsed\n        moved = board[sr][sc]\n        captured = board[dr_][dc_]\n        placed = ("+" + moved) if promote else moved\n        board[dr_][dc_] = placed\n        board[sr][sc] = None\n        if captured is not None:\n            pos.hands[side][base_type(captured)] += 1\n        undo = ("board", (sr, sc), (dr_, dc_), moved, captured)\n    pos.turn = "w" if side == "b" else "b"\n    pos.move_number += 1\n    return undo\n\n\ndef _unmake(pos: Position, undo) -> None:\n    pos.turn = "w" if pos.turn == "b" else "b"\n    pos.move_number -= 1\n    side = pos.turn\n    board = pos.board\n    if undo[0] == "drop":\n        _, piece, (r, c) = undo\n        board[r][c] = None\n        pos.hands[side][piece] += 1\n    else:\n        _, (sr, sc), (dr_, dc_), moved, captured = undo\n        board[sr][sc] = moved\n        board[dr_][dc_] = captured\n        if captured is not None:\n            pos.hands[side][base_type(captured)] -= 1\n\n\n# ==========================================================================\n# 疑似合法手生成 (自玉への王手放置と打ち歩詰めは含めて生成し、後段で除外)\n# ==========================================================================\ndef _pseudo_board_moves(pos: Position):\n    board = pos.board\n    side = pos.turn\n    for sr in range(9):\n        for sc in range(9):\n            p = board[sr][sc]\n            if p is None or owner_of(p) != side:\n                continue\n            base = base_type(p)\n            promoted = is_promoted(p)\n            dests: List[Tuple[int, int]] = []\n            for dr, dc in _STEPS[p]:\n                r, c = sr + dr, sc + dc\n                if 0 <= r < 9 and 0 <= c < 9:\n                    q = board[r][c]\n                    # 空きマス、または玉以外の敵駒へのみ動ける (玉は取れない駒:\n                    # 相手玉が取れる局面は直前の手が王手放置だった非正規局面)\n                    if q is None or (owner_of(q) != side and base_type(q) != "K"):\n                        dests.append((r, c))\n            for dr, dc in _SLIDES[p]:\n                r, c = sr + dr, sc + dc\n                while 0 <= r < 9 and 0 <= c < 9:\n                    q = board[r][c]\n                    if q is None:\n                        dests.append((r, c))\n                    else:\n                        if owner_of(q) != side and base_type(q) != "K":\n                            dests.append((r, c))\n                        break\n                    r += dr\n                    c += dc\n            src = rc_to_usi_square(sr, sc)\n            for r, c in dests:\n                dst = rc_to_usi_square(r, c)\n                can_promote = (\n                    not promoted\n                    and base in _PROMOTABLE\n                    and (_in_promo_zone(side, sr) or _in_promo_zone(side, r))\n                )\n                must = (not promoted) and _must_promote(side, base, r)\n                if must:\n                    yield ("board", (sr, sc), (r, c), True), src + dst + "+"\n                else:\n                    yield ("board", (sr, sc), (r, c), False), src + dst\n                    if can_promote:\n                        yield ("board", (sr, sc), (r, c), True), src + dst + "+"\n\n\ndef _pseudo_drop_moves(pos: Position):\n    board = pos.board\n    side = pos.turn\n    for piece in HAND_ORDER:\n        if pos.hands[side][piece] <= 0:\n            continue\n        for r in range(9):\n            if _drop_forbidden_square(side, piece, r):\n                continue\n            for c in range(9):\n                if board[r][c] is not None:\n                    continue\n                if piece == "P" and _nifu(board, side, c):\n                    continue\n                yield ("drop", piece, (r, c)), piece + "*" + rc_to_usi_square(r, c)\n\n\ndef _pawn_drop_is_mate(pos: Position, parsed) -> bool:\n    """\n    歩を打った直後の局面 (pos は打った後・相手番) が詰みかどうか。\n    打った歩による王手は玉に隣接した王手なので、相手は合い駒 (打ち駒) で\n    受けることができない。したがって相手の受けは盤上の手 (玉移動・歩の除去)\n    に限られ、相手側の打ち歩詰め規則を再帰的に考慮する必要はない。\n    """\n    opponent = pos.turn  # _make 後なので手番は相手\n    if not is_in_check(pos, opponent):\n        return False  # 王手ですらなければ詰みではない\n    for parsed2, _ in _pseudo_board_moves(pos):\n        undo2 = _make(pos, parsed2)\n        ok = not is_in_check(pos, opponent)\n        _unmake(pos, undo2)\n        if ok:\n            return False\n    return True\n\n\n# ==========================================================================\n# 公開API\n# ==========================================================================\ndef legal_moves(pos: Position) -> List[str]:\n    """現局面の合法手 (USI表記) を全て返す。打ち歩詰め・王手放置は除外済み。"""\n    work = pos.clone()\n    side = work.turn\n    result: List[str] = []\n    for parsed, usi in _pseudo_board_moves(work):\n        undo = _make(work, parsed)\n        if not is_in_check(work, side):\n            result.append(usi)\n        _unmake(work, undo)\n    for parsed, usi in _pseudo_drop_moves(work):\n        undo = _make(work, parsed)\n        ok = not is_in_check(work, side)\n        if ok and parsed[1] == "P" and _pawn_drop_is_mate(work, parsed):\n            ok = False\n        _unmake(work, undo)\n        if ok:\n            result.append(usi)\n    return result\n\n\ndef validate_move(pos: Position, move: str) -> None:\n    """\n    合法なら何もしない。非合法なら IllegalMoveError (日本語の理由付き) を送出。\n    """\n    parsed = _parse_usi_move(move)\n    board = pos.board\n    side = pos.turn\n\n    if parsed[0] == "drop":\n        _, piece, (r, c) = parsed\n        if pos.hands[side][piece] <= 0:\n            raise IllegalMoveError("持ち駒にありません: " + piece)\n        if board[r][c] is not None:\n            raise IllegalMoveError("打とうとしたマスに既に駒があります")\n        if _drop_forbidden_square(side, piece, r):\n            raise IllegalMoveError("行き所のないマスには打てません")\n        if piece == "P" and _nifu(board, side, c):\n            raise IllegalMoveError("二歩です")\n        work = pos.clone()\n        undo = _make(work, parsed)\n        if is_in_check(work, side):\n            raise IllegalMoveError("王手放置になります (自玉に相手の利きが残ります)")\n        if piece == "P" and _pawn_drop_is_mate(work, parsed):\n            raise IllegalMoveError("打ち歩詰めです")\n        return\n\n    _, (sr, sc), (dr_, dc_), promote = parsed\n    p = board[sr][sc]\n    if p is None:\n        raise IllegalMoveError("移動元(%s)に駒がありません" % rc_to_usi_square(sr, sc))\n    if owner_of(p) != side:\n        raise IllegalMoveError("手番ではない側の駒です")\n    q = board[dr_][dc_]\n    if q is not None and owner_of(q) == side:\n        raise IllegalMoveError("移動先に自分の駒があります")\n    if q is not None and base_type(q) == "K":\n        raise IllegalMoveError(\n            "玉を取る手は指せません (相手玉が取れる局面は、直前の手が王手放置だった非正規局面です)")\n\n    # 動きの規則と経路\n    reachable = False\n    vec = (dr_ - sr, dc_ - sc)\n    if vec in _STEPS[p]:\n        reachable = True\n    else:\n        for ddr, ddc in _SLIDES[p]:\n            # 方向が一致するか (縦横斜めの整数倍)\n            steps_n = None\n            if ddr != 0 and ddc != 0:\n                if vec[0] % ddr == 0 and vec[1] % ddc == 0:\n                    n1, n2 = vec[0] // ddr, vec[1] // ddc\n                    if n1 == n2 and n1 >= 1:\n                        steps_n = n1\n            elif ddr != 0:\n                if vec[1] == 0 and vec[0] % ddr == 0 and vec[0] // ddr >= 1:\n                    steps_n = vec[0] // ddr\n            else:\n                if vec[0] == 0 and vec[1] % ddc == 0 and vec[1] // ddc >= 1:\n                    steps_n = vec[1] // ddc\n            if steps_n is None:\n                continue\n            blocked = False\n            r, c = sr + ddr, sc + ddc\n            for _ in range(steps_n - 1):\n                if board[r][c] is not None:\n                    blocked = True\n                    break\n                r += ddr\n                c += ddc\n            if blocked:\n                raise IllegalMoveError("駒の利きが他の駒に遮られています")\n            reachable = True\n            break\n    if not reachable:\n        raise IllegalMoveError("その駒の動きでは移動できないマスです")\n\n    base = base_type(p)\n    if promote:\n        if is_promoted(p):\n            raise IllegalMoveError("既に成っている駒です")\n        if base not in _PROMOTABLE:\n            raise IllegalMoveError("この駒は成れません")\n        if not (_in_promo_zone(side, sr) or _in_promo_zone(side, dr_)):\n            raise IllegalMoveError("敵陣が絡まない移動では成れません")\n    else:\n        if (not is_promoted(p)) and _must_promote(side, base, dr_):\n            raise IllegalMoveError("行き所のない駒になるため成りが必須です")\n\n    work = pos.clone()\n    _make(work, parsed)\n    if is_in_check(work, side):\n        raise IllegalMoveError("王手放置になります (自玉に相手の利きが残ります)")\n\n\ndef apply_move(pos: Position, move: str, validate: bool = True) -> Position:\n    """合法性を検証した上で、指した後の新しい Position を返す (pos は変更しない)。"""\n    if validate:\n        validate_move(pos, move)\n    parsed = _parse_usi_move(move)\n    new_pos = pos.clone()\n    _make(new_pos, parsed)\n    return new_pos\n\n\ndef is_checkmate(pos: Position) -> bool:\n    """手番側が詰んでいるか (王手されていて合法手なし)。"""\n    return is_in_check(pos, pos.turn) and len(legal_moves(pos)) == 0\n\n\ndef parse_position_command(tokens: List[str]) -> Position:\n    """\n    USI の position コマンドの引数 (positionを除いたトークン列) から局面を作る。\n    例: ["startpos", "moves", "7g7f", "3c3d"]\n        ["sfen", "<盤面>", "b", "-", "1", "moves", "7g7f"]\n    """\n    if not tokens:\n        raise ValueError("position コマンドの引数がありません")\n    idx = 0\n    if tokens[0] == "startpos":\n        pos = parse_sfen(STARTPOS_SFEN)\n        idx = 1\n    elif tokens[0] == "sfen":\n        if "moves" in tokens:\n            m = tokens.index("moves")\n            sfen_tokens, idx = tokens[1:m], m\n        else:\n            sfen_tokens, idx = tokens[1:], len(tokens)\n        pos = parse_sfen(" ".join(sfen_tokens))\n    else:\n        raise ValueError("position の形式が不正です: " + " ".join(tokens))\n    if idx < len(tokens) and tokens[idx] == "moves":\n        for mv in tokens[idx + 1:]:\n            pos = apply_move(pos, mv, validate=True)\n    return pos\n\n\ndef position_repetition_key(pos: Position) -> str:\n    """千日手判定用の局面キー (盤面・手番・持ち駒。手数は含めない)。"""\n    return " ".join(serialize_sfen(pos).split()[0:3])\n\n\ndef is_forbidden_by_repetition(history_keys: List[str],\n                               history_checks: List[bool],\n                               pos: Position, move: str) -> bool:\n    """\n    連続王手の千日手 (指した側の反則負け) を move が完成させるなら\n    True。エンジンの責務「反則になる手をそもそも指さない」の履歴系\n    判定 (仕様 2026-08-27)。\n\n    history_keys   : 開始局面から現局面までの各局面のキー\n                     (position_repetition_key、現局面を含む)\n    history_checks : 各指し手が王手だったか (history_keys より1つ短い:\n                     手 i は局面 i から局面 i+1 への着手)\n    pos, move      : 現局面と、指そうとしている手 (合法前提)\n\n    判定: move 後の局面キーが履歴中に既に3回現れており (=今回で4回目、\n    千日手成立)、かつ最初の出現以降の「指した側の手」がすべて王手で\n    ある場合に True (連続王手の千日手は王手を掛け続けた側の負け)。\n    """\n    nxt = apply_move(pos, move, validate=False)\n    key = position_repetition_key(nxt)\n    occurrences = [i for i, k in enumerate(history_keys) if k == key]\n    if len(occurrences) < 3:\n        return False\n    first = occurrences[0]\n    # 最初の出現局面から今回の move まで、指した側の手は\n    # history_checks[first], [first+2], ... と move 自身。\n    my_checks = history_checks[first::2]\n    if not all(my_checks):\n        return False\n    return is_in_check(nxt, nxt.turn)  # move 自身も王手であること\n\n\ndef perft(pos: Position, depth: int) -> int:\n    """合法手生成の検証用: depth 手先までのゲーム木の葉ノード数。"""\n    if depth == 0:\n        return 1\n    moves = legal_moves(pos)\n    if depth == 1:\n        return len(moves)\n    total = 0\n    for mv in moves:\n        nxt = apply_move(pos, mv, validate=False)\n        total += perft(nxt, depth - 1)\n    return total\n\n\n# ==========================================================================\n# 自己テスト\n# ==========================================================================\ndef _self_test(full: bool = False) -> None:\n    import time\n\n    def check(label, actual, expected):\n        status = "OK " if actual == expected else "FAIL"\n        print("%s %s: %r (期待値 %r)" % (status, label, actual, expected))\n        if actual != expected:\n            raise SystemExit("自己テスト失敗: " + label)\n\n    def expect_illegal(label, sfen, move, reason_part):\n        pos = parse_sfen(sfen)\n        try:\n            validate_move(pos, move)\n        except IllegalMoveError as e:\n            ok = reason_part in str(e)\n            print("%s %s -> %s" % ("OK " if ok else "FAIL", label, e))\n            if not ok:\n                raise SystemExit("自己テスト失敗 (理由が想定と異なる): " + label)\n            return\n        raise SystemExit("自己テスト失敗 (非合法のはずの手が通った): " + label)\n\n    # --- SFEN 往復 ---\n    for sfen in [\n        STARTPOS_SFEN,\n        "R8/2K1S1SSk/4B4/9/9/9/9/9/1L1L1L3 b RBGSNLP3g3n17p 1",\n        "8l/1l+R2P3/p2pBG1pp/kps1p4/Nn1P2G2/P1P1P2PP/1PS6/1KSG3+r1/LN2+p3L w Sbgn3p 124",\n    ]:\n        check("SFEN往復 " + sfen[:24] + "...", serialize_sfen(parse_sfen(sfen)), sfen)\n\n    # --- perft (基準値: TalkChess/やねうら王ブログ/merom686/ak11 の一致値) ---\n    start = parse_sfen(STARTPOS_SFEN)\n    t0 = time.time()\n    check("perft(1)", perft(start, 1), 30)\n    check("perft(2)", perft(start, 2), 900)\n    check("perft(3)", perft(start, 3), 25470)\n    print("    (perft 1-3 所要 %.1f 秒)" % (time.time() - t0))\n    if full:\n        t0 = time.time()\n        check("perft(4)", perft(start, 4), 719731)\n        print("    (perft 4 所要 %.1f 秒)" % (time.time() - t0))\n\n    # --- 最多合法手局面 (証明済みの593手) ---\n    p593 = parse_sfen("R8/2K1S1SSk/4B4/9/9/9/9/9/1L1L1L3 b RBGSNLP3g3n17p 1")\n    check("最多合法手局面", len(legal_moves(p593)), 593)\n\n    # --- 個別ルール ---\n    # 二歩\n    expect_illegal("二歩", "4k4/9/9/9/9/4P4/9/9/4K4 b P 1", "P*5e", "二歩")\n    # 成り歩(と金)は二歩に数えない\n    pos = parse_sfen("4k4/9/9/9/9/4+P4/9/9/4K4 b P 1")\n    validate_move(pos, "P*5e")\n    print("OK と金がある筋への歩打ちは二歩ではない")\n    # 打ち歩詰め (5aの玉、4a/6aは自駒の香でふさがれ、5cの金が5b/4b/6bをカバー)\n    expect_illegal("打ち歩詰め", "3lkl3/9/4G4/9/9/9/9/9/4K4 b P 1", "P*5b", "打ち歩詰め")\n    # 王手になるが詰みではない歩打ちは合法 (4aが空いて逃げられる)\n    pos = parse_sfen("3lk4/9/4G4/9/9/9/9/9/4K4 b P 1")\n    validate_move(pos, "P*5b")\n    print("OK 詰みでない歩打ち王手は合法")\n    # 行き所のない駒 (打ち)\n    expect_illegal("最奥段への歩打ち", "4k4/9/9/9/9/9/9/9/4K4 b P 1", "P*1a", "行き所のない")\n    expect_illegal("奥2段目への桂打ち", "4k4/9/9/9/9/9/9/9/4K4 b N 1", "N*5b", "行き所のない")\n    # 強制成り (移動)\n    expect_illegal("最奥段への歩の不成", "8k/4P4/9/9/9/9/9/9/4K4 b - 1", "5b5a", "成りが必須")\n    pos = parse_sfen("8k/4P4/9/9/9/9/9/9/4K4 b - 1")\n    validate_move(pos, "5b5a+")\n    print("OK 最奥段への歩は成りなら合法")\n    # 敵陣が絡まない成り\n    expect_illegal("敵陣外での成り", STARTPOS_SFEN, "9i9h+", "敵陣")\n    # 駒の動きの規則\n    expect_illegal("歩の2マス移動", STARTPOS_SFEN, "7g7e", "動きでは移動できない")\n    # 走り駒の遮り\n    expect_illegal("飛車の経路遮り", "4k4/9/9/9/4p4/9/4P4/4R4/4K4 b - 1", "5h5d", "遮られて")\n    # 王手放置 (ピン)\n    expect_illegal("ピンされた駒の移動", "4r4/9/9/9/4G4/9/9/9/4K4 b - 1", "5e4e", "王手放置")\n    # ピンの線上の移動は合法\n    pos = parse_sfen("4r4/9/9/9/4G4/9/9/9/4K4 b - 1")\n    validate_move(pos, "5e5d")\n    print("OK ピンの線上の前進は合法")\n    # 王手を放置する無関係な手\n    expect_illegal("王手放置", "4r4/9/9/9/9/9/9/8G/4K4 b - 1", "1h1g", "王手放置")\n    # (桂の跳び越えは perft 値の一致により検証される)\n\n    print("\\n全テスト合格")\n\n\nif __name__ == "__main__":\n    _self_test(full="--full" in sys.argv)\n'


# =============================================================================
# Shogi rules: coralia_shogi_rules v0.4.0, embedded verbatim, exactly as in
# nagisa3_selfplay.py 0.2.0 (= engine_thematic_gauntlet.py 0.19.0).
# =============================================================================
class _RulesNS:
    pass
R = _RulesNS()
exec(compile(_RULES_SRC, "coralia_shogi_rules_v0_4_0(embedded)", "exec"), R.__dict__)


# -----------------------------------------------------------------------------
# Progress. Ticker and Heartbeat verbatim from nagisa3_selfplay.py 0.2.0.
# -----------------------------------------------------------------------------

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


def _hms(seconds: float) -> str:
    """Verbatim from tuyouraou_match.py 2026-12-09.1."""
    s = int(max(seconds, 0))
    return f"{s // 3600:d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def log(text: str) -> None:
    print(text, flush=True)


# -----------------------------------------------------------------------------
# Settings (toml)
# -----------------------------------------------------------------------------

class ConfigError(Exception):
    pass


def load_config(path: Path) -> dict:
    """Read and check the toml. Returns {"play": {...}, "engines": [ {key, number, jobs, path}, ... ]}
    with the engines in engine-number order."""
    if not path.is_file():
        raise ConfigError(f"settings file not found: {path} (resolved: {path.resolve()})")
    with open(path, "rb") as f:
        try:
            data = tomllib.load(f)
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"{path}: not valid TOML ({exc})")
    play = data.get("play")
    if not isinstance(play, dict):
        raise ConfigError(f"{path}: [play] is missing")
    out_play = {}
    for name, kind in (("seconds", (int, float)), ("max_plies", int), ("stop_minutes", (int, float))):
        v = play.get(name)
        if not isinstance(v, kind) or isinstance(v, bool) or v <= 0:
            raise ConfigError(f"{path}: [play] {name} must be a positive number (given: {v!r})")
        out_play[name] = v
    engines = data.get("engines")
    if not isinstance(engines, dict) or not engines:
        raise ConfigError(f"{path}: [engines.<name>] is missing")
    out_eng = []
    numbers = set()
    for key, e in engines.items():
        if not re.fullmatch(r"[a-z0-9_]+", key):
            raise ConfigError(f"{path}: engine name {key!r}: use a-z, 0-9 and _ only")
        num, jobs, epath = e.get("number"), e.get("jobs"), e.get("path")
        if not isinstance(num, int) or isinstance(num, bool) or not 1 <= num <= 9:
            raise ConfigError(f"{path}: [engines.{key}] number must be one digit 1-9 (given: {num!r})")
        if num in numbers:
            raise ConfigError(f"{path}: [engines.{key}] number {num} is used twice")
        numbers.add(num)
        if not isinstance(jobs, int) or isinstance(jobs, bool) or jobs < 0:
            raise ConfigError(f"{path}: [engines.{key}] jobs must be 0 or more (given: {jobs!r})")
        if not isinstance(epath, str) or not epath:
            raise ConfigError(f"{path}: [engines.{key}] path is missing")
        out_eng.append({"key": key, "number": num, "jobs": jobs, "path": Path(epath)})
    out_eng.sort(key=lambda e: e["number"])
    total = sum(e["jobs"] for e in out_eng)
    if not 1 <= total <= 20:
        raise ConfigError(f"{path}: total jobs must be 1-20 (GitHub Free runs 20 jobs at once); given {total}")
    return {"play": out_play, "engines": out_eng}


def engine_by_key(cfg: dict, key: str) -> dict:
    for e in cfg["engines"]:
        if e["key"] == key:
            return e
    raise ConfigError(f"engine {key!r} is not in the settings (there: "
                      f"{', '.join(e['key'] for e in cfg['engines'])})")


# -----------------------------------------------------------------------------
# Start position
# -----------------------------------------------------------------------------

def check_sfen(given: str) -> str:
    """The start SFEN to use: empty = initial position of an even game.
    A leading 'sfen ' is allowed. Returns the SFEN as given (stripped);
    raises ValueError with the reason when it cannot start a game."""
    s = (given or "").strip()
    if s.startswith("sfen "):
        s = s[5:].strip()
    if not s:
        return R.STARTPOS_SFEN
    try:
        pos = R.parse_sfen(s)
    except (ValueError, KeyError) as exc:
        raise ValueError(f"not a valid SFEN ({exc})")
    if R.is_in_check(pos, "w" if pos.turn == "b" else "b"):
        raise ValueError("the side not to move is in check, so this position cannot occur in a game")
    if not R.legal_moves(pos):
        raise ValueError("the side to move has no legal move")
    return s


def sfen_move_number(sfen: "str | None") -> int:
    """Verbatim from nagisa3_selfplay.py 0.2.0."""
    if not sfen:
        return 1
    toks = sfen.split()
    if len(toks) < 4:
        return 1
    try:
        return max(1, int(toks[3]))
    except ValueError:
        return 1


def absolute_draw_ply(start_move_number: int, plies: int, forced: int) -> int:
    """Verbatim from nagisa3_selfplay.py 0.2.0."""
    return start_move_number - 1 + forced + plies


# -----------------------------------------------------------------------------
# Engine (USI). From tuyouraou_match.py 2026-12-09.1 Engine: the reader thread,
# the queue with timeouts, the option list and the stop handling are the same.
# Changed: the engine path comes from the toml, the position is sent as
# `position sfen ...`, and only `go movetime` is used.
# -----------------------------------------------------------------------------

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


def game_line(number: int, r: dict) -> str:
    result = {"b": "W", "w": "L", None: "D"}[r["winner"]]
    return f"{number}{result}{r['code']}"


# -----------------------------------------------------------------------------
# Writing files: atomic for whole files (script_coding_style.md 1), line by
# line with flush + fsync for the lines file, which must survive a job that
# is cut off.
# -----------------------------------------------------------------------------

def write_text_atomically(path: Path, text: str) -> None:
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


def refuse_existing(paths: list) -> bool:
    there = [p for p in paths if p.exists()]
    for p in there:
        log(f"Output already exists, nothing written: {p} (resolved: {p.resolve()})")
    return bool(there)


# -----------------------------------------------------------------------------
# Subcommands
# -----------------------------------------------------------------------------

def cmd_setup(args, cfg: dict) -> int:
    try:
        sfen = check_sfen(args.sfen)
    except ValueError as exc:
        log(f"Start SFEN {args.sfen!r}: {exc}")
        return 2
    include = []
    for e in cfg["engines"]:
        for j in range(1, e["jobs"] + 1):
            include.append({"engine": e["key"], "job": j})
    for e in cfg["engines"]:
        log(f"Engine {e['number']} {e['key']}: {e['jobs']} jobs, {e['path']}")
    p = cfg["play"]
    log(f"Seconds per move {p['seconds']:g}, ply cap {p['max_plies']}, "
        f"no new game after {p['stop_minutes']:g} minutes")
    log(f"Start SFEN: {sfen}")
    log(f"Jobs: {len(include)}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("matrix=" + json.dumps({"include": include}) + "\n")
            f.write("sfen=" + sfen + "\n")
    else:
        log("GITHUB_OUTPUT is not set (not on GitHub Actions); matrix: " + json.dumps({"include": include}))
    return 0


def cmd_play(args, cfg: dict) -> int:
    e = engine_by_key(cfg, args.engine)
    p = cfg["play"]
    try:
        sfen = check_sfen(args.sfen)
    except ValueError as exc:
        log(f"Start SFEN {args.sfen!r}: {exc}")
        return 2
    out_dir = Path(args.out)
    stem = f"{e['key']}_{args.job:02d}"
    lines_path = out_dir / f"{stem}.txt"
    log_path = out_dir / f"{stem}_engine.log"
    if refuse_existing([lines_path, log_path]):
        return 2
    if not e["path"].is_file():
        log(f"Engine not found: {e['path']} (resolved: {e['path'].resolve()})")
        return 2
    mode = e["path"].stat().st_mode
    if not mode & stat.S_IXUSR:
        os.chmod(e["path"], mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    movetime_ms = int(round(p["seconds"] * 1000))
    max_plies = p["max_plies"]
    stop_s = p["stop_minutes"] * 60.0
    threads = os.cpu_count() or 1
    draw_ply = absolute_draw_ply(sfen_move_number(sfen), max_plies, 0)

    log(f"tuyouraou_selfplay.py {SCRIPT_VERSION} play")
    log(f"Engine      : {e['number']} {e['key']} ({e['path']}), job {args.job}")
    log(f"Start SFEN  : {sfen}")
    log(f"Per move    : go movetime {movetime_ms}")
    log(f"Ply cap     : {max_plies} (MaxMovesToDraw {draw_ply})")
    log(f"Threads     : {threads}, USI_Hash {HASH_MB} MB")
    log(f"Stop        : no new game after {p['stop_minutes']:g} minutes")

    out_dir.mkdir(parents=True, exist_ok=True)
    games = dropped = failures = 0
    eng = None
    ticker = Ticker()
    with open(log_path, "a", encoding="utf-8") as elog, \
         open(lines_path, "a", encoding="utf-8", newline="\n") as lines:
        try:
            while time.monotonic() - SCRIPT_START < stop_s:
                if eng is None:
                    try:
                        eng = Engine(e["key"], e["path"], threads, HASH_MB, draw_ply, elog)
                    except EngineDead as exc:
                        failures += 1
                        log(f"Engine start failed ({failures} in a row): {exc}")
                        if failures >= MAX_START_FAILURES:
                            log(f"Stopped: {MAX_START_FAILURES} failed starts in a row.")
                            return 1
                        continue
                    failures = 0
                    log(f"Engine ready: {', '.join(f'{k} {v}' for k, v in eng.settings.items())}")
                g = games + 1
                t0 = time.monotonic()

                def on_ply(ply, usi, elapsed, g=g, t0=t0):
                    ticker.update(f"Game {g}  ply {ply}/{max_plies}  {usi}  {elapsed:.3f}s  "
                                  f"game {time.monotonic() - t0:.0f}s  job {_hms(time.monotonic() - SCRIPT_START)}")

                try:
                    r = play_one_game(eng, sfen, movetime_ms, max_plies, on_ply)
                except EngineDead as exc:
                    ticker.done()
                    dropped += 1
                    log(f"Game {g}: dropped, engine stopped answering ({exc}). Starting the engine again.")
                    eng.quit()
                    eng = None
                    continue
                ticker.done()
                line = game_line(e["number"], r)
                lines.write(line + "\n")
                lines.flush()
                os.fsync(lines.fileno())
                games += 1
                log(f"Game {g}: {line}  {r['reason']}, {r['plies']} plies, "
                    f"{time.monotonic() - t0:.1f} s, job {_hms(time.monotonic() - SCRIPT_START)}")
        finally:
            ticker.done()
            if eng is not None:
                eng.quit()
    log(f"Finished: {games} games written to {lines_path}, {dropped} dropped, "
        f"job {_hms(time.monotonic() - SCRIPT_START)}")
    return 0


def cmd_merge(args, cfg: dict) -> int:
    try:
        sfen = check_sfen(args.sfen)
    except ValueError as exc:
        log(f"Start SFEN {args.sfen!r}: {exc}")
        return 2
    in_dir, out_dir = Path(args.in_dir), Path(args.out)
    result_path, sfen_path = out_dir / "result.txt", out_dir / "sfen.txt"
    if refuse_existing([result_path, sfen_path]):
        return 2
    if not in_dir.is_dir():
        log(f"Input folder not found: {in_dir} (resolved: {in_dir.resolve()})")
        return 2
    all_lines: list[str] = []
    missing = bad = 0
    for e in cfg["engines"]:
        for j in range(1, e["jobs"] + 1):
            name = f"{e['key']}_{j:02d}.txt"
            hits = sorted(in_dir.rglob(name))
            if not hits:
                missing += 1
                log(f"{name}: not found (that job wrote no lines)")
                continue
            got = 0
            for raw in hits[0].read_text(encoding="utf-8").splitlines():
                s = raw.strip()
                if not s:
                    continue
                if len(s) != 3 or s[0] != str(e["number"]) or not LINE_RE_TAIL.match(s[1:]):
                    bad += 1
                    log(f"{name}: line not in the format, skipped: {s!r}")
                    continue
                all_lines.append(s)
                got += 1
            log(f"{name}: {got} games")
    out_dir.mkdir(parents=True, exist_ok=True)
    write_text_atomically(result_path, "".join(s + "\n" for s in all_lines))
    write_text_atomically(sfen_path, sfen + "\n")
    log(f"result.txt: {len(all_lines)} games; sfen.txt: {sfen}")
    if missing or bad:
        log(f"{missing} job file(s) missing, {bad} line(s) skipped.")
    return 0


# -----------------------------------------------------------------------------
# Entry
# -----------------------------------------------------------------------------

def _natural_int(s: str) -> int:
    """A natural number (1, 2, 3, ...). Verbatim from nagisa3_selfplay.py 0.2.0."""
    try:
        v = int(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a natural number, got {s!r}")
    if v < 1:
        raise argparse.ArgumentTypeError(f"expected a natural number >= 1, got {v}")
    return v


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Self-play of tuyouraou-11mini / 11micro on GitHub Actions: one line per game "
                    "(engine number, W/L/D from sente's view, reason 1-6). No game record is kept.")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG),
                    help=f"settings toml (default {DEFAULT_CONFIG})")
    ap.add_argument("--version", action="version", version=f"%(prog)s {SCRIPT_VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("setup", help="check the settings and the start SFEN; write the job list to GITHUB_OUTPUT")
    sp.add_argument("--sfen", default="", help="start SFEN (empty = initial position of an even game)")

    pp = sub.add_parser("play", help="play games until stop_minutes, one line per game")
    pp.add_argument("--engine", required=True, help="engine name in the settings (mini, micro)")
    pp.add_argument("--job", type=_natural_int, required=True, help="job number of this engine (1, 2, ...)")
    pp.add_argument("--sfen", default="", help="start SFEN (empty = initial position of an even game)")
    pp.add_argument("--out", required=True, help="output folder")

    mp = sub.add_parser("merge", help="join the lines of all jobs into result.txt and write sfen.txt")
    mp.add_argument("--in", dest="in_dir", required=True, help="folder holding the jobs' <engine>_<job>.txt")
    mp.add_argument("--sfen", default="", help="start SFEN used (empty = initial position of an even game)")
    mp.add_argument("--out", required=True, help="output folder")

    args = ap.parse_args()
    try:
        cfg = load_config(Path(args.config))
        if args.cmd == "setup":
            return cmd_setup(args, cfg)
        if args.cmd == "play":
            return cmd_play(args, cfg)
        return cmd_merge(args, cfg)
    except ConfigError as exc:
        log(str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
