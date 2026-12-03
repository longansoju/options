"""User 12-03: "run the trend-hold faster switch backtest". Trend-hold buys a 20d closing-breakout CALL only while SMH > its
50-day MA; the 11-27 -> 12-03 chip rebound (+7% SMH, memory +16-29%) happened with SMH still ~11% under its 50d, so the switch
stayed off. Question: does a FASTER switch (SMH > 20d or > 10d MA) add trades that pay?
Same machinery as swing_now.py (5y daily, 26 names, gates whipsaw / 3d counter-trend / RSI, 0.2-sigma call 2 Fridays out,
trailing exit, 4% friction, IV = RV and 1.15x RV, IS/OOS halves by date). Cut A (vol >= 1.5x) kept.
RULE FIXED BEFORE RUNNING: adopt a faster switch only if the trades it ADDS (SMH above the faster MA but below the 50d) are
positive at IV = 1.15x RV in BOTH halves AND in at least 3 of the 5 calendar years; otherwise keep the 50d switch.
  python research/trend_switch.py fetch   then   python research/trend_switch.py"""
import sys, math, datetime as dt, warnings
warnings.filterwarnings('ignore'); sys.path.insert(0, '/home/user/options'); sys.path.insert(0, '/home/user/options/research')
import numpy as np, pandas as pd, config
from analysis import event_radar as er
from trend_bt import signals, bs
OUT = '/tmp/claude-0/-home-user-options/1900b617-71ad-55f2-b6c2-442b5e790faa/scratchpad/swing5y.pkl'
SYMS = config.FOCUS_AI_SEMI_IT + config.DAYTRADE_EXPANSION
if len(sys.argv) > 1 and sys.argv[1] == 'fetch':
    D = {}
    for s in SYMS + ['SMH']:
        try: D[s] = er.daily_frame(s, '5y').dropna()
        except Exception as e: print('skip', s, e)
    pd.to_pickle(D, OUT); print('fetched', len(D)); sys.exit()
D = pd.read_pickle(OUT)
for k in D: D[k].index = pd.Index([pd.Timestamp(i).date() for i in D[k].index])
smh = D['SMH'].C; ma = {n: smh > smh.rolling(n).mean() for n in (10, 20, 50)}
data = {s: D[s] for s in SYMS if s in D}
sig = signals(data, {'whip', 'ct', 'rsi'})


def path(r, wk, ivm):
    d = data[r.sym]; day = r.day
    exp = day + dt.timedelta(days=(4 - day.weekday()) % 7 + 7 * wk)
    T0 = int(np.busday_count(day, exp)) / 252; v = r.rv * ivm
    K = r.S * math.exp(0.2 * r.rv * math.sqrt(T0)); p0 = bs(r.S, K, T0, v, 'call'); P = []
    for j in range(r.i + 1, len(d)):
        bd = int(np.busday_count(d.index[j], exp))
        if bd < 0: break
        Tm = (bd + 0.5) / 252
        P.append((bs(d.L.iloc[j], K, Tm, v, 'call') / p0 - 1, bs(d.H.iloc[j], K, Tm, v, 'call') / p0 - 1, bs(d.C.iloc[j], K, max(bd, 1e-3) / 252, v, 'call') / p0 - 1, bd))
    return P


def trail(P):
    peak = None
    for w, b, c, bd in P:
        if w <= -0.5: return -0.5
        if peak is not None and (1 + w) <= (1 + peak) * 0.7: return (1 + peak) * 0.7 - 1
        if b >= 0.5: peak = b if peak is None else max(peak, b)
        if bd <= 2: return c
    return P[-1][2] if P else None


rows = []
for r in sig.itertuples():
    if r.kind != 'call': continue
    vx = data[r.sym].V.iloc[r.i] / data[r.sym].V.iloc[r.i - 20:r.i].mean()
    if vx < 1.5: continue
    rec = dict(day=r.day, sym=r.sym, **{f'm{n}': bool(ma[n].get(r.day, False)) for n in (10, 20, 50)})
    for ivm in (1.0, 1.15):
        x = trail(path(r, 2, ivm)); rec[f'r{ivm}'] = None if x is None else x - 0.04
    rows.append(rec)
T = pd.DataFrame(rows).dropna(); days = sorted(T.day.unique()); cut = days[len(days) // 2]
T['yr'] = [d.year for d in T.day]
print(f"{len(T)} gated 20d-breakout calls with vol >= 1.5x, {days[0]}..{days[-1]}, split {cut}")
cuts = {'current: SMH > 50d': T.m50, 'SMH > 20d': T.m20, 'SMH > 10d': T.m10,
        'ADDED by 20d (>20d, <50d)': T.m20 & ~T.m50, 'ADDED by 10d (>10d, <50d)': T.m10 & ~T.m50, 'SMH < 50d, all': ~T.m50}
for n, m in cuts.items():
    g = T[m]; i, o = g[g.day < cut], g[g.day >= cut]
    yrs = ' '.join(f"{y}:{x['r1.15'].mean():+.0%}({len(x)})" for y, x in g.groupby('yr'))
    print(f"\n  {n:28s} n={len(g)} (IS {len(i)} / OOS {len(o)})  win {(g['r1.15'] > 0).mean():.0%}  median {g['r1.15'].median():+.0%}"
          f"\n    IV=RV   {g['r1.0'].mean():+6.1%} (IS {i['r1.0'].mean():+6.1%} / OOS {o['r1.0'].mean():+6.1%})"
          f"\n    IV=1.15 {g['r1.15'].mean():+6.1%} (IS {i['r1.15'].mean():+6.1%} / OOS {o['r1.15'].mean():+6.1%})\n    by year @1.15: {yrs}")

# robustness (reported with the result, not part of the rule): drop the best 3 trades of each added set; today's switch state
for n, m in (('ADDED by 20d', T.m20 & ~T.m50), ('ADDED by 10d', T.m10 & ~T.m50)):
    g = T[m].sort_values('r1.15'); print(f"\n{n}: without best 3 @1.15 {g['r1.15'].iloc[:-3].mean():+.1%} | best 3: " + ', '.join(f"{r[0]} {r[1]} {r[2]:+.0%}" for r in g.tail(3)[['sym','day','r1.15']].itertuples(index=False, name=None)))
print('\nSMH now', round(smh.iloc[-1], 2), {n: round(smh.rolling(n).mean().iloc[-1], 2) for n in (10, 20, 50)})
