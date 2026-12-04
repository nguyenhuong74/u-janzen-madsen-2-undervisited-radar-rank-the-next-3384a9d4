#!/usr/bin/env python3
"""Undervisited Radar forecaster.

Each eligible game (<25,000 visits) gets a projected 30-day total under
damped growth: a robust recent level, a log-linear growth slope scaled by
staying power (favorites share + session length), growth that stops after a
staying-power- and age-dependent duration and then decays, plus the platform
drift estimated from established games (which also reveals the kind of week:
nothing / quiet / normal / viral). One-day spikes and games already fading
from a recent peak are discounted hard, since spikes fade within days.

Projections become breakout probabilities; the list length is chosen to
maximize expected passed bars (0.2/0.4/0.6) under those probabilities and
the drift-implied expected number of breakouts, enumerating hit subsets of
the top 10. A strongly negative drift means a nothing week: answer empty.
"""
import json
import math
import os
import statistics as st


def clip(x, a, b):
    return a if x < a else b if x > b else x


def slope(ys):
    pts = [(i, math.log(y + 1.0)) for i, y in enumerate(ys)]
    n = len(pts)
    if n < 3:
        return 0.0
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    den = sum((x - mx) ** 2 for x, _ in pts)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in pts) / den


def staying_power(g):
    fav = g.get("favorites", 0) / max(g.get("visits", 0), 1)
    sess = g.get("avg_session_min", 0) or 0
    return 0.5 * clip((fav - 0.025) / 0.075, 0.0, 1.0) + 0.5 * clip(
        (sess - 4.0) / 20.0, 0.0, 1.0
    )


def project(g, drift):
    d = [float(x) for x in g.get("daily_visits", [])]
    v = float(g.get("visits", 0))
    if not d:
        return v
    age = g.get("days_since_release", len(d)) or len(d)
    q = staying_power(g)
    last3 = sum(d[-3:]) / min(3, len(d))
    if age <= 5:
        # New launch: level from its nonzero days (recent-weighted), soft-
        # capped because a huge launch burst usually fades; growth assumed
        # from staying power, nudged by any observed trend.
        nz = [x for x in d if x > 0][-5:]
        if not nz:
            return v
        weights = [0.10, 0.15, 0.20, 0.25, 0.30][-len(nz):]
        level = sum(w * x for w, x in zip(weights, nz)) / sum(weights)
        if level > 1100:
            level = 1100 + 0.25 * (level - 1100)
        s = 0.01 + 0.07 * q
        if len(nz) >= 3:
            s += 0.15 * clip(slope(nz), -0.10, 0.15)
        if nz[-1] < 0.55 * max(nz):
            s -= 0.03
            level *= 0.85
        s = clip(s, -0.02, 0.12)
        duration = 7.0 + 8.0 * q
    else:
        # Robust level: weighted last 5 days, each capped against the median
        # so a one-day spike cannot dominate.
        tail = d[-5:]
        med = st.median(tail)
        cap = max(1.8 * med, med + 50.0)
        weights = [0.10, 0.15, 0.20, 0.25, 0.30][-len(tail):]
        level = sum(w * min(x, cap) for w, x in zip(weights, tail)) / sum(weights)
        window = d[-8:]
        had_zero = window[0] == 0
        while window and window[0] == 0:
            window = window[1:]
        nz = [x for x in window if x > 0]
        if len(nz) >= 3:
            s = clip(slope(window), -0.08, 0.26) * len(nz) / (len(nz) + 2.0)
            if had_zero:
                s *= 0.75  # launch ramp inside the window, not sustained growth
        else:
            s = 0.0
        # Fading from a recent peak: the spike is already over.
        peak7 = max(d[-7:])
        if peak7 > 0:
            fade = last3 / peak7
            if fade < 0.5:
                s = min(s, -0.04)
                level = min(level, last3)
            elif fade < 0.7:
                s *= 0.4
        if len(d) >= 14:
            prev4 = sum(d[-7:-3]) / 4.0
            if prev4 > 0:
                r37 = last3 / prev4
                if r37 > 3.0:
                    # Jump concentrated in 3 days: a spike, not growth.
                    level = min(level, prev4 * 1.6 + 100.0)
                    s = min(s, 0.02)
                elif r37 > 2.2:
                    s *= 0.6
                elif r37 < 0.75:
                    s = min(s, 0.0)
        duration = (9.0 + 10.0 * q) if age <= 10 else (11.0 + 14.0 * q)
    s_eff = clip(s * (0.72 + 0.38 * q) + 0.9 * drift, -0.08, 0.24)
    decay = 0.018
    total = v
    for t in range(1, 31):
        if s_eff > 0:
            expo = s_eff * min(t, duration) - decay * max(0.0, t - duration)
        else:
            expo = s_eff * t
        total += level * math.exp(expo)
    return total


def prob(proj):
    return 1.0 / (1.0 + math.exp(-clip(math.log(max(proj, 1.0) / 100000.0) / 0.45, -12, 12)))


def choose_k(probs, drift):
    """List length maximizing expected passed bars under independent probs."""
    if drift > 0.015:
        prior_b = 14.0
    elif drift > -0.002:
        prior_b = 6.0
    else:
        prior_b = 3.0
    total_p = sum(probs)
    scale = clip(prior_b / max(total_p, 0.1), 0.5, 2.0)
    ps = [min(0.95, p * scale) for p in probs]
    top = ps[:10]
    rest_p = sum(ps[10:])
    p_nothing = 1.0 / (1.0 + math.exp(-clip((-0.016 - drift) / 0.0015, -12, 12)))
    disc = [1.0 / math.log2(i + 2) for i in range(10)]
    best_k, best_u = 0, p_nothing * 0.83
    for k in range(1, min(10, len(top)) + 1):
        mu = rest_p + sum(top[k:])
        # Poisson pmf for breakouts outside the picks.
        pois = [math.exp(-mu)]
        for x in range(1, 25):
            pois.append(pois[-1] * mu / x)
        util = 0.0
        for mask in range(1 << k):
            pr = 1.0
            num = 0.0
            hits = 0
            for i in range(k):
                if mask >> i & 1:
                    pr *= top[i]
                    num += disc[i]
                    hits += 1
                else:
                    pr *= 1.0 - top[i]
            if pr < 1e-9:
                continue
            for x, px in enumerate(pois):
                b = hits + x
                if b == 0 or px < 1e-9:
                    continue
                den = sum(disc[: max(k, min(b, 10))])
                sc = num / den
                util += pr * px * ((sc >= 0.2) + (sc >= 0.4) + (sc >= 0.6)) / 3.0
        util = util * (1.0 - p_nothing) - 0.001 * k
        if util > best_u:
            best_k, best_u = k, util
    return best_k


def rank(games):
    est = [g for g in games if g.get("visits", 0) >= 25000 and len(g.get("daily_visits", [])) >= 7]
    drift = st.median([slope([float(x) for x in g["daily_visits"]]) for g in est]) if est else 0.0
    if drift < -0.016 and len(games) > 20:
        return []  # a week where nothing breaks out: empty list scores 1
    scored = []
    for g in games:
        if g.get("visits", 0) < 25000:
            scored.append((project(g, drift), g["id"]))
    scored.sort(key=lambda t: (-t[0], t[1]))
    if not scored:
        return []
    k = choose_k([prob(p) for p, _ in scored], drift)
    return [gid for _, gid in scored[:k]]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    try:
        names = sorted(os.listdir(in_dir))
    except OSError:
        return
    for name in names:
        if not name.endswith(".in"):
            continue
        with open(os.path.join(in_dir, name), encoding="utf-8-sig") as f:
            snap = json.load(f)
        picks = rank(snap.get("games", []))
        out_name = name[:-3] + ".out"
        with open(os.path.join(out_dir, out_name), "w", encoding="utf-8") as f:
            f.write(json.dumps({"ranked": picks}) + "\n")


if __name__ == "__main__":
    main()
