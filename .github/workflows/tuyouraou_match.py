#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tuyouraou_match.py - つようら王11micro と つようら王11mini を、GitHub Actions の上で対局させ、結果を集計する。
組み合わせは mini 対 micro (既定)、mini 対 mini、micro 対 micro から選ぶ (--pair)。

置き場所: リポジトリの .github/workflows/ (tuyouraou-match.yml と同じフォルダ)。
実行: GitHub Actions のワークフロー tuyouraou-match.yml が、リポジトリのルートをカレントフォルダにして呼ぶ。

使い方 (ワークフローの中で):
  python3 .github/workflows/tuyouraou_match.py play --shard 3 --shards 10 --games 400 --seconds 1 --out match_out
  python3 .github/workflows/tuyouraou_match.py play --pair mini-mini --shard 3 --shards 10 --games 400 --seconds 0.1 --out match_out
  python3 .github/workflows/tuyouraou_match.py play --sfen "lnsgkgsnl/1r5b1/ppppppppp/9/9/2P6/PP1PPPPPP/1B5R1/LNSGKGSNL w - 2" ...
  python3 .github/workflows/tuyouraou_match.py summary --in result --out result/summary.txt

play: 総局数 --games を --shards 本のジョブに分けたうちの、--shard 番目のジョブの分を指す。
  - 1 本のジョブの局数は、総局数 ÷ ジョブ数 を切り上げ、さらに偶数に切り上げた数 (先後を同じ数にするため)。
  - --pair で組み合わせを選ぶ。mini-micro (既定): micro と mini。局ごとに先後を入れ替える (1 局目は micro が先手)。
    mini-mini / micro-micro: 同じエンジンを 2 つ起動し、先手と後手を指させる (局ごとに 2 つの先後を入れ替える)。
  - 開始局面は、--sfen が無いか空なら平手の初期局面。--sfen に SFEN を渡すと、どの局もその局面から始める
    (先頭の "sfen " は付けても付けなくてもよい)。読めない SFEN、手番でない側の玉に王手がかかっている局面、
    手番の側に指せる手が無い局面は、1 局も指す前に、渡された文字列と理由を出して止まる。定跡は使わない。
  - 1 手の制限は、--seconds のときは go movetime (秒数)、--nodes のときは go nodes (ノード数)。どちらか一方を指定する。
    エンジンが考えている間、相手のエンジンは考えない (先読みなし)。
  - 1 局ずつ CSA ファイル (V3.0) を --out に書く。名前は sNN_gNNN_先手_後手.csa (ジョブの番号と局の番号で一意)。
  - 引き分けの手数は --plies 手 (既定 320)。開始局面から この手数を指し終えたら %MAX_MOVES。エンジンには
    MaxMovesToDraw で、SFEN の手数を足した手数 (SFEN の手数 − 1 + --plies) を伝える (平手の初期局面なら --plies と同じ)。
  - 千日手 (同じ局面が 4 回) は %SENNICHITE。そのうち一方が王手を続けていたときは、王手をした側の反則負け
    (%+ILLEGAL_ACTION / %-ILLEGAL_ACTION。CSA の仕様に連続王手の千日手の記号は無いので、反則行為の記号を使い、
    内容をコメントに書く)。
  - 入玉宣言 (bestmove win) は 27 点法で確かめる。条件を満たせば %KACHI、満たさなければ %ILLEGAL_MOVE (理由はコメント)。
  - ジョブには 6 時間の上限がある。--stop-minutes 分 (既定 330) を超えそうなら、次の局を始めずに終える
    (それまでの局は残る)。秒でもノードでも同じ (経過時間と、それまででいちばん長かった局の時間で決める)。
summary: --in の下にある CSA を全部読み、勝敗、得点率、レーティング差と 95% 信頼区間を --out に書き、画面にも出す。
  先手と後手の名前の組み合わせごとに分けて集計する。mini 対 micro は mini から見た結果 (これまでと同じ)。
  同じエンジンどうし (mini 対 mini など) は、先手から見た結果 (先手の勝敗、得点率、先手 − 後手のレーティング差)。
  環境変数 GITHUB_STEP_SUMMARY があれば (GitHub Actions の中)、同じ内容を実行結果のページの要約にも書く。

CSA の書き方 (CSA 標準棋譜ファイル形式 V3.0: http://www2.computer-shogi.org/protocol/record_v3.html):
  'CSA encoding=UTF-8 / V3.0 / N+ / N- / $START_TIME / $END_TIME / $TIME / $MAX_MOVES / $JISHOGI / PI / + のあと、
  (--nodes のときは $TIME を書かず、その場所に $NOTE:1手 N ノード (go nodes) と書く。CSA V3.0 に
  ノード数の制限を書く欄は無いので、仕様にある自由記述の欄 $NOTE を使う。)
  指し手の行、T の行 (その手に使った秒数。小数 3 桁まで)、'** の行 (評価値、読み筋、#ノード数) を手ごとに書く。
  開始局面が平手の初期局面でないときは、PI の代わりに P1〜P9、P+、P- (持駒) と手番の行で局面を書き、
  その前に注釈の行 'SFEN <開始局面の SFEN> を書く (summary が開始局面を示すために読む)。
  評価値は先手から見た整数。詰みの評価値は ±(32000 − 詰みまでの手数) で書く (32000 はやねうら王の詰みの値)。
  読み筋は、指した手のあとに続く手順 (相手の手から)。終局は % の行。

レーティング差: 得点率 p (勝ち 1、引き分け 0.5、負け 0 の平均) から 400 × log10(p / (1 − p))。
  95% 信頼区間は、1 局ごとの得点の標準誤差から p の区間を出し、同じ式でレーティング差に直したもの。
  p が 0 か 1 のとき (一方が 1 局も得点していない) は、差は求められない。

必要なパッケージ (cshogi) は無ければ起動時に pip で自動導入する。パスはすべてカレントフォルダからの相対パス。

版:
  - 2026-12-08.1 [追加] 初版。
  - 2026-12-08.2 [修正] GitHub Actions の上で、pip で python-shogi を入れたあとの読み込みが ModuleNotFoundError で止まった。
                 pip が、起動したときには無かった利用者用の置き場所 (~/.local) に入れたため。入れたあと、その置き場所を
                 読み込む場所に足す。
  - 2026-12-08.3 [変更] 盤の判定 (合法手、王手、千日手の局面、入玉宣言の点数) と CSA の指し手を、python-shogi から
                 cshogi に替える (プロジェクトで盤の判定に使うと決めているライブラリ)。千日手は、盤・手番・持駒が
                 同じ局面の出現回数を自分で数える。
  - 2026-12-09.1 [追加] play に --nodes (go nodes) を足す。--seconds とどちらか一方を指定する。--seconds のときの
                 動作と CSA は変えない。--nodes のときの CSA は $TIME の代わりに $NOTE に制限を書く。
  - 2026-12-15.1 [追加] play に --pair (mini-micro / mini-mini / micro-micro) を足す。既定の mini-micro の動作と
                 CSA は変えない。summary は先手と後手の名前の組み合わせごとに集計する (mini 対 micro の集計の
                 文はこれまでと同じ)。
  - 2026-12-15.2 [追加] play に --sfen (開始局面) を足す。無いか空なら、これまでと同じ平手の初期局面で、CSA も
                 変えない。summary は、手番の行 (+ / -) から開始局面の手番を読んで勝敗を決め、平手の初期局面で
                 ない組には開始局面の行を足す。
"""
from __future__ import annotations

import argparse
import importlib
import math
import os
import queue
import re
import site
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

SCRIPT_VERSION = "2026-12-15.2"

# ---------------------------------------------------------------- 定数
ENGINE_DIR = Path("shogi") / "engine"
ENGINES = {
    "micro": {"name": "tuyouraou-11micro",
              "path": ENGINE_DIR / "tuyouraou-11micro-linux" / "9.80git-c1b80eaa" / "tuyouraou-11micro"},
    "mini": {"name": "tuyouraou-11mini",
             "path": ENGINE_DIR / "tuyouraou-11mini-linux" / "9.80git-c1b80eaa" / "tuyouraou-11mini"},
}
ORDER = ("micro", "mini")             # 1 局目の先手、後手
PAIRS = {                             # --pair の値: (1 局目の先手、後手)。局ごとに入れ替える
    "mini-micro": ORDER,
    "mini-mini": ("mini", "mini"),
    "micro-micro": ("micro", "micro"),
}
HASH_MB = 1024                        # エンジンの既定値と同じ
MATE_VALUE = 32000                    # やねうら王の詰みの値
STOP_GRACE = 30.0                     # 指定の時間を過ぎても bestmove が来ないとき、stop を送るまでの秒数
DEAD_GRACE = 10.0                     # stop を送ってから、エンジンが止まったとみなすまでの秒数
SLOW_NPS = 100_000                    # --nodes のとき、bestmove を待つ時間の見積もりに使う遅めの nps (自分で決めた値。
                                      # 2026-12-08 の GitHub の実行 #2 で、時間を 9 割以上使った手の nps の最小は
                                      # mini 354,038、micro 634,125。その 3 分の 1 以下にした)
JST = timezone(timedelta(hours=9))

REQUIRED = {"cshogi": "cshogi"}

cshogi = None                         # ensure_packages の後に読み込む


def ensure_packages(required=REQUIRED):
    """無いパッケージを pip で入れる。"""
    missing = []
    for module, package in required.items():
        try:
            __import__(module)
        except ImportError:
            missing.append(package)
    if missing:
        print("足りないパッケージを入れます:", " ".join(missing), flush=True)
        subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])
        importlib.invalidate_caches()
        if site.ENABLE_USER_SITE and site.getusersitepackages() not in sys.path:
            site.addsitedir(site.getusersitepackages())     # pip が今作ったばかりの置き場所を、読み込む場所に足す


def load_cshogi():
    global cshogi, BIG
    import cshogi as _cshogi
    cshogi = _cshogi
    BIG = {cshogi.BISHOP, cshogi.ROOK, cshogi.PROM_BISHOP, cshogi.PROM_ROOK}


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

    def think(self, moves: list, go: dict, sfen=None):
        """局面を送って考えさせ、(bestmove, 最後の info の辞書, かかった秒数) を返す。
        go は {"movetime": ミリ秒} か {"nodes": ノード数}。sfen は開始局面 (None なら平手の初期局面)。"""
        base = "position startpos" if sfen is None else f"position sfen {sfen}"
        self.send(base + (" moves " + " ".join(moves) if moves else ""))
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


# ---------------------------------------------------------------- 盤 (cshogi) と CSA

# 大駒 (入玉宣言で 5 点): 盤上の駒の種類と、持駒の並び (歩 香 桂 銀 金 角 飛) の番号
BIG = None                            # load_cshogi で決める
BIG_HAND = (5, 6)                     # 持駒の角、飛


def position_key(board) -> str:
    """千日手を数えるための局面 (盤、手番、持駒)。SFEN から手数を除いたもの。"""
    return " ".join(board.sfen().split()[:3])


def to_move(board, usi: str) -> int:
    """usi を board で指せる手にする。指せない手なら 0。"""
    try:
        move = board.move_from_usi(usi)
    except Exception:
        return 0
    return move if move and board.is_legal(move) else 0


def csa_move(board, move: int) -> str:
    """board で move を指したときの CSA の指し手 (board はまだ動かさない)。"""
    return ("+" if board.turn == cshogi.BLACK else "-") + cshogi.move_to_csa(move)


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


def csa_pv(board_after, pv_after: list) -> str:
    """指した手のあとに続く読み筋を CSA の指し手で並べる (指せない手が来たらそこで切る)。"""
    b = board_after.copy()
    out = []
    for usi in pv_after:
        move = to_move(b, usi)
        if not move:
            break
        out.append(csa_move(b, move))
        b.push(move)
    return " ".join(out)


def declaration_ok(board) -> tuple:
    """手番の側の入玉宣言が 27 点法 (CSA) の条件を満たすか。(結果, 理由)。"""
    side = board.turn
    camp = (0, 1, 2) if side == cshogi.BLACK else (6, 7, 8)          # 段 (a = 0)
    king = board.king_square(side)
    if king % 9 not in camp:
        return False, "玉が敵陣に入っていない"
    if board.is_check():
        return False, "王手がかかっている"
    count = points = 0
    for sq in range(81):
        if sq % 9 not in camp or sq == king:
            continue
        p = board.piece(sq)
        if p == cshogi.NONE or (p >= cshogi.WPAWN) != (side == cshogi.WHITE):
            continue
        count += 1
        points += 5 if cshogi.piece_to_piece_type(p) in BIG else 1
    for i, n in enumerate(board.pieces_in_hand[side]):
        points += n * (5 if i in BIG_HAND else 1)
    need = 28 if side == cshogi.BLACK else 27
    if count < 10:
        return False, f"敵陣の駒が {count} 枚 (10 枚以上が必要)"
    if points < need:
        return False, f"点数が {points} 点 ({need} 点以上が必要)"
    return True, f"敵陣の駒 {count} 枚、{points} 点"


def repetition_result(keys: list, checks: list):
    """同じ局面が 4 回になったとき、(終局の記号, コメント) を返す。そうでなければ None。
    keys[i] は i 手目を指したあとの局面 (keys[0] は開始局面)。
    checks[i] は i 手目について (指した側, その手が王手だったか)。"""
    now = len(keys) - 1
    if keys.count(keys[now]) < 4:
        return None
    first = keys.index(keys[now])              # この局面が最初に現れた手数
    span = range(first + 1, now + 1)           # その次の手から今の手まで
    for side in (cshogi.BLACK, cshogi.WHITE):
        own = [i for i in span if checks[i][0] == side]
        if own and all(checks[i][1] for i in own):
            loser = "+" if side == cshogi.BLACK else "-"
            who = "先手" if side == cshogi.BLACK else "後手"
            return (f"%{loser}ILLEGAL_ACTION",
                    f"' 連続王手の千日手 ({who}が王手を続けた。{first} 手目のあとと同じ局面が 4 回目)")
    return "%SENNICHITE", None


def check_sfen(given: str):
    """開始局面の SFEN を確かめる。空なら None (平手の初期局面)。先頭の "sfen " は外す。
    使えない局面なら ValueError (理由つき)。"""
    s = " ".join((given or "").split())
    if s.startswith("sfen "):
        s = s[5:]
    if not s:
        return None
    if len(s.split()) < 3:
        raise ValueError("盤面・手番・持駒の 3 つの欄が要る")
    try:
        board = cshogi.Board(s)
    except Exception as exc:
        raise ValueError(f"SFEN として読めない ({exc})")
    tk = s.split()
    other = cshogi.Board(" ".join([tk[0], "w" if tk[1] == "b" else "b"] + tk[2:]))   # 手番だけを替えた局面
    if other.is_check():
        raise ValueError("手番でない側の玉に王手がかかっている (対局では起きない局面)")
    if not list(board.legal_moves):
        raise ValueError("手番の側に指せる手が無い")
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


def play_game(black: Engine, white: Engine, go: dict, max_plies: int, progress, game_label: str,
              sfen=None) -> dict:
    """1 局を指す。CSA の本体 (指し手から終局まで) の行と、結果を返す。sfen は開始局面 (None なら平手の初期局面)。"""
    board = cshogi.Board() if sfen is None else cshogi.Board(sfen)
    moves, body = [], []
    keys, checks = [position_key(board)], [None]
    result = None                       # "black" / "white" / "draw" / None (中断)
    end = None
    for eng in (black, white):
        eng.new_game()
    while True:
        ply = len(moves) + 1
        if ply > max_plies:
            end, result = "%MAX_MOVES", "draw"
            break
        eng = black if board.turn == cshogi.BLACK else white
        mover_black = board.turn == cshogi.BLACK
        progress.set_note(f"{game_label} {ply} 手目 ({eng.name})")
        try:
            best, info, spent = eng.think(moves, go, sfen)
        except EngineDead as exc:
            body.append(f"' 中断: {exc}")
            end, result = "%CHUDAN", None
            break
        if best == "resign":
            end, result = "%TORYO", ("white" if mover_black else "black")
            break
        if best == "win":
            ok, why = declaration_ok(board)
            body.append(f"' 入玉宣言: {why}")
            if ok:
                end, result = "%KACHI", ("black" if mover_black else "white")
            else:
                end, result = "%ILLEGAL_MOVE", ("white" if mover_black else "black")
            break
        move = to_move(board, best)
        if not move:
            body.append(f"' 反則: 指せない手 {best}")
            end, result = "%ILLEGAL_MOVE", ("white" if mover_black else "black")
            break
        body.append(csa_move(board, move))
        board.push(move)
        moves.append(best)
        body.append(f"T{spent:.3f}")
        value = csa_eval(info, mover_black)
        if value is not None:
            pv = info.get("pv", [])
            rest = pv[1:] if pv and pv[0] == best else []
            line = f"'** {value}"
            pv_csa = csa_pv(board, rest)
            if pv_csa:
                line += " " + pv_csa
            if "nodes" in info:
                line += f" #{info['nodes']}"
            body.append(line)
        keys.append(position_key(board))
        checks.append((cshogi.BLACK if mover_black else cshogi.WHITE, board.is_check()))
        rep = repetition_result(keys, checks)
        if rep is not None:
            end, comment = rep
            if comment:
                body.append(comment)
            result = ("white" if end == "%+ILLEGAL_ACTION" else "black" if end == "%-ILLEGAL_ACTION" else "draw")
            break
    body.append(end)
    if result is not None:
        black.game_over("draw" if result == "draw" else "win" if result == "black" else "lose")
        white.game_over("draw" if result == "draw" else "win" if result == "white" else "lose")
    return {"body": body, "result": result, "end": end, "plies": len(moves)}


def csa_header(black_name: str, white_name: str, start: datetime, finish: datetime,
               seconds, nodes, max_plies: int, sfen=None) -> list:
    if nodes is not None:
        limit = f"$NOTE:1手 {nodes} ノード (go nodes)"   # CSA V3.0 にノード数の欄は無い
    else:
        limit = f"$TIME:0+{seconds:g}+0"
    return ["'CSA encoding=UTF-8",
            "V3.0",
            f"N+{black_name}",
            f"N-{white_name}",
            f"$START_TIME:{start.strftime('%Y/%m/%d %H:%M:%S')}",
            f"$END_TIME:{finish.strftime('%Y/%m/%d %H:%M:%S')}",
            limit,
            f"$MAX_MOVES:{max_plies}",
            "$JISHOGI:27"] + csa_position(sfen)


def csa_position(sfen) -> list:
    """開始局面の行。平手の初期局面なら PI と +。それ以外は 'SFEN の注釈、P1〜P9、P+、P-、手番。"""
    if sfen is None:
        return ["PI", "+"]
    return [f"'SFEN {sfen}"] + [line for line in cshogi.Board(sfen).csa_pos().splitlines() if line.strip()]


# ---------------------------------------------------------------- play

def shard_games(total: int, shards: int) -> int:
    n = -(-total // shards)
    return n + (n % 2)


def cmd_play(args) -> int:
    started = time.monotonic()
    print(f"tuyouraou_match.py 版 {SCRIPT_VERSION}  play", flush=True)
    order = PAIRS[args.pair]
    same = order[0] == order[1]
    for key in sorted(set(order)):
        path = ENGINES[key]["path"]
        if not path.is_file():
            raise SystemExit(f"エンジンが見つからない: {path} (リポジトリのルートで実行してください)")
    try:
        sfen = check_sfen(args.sfen)
    except ValueError as exc:
        raise SystemExit(f"--sfen の局面を使えない: {exc}\n  渡された文字列: {args.sfen!r}")
    draw_ply = absolute_draw_ply(sfen_move_number(sfen), args.plies, 0)
    games = shard_games(args.games, args.shards)
    threads = args.threads or os.cpu_count() or 1
    if args.nodes is not None:
        go = {"nodes": args.nodes}
        limit_text = f"1 手 {args.nodes} ノード"
    else:
        go = {"movetime": max(1, int(round(args.seconds * 1000)))}
        limit_text = f"1 手 {args.seconds:g} 秒"
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pair_text = f"{ENGINES[order[0]]['name']} 対 {ENGINES[order[1]]['name']}" + ("" if same else " (先後交互)")
    print(f"ジョブ {args.shard}/{args.shards}: {pair_text}、{games} 局 (総局数 {args.games})、{limit_text}、"
          f"Threads {threads}、USI_Hash {args.hash} MB、引き分け {args.plies} 手、"
          f"打ち切り {args.stop_minutes:g} 分", flush=True)
    print(f"開始局面: {'平手の初期局面' if sfen is None else 'sfen ' + sfen}"
          + ("" if draw_ply == args.plies else f" (エンジンの MaxMovesToDraw {draw_ply})"), flush=True)

    engines = {}                                       # 0: 1 局目の先手、1: 1 局目の後手

    def start_engines():
        for slot, key in enumerate(order):
            suffix = f"_{slot + 1}" if same else ""     # 同じエンジンを 2 つ起動するときは、記録を分ける
            engines[slot] = Engine(key, threads, args.hash, draw_ply,
                                   out / f"s{args.shard:02d}_{ENGINES[key]['name']}{suffix}.stderr.log")

    def stop_engines():
        for eng in engines.values():
            eng.quit()
        engines.clear()

    start_engines()
    for slot in (0, 1):
        print(f"  {engines[slot].name}: " + ", ".join(f"{k}={v}" for k, v in engines[slot].settings.items()),
              flush=True)

    progress = Progress(total=games, label="対局")
    longest = 0.0
    played = 0
    try:
        for g in range(games):
            elapsed = time.monotonic() - started
            if elapsed + longest > args.stop_minutes * 60:
                say(progress, f"打ち切り: 経過 {_hms(elapsed)} + いちばん長かった局 {_hms(longest)} が "
                              f"{args.stop_minutes:g} 分を超えるので、{g} 局で終える")
                break
            black_slot, white_slot = (0, 1) if g % 2 == 0 else (1, 0)
            black, white = engines[black_slot], engines[white_slot]
            label = f"{g + 1} 局目"
            progress.update(g, label)
            t0 = time.monotonic()
            start = datetime.now(JST)
            game = play_game(black, white, go, args.plies, progress, label, sfen)
            finish = datetime.now(JST)
            longest = max(longest, time.monotonic() - t0)
            name = f"s{args.shard:02d}_g{g + 1:03d}_{black.name}_{white.name}.csa"
            lines = csa_header(black.name, white.name, start, finish, args.seconds, args.nodes,
                               args.plies, sfen) + game["body"]
            with open(out / name, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(lines) + "\n")
            played += 1
            winner = {"black": "先手 " + black.name if same else black.name,
                      "white": "後手 " + white.name if same else white.name,
                      "draw": "引き分け", None: "中断"}[game["result"]]
            say(progress, f"{label}: 先手 {black.name} 後手 {white.name}  {game['end']}  {game['plies']} 手  "
                          f"勝ち {winner}  ({_hms(time.monotonic() - t0)})  → {name}")
            if game["result"] is None:                 # エンジンが止まった。立ち上げ直して続ける
                stop_engines()
                start_engines()
            progress.update(g + 1, label)
    finally:
        progress.done()
        stop_engines()
    print(f"ジョブ {args.shard}: {played} 局を書いた  所要時間 {_hms(time.monotonic() - started)}", flush=True)
    return 0


# ---------------------------------------------------------------- summary

def read_csa(path: Path):
    """(先手の名前, 後手の名前, 先手の得点, 終局の記号, 手数, 開始局面の SFEN) を返す。
    結果の無い局 (%CHUDAN など) は得点 None。開始局面が平手の初期局面なら SFEN は None。"""
    black = white = end = sfen = None
    plies = 0
    start_black = True                                  # 開始局面の手番 (手番の行 + / -)
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("'SFEN ") and sfen is None:
            sfen = line[6:].strip()
        elif line in ("+", "-") and plies == 0:
            start_black = line == "+"
        elif line.startswith("N+"):
            black = line[2:]
        elif line.startswith("N-"):
            white = line[2:]
        elif re.fullmatch(r"[+-]\d{4}[A-Z]{2}", line):
            plies += 1
        elif line.startswith("%"):
            end = line.split(",")[0]
    to_move_black = start_black == (plies % 2 == 0)     # 終局の時点で手番の側
    if end in ("%TORYO", "%ILLEGAL_MOVE", "%TIME_UP", "%TSUMI"):
        score = 0.0 if to_move_black else 1.0           # 手番の側の負け
    elif end == "%KACHI":
        score = 1.0 if to_move_black else 0.0           # 手番の側の勝ち
    elif end == "%+ILLEGAL_ACTION":
        score = 0.0
    elif end == "%-ILLEGAL_ACTION":
        score = 1.0
    elif end in ("%SENNICHITE", "%MAX_MOVES", "%JISHOGI", "%HIKIWAKE"):
        score = 0.5
    else:
        score = None
    return black, white, score, end, plies, sfen


def elo(p: float) -> float:
    return 400.0 * math.log10(p / (1.0 - p))


def summary_text(group: dict, max_t: float) -> list:
    """1 つの組み合わせの集計の文を返す。group は read_csa の結果を集めたもの。"""
    a, b = group["a"], group["b"]                        # b から見た結果を書く (同じエンジンどうしは先手から)
    same = group["same"]
    scores, by_color, ends, plies, skipped = (group["scores"], group["by_color"], group["ends"],
                                              group["plies"], group["skipped"])
    n = len(scores)
    win = sum(1 for s in scores if s == 1.0)
    loss = sum(1 for s in scores if s == 0.0)
    draw = n - win - loss
    who = "先手" if same else b
    lines = [f"# {b} 対 {a} の結果 (tuyouraou_match.py 版 {SCRIPT_VERSION})", ""]
    if group.get("start"):
        lines.append(f"- 開始局面: {group['start']}")
    lines.append(f"- 集計した局: {n} 局 ({who}の {win} 勝 {loss} 敗 {draw} 分)" if same else
                 f"- 集計した局: {n} 局 ({b} の {win} 勝 {loss} 敗 {draw} 分)")
    if skipped:
        lines.append(f"- 集計から外した局 (結果の無い局): {len(skipped)} 局 — " + "、".join(skipped))
    if n:
        p = sum(scores) / n
        lines.append(f"- {who}の得点率: {p * 100:.2f}%" if same else f"- {b} の得点率: {p * 100:.2f}%")
        if not same:
            for color, label in (("black", "先手"), ("white", "後手")):
                c = by_color[color]
                if c:
                    lines.append(f"  - {b} が{label}のとき: {len(c)} 局、得点率 {sum(c) / len(c) * 100:.2f}%")
        diff = "先手 − 後手" if same else f"{b} − {a}"
        if 0.0 < p < 1.0 and n >= 2:
            var = sum((s - p) ** 2 for s in scores) / n
            se = math.sqrt(var / n)
            lo, hi = max(p - 1.96 * se, 1e-9), min(p + 1.96 * se, 1 - 1e-9)
            lines.append(f"- レーティング差 ({diff}): {elo(p):+.1f}  "
                         f"(95% 信頼区間 {elo(lo):+.1f} 〜 {elo(hi):+.1f})")
        else:
            lines.append(f"- レーティング差: 求められない (一方が 1 局も得点していない、または局数が足りない)")
        lines.append(f"- 平均手数: {sum(plies) / len(plies):.1f} 手 (最短 {min(plies)}、最長 {max(plies)})")
    lines.append(f"- 終局の内訳: " + "、".join(f"{k} {v}" for k, v in sorted(ends.items(), key=lambda kv: str(kv[0]))))
    lines.append(f"- 1 手にかかった時間の最大: {max_t:.3f} 秒")
    return lines


def cmd_summary(args) -> int:
    print(f"tuyouraou_match.py 版 {SCRIPT_VERSION}  summary", flush=True)
    files = sorted(Path(args.inp).rglob("*.csa"))
    if not files:
        raise SystemExit(f"{Path(args.inp).resolve()} に CSA が一つも無い")
    micro, mini = ENGINES["micro"]["name"], ENGINES["mini"]["name"]
    groups = {}                                          # 先手と後手の名前の組 → 集計
    progress = Progress(total=len(files), label="CSA")
    try:
        for i, path in enumerate(files, 1):
            black, white, score, end, n, start = read_csa(path)
            key = (tuple(sorted((str(black), str(white)))), start or "")
            g = groups.get(key)
            if g is None:
                same = black == white
                if same:
                    a = b = black
                elif set(key[0]) == {micro, mini}:
                    a, b = micro, mini                   # mini から見る (これまでと同じ)
                else:
                    a, b = key[0][1], key[0][0]
                g = groups[key] = {"a": a, "b": b, "same": same, "scores": [], "plies": [], "skipped": [],
                                   "start": f"sfen {start}" if start else None,
                                   "by_color": {"black": [], "white": []}, "ends": {}, "max_t": 0.0}
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("T"):
                    try:
                        g["max_t"] = max(g["max_t"], float(line[1:]))
                    except ValueError:
                        pass
            g["ends"][end] = g["ends"].get(end, 0) + 1
            if score is None:
                g["skipped"].append(f"{path.name} ({end})")
            else:
                s = score if g["same"] or black == g["b"] else 1.0 - score
                g["scores"].append(s)
                g["by_color"]["black" if black == g["b"] else "white"].append(s)
                g["plies"].append(n)
            progress.update(i, path.name)
    finally:
        progress.done()

    order = sorted(groups, key=lambda k: (set(k[0]) != {micro, mini}, k))   # mini 対 micro を先に
    blocks = ["\n".join(summary_text(groups[k], groups[k]["max_t"])) for k in order]
    text = "\n\n".join(blocks) + "\n"

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    print(text, flush=True)
    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as f:
            f.write(text)
    print(f"保存: {out}", flush=True)
    return 0


# ---------------------------------------------------------------- main

def parse_args(argv):
    ap = argparse.ArgumentParser(prog="tuyouraou_match.py",
                                 description="つようら王11micro と 11mini を対局させ (play)、結果を集計する (summary)。")
    ap.add_argument("--version", action="version", version="tuyouraou_match.py " + SCRIPT_VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("play", help="1 本のジョブの分の対局を指す")
    p.add_argument("--pair", choices=sorted(PAIRS), default="mini-micro",
                   help="組み合わせ (既定 mini-micro: micro と mini を先後交互。mini-mini / micro-micro: 同じエンジンどうし)")
    p.add_argument("--sfen", default="",
                   help="開始局面の SFEN (無いか空なら平手の初期局面。先頭の sfen は付けても付けなくてもよい)")
    p.add_argument("--shard", type=int, required=True, help="このジョブの番号 (1 から)")
    p.add_argument("--shards", type=int, required=True, help="ジョブの数")
    p.add_argument("--games", type=int, required=True, help="総局数 (全部のジョブの合計)")
    limit = p.add_mutually_exclusive_group(required=True)
    limit.add_argument("--seconds", type=float, help="1 手の秒数 (go movetime)")
    limit.add_argument("--nodes", type=int, help="1 手のノード数 (go nodes)")
    p.add_argument("--out", required=True, help="CSA を書くフォルダ")
    p.add_argument("--plies", type=int, default=320, help="引き分けにする手数 (既定 320)")
    p.add_argument("--threads", type=int, default=0, help="エンジンの Threads (既定: CPU の数)")
    p.add_argument("--hash", type=int, default=HASH_MB, help=f"エンジンの USI_Hash (MB。既定 {HASH_MB})")
    p.add_argument("--stop-minutes", type=float, default=330.0,
                   help="この分数を超えそうなら次の局を始めない (既定 330。ジョブの上限は 360 分)")
    s = sub.add_parser("summary", help="CSA を集計する")
    s.add_argument("--in", dest="inp", required=True, help="CSA があるフォルダ (下のフォルダも読む)")
    s.add_argument("--out", required=True, help="集計を書くファイル")
    args = ap.parse_args(argv)
    if args.cmd == "play" and not (1 <= args.shard <= args.shards):
        ap.error("--shard は 1 から --shards の範囲")
    if args.cmd == "play" and args.nodes is not None and not args.nodes >= 1:
        ap.error(f"--nodes は 1 以上の整数 (渡された値: {args.nodes})")
    return args


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    ensure_packages()
    load_cshogi()
    return cmd_play(args) if args.cmd == "play" else cmd_summary(args)


if __name__ == "__main__":
    sys.exit(main())
