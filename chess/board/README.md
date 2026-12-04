# Chess Board

A chess board that replays a game, with two piece sets to choose from:
shogi-shaped pieces for chess ("Seiyo Shogi") and standard chess pieces.

Play moves on the board (legal moves only), or pass a position and moves in the URL.
The page fits both landscape and portrait screens.
It also works when you open `index.html` directly on a PC.

Page: https://natsumiokishima.github.io/chess/board/

## Shogi-shaped pieces

| Chess piece | Character |
|---|---|
| King | 王 |
| Queen | 奔 |
| Bishop | 角 |
| Knight | 桂 |
| Rook | 飛 |
| Pawn | 歩 |

White pieces are light with black characters. Black pieces are dark with white characters, and point the other way.

## Controls

| Button (left to right) | Key | Action |
|---|---|---|
| First | Home | Go to the starting position |
| Back | ← | Go back one move |
| Play / pause | Space | Start or stop auto-play (one move every 2 seconds; stops at the last position) |
| Forward | → | Go forward one move |
| Last | End | Go to the last position |
| Shogi piece | | Use the shogi-shaped pieces |
| Chess piece | | Use the standard chess pieces |

- A piece sound plays when a move is made on the board or played forward.
- If you go back and play a different move, the moves after that point are replaced.
- The chosen piece set is saved in your browser.

## Passing a game in the URL

```
https://natsumiokishima.github.io/chess/board/?fen=<position and moves>&num=<move number>
```

- `fen` — a UCI `position` command: `position fen <FEN> moves <moves>` or `position startpos moves <moves>`.
  Write `_` for a space and `~` for `/`. The `moves` part can be left out.
- Moves are in UCI format: `e2e4`; a promotion is `e7e8q`; castling is the king's move, `e1g1`.
- `num` — the move number shown first. `0` is the starting position, `-1` is the last position. The default is `0`.

Examples:

```
https://natsumiokishima.github.io/chess/board/?fen=position_startpos_moves_e2e4_e7e5_g1f3&num=-1
```

```
https://natsumiokishima.github.io/chess/board/?fen=position_fen_r1bqkbnr~pppp1ppp~2n5~4p3~4P3~5N2~PPPP1PPP~RNBQKB1R_w_KQkq_-_2_3_moves_f1b5_a7a6_b5c6_d7c6_e1g1
```

Shorter forms are also read: without the leading `position`, a FEN alone, and a URL-encoded value (`%20` for a space) instead of `_` and `~`.
If the position or a move cannot be read, a message appears above the board and the game is loaded up to that point.

## Files

- `index.html` — the page (both piece sets are inside this file)
- `images/board.jpg` — the board
- `images/background_landscape.jpg` — background for landscape screens
- `images/background_portrait.jpg` — background for portrait screens
- `sound/koma_move.mp3` — piece sound for a move
- `sound/koma_capture.mp3` — piece sound for a capture
- `lib/` — third-party libraries

## Credits and licenses

- Board component: [cm-chessboard](https://github.com/shaack/cm-chessboard) by Stefan Haack — MIT License (`lib/cm-chessboard/LICENSE`)
- Chess rules: [chess.js](https://github.com/jhlywa/chess.js) by Jeff Hlywa — BSD 2-Clause License (`lib/chess.js/LICENSE`)
- Standard chess pieces: by Colin M.L. Burnett (Wikimedia Commons user Cburnett), with the colors changed —
  CC BY-SA 3.0 (`lib/cm-chessboard/assets/pieces/LICENSE-ocean.txt`)
- Characters on the shogi-shaped pieces: outlines of the font [Yuji Mai](https://fonts.google.com/specimen/Yuji+Mai) — SIL Open Font License
