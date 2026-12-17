// maia2_selfplay.mjs — Maia-2 Shogi self-play; every move is drawn by Maia-2's probability.
// Run by .github/workflows/maia2-selfplay.yml. See maia2_selfplay_spec.md. `node maia2_selfplay.mjs --help`
export const SCRIPT_VERSION = '0.1.0';
import fs from 'node:fs';
import path from 'node:path';
import { parseArgs } from 'node:util';

const HANDICAPS = { // KIF 手合割 name -> start SFEN (上手 = gote moves first in 駒落ち)
  '平手': 'lnsgkgsnl/1r5b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL b - 1',
  '香落ち': 'lnsgkgsn1/1r5b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL w - 1',
  '角落ち': 'lnsgkgsnl/1r7/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL w - 1',
  '飛車落ち': 'lnsgkgsnl/7b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL w - 1',
  '飛香落ち': 'lnsgkgsn1/7b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL w - 1',
  '二枚落ち': 'lnsgkgsnl/9/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL w - 1',
  '四枚落ち': '1nsgkgsn1/9/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL w - 1',
  '六枚落ち': '2sgkgs2/9/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL w - 1',
};
const HELP = `Maia-2 Shogi self-play (${SCRIPT_VERSION}). Every move is drawn by its probability.
usage: node maia2_selfplay.mjs --model model.onnx --out DIR --rating-a R --rating-b R
         --side A|B|furigoma --handicap NAME [--sfen SFEN] --games N [--max-moves 320]
  --side      who holds the sente (下手) pieces in game 1; furigoma only for 平手.
              平手: sente/gote change every game. 駒落ち: the same player is 下手 in every game.
  --handicap  ${Object.keys(HANDICAPS).join(' ')}
  --sfen      start position (empty = the handicap's initial position); the handicap then only names the players.
  ratings 800-2799. No new game starts after 330 minutes.`;

function fail(msg) { console.error(`error: ${msg}`); process.exit(2); }

function readOptions(argv) {
  let a;
  try {
    a = parseArgs({ args: argv, options: {
      help: { type: 'boolean' }, model: { type: 'string' }, out: { type: 'string' },
      'rating-a': { type: 'string' }, 'rating-b': { type: 'string' }, side: { type: 'string' },
      handicap: { type: 'string' }, sfen: { type: 'string', default: '' }, games: { type: 'string' },
      'max-moves': { type: 'string', default: '320' } } }).values;
  } catch (e) { fail(e.message); }
  if (a.help) { console.log(HELP); process.exit(0); }
  for (const k of ['model', 'out', 'rating-a', 'rating-b', 'side', 'handicap', 'games']) if (a[k] === undefined || a[k] === '') fail(`--${k} is required (see --help)`);
  const int = (k, lo, hi) => {
    const v = String(a[k]).trim();
    if (!/^\d+$/.test(v) || Number(v) < lo || Number(v) > hi) fail(`--${k} ${JSON.stringify(a[k])}: must be an integer ${lo}-${hi}`);
    return Number(v);
  };
  const o = { model: a.model, out: a.out, ratings: [int('rating-a', 800, 2799), int('rating-b', 800, 2799)],
    games: int('games', 1, 100000), maxMoves: int('max-moves', 1, 100000), sfen: a.sfen.trim() };
  o.handicap = a.handicap.trim();
  if (!(o.handicap in HANDICAPS)) fail(`--handicap ${JSON.stringify(a.handicap)}: choose one of ${Object.keys(HANDICAPS).join(' ')}`);
  o.side = a.side.trim();
  if (!['A', 'B', 'furigoma'].includes(o.side)) fail(`--side ${JSON.stringify(a.side)}: choose A, B or furigoma`);
  if (o.side === 'furigoma' && o.handicap !== '平手') fail(`--side furigoma is only for 平手 (handicap is ${o.handicap})`);
  if (!fs.existsSync(o.model)) fail(`--model ${JSON.stringify(o.model)}: file not found (resolved ${path.resolve(o.model)})`);
  return o;
}

const opt = readOptions(process.argv.slice(2));
const t0 = Date.now();
const elapsed = () => { const s = Math.floor((Date.now() - t0) / 1000); return `${Math.floor(s / 3600)}:${String(Math.floor(s / 60) % 60).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`; };
let status = 'loading modules';
const ticker = setInterval(() => console.log(`[${elapsed()}] ${status}`), 1000);

const core = await import('./maia2_core.mjs');
const { Position, encodeBoard, moveLabel, legalProbabilities, ratingBin, newSeed, mulberry32, drawIndex,
  moveToKif, moveToKi2, percent, boardDiagram } = core;
let startPos;
try { startPos = Position.fromSfen(opt.sfen || HANDICAPS[opt.handicap]); } catch (e) { clearInterval(ticker); fail(e.message); }
if (fs.existsSync(opt.out) && fs.readdirSync(opt.out).length) { clearInterval(ticker); fail(`--out ${JSON.stringify(opt.out)} is not empty; nothing written`); }
fs.mkdirSync(opt.out, { recursive: true });

status = 'loading onnxruntime-web';
const ort = await import('onnxruntime-web');
ort.env.wasm.numThreads = 1;
status = `loading model ${opt.model}`;
const session = await ort.InferenceSession.create(fs.readFileSync(opt.model), { executionProviders: ['wasm'] });
const bins = opt.ratings.map(ratingBin);
const even = opt.handicap === '平手';
const NAMES = even ? ['先手', '後手'] : ['下手', '上手'];
const PLAYER = ['A', 'B'];
const STOP_MS = 330 * 60 * 1000;

async function predict(pos, legal, players) { // players[color] = 0 (A) or 1 (B)
  const mask = new Float32Array(2187);
  for (const m of legal) mask[moveLabel(m, pos.turn)] = 1;
  const o = await session.run({
    board: new ort.Tensor('float32', encodeBoard(pos), [1, 9, 9, 119]),
    rating_self: new ort.Tensor('int32', Int32Array.from([bins[players[pos.turn]]]), [1]),
    rating_oppo: new ort.Tensor('int32', Int32Array.from([bins[players[1 - pos.turn]]]), [1]),
    legal_moves: new ort.Tensor('float32', mask, [1, 2187]),
  });
  const v = o['Identity_1:0'].data[0];
  if (!(v >= 0 && v <= 1)) throw new Error(`Maia-2 value out of range: ${v}`);
  return { probs: legalProbabilities(o['Identity:0'].data, legal, pos.turn), sente: pos.turn === 0 ? v : 1 - v };
}

// Same rules as maia_match.py Referee: repetition on the 4th occurrence (perpetual check loses),
// then no legal move, 27-point declaration, ply cap.
async function playOne(rand, players, label) {
  let pos = startPos.clone();
  const seen = new Map([[pos.key(), [0]]]), checks = [], lines = [];
  let prevTo = -1, legal = pos.legalMoves(), result = null;
  const atTurn = () => {
    if (legal.length === 0) return { reason: pos.inCheck() ? '詰み' : '合法手なし', winner: 1 - pos.turn };
    if (pos.isNyugyoku27()) return { reason: '入玉宣言勝ち', winner: pos.turn };
    if (checks.length >= opt.maxMoves) return { reason: '手数制限', winner: null };
    return null;
  };
  result = atTurn();
  while (!result) {
    const { probs, sente } = await predict(pos, legal, players);
    const k = drawIndex(probs, rand);
    const order = probs.map((p, i) => i).sort((a, b) => probs[b] - probs[a]);
    const m = legal[k], n = lines.length + 1;
    const top = order.slice(0, 5).map((i, r) => `${r + 1}位 ${moveToKi2(pos, legal[i], legal, prevTo)} ${percent(probs[i])}`);
    lines.push([`${String(n).padStart(4)} ${moveToKif(m, prevTo)}`,
      `*選択率 ${percent(probs[k])}（${order.indexOf(k) + 1}位）　着手前の${NAMES[0]}期待勝率 ${(sente * 100).toFixed(2)}%`,
      '*' + top.join('　')].join('\r\n'));
    const mover = pos.turn;
    pos = pos.play(m); prevTo = m.to;
    checks.push([mover, pos.inCheck()]);
    const key = pos.key(), times = seen.get(key) || [];
    times.push(checks.length); seen.set(key, times);
    status = `${label} ply ${n}`;
    if (times.length === 4) {
      const cycle = checks.slice(times[0]);
      result = { reason: '千日手', winner: null };
      for (const side of [0, 1]) {
        const own = cycle.filter(([s]) => s === side).map(([, c]) => c);
        if (own.length && own.every(Boolean)) result = { reason: '連続王手の千日手', winner: 1 - side };
      }
      break;
    }
    legal = pos.legalMoves();
    result = atTurn();
  }
  return { lines, result, turn: pos.turn };
}

function ending(result, turn) {
  const { reason, winner } = result;
  if (winner === null) return reason === '千日手' ? ['千日手', '千日手'] : ['中断', '中断'];
  const w = NAMES[winner];
  if (reason === '連続王手の千日手') return [turn === winner ? '反則勝ち' : '反則負け', w + 'の反則勝ち'];
  if (reason === '入玉宣言勝ち') return ['入玉勝ち', w + 'の入玉勝ち'];
  return [reason === '詰み' ? '詰み' : '投了', w + 'の勝ち'];
}

const stamp = (d) => d.toLocaleString('sv-SE', { timeZone: 'Asia/Tokyo' }).replace(/-/g, '/');
const width = String(opt.games).length;
let firstSente = opt.side === 'A' ? 0 : opt.side === 'B' ? 1 : null; // player index holding the sente pieces in game 1
let sideNote = '';
const tally = [];
for (let g = 1; g <= opt.games; g++) {
  if (Date.now() - t0 > STOP_MS) { console.log(`330 minutes passed: no new game after game ${g - 1}`); break; }
  const seed = newSeed();
  const rand = mulberry32(seed);
  if (firstSente === null) { // furigoma: first random number of game 1
    firstSente = rand() < 0.5 ? 0 : 1;
    sideNote = `振り駒（1局目の乱数の種で決定）で1局目は${PLAYER[firstSente]}が先手`;
  } else if (g === 1) {
    sideNote = `1局目は${PLAYER[firstSente]}が${NAMES[0]}（指定）`;
  }
  const senteP = even && g % 2 === 0 ? 1 - firstSente : firstSente;
  const players = [senteP, 1 - senteP];
  const start = new Date();
  const label = `game ${g}/${opt.games} (${NAMES[0]} ${PLAYER[players[0]]} R${opt.ratings[players[0]]}, ${NAMES[1]} ${PLAYER[players[1]]} R${opt.ratings[players[1]]}, seed ${seed})`;
  status = `${label} ply 0`;
  const { lines, result, turn } = await playOne(rand, players, label);
  const [word, last] = ending(result, turn);
  let why = result.reason;
  if (why === '連続王手の千日手') why += `（${NAMES[1 - result.winner]}の反則負け）`;
  if (why === '手数制限') why += `（${opt.maxMoves}手）による引き分け`;
  const n = lines.length;
  const alternation = even ? '以後1局ごとに先後を交代' : '全局同じ';
  const startText = opt.sfen ? boardDiagram(startPos, NAMES) : [`手合割：${opt.handicap}`];
  const record = [
    `開始日時：${stamp(start)}`, `終了日時：${stamp(new Date())}`, '棋戦：Maia-2 Shogi 自動対局',
    ...startText,
    `${NAMES[0]}：Maia-2 Shogi R${opt.ratings[players[0]]}（${PLAYER[players[0]]}）`,
    `${NAMES[1]}：Maia-2 Shogi R${opt.ratings[players[1]]}（${PLAYER[players[1]]}）`,
    '手数----指手---------消費時間--',
    `*合法手の選択率どおりに抽選（全合法手、確率の加工なし）。乱数の種 ${seed}（mulberry32）。入玉宣言は27点法。上限${opt.maxMoves}手。`,
    `*${g}局目／${opt.games}局。${sideNote}、${alternation}。` + (opt.sfen ? `開始局面 ${startPos.key()}` : ''),
    ...lines, `*終局理由　${why}`, `${String(n + 1).padStart(4)} ${word}`, `まで${n}手で${last}`, '',
  ].join('\r\n');
  const file = path.join(opt.out, `${String(g).padStart(width, '0')}_R${opt.ratings[players[0]]}_R${opt.ratings[players[1]]}_seed${seed}.kifu`);
  const tmp = file + '.tmp';
  fs.writeFileSync(tmp, record, { encoding: 'utf8', flag: 'wx' });
  fs.renameSync(tmp, file);
  const winnerP = result.winner === null ? null : PLAYER[players[result.winner]];
  tally.push(winnerP);
  console.log(`[${elapsed()}] ${label}: ${n} plies, ${result.reason}, ${last}${winnerP ? `（${winnerP}）` : ''} -> ${path.basename(file)}`);
}
clearInterval(ticker);
const count = (x) => tally.filter((w) => w === x).length;
console.log(`done ${tally.length} games: A ${count('A')} wins, B ${count('B')} wins, draws ${count(null)} [${elapsed()}]`);
