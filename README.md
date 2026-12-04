# Undervisited Radar: Rank the Next Breakout

[![make.fun bounty](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/nguyenhuong74/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/nguyenhuong74/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Reads one snapshot JSON from `/input/<id>.in` and writes
`/output/<id>.out` with `{"ranked": [...]}`: at most 10 eligible games
(under 25,000 visits) likeliest to pass 100,000 total visits within 30 days,
likeliest first. An empty list means a week where nothing is expected to
break out.

## Method

- Platform drift is the median 14-day log-slope of established games
  (25,000+ visits); it reveals the kind of week (nothing / quiet / normal /
  viral) and shifts every projection. Strongly negative drift answers empty.
- Each eligible game gets a projected 30-day total under damped growth: a
  spike-robust recent level, a log-linear growth slope scaled by staying
  power (favorites share + session length), growth that stops after a
  staying-power- and age-dependent duration and then decays. New launches
  use a soft-capped launch level and staying-power growth; games fading
  from a recent peak or jumping only in the last 3 days are discounted as
  fading spikes.
- Projections become breakout probabilities, and the list length maximizes
  expected passed score bars (0.2/0.4/0.6) by enumerating hit subsets of
  the top 10 against the drift-implied expected breakout count.

Deterministic, Python 3.13 standard library only, no network, well under
the 2-second cap per case.

## Run

```sh
python3 main.py
# overrides: MAKEFUN_INPUT_DIR=/input MAKEFUN_OUTPUT_DIR=/output python3 main.py
```

Every `*.in` file in the input directory produces a matching `*.out` file
in the output directory.
