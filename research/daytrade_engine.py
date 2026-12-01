"""Day-trade PAPER engine (practice mode, started 2026-10-05). Flat by the close.

Rule = the least-bad variant from the 60-session backtest (dt_backtest.py), which
is still NEGATIVE (-6.9% avg before friction). This is a forward test, not an edge.
  ENTRY  (10:00-15:00 ET) opening range = 09:30-10:00 high/low. Break held >=10
         consecutive 1m closes, right side of session VWAP, day relvol >= 1.0x
         (same clock time vs 20 sessions). Gates: whipsaw, counter-trend 3d, RSI,
         earnings before expiry. Vehicle: NEXT week's Friday (less theta per day),
         nearest strike in 0.3-0.6 sigma, 1 contract, model premium <= $1,000.
         Max 3 entries/day, one per name.
  EXIT   +30% / -30% on the 1m best/worst price (stop checked first), else 15:45.
Emits DT ENTRY / DT EXIT; Claude does every book write by protocol.
FILLS (11-04, user: "buy at the ASK, sell at the BID"): entries at the real Yahoo ask (~15m delayed, IV solved
against the spot at quote time, re-priced to the live spot); caps checked against it. Positions are then marked at
the BID-side IV from the entry quote, so stops/targets/time stops are realistic sell prices minute by minute.
No usable quote -> model (BS at RV30) fallback, flagged in the entry line."""
import sys, os, json, time, math, datetime as dt
sys.path.insert(0, '/home/user/options')
import numpy as np, pandas as pd, config
from analysis import event_radar as er
from analysis import bankroll   # November $1,000 cash book (user 11-01)
from analysis import option_quotes as oq   # 11-04: real fills - buy at the ASK, sell at the BID (Yahoo, ~15m delayed)
config.YF_INTER_CALL_DELAY = 0.2

SYMS = config.FOCUS_AI_SEMI_IT + config.DAYTRADE_EXPANSION
TODAY = pd.Timestamp.now(tz='America/New_York').date()
EXPIRY = TODAY + dt.timedelta(days=(4 - TODAY.weekday()) % 7 + 14)      # Friday two weeks out (pen-test 10-06)
EARN = {k: dt.date.fromisoformat(v) for k, v in config.DAYTRADE_EARNINGS.items()}   # verified dates (config.py)
NEXT_SESSION = pd.Timestamp(np.busday_offset(TODAY, 1, roll='forward')).date()
BUDGET, TGT, STOP, MAXHOLD = 1000.0, 0.20, 0.20, 120   # pen-test 10-06; BUDGET is now only the ceiling - see dt_budget()
MAXN = 10**6          # no daily cap (user decision 2026-10-07); still one trade per name per day
DT_PAUSED = False     # 12-01 user: "you can resume day trades as well. but do them with caution" -> resumed with: max 1 open, premium <= $1,000 (even with the book uncapped), spread <= 8%.
                      # 11-24 user: "pause the day trades, keep the rest running" - 2-week day trades are NOT entered; signals that would
                      # have been taken are printed as PAUSED with their real-quote contract (forward record). The Z0 same-day slot keeps running.
PRE = pd.read_pickle('sweep_pre.pkl')
ST = f'dt_state_{TODAY}.json'
# Same-day ticket slot (user 11-03: "be slightly more open to such trades" -> "fund a tiny slot"): the first
# confirmed opening-range break of the day on a daily-expiry name buys a SAME-DAY option ~1 remaining-session
# sigma OTM, <= 2% of November equity, one a day, gates NOT applied (the MU 840P case was whipsaw-blocked),
# earnings day/day before still blocked. Exits +100% / -50% / 15:45. research/zerodte_bt.py: ~-32%/ticket.
ZDAILY = {'NVDA', 'AAPL', 'MSFT', 'AMZN', 'META', 'GOOGL', 'MU'}   # daily expiries assumed - confirm on moomoo
ZDAYS = (0, 2, 4)   # 11-12: Yahoo lists Mon/Wed/Fri expiries only for these names (11-13, 11-16, 11-18, 11-20) - NVDA261112C00170000 (a Thursday) was a contract that does not exist; voided before booking


def N(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))


HALF_DAYS = {dt.date(2026, 11, 27), dt.date(2026, 12, 24)}        # 11-27: NYSE early closes (13:00 ET)
CLOSE_MIN = 13 * 60 if TODAY in HALF_DAYS else 16 * 60            # session close, minutes after midnight ET
CLOSE_T = dt.time(CLOSE_MIN // 60, 0)
LAST_ENTRY = dt.time(CLOSE_MIN // 60 - 1, 0)                      # entries stop 60 min before the close (15:00 on a full day)
FLAT_T = dt.time(CLOSE_MIN // 60 - 1, 45)                         # flat 15 min before the close (15:45 on a full day)


def T_at(ts):
    mins = max(CLOSE_MIN - (ts.hour * 60 + ts.minute), 0)
    return max((mins / 390 + int(np.busday_count(ts.date(), EXPIRY))) / 252, 1e-6)


def bs(S, K, T, v, kind):
    d1 = (math.log(S / K) + v * v / 2 * T) / (v * math.sqrt(T)); d2 = d1 - v * math.sqrt(T)
    return (S * N(d1) - K * N(d2)) if kind == 'call' else (K * N(-d2) - S * N(-d1))


def inc(S): return 10.0 if S >= 1000 else 5.0 if S >= 500 else 2.5 if S >= 200 else 1.0 if S >= 50 else 0.5


def quote_buy(occ, S, Sq, T, rv, model, sa=None):
    """Real ask fill (re-priced to the live spot) or the model fallback. ivx = the IV the position is marked at
    afterwards (the BID-side IV, so every intraday mark is a realistic sell price)."""
    q = oq.fill(occ, 'buy', S, Sq, rv=rv, T=T, spot_at_age=sa)
    if not q: return dict(prem=model, ivx=rv, src='model', note=f'NO QUOTE - model ${model:.0f} (flag price_source=model)')
    return dict(prem=q['prem'], ivx=q['iv_bid'] or q['iv_ask'] or rv, src='yahoo_chain', note=f"REAL ASK [{q['note']}]", spread=q.get('spread', 0))


MAX_SPREAD = 0.25   # 11-11 data-quality guard: a quote whose spread is > 25% of mid is not a tradeable market (COHR 11-11: 3.80/7.50 = 65%, vol 6 ->
                    # -45% at entry, -$374). Skip that strike. A tighter cap (15%) is pending the user's decision and the quote-log test.
DT_MAX_SPREAD = 0.08   # 12-01 caution: 8% (11-13 live split: spread <= 8% 10 trades 60% win +$116; > 8% 1 win in 11). Was 0.10:
                       # 11-13 week review (user: "make the required improvements"): 2-week day trades need a real quote with a spread
                       # <= 10% of mid (= config.MAX_BID_ASK_SPREAD_PCT, the system's original liquidity filter). research/spread_stop.py:
                       # the +20/-20 rule loses about one point per point of spread (4% -3.0%, 8% -6.4%, 12% -10.6%, 16% -14.7%); live Nov:
                       # spread <= 8% 10 trades 60% win +$116, > 8% 11 trades 1 win -$812. Z0 same-day tickets keep the 25% guard.


def pick(sym, S, kind, ts, rv, budget=BUDGET, Sq=None, sa=None):
    T = T_at(ts); sd = rv * math.sqrt(T); step = inc(S); sg = 1 if kind == 'call' else -1
    best = None
    for f in (0.0, 0.1, 0.2, 0.3, 0.4):
        K = oq.snap(sym, EXPIRY, round(S * math.exp(sg * f * sd) / step) * step)   # listed strikes only (11-05)
        sig = abs(math.log(K / S)) / sd
        if sig > 0.4: continue
        occ = f"{sym}{EXPIRY.strftime('%y%m%d')}{'C' if kind == 'call' else 'P'}{int(round(K * 1000)):08d}"
        f_ = quote_buy(occ, S, Sq or S, T, rv, bs(S, K, T, rv, kind) * 100, sa); prem = f_['prem']
        if f_['src'] == 'model': continue                      # 11-13: no real quote -> no trade (the spread cannot be checked)
        if f_.get('spread', 0) > DT_MAX_SPREAD: continue
        if prem <= budget:
            c = dict(K=K, prem=prem, sig=sig, occ=occ, ivx=f_['ivx'], src=f_['src'], note=f_['note'])
            if best is None or abs(sig - 0.2) < abs(best['sig'] - 0.2): best = c
    return best


def dt_budget(st):
    """Premium allowed for a new day trade now: 50% of November equity, within cash, max 2 open.
    Engine positions not yet in the CSV are subtracted so a fresh entry is not spent twice."""
    try:
        book = pd.read_csv('/home/user/options/data/recommendations.csv')
        booked = set(book[(book.status == 'open')].occ_code)
        unbooked = sum(p['prem'] for o, p in st['pos'].items() if o not in booked)
        return min(BUDGET, bankroll.budget('daytrade', book, unbooked=unbooked, open_now=len(st['pos'])))
    except Exception:
        return 0.0      # cannot read the book -> no new entries


def gates(p, kind, sym):
    b = []
    if p['chop']: b.append(f"whipsaw {p['up5']}/{p['dn5']}")
    # 3-day move must be >= 1% in the trade's direction (user OK 2026-10-23; research/margin_bt.py:
    # entries with |3d| < 1% averaged -7.2% vs -2.7%, worse in both halves)
    if kind == 'call' and p['ct3'] < 1.0: b.append(f"counter-trend 3d {p['ct3']:+.1f}% (need >= +1%)")
    if kind == 'put' and p['ct3'] > -1.0: b.append(f"counter-trend 3d {p['ct3']:+.1f}% (need <= -1%)")
    if kind == 'call' and p['rsi'] > 70: b.append(f"RSI {p['rsi']:.0f}")
    if kind == 'put' and p['rsi'] < 32: b.append(f"RSI {p['rsi']:.0f}")
    # day trades are flat by 15:45, so they never hold through a print: block only the report day and the
    # session before it (user OK 2026-10-20; the old 'any print before expiry' gate was never pen-tested)
    if EARN.get(sym) and TODAY <= EARN[sym] <= NEXT_SESSION: b.append(f"earnings {EARN[sym]} (report day / day before)")
    if sym not in EARN: b.append('no verified earnings date')   # all names, not just expansion (10-12)
    return b


# 12-01 (user: "short expiry trades should still be available ... be more versatile"): on Tue/Thu there is no same-day
# expiry for the ZDAILY names, so the Z0 slot buys the NEXT listed Mon/Wed/Fri expiry (1 session out) with the same trigger,
# strike rule and exits (+100% / -50% / flat by 15:45 - still an intraday trade, never held overnight).
ZEXP = TODAY
while ZEXP.weekday() not in ZDAYS or ZEXP.isoformat() in ('2026-12-25', '2027-01-01', '2027-01-18', '2027-02-15'):
    ZEXP += dt.timedelta(days=1)
ZEXTRA = int(np.busday_count(TODAY, ZEXP, holidays=['2026-12-25', '2027-01-01', '2027-01-18', '2027-02-15']))


def z_left(ts): return (max(CLOSE_MIN - (ts.hour * 60 + ts.minute), 0) / 390 + ZEXTRA) / 252


def z_pick(sym, S, kind, ts, rv, cap, Sq=None, sa=None):
    T = max(z_left(ts), 1e-6); sd = rv * math.sqrt(T); sg = 1 if kind == 'call' else -1
    step = 10.0 if S >= 1000 else 5.0 if S >= 500 else 2.5 if S >= 100 else 1.0
    for f in (1.0, 1.25, 1.5):
        K = oq.snap(sym, ZEXP, (math.ceil if sg == 1 else math.floor)(S * math.exp(sg * f * sd) / step) * step, 'up' if sg == 1 else 'down')
        if abs(math.log(K / S)) / sd > 1.6: continue   # 11-05: the listed-strike snap pushed META to 1.85 sigma - keep the slot at ~1.0-1.5
        occ = f"{sym}{ZEXP.strftime('%y%m%d')}{'C' if kind == 'call' else 'P'}{int(round(K * 1000)):08d}"
        f_ = quote_buy(occ, S, Sq or S, T, rv, bs(S, K, T, rv, kind) * 100, sa); prem = f_['prem']
        if f_['src'] == 'model': continue                      # 11-13: no real quote -> no ticket (11-12: NVDA261112C00170000 did not exist)
        if f_.get('spread', 0) > MAX_SPREAD: continue
        if 1 <= prem <= cap:
            return dict(K=K, prem=prem, sig=abs(math.log(K / S)) / sd, occ=occ, ivx=f_['ivx'], src=f_['src'], note=f_['note'])
    return None


def say(now, msg):
    print(f"[{now.strftime('%H:%M')}ET/{now.tz_convert('Asia/Singapore').strftime('%H:%M')}SGT] {msg}", flush=True)


st = json.load(open(ST)) if os.path.exists(ST) else {'pos': {}, 'done': [], 'rej': [], 'hb': None}
st.setdefault('start', pd.Timestamp.now(tz='America/New_York').isoformat())   # first engine run of the day
while True:
    now = pd.Timestamp.now(tz='America/New_York')
    if now.time() > dt.time(CLOSE_MIN // 60, 1) and not st['pos']:
        say(now, f"close — day-trade engine ending | entries today {len(st['done']) + len(st['pos'])}"); break
    try:
        live = {}
        for s in SYMS:
            try:
                x = er.fetch_chart(s, '1m', '1d')
            except (KeyError, IndexError, TypeError):   # no bars yet (e.g. 09:30:00) - skip this name this poll
                continue
            x = x[(x.index.time >= dt.time(9, 30)) & (x.index.time < CLOSE_T)].dropna()
            x = x[x.V > 0]
            if len(x): live[s] = x
        ev = []
        # ---- exits first
        for occ, p in list(st['pos'].items()):
            x = live.get(p['sym'])
            if x is None: continue
            since = x[x.index > pd.Timestamp(p['ts'])]
            kind, K, rv, e = p['kind'], p['K'], p.get('ivx', p['rv']), p['prem']
            reason = None; exitp = None
            for ts, r in since.iterrows():
                T = T_at(ts + pd.Timedelta(minutes=1))
                worst = bs(r.L if kind == 'call' else r.H, K, T, rv, kind) * 100
                best = bs(r.H if kind == 'call' else r.L, K, T, rv, kind) * 100
                if worst <= e * (1 - STOP): reason, exitp, ref = f'-{STOP:.0%} stop', e * (1 - STOP), ts; break
                if best >= e * (1 + TGT): reason, exitp, ref = f'+{TGT:.0%} target (resting limit)', e * (1 + TGT), ts; break
                if (ts - pd.Timestamp(p['ts'])).total_seconds() >= MAXHOLD * 60:
                    reason, exitp, ref = f'{MAXHOLD}-min max-hold time stop', bs(r.C, K, T, rv, kind) * 100, ts; break
                if ts.time() >= FLAT_T:
                    reason, exitp, ref = '15:45 day-trade time stop', bs(r.C, K, T, rv, kind) * 100, ts; break
            if reason:
                px = float(since.loc[ref].C)
                ev.append(f"*** DT EXIT {occ} — {reason} at {ref.strftime('%H:%M')} | ~${exitp:.0f} vs entry ${e:.0f} ({(exitp/e-1)*100:+.0f}%) | {p['sym']} {px:.2f}")
                st['done'].append(occ); del st['pos'][occ]
        z = st.get('z')
        if z and not z.get('done') and live.get(z['sym']) is not None:
            since = live[z['sym']][live[z['sym']].index > pd.Timestamp(z['ts'])]; zr = None
            for ts, r in since.iterrows():
                T = max(z_left(ts + pd.Timedelta(minutes=1)), 1e-6); k = z['kind']
                zv = z.get('ivx', z['rv'])
                w = bs(r.L if k == 'call' else r.H, z['K'], T, zv, k) * 100; b = bs(r.H if k == 'call' else r.L, z['K'], T, zv, k) * 100
                if w <= z['prem'] * 0.5: zr = ('-50% stop', z['prem'] * 0.5, ts); break
                if b >= z['prem'] * 2.0: zr = ('+100% target (resting limit)', z['prem'] * 2.0, ts); break
                if ts.time() >= FLAT_T: zr = (f'{FLAT_T:%H:%M} time stop', bs(r.C, z['K'], T, zv, k) * 100, ts); break
            if zr:
                ev.append(f"*** Z0 EXIT {z['occ']} — {zr[0]} at {zr[2].strftime('%H:%M')} | ~${zr[1]:.0f} vs entry ${z['prem']:.0f} ({(zr[1]/z['prem']-1)*100:+.0f}%) | {z['sym']} {float(since.loc[zr[2]].C):.2f}")
                z['done'] = True
        # ---- quote prefetch (11-05): warm the option-chain cache for the 2 names closest to breaking their opening range,
        # so a confirmed break finds a real quote even while Yahoo rate-limits (11-04: NBIS + the AAPL ticket fell back to model)
        if dt.time(10, 0) <= now.time() < LAST_ENTRY:
            near = []
            for s, x in live.items():
                if s not in PRE or s in {p_['sym'] for p_ in st['pos'].values()}: continue
                orb = x[x.index.time < dt.time(10, 0)]
                if len(orb) < 20: continue
                px_ = float(x.C.iloc[-1]); d_ = min(abs(px_ / float(orb.H.max()) - 1), abs(px_ / float(orb.L.min()) - 1))
                near.append((d_, s))
            for d_, s in sorted(near)[:2]:
                if d_ < 0.01:
                    try: oq.prefetch(s, EXPIRY)
                    except Exception: pass
        # ---- entries
        n_today = len(st['done']) + len(st['pos'])
        held = {p['sym'] for p in st['pos'].values()} | {o[:len(o) - 15] for o in st['done']}
        if dt.time(10, 0) <= now.time() < LAST_ENTRY and n_today < MAXN:
            for s, x in live.items():
                if s in held or s not in PRE: continue
                p = PRE[s]; orb = x[x.index.time < dt.time(10, 0)]
                if len(orb) < 20: continue
                hi, lo = float(orb.H.max()), float(orb.L.min())
                post = x[x.index.time >= dt.time(10, 0)]
                px = float(x.C.iloc[-1]); vw = float((x.C * x.V).sum() / x.V.sum()); t = x.index[-1].time()
                ref = [float(cs[cs.index.time <= t].iloc[-1]) for cs in p['curve'].values() if (cs.index.time <= t).any()]
                vcap = x.V.copy(); late = vcap.index.time >= dt.time(9, 35)   # keep the real opening auction; cap post-open feed bursts
                vcap[late] = vcap[late].clip(upper=10 * max(float(vcap[late].median()), 1))   # (NVDA 10-07/10-09: 25-43M-share bars on flat price)
                rv_ = float(vcap.sum()) / max(np.median(ref), 1) if ref else 0
                raw_rv = float(x.V.sum()) / max(np.median(ref), 1) if ref else 0   # 11-10: uncapped, for the data-sanity flag
                vflag = f" | VOLUME DATA SUSPECT: raw volume {raw_rv:.0f}x same-clock (feed error? 11-09 NVDA printed 3.5B shares)" if raw_rv >= 15 else ''
                for kind, beyond in (('call', post.C > hi), ('put', post.C < lo)):
                    key = f'{s}:{kind}'
                    if not len(beyond) or not beyond.iloc[-1]:
                        st.setdefault('seen', {}).pop(key, None); continue   # break failed -> a later re-break is a new signal
                    run = int(beyond[::-1].cumprod().sum())
                    if run < 10: st.setdefault('seen', {}).pop(key, None); continue
                    if not (px > vw if kind == 'call' else px < vw) or rv_ < 1.0: continue
                    rng = (float(x.H.max()) / float(x.L.min()) - 1) * 100
                    if rv_ >= 4.0 and rng < 2.0:   # data-quality guard (10-07 NVDA: 6x volume on a 1% range, no news)
                        if key + ':volsus' not in st['rej']:
                            ev.append(f"DT signal {s} {kind} REJECTED: volume suspect ({rv_:.1f}x on a {rng:.1f}% day range, unexplained) | {px:.2f}")
                            st['rej'].append(key + ':volsus')
                        continue
                    # stale-signal rule (CLAUDE.md 10-07, extended 11-04, corrected 11-06): a signal is MISSED when it was first
                    # CONFIRMED (break held >= 10 closes AND VWAP side AND relvol >= 1.0) more than 10 min ago - e.g. it fired while
                    # both slots were full (11-04 TSM 39 min, SMCI 14 min late). Age runs from full confirmation, not the first
                    # break: 11-06 GOOGL was marked stale at 'held 29m' although volume/VWAP only confirmed later. Late start:
                    # a break first seen already held > 20 closes, with the engine not watching then, is MISSED as before.
                    seen = st.setdefault('seen', {})
                    first_seen = key not in seen
                    if first_seen: seen[key] = x.index[-1].isoformat()
                    age = (x.index[-1] - pd.Timestamp(seen[key])).total_seconds() / 60
                    watched = (now - pd.Timestamp(st['start'])).total_seconds() / 60
                    if age > 10 or (first_seen and run > 20 and (run - 10) > watched + 2):
                        if key + ':stale' not in st['rej'] and key not in st['rej']:   # don't re-report a gate rejection as 'missed'
                            ev.append(f"DT signal {s} {kind} MISSED: confirmed ~{max(age, run - 10):.0f}m ago (stale, not chased - late start or slots were full) | {px:.2f} OR {lo:.2f}-{hi:.2f} held {run}m relvol {rv_:.2f}x")
                            st['rej'].append(key + ':stale')
                        continue
                    Sq = float(x.C[x.index <= x.index[-1] - pd.Timedelta(minutes=oq.DELAY_MIN)].iloc[-1]) if (x.index <= x.index[-1] - pd.Timedelta(minutes=oq.DELAY_MIN)).any() else px
                    sa = (lambda m, x=x, px=px: float(x.C[x.index <= x.index[-1] - pd.Timedelta(minutes=m)].iloc[-1]) if (x.index <= x.index[-1] - pd.Timedelta(minutes=m)).any() else px)
                    if s in ZDAILY and 'z' not in st and not (EARN.get(s) and TODAY <= EARN[s] <= NEXT_SESSION):
                        try:
                            book = pd.read_csv('/home/user/options/data/recommendations.csv')
                            booked = set(book[book.status == 'open'].occ_code)
                            unb = sum(q['prem'] for o, q in st['pos'].items() if o not in booked)
                            zc = z_pick(s, px, kind, x.index[-1], p['rv'], bankroll.budget('zerodte', book, unbooked=unb, open_now=0), Sq, sa)
                        except Exception:
                            zc = None
                        if zc:
                            st['z'] = dict(sym=s, kind=kind, K=zc['K'], prem=zc['prem'], rv=p['rv'], ivx=zc['ivx'], src=zc['src'], ts=x.index[-1].isoformat(), px=px, occ=zc['occ'])
                            ev.append(f"*** Z0 ENTRY {s} {kind.upper()} {zc['occ']} ~${zc['prem']:.0f} ({'same-day' if ZEXTRA == 0 else 'expiry ' + ZEXP.isoformat()}, {zc['sig']:.2f} sigma to expiry, RV {p['rv']:.0%}) | "
                                      f"{s} {px:.2f} broke OR {'high' if kind == 'call' else 'low'} {hi if kind == 'call' else lo:.2f}, held {run}m, relvol {rv_:.2f}x | "
                                      f"gates NOT applied (tiny slot) | exits +100% ${zc['prem']*2:.0f} / -50% ${zc['prem']*0.5:.0f} / 15:45{vflag}\n      {zc['note']}")
                    g = gates(p, kind, s)
                    bud = dt_budget(st) if not g else 0.0
                    c = pick(s, px, kind, x.index[-1], p['rv'], bud, Sq, sa) if not g else None
                    if not g and c is None: g.append(f'no 0-0.4 sigma strike within ${bud:,.0f} with a real quote and a spread <= {DT_MAX_SPREAD:.0%} (November book: 25% of equity, within cash, max 2 open)')
                    if g:
                        if key not in st['rej']:
                            ev.append(f"DT signal {s} {kind} REJECTED: {'; '.join(g)} | {px:.2f} OR {lo:.2f}-{hi:.2f} held {run}m relvol {rv_:.2f}x{vflag}")
                            st['rej'].append(key)
                        continue
                    if DT_PAUSED:
                        if key not in st['rej']:
                            ev.append(f"DT signal {s} {kind} PAUSED (day trades paused 11-24, not entered): would buy {c['occ']} ~${c['prem']:.0f} ({c['sig']:.2f} sigma) | "
                                      f"{px:.2f} OR {lo:.2f}-{hi:.2f} held {run}m relvol {rv_:.2f}x{vflag}\n      {c['note']}")
                            st['rej'].append(key)
                        continue
                    if len(st['done']) + len(st['pos']) >= MAXN: break
                    st['pos'][c['occ']] = dict(sym=s, kind=kind, K=c['K'], prem=c['prem'], rv=p['rv'], ivx=c['ivx'], src=c['src'], ts=x.index[-1].isoformat(), px=px)
                    ev.append(f"*** DT ENTRY {s} {kind.upper()} {c['occ']} ~${c['prem']:.0f} ({c['sig']:.2f} sigma, RV {p['rv']:.0%}) | {s} {px:.2f} "
                              f"broke OR {'high' if kind == 'call' else 'low'} {hi if kind == 'call' else lo:.2f}, held {run}m, VWAP {vw:.2f}, relvol {rv_:.2f}x | "
                              f"gates PASS (whipsaw {p['up5']}/{p['dn5']}, 3d {p['ct3']:+.1f}%, RSI {p['rsi']:.0f}) | "
                              f"exits +{TGT:.0%} ${c['prem']*(1+TGT):.0f} / -{STOP:.0%} ${c['prem']*(1-STOP):.0f} / max hold {MAXHOLD}m / 15:45{vflag}\n      {c['note']}")
                    break
        # ---- marks + heartbeat
        marks = []
        for occ, p in st['pos'].items():
            x = live.get(p['sym'])
            if x is None: continue
            cur = bs(float(x.C.iloc[-1]), p['K'], T_at(x.index[-1]), p.get('ivx', p['rv']), p['kind']) * 100
            marks.append(f"{occ} ~${cur:.0f} ({(cur/p['prem']-1)*100:+.0f}%)")
        hb = pd.Timestamp(st['hb']) if st.get('hb') else None
        if ev or hb is None or (now - hb).total_seconds() >= 1800:
            lag = max(((now - x.index[-1]).total_seconds() / 60 - 1) for x in live.values()) if live else 0
            say(now, f"day-trade engine | open: {', '.join(marks) if marks else 'none'} | entries today {len(st['done']) + len(st['pos'])} (no cap) | feed lag {lag:.0f} min"
                     + ('' if ev else ' (heartbeat)'))
            for e_ in ev: print('   ' + e_, flush=True)
            st['hb'] = now.isoformat()
        json.dump(st, open(ST, 'w'))
    except Exception as e:
        say(now, f"engine error {type(e).__name__}: {str(e)[:80]}")
    time.sleep(60)
