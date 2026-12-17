// maia2_core.mjs — shogi rules, Maia-2 input encoding, seeded sampling, KIF writer.
// Plain ES module with no dependencies, so the same file runs in a browser and in Node.
// Square index: sq = (file - 1) * 9 + (rank - 1)  (1一 = 0, 9九 = 80), the same as cshogi.
// Piece code: color * 16 + type. type 1..14 = P L N S B R G K +P +L +N +S +B(H) +R(D). color 0 = sente.

export const SFEN_START = 'lnsgkgsnl/1r5b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL b - 1';
const P = 1, L = 2, N = 3, S = 4, B = 5, R = 6, G = 7, K = 8, H = 13, D = 14;
const SFEN_LETTER = { p: P, l: L, n: N, s: S, b: B, r: R, g: G, k: K };
const LETTER_OF = ['', 'P', 'L', 'N', 'S', 'B', 'R', 'G', 'K'];

const ORTH = [[0, -1], [0, 1], [1, 0], [-1, 0]];
const DIAG = [[1, -1], [-1, -1], [1, 1], [-1, 1]];
const GOLD = [[0, -1], [1, -1], [-1, -1], [1, 0], [-1, 0], [0, 1]];
const STEPS = {
  [P]: [[0, -1]], [N]: [[1, -2], [-1, -2]],
  [S]: [[0, -1], [1, -1], [-1, -1], [1, 1], [-1, 1]],
  [G]: GOLD, [K]: [...ORTH, ...DIAG], 9: GOLD, 10: GOLD, 11: GOLD, 12: GOLD,
  [H]: ORTH, [D]: DIAG, [L]: [], [B]: [], [R]: [],
};
const SLIDES = { [L]: [[0, -1]], [B]: DIAG, [R]: ORTH, [H]: DIAG, [D]: ORTH };

export const fileOf = (sq) => Math.floor(sq / 9) + 1;
export const rankOf = (sq) => (sq % 9) + 1;
const sqOf = (file, rank) => (file - 1) * 9 + (rank - 1);

export class Position {
  constructor() {
    this.board = new Int8Array(81);
    this.hands = [new Int8Array(8), new Int8Array(8)]; // index = type 1..7
    this.turn = 0;
  }
  // Throws Error with the reason when the SFEN is malformed.
  static fromSfen(sfen) {
    const bad = (why) => { throw new Error(`bad SFEN (${why}): ${JSON.stringify(sfen)}`); };
    const parts = String(sfen).trim().split(/\s+/);
    if (parts.length < 3 || parts.length > 4) bad('expected "board turn hands [move]"');
    if (!/^[bw]$/.test(parts[1])) bad('turn must be b or w');
    if (!/^(-|(\d*[PLNSGBRplnsgbr])+)$/.test(parts[2])) bad('hands');
    const rows = parts[0].split('/');
    if (rows.length !== 9) bad('board must have 9 ranks');
    for (const row of rows) {
      if (!/^(\+?[plnsgbrkPLNSGBRK]|[1-9])+$/.test(row) || /\+[kKgG]/.test(row)) bad(`rank "${row}"`);
      const width = row.replace(/\+/g, '').split('').reduce((w, ch) => w + (/[1-9]/.test(ch) ? Number(ch) : 1), 0);
      if (width !== 9) bad(`rank "${row}" is not 9 squares`);
    }
    if ((parts[0].match(/K/g) || []).length !== 1 || (parts[0].match(/k/g) || []).length !== 1) bad('each side needs one king');
    const pos = new Position();
    const [bd, turn, hand] = sfen.trim().split(/\s+/);
    let rank = 1, file = 9, promote = false;
    for (const ch of bd) {
      if (ch === '/') { rank++; file = 9; continue; }
      if (ch === '+') { promote = true; continue; }
      if (/[1-9]/.test(ch)) { file -= Number(ch); continue; }
      const type = SFEN_LETTER[ch.toLowerCase()] + (promote ? 8 : 0);
      const color = ch === ch.toUpperCase() ? 0 : 1;
      pos.board[sqOf(file, rank)] = color * 16 + type;
      file--; promote = false;
    }
    pos.turn = turn === 'b' ? 0 : 1;
    if (hand && hand !== '-') {
      let count = 0;
      for (const ch of hand) {
        if (/[0-9]/.test(ch)) { count = count * 10 + Number(ch); continue; }
        pos.hands[ch === ch.toUpperCase() ? 0 : 1][SFEN_LETTER[ch.toLowerCase()]] += count || 1;
        count = 0;
      }
    }
    return pos;
  }
  clone() {
    const p = new Position();
    p.board.set(this.board); p.hands[0].set(this.hands[0]); p.hands[1].set(this.hands[1]);
    p.turn = this.turn;
    return p;
  }
  // SFEN without the move number: the key for repetition (board, side to move, hands).
  key() {
    let s = '';
    for (let rank = 1; rank <= 9; rank++) {
      let empty = 0;
      for (let file = 9; file >= 1; file--) {
        const pc = this.board[sqOf(file, rank)];
        if (!pc) { empty++; continue; }
        if (empty) { s += empty; empty = 0; }
        const type = pc & 15;
        const letter = LETTER_OF[type > 8 ? type - 8 : type];
        s += (type > 8 ? '+' : '') + (pc >> 4 ? letter.toLowerCase() : letter);
      }
      if (empty) s += empty;
      if (rank < 9) s += '/';
    }
    let h = '';
    for (const c of [0, 1]) for (const t of [R, B, G, S, N, L, P]) {
      const n = this.hands[c][t];
      if (n) h += (n > 1 ? n : '') + (c ? LETTER_OF[t].toLowerCase() : LETTER_OF[t]);
    }
    return `${s} ${this.turn ? 'w' : 'b'} ${h || '-'}`;
  }
  // Squares attacked by the piece on sq (blocked rays stop on, and include, the first occupied square).
  attacksFrom(sq) {
    const pc = this.board[sq], type = pc & 15, sign = pc >> 4 ? -1 : 1;
    const f = fileOf(sq), r = rankOf(sq), out = [];
    for (const [df, dr] of STEPS[type]) {
      const f2 = f + df * sign, r2 = r + dr * sign;
      if (f2 >= 1 && f2 <= 9 && r2 >= 1 && r2 <= 9) out.push(sqOf(f2, r2));
    }
    for (const [df, dr] of SLIDES[type] || []) {
      let f2 = f + df * sign, r2 = r + dr * sign;
      while (f2 >= 1 && f2 <= 9 && r2 >= 1 && r2 <= 9) {
        const s2 = sqOf(f2, r2);
        out.push(s2);
        if (this.board[s2]) break;
        f2 += df * sign; r2 += dr * sign;
      }
    }
    return out;
  }
  isAttacked(sq, byColor) {
    for (let s = 0; s < 81; s++) {
      const pc = this.board[s];
      if (pc && pc >> 4 === byColor && this.attacksFrom(s).includes(sq)) return true;
    }
    return false;
  }
  kingSquare(color) { return this.board.indexOf(color * 16 + K); }
  inCheck(color = this.turn) {
    const k = this.kingSquare(color);
    return k >= 0 && this.isAttacked(k, 1 - color);
  }
  // move = { from: -1 for a drop, to, promote, drop: piece type or 0, piece: moving piece type }
  play(m) {
    const p = this.clone(), c = this.turn;
    if (m.from < 0) {
      p.board[m.to] = c * 16 + m.drop;
      p.hands[c][m.drop]--;
    } else {
      const cap = p.board[m.to];
      if (cap) { const t = cap & 15; p.hands[c][t === K ? K : (t > 8 ? t - 8 : t)]++; }
      p.board[m.to] = p.board[m.from] + (m.promote ? 8 : 0);
      p.board[m.from] = 0;
    }
    p.turn = 1 - c;
    return p;
  }
  pseudoMoves() {
    const c = this.turn, out = [];
    const relRank = (sq) => (c === 0 ? rankOf(sq) : 10 - rankOf(sq)); // 1 = farthest rank
    for (let from = 0; from < 81; from++) {
      const pc = this.board[from];
      if (!pc || pc >> 4 !== c) continue;
      const type = pc & 15;
      for (const to of this.attacksFrom(from)) {
        const tgt = this.board[to];
        if (tgt && tgt >> 4 === c) continue;
        const canPromote = type <= R && (relRank(from) <= 3 || relRank(to) <= 3);
        const dead = ((type === P || type === L) && relRank(to) === 1) || (type === N && relRank(to) <= 2);
        if (canPromote) out.push({ from, to, promote: true, drop: 0, piece: type });
        if (!dead) out.push({ from, to, promote: false, drop: 0, piece: type });
      }
    }
    for (let t = P; t <= G; t++) {
      if (!this.hands[c][t]) continue;
      for (let to = 0; to < 81; to++) {
        if (this.board[to]) continue;
        const rr = relRank(to);
        if ((t === P || t === L) && rr === 1) continue;
        if (t === N && rr <= 2) continue;
        if (t === P) { // nifu
          const f = fileOf(to);
          let two = false;
          for (let r = 1; r <= 9; r++) if (this.board[sqOf(f, r)] === c * 16 + P) two = true;
          if (two) continue;
        }
        out.push({ from: -1, to, promote: false, drop: t, piece: t });
      }
    }
    return out;
  }
  legalMoves() {
    const c = this.turn, out = [];
    for (const m of this.pseudoMoves()) {
      const after = this.play(m);
      if (after.inCheck(c)) continue;
      if (m.drop === P) { // uchifuzume: a pawn drop that checkmates is illegal
        const ek = after.kingSquare(1 - c);
        if (ek >= 0 && after.isAttacked(ek, c) && after.legalMovesNoDropMate().length === 0) continue;
      }
      out.push(m);
    }
    return out;
  }
  legalMovesNoDropMate() { // used only to test for mate after a pawn drop
    const c = this.turn;
    return this.pseudoMoves().filter((m) => !this.play(m).inCheck(c));
  }
  // 27-point entering-king declaration (same conditions as cshogi nyugyoku LAW_27).
  isNyugyoku27() {
    const us = this.turn;
    if (this.inCheck(us)) return false;
    const inCamp = (sq) => (us === 0 ? rankOf(sq) <= 3 : rankOf(sq) >= 7);
    const k = this.kingSquare(us);
    if (k < 0 || !inCamp(k)) return false;
    let own = 0, big = 0;
    for (let s = 0; s < 81; s++) {
      const pc = this.board[s];
      if (!pc || pc >> 4 !== us || !inCamp(s) || (pc & 15) === K) continue;
      own++;
      const t = pc & 15;
      if (t === B || t === R || t === H || t === D) big++;
    }
    if (own < 10) return false;
    const h = this.hands[us];
    const val = (own - big) + h[P] + h[L] + h[N] + h[S] + h[G] + (big + h[R] + h[B]) * 5;
    return val >= (us === 0 ? 28 : 27);
  }
}

// ---- Maia-2 input (dlshogi features of cshogi, as used by run_maia2_predict_sfen.py) ----
export const MOVE_LABELS = 2187;

export function moveLabel(m, color) {
  let to = m.to;
  if (m.from < 0) {
    if (color === 1) to = 80 - to;
    return 81 * (20 + (m.drop - 1)) + to; // hand order P L N S B R G = piece type - 1
  }
  let from = m.from;
  if (color === 1) { to = 80 - to; from = 80 - from; }
  const toX = Math.floor(to / 9), toY = to % 9, fromX = Math.floor(from / 9), fromY = from % 9;
  const dx = fromX - toX, dy = toY - fromY;
  let dir;
  if (dy < 0 && dx === 0) dir = 0;            // UP
  else if (dy === -2 && dx === -1) dir = 8;   // UP2_LEFT
  else if (dy === -2 && dx === 1) dir = 9;    // UP2_RIGHT
  else if (dy < 0 && dx < 0) dir = 1;         // UP_LEFT
  else if (dy < 0 && dx > 0) dir = 2;         // UP_RIGHT
  else if (dy === 0 && dx < 0) dir = 3;       // LEFT
  else if (dy === 0 && dx > 0) dir = 4;       // RIGHT
  else if (dy > 0 && dx === 0) dir = 5;       // DOWN
  else if (dy > 0 && dx < 0) dir = 6;         // DOWN_LEFT
  else dir = 7;                               // DOWN_RIGHT
  if (m.promote) dir += 10;
  return 81 * dir + to;
}

// Returns Float32Array laid out as (9, 9, 119): index = sq2 * 119 + channel.
export function encodeBoard(pos) {
  const out = new Float32Array(81 * 119);
  const flip = pos.turn === 1;
  const attackType = [new Map(), new Map()]; // per color: square -> Set of piece types
  const attackCount = [new Uint8Array(81), new Uint8Array(81)];
  for (let s = 0; s < 81; s++) {
    const pc = pos.board[s];
    if (!pc) continue;
    const c = pc >> 4, t = pc & 15;
    for (const a of pos.attacksFrom(s)) {
      attackCount[c][a]++;
      if (!attackType[c].has(a)) attackType[c].set(a, new Set());
      attackType[c].get(a).add(t);
    }
  }
  const set = (sq, ch) => { out[(flip ? 80 - sq : sq) * 119 + ch] = 1; };
  for (const c of [0, 1]) {
    const c2 = flip ? 1 - c : c, base = c2 * 31;
    for (let s = 0; s < 81; s++) {
      const pc = pos.board[s];
      if (pc && pc >> 4 === c) set(s, base + (pc & 15) - 1);
      const ts = attackType[c].get(s);
      if (ts) for (const t of ts) set(s, base + 14 + t - 1);
      const n = Math.min(3, attackCount[c][s]);
      for (let k = 0; k < n; k++) set(s, base + 28 + k);
    }
    const h = pos.hands[c];
    const fills = [[P, 0, 8], [L, 8, 4], [N, 12, 4], [S, 16, 4], [G, 20, 4], [B, 24, 2], [R, 26, 2]];
    for (const [t, off, max] of fills) {
      const n = Math.min(h[t], max);
      for (let k = 0; k < n; k++) for (let s = 0; s < 81; s++) out[s * 119 + 62 + c2 * 28 + off + k] = 1;
    }
  }
  if (pos.inCheck()) for (let s = 0; s < 81; s++) out[s * 119 + 118] = 1;
  return out;
}

export const ratingBin = (r) => {
  if (!(r >= 800 && r < 2800)) throw new Error(`rating must be 800..2799 (got ${r})`);
  return Math.floor((r - 800) / 100);
};

// Probabilities over the legal moves only (softmax of the policy logits restricted to legal labels).
export function legalProbabilities(logits, moves, color) {
  const labels = moves.map((m) => moveLabel(m, color));
  let max = -Infinity;
  for (const l of labels) max = Math.max(max, logits[l]);
  const e = labels.map((l) => Math.exp(logits[l] - max));
  const sum = e.reduce((a, b) => a + b, 0);
  return e.map((x) => x / sum);
}

// ---- seeded random numbers ----
export function newSeed() { // a fresh 32-bit seed from the browser/Node crypto source
  const a = new Uint32Array(1);
  globalThis.crypto.getRandomValues(a);
  return a[0];
}
export function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
// Draw one index with the given probabilities (temperature 1, every legal move can be drawn).
export function drawIndex(probs, rand) {
  const u = rand();
  let acc = 0;
  for (let i = 0; i < probs.length; i++) { acc += probs[i]; if (u < acc) return i; }
  return probs.length - 1;
}

// ---- notation ----
const ZEN = ['', '１', '２', '３', '４', '５', '６', '７', '８', '９'];
const KAN = ['', '一', '二', '三', '四', '五', '六', '七', '八', '九'];
const NAME = ['', '歩', '香', '桂', '銀', '角', '飛', '金', '玉', 'と', '成香', '成桂', '成銀', '馬', '龍'];
const sqName = (sq) => ZEN[fileOf(sq)] + KAN[rankOf(sq)];

export function moveToKif(m, prevTo) {
  const to = m.to === prevTo ? '同　' : sqName(m.to);
  if (m.from < 0) return `${to}${NAME[m.drop]}打`;
  return `${to}${NAME[m.piece]}${m.promote ? '成' : ''}(${fileOf(m.from)}${rankOf(m.from)})`;
}

// KI2 per the usual rules: 上/引/寄 first, then 右/左 (直 for a gold-type or silver moving straight up),
// then 右/左 together with 上/引/寄; 打 only when a piece on the board could also move there.
export function moveToKi2(pos, m, legal, prevTo) {
  const c = pos.turn;
  const head = (rest) => (c === 0 ? '▲' : '△') + (m.to === prevTo ? (rest.length === 1 ? '同　' : '同') : sqName(m.to)) + rest;
  if (m.from < 0) {
    const also = legal.some((x) => x.from >= 0 && x.to === m.to && x.piece === m.drop);
    return head(NAME[m.drop] + (also ? '打' : ''));
  }
  let s = NAME[m.piece];
  const froms = [...new Set(legal.filter((x) => x.from >= 0 && x.to === m.to && x.piece === m.piece).map((x) => x.from))];
  if (froms.length > 1) {
    const view = (sq) => (c === 0 ? sq : 80 - sq);
    const fx = (sq) => Math.floor(view(sq) / 9), fy = (sq) => view(sq) % 9; // x: smaller = right side
    const motion = (sq) => (fy(sq) > fy(m.to) ? '上' : fy(sq) < fy(m.to) ? '引' : '寄');
    const mine = motion(m.from);
    const same = froms.filter((f) => motion(f) === mine);
    const goldLike = [S, G, 9, 10, 11, 12].includes(m.piece);
    const rightmost = (list) => list.every((f) => f === m.from || fx(f) > fx(m.from));
    const leftmost = (list) => list.every((f) => f === m.from || fx(f) < fx(m.from));
    if (same.length === 1) s += mine;
    else if (goldLike && mine === '上' && fx(m.from) === fx(m.to)) s += '直';
    else if (rightmost(froms)) s += '右';
    else if (leftmost(froms)) s += '左';
    else if (rightmost(same)) s += '右' + mine;
    else if (leftmost(same)) s += '左' + mine;
  }
  if (m.promote) s += '成';
  else if (m.piece <= R) {
    const zone = (sq) => (c === 0 ? rankOf(sq) <= 3 : rankOf(sq) >= 7);
    if (zone(m.from) || zone(m.to)) s += '不成';
  }
  return head(s);
}

// Start position diagram (BOD) for a kifu that does not start from a handicap's initial position.
const BOD_PIECE = ['', '歩', '香', '桂', '銀', '角', '飛', '金', '玉', 'と', '杏', '圭', '全', '馬', '龍'];
const KAN_NUM = ['', '', '二', '三', '四', '五', '六', '七', '八', '九', '十', '十一', '十二', '十三', '十四', '十五', '十六', '十七', '十八'];
export function boardDiagram(pos, names) { // names = ['先手', '後手'] or ['下手', '上手']
  const hand = (c) => {
    const items = [];
    for (const t of [R, B, G, S, N, L, P]) {
      const n = pos.hands[c][t];
      if (n) items.push(BOD_PIECE[t] + KAN_NUM[n]);
    }
    return `${names[c]}の持駒：${items.length ? items.join('　') : 'なし'}`;
  };
  const out = [hand(1), '  ９ ８ ７ ６ ５ ４ ３ ２ １', '+---------------------------+'];
  for (let rank = 1; rank <= 9; rank++) {
    let row = '|';
    for (let file = 9; file >= 1; file--) {
      const pc = pos.board[sqOf(file, rank)];
      row += pc ? (pc >> 4 ? 'v' : ' ') + BOD_PIECE[pc & 15] : ' ・';
    }
    out.push(row + '|' + KAN[rank]);
  }
  out.push('+---------------------------+', hand(0));
  if (pos.turn === 1) out.push(`${names[1]}番`);
  return out;
}

export const percent = (v) => (v >= 0.01 ? (v * 100).toFixed(2) : (v * 100).toFixed(4)) + '%';
