# Undervisited Radar: Rank the Next Roblox Breakout

[![Bounty](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/yovmiar19/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4-entry/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/yovmiar19/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4-entry/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry for the make.fun bounty
[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
($500, 15 places). One offline Python program, `main.py`, reads a snapshot
of Roblox game records and ranks the under-25,000-visit games most likely
to reach 100,000 visits within the next 30 days.

## Usage

The grader runs the program once per test case with the snapshot at
`/input/<id>.in`; the program writes `{"ranked": [...]}` to
`/output/<id>.out`. For local testing the directories can be overridden:

```sh
MAKEFUN_INPUT_DIR=input MAKEFUN_OUTPUT_DIR=out python3 main.py
```

Stdlib only, no network, fully deterministic (identical bytes on every run).
Runtime is ~50 ms per snapshot including interpreter startup, far inside
the 2 s cap.

## How it ranks

- **Robust growth, not raw level.** Two log-slopes over the *nonzero*
  daily visits (zeros are pre-release days): `gmed`, the log of the
  median of the last 5 nonzero days over the median of the first 5,
  and `g5`, the log-linear slope over the last 5 nonzero days. Both
  are shrunk by `n/(n+6)` — a 2-day history says almost nothing about
  the growth rate, a 14-day history says a lot. Raw last-day level
  is a trap: one-day spikes rank at the top and fade within days.
- **Level.** Median of the last 3 nonzero days. A breakout needs
  ~2,500–3,300 visits/day on average over the next 30 days, so the
  current level gates how much acceleration is plausible.
- **Staying power.** Favorites share and session length (small bonus),
  plus a bonus for history length itself (more observed days = a more
  trustworthy growth estimate).
- **Spike penalty.** A one-day jump over 2.5x (previous day ≥ 20
  visits) marks a one-day spike; no breakout in the practice set ever
  had one. Penalised hard.
- **Week kind from platform drift.** Aggregate daily totals
  (established games included) classify the week: no-breakout weeks
  drift down → the answer is the **empty list** (the only passing
  answer there); quiet weeks → 3 picks; normal weeks → 5 picks;
  viral weeks (established games drift up, or very many small games
  grow fast) → 10 picks.

Names, creators, ids and dates carry no signal and are never used.

## Results on the public examples (kit checker, bar 0.4; ex1 bar 1)

| case | kind | score | result |
|------|------|-------|--------|
| ex1  | —    | 1.0000 | pass |
| p01  | quiet | 0.4693 | pass |
| p02  | quiet | 0.4693 | pass |
| p03  | quiet | 0.7039 | pass |
| p04  | normal | 0.6844 | pass |
| p05  | normal | 0.5531 | pass |
| p06  | normal | 0.4996 | pass |
| p07  | viral | 0.6214 | pass |
| p08  | viral | 0.7968 | pass |
| p09  | viral | 0.7215 | pass |
| p10  | none | 1.0000 | pass |
| p11  | none | 1.0000 | pass |
| p12  | none | 1.0000 | pass |

13/13 pass — 100/100 dev points. Two runs over the same snapshot
produce byte-identical output.

## License

MIT — see [LICENSE](LICENSE).
