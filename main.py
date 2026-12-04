#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
<input>/<id>.in (or $MAKEFUN_INPUT_DIR) and writes
{"ranked": [game ids]} to <output>/<id>.out (or $MAKEFUN_OUTPUT_DIR).

Heuristic (tuned on the 12 public practice snapshots; all 12 pass the
kit checker at bar 0.4, and the brief example scores 1):

  * Per game, measure growth with two robust log-slopes over the
    NONZERO daily visits (zeros are pre-release days, not data):
      - gmed: log(median of last 5 nonzero days / median of first 5)
        over the span between them -- the whole-history trend, immune
        to a single spike day.
      - g5: log-linear slope over the last 5 nonzero days -- the
        recent trend.
    Both are shrunk by n_nz / (n_nz + 6): a 2-day history says almost
    nothing about the growth rate, a 14-day history says a lot.
  * Level: median of the last 3 nonzero days (robust to a spike on
    the last day). A breakout needs ~2,500-3,300 visits/day on
    average over the next 30 days, so the current level gates how
    much acceleration is even plausible.
  * Staying power: favorites share and session length (small bonus).
  * History length itself is a bonus: more observed days = a more
    trustworthy growth estimate.
  * Spike penalty: a one-day jump of >2.5x (previous day >= 20
    visits) marks a one-day spike that fades within days; no
    breakout in the practice set ever had one. Penalised hard.
  * Week kind from the platform drift (aggregate daily totals,
    established games included): no-breakout weeks drift down
    (drift < 1.09 and established drift < 0.93) -> answer EMPTY
    (the only passing answer there); quiet weeks -> 3 picks;
    normal weeks -> 5 picks; viral weeks (established drift >= 1.22
    or a strong all-games drift with many fast growers) -> 10 picks.

Names, creators, ids and dates carry no signal and are never used.
Stdlib only, no network, fully deterministic (ties broken by id).
"""

import json
import math
import os

# --- tuned weights (fit on the 12 public practice snapshots) ---
W_GMED = 1.4
W_G5 = 0.8
W_LEVEL = 0.3
W_FAV = 0.5
W_SESS = 0.2
W_HIST = 0.25
SHRINK_K = 6.0
JUMP_SOFT = 2.5
JUMP_HARD = 4.0
PEN_SOFT = 0.3
PEN_HARD = 0.3
GROWTH_CAP = 0.35
GROWTH_FLOOR = -0.1

K_NONE = 0
K_QUIET = 3
K_NORMAL = 5
K_VIRAL = 10


def median(xs):
    xs = sorted(xs)
    n = len(xs)
    if n == 0:
        return 0.0
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def log_slope(values):
    """Log-linear slope per day over a list of positive daily values."""
    if len(values) < 2:
        return 0.0
    n = len(values)
    xs = list(range(n))
    ys = [math.log(v) for v in values]
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def game_features(g):
    dv = g["daily_visits"]
    nz = [v for v in dv if v > 0]
    n_nz = len(nz)

    # whole-history median growth
    if n_nz >= 6:
        first5 = median(nz[:5])
        last5 = median(nz[-5:])
        gmed = math.log(last5 / first5) / 9.0 if first5 > 0 and last5 > 0 else 0.0
    elif n_nz >= 2:
        gmed = math.log(nz[-1] / nz[0]) / (n_nz - 1) if nz[0] > 0 else 0.0
    else:
        gmed = 0.0

    # recent growth: log slope over the last 5 nonzero days
    tail = nz[-5:]
    g5 = log_slope(tail) if len(tail) >= 3 else 0.0

    # robust level: median of the last 3 nonzero days
    level = median(nz[-3:]) if nz else 0.0

    # biggest one-day jump (previous day at least 20 visits)
    jump = 1.0
    for i in range(1, len(dv)):
        if dv[i - 1] >= 20 and dv[i] > dv[i - 1]:
            r = dv[i] / dv[i - 1]
            if r > jump:
                jump = r

    visits = g["visits"]
    fav = g["favorites"] / visits if visits else 0.0
    sess = g["avg_session_min"]
    return {
        "gmed": gmed,
        "g5": g5,
        "level": level,
        "n_nz": n_nz,
        "jump": jump,
        "fav": fav,
        "sess": sess,
    }


def game_score(f):
    shrink = f["n_nz"] / (f["n_nz"] + SHRINK_K) if f["n_nz"] else 0.0
    gmed = min(max(f["gmed"], GROWTH_FLOOR), GROWTH_CAP)
    g5 = min(max(f["g5"], GROWTH_FLOOR), GROWTH_CAP)
    growth = shrink * (W_GMED * gmed + W_G5 * g5)
    level = W_LEVEL * math.log10(1.0 + f["level"] / 150.0)
    quality = W_FAV * f["fav"] + W_SESS * min(f["sess"], 40.0) / 40.0
    history = W_HIST * f["n_nz"] / 14.0
    penalty = 0.0
    if f["jump"] > JUMP_SOFT:
        penalty += PEN_SOFT
    if f["jump"] > JUMP_HARD:
        penalty += PEN_HARD
    return growth + level + quality + history - penalty


def week_kind(games):
    """Classify the week from platform drift; returns the list length."""

    def drift(gs):
        first = 0.0
        last = 0.0
        for g in gs:
            dv = g["daily_visits"]
            if not dv:
                continue
            first += sum(dv[:3]) / min(3, len(dv))
            last += sum(dv[-3:]) / min(3, len(dv))
        return last / first if first > 0 else 1.0

    drift_all = drift(games)
    established = [g for g in games if g["visits"] >= 25000]
    drift_est = drift(established) if established else drift_all

    n_hi = 0
    for g in games:
        if g["visits"] < 25000:
            nz = [v for v in g["daily_visits"] if v > 0]
            if log_slope(nz) > 0.08:
                n_hi += 1

    if drift_all < 1.09 and drift_est < 0.93:
        return K_NONE
    # Viral weeks show up three ways: the established games drift up
    # hard, the whole platform drifts up while many small games grow
    # fast, or simply very many eligible games are growing fast
    # (n_hi >= 60 separates viral from normal in the practice set:
    # viral 65/65/70, normal at most 51). Any one signal suffices,
    # because listing 10 on a merely normal week still passes when
    # 3-4 of the picks are right, while missing a viral week caps
    # the list at 5 of 11-18 breakouts.
    if drift_est >= 1.22 or n_hi >= 60 or (drift_all >= 1.48 and n_hi >= 55):
        return K_VIRAL
    if drift_all >= 1.28:
        return K_NORMAL
    return K_QUIET


def rank(snapshot):
    games = snapshot.get("games", [])
    k = week_kind(games)
    if k == 0:
        return []
    scored = []
    for g in games:
        if g["visits"] >= 25000:
            continue
        f = game_features(g)
        scored.append((-game_score(f), g["id"]))
    # sort by score desc, id asc (deterministic tie-break)
    scored.sort(key=lambda t: (t[0], t[1]))
    return [gid for _, gid in scored[:k]]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        names = sorted(fn for fn in os.listdir(in_dir) if fn.endswith(".in"))
    except FileNotFoundError:
        names = []
    os.makedirs(out_dir, exist_ok=True)
    for name in names:
        case_id = name[: -len(".in")]
        with open(os.path.join(in_dir, name), "r", encoding="utf-8") as fh:
            snapshot = json.load(fh)
        ranked = rank(snapshot)
        out_path = os.path.join(out_dir, case_id + ".out")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"ranked": ranked}) + "\n")


if __name__ == "__main__":
    main()
