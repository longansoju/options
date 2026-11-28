"""CHEAP-VOLATILITY STRANGLE - paper forward test (user 11-28: "yes set it up").
Hypothesis (research/vrp_quotes.py, 11-10 -> 11-23): 2-week options were priced BELOW the volatility that followed (median
IV_ask / forward RV 0.64), short-dated ones above it (1.58). Window holds the 11-19/20 crash -> a lead, not proof.
RULES - fixed 2026-11-28, BEFORE any further data; do not tune them on the results:
  universe  config.FOCUS_AI_SEMI_IT + DAYTRADE_EXPANSION with RV30 >= 60% (the high-volatility names)
  vehicle   0.2-sigma call + 0.2-sigma put, the Friday two weeks out (10-16 calendar days), listed strikes, 1 contract each
  entry     at the 15:50 ET run; real quotes on BOTH legs, each spread <= 10% of mid; max-leg IV_ask / RV30 <= 0.90;
            no earnings from today through expiry (multi-day rule); spot <= 10 min old; lowest IV ratio first;
            max 1 new pair a night, max 2 pairs open, one pair per name
  exit      each 15:50 run, pair marked at the real BID: >= +50% -> sell; <= -50% -> sell; 5th session after entry -> sell
  book      strategy=volstrangle, book=paper (paper book uncapped since 11-28), one row per leg, pair = symbol + created_date
  review    at 20 closed pairs: keep only if real-fill P&L >= 0 AND median IV_ask / forward RV < 1 on the entries
  python research/volc_engine.py
"""
import sys, math, datetime as dt, warnings
warnings.filterwarnings('ignore'); sys.path.insert(0, '/home/user/options')
import numpy as np, pandas as pd, config
from analysis import event_radar as er
from analysis import option_quotes as oq

SYMS = config.FOCUS_AI_SEMI_IT + config.DAYTRADE_EXPANSION
RV_MIN, IV_MAX, SPREAD_MAX, SIG = 0.60, 0.90, 0.10, 0.2
TGT, STOP, MAX_SESS, MAXNEW, MAXOPEN = 0.50, 0.50, 5, 1, 2
HOL = ['2026-11-26', '2026-12-25', '2027-01-01', '2027-01-18', '2027-02-15']
EARN = {k: dt.date.fromisoformat(v) for k, v in config.DAYTRADE_EARNINGS.items()}
N = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, v, k):
    T = max(T, 1e-6); d1 = (math.log(S / K) + v * v / 2 * T) / (v * math.sqrt(T)); d2 = d1 - v * math.sqrt(T)
    return S * N(d1) - K * N(d2) if k == 'call' else K * N(-d2) - S * N(-d1)


def inc(S): return 10.0 if S >= 1000 else 5.0 if S >= 500 else 2.5 if S >= 200 else 1.0 if S >= 50 else 0.5


def T_at(now, exp):
    return (max(oq.close_min(now.date()) - (now.hour * 60 + now.minute), 0) / 390 + int(np.busday_count(now.date(), exp, holidays=HOL))) / 252


def run():
    now = pd.Timestamp.now(tz='America/New_York'); today = now.date()
    book = pd.read_csv('/home/user/options/data/recommendations.csv')
    op = book[(book.strategy == 'volstrangle') & (book.status == 'open')]
    print(f"[{now:%H:%M}ET] cheap-vol strangle | RV30 >= {RV_MIN:.0%}, IV_ask/RV30 <= {IV_MAX}, exits +{TGT:.0%}/-{STOP:.0%}/{MAX_SESS} sessions")
    still = 0
    for (s, d0), g in op.groupby(['symbol', 'created_date']):          # ---- exits first
        d0 = dt.date.fromisoformat(d0)
        if d0 >= today: still += 1; continue
        S, age = er.live_price(s); sess = int(np.busday_count(d0, today, holidays=HOL))
        val, ent, notes = 0.0, float(g.entry_premium.sum()), []
        for r in g.itertuples():
            exp = dt.date.fromisoformat(r.expiry); rv = float(r.thesis.split('RV30 ')[1].split('%')[0]) / 100
            q = oq.fill(r.occ_code, 'sell', S, oq.spot_at(s) or S, rv=rv, T=T_at(now, exp), patient=True, spot_at_age=lambda m_, s_=s: oq.spot_at(s_, m_))
            p = q['prem'] if q else bs(S, float(r.strike), T_at(now, exp), rv, r.direction) * 100
            val += p; notes.append(f"{r.occ_code} ${p:.0f} " + (f"REAL BID [{q['note']}]" if q else 'NO QUOTE - model'))
        ch = val / ent - 1
        why = '+50% target' if ch >= TGT else '-50% stop' if ch <= -STOP else f'{MAX_SESS}-session max hold' if sess >= MAX_SESS else None
        tag = f"{s} {S:.2f} | pair ${val:.0f} vs entry ${ent:.0f} ({ch:+.0%}) | session {sess}/{MAX_SESS}"
        if why: print(f"*** VC EXIT {tag} | {why}\n      " + '\n      '.join(notes))
        else: print(f"   VC hold {tag}"); still += 1
    if still >= MAXOPEN: print(f"   no entry: {still} pairs open (max {MAXOPEN})"); return
    held = set(op.symbol)
    exp = today + dt.timedelta(days=(4 - today.weekday()) % 7)
    exp = exp + dt.timedelta(days=7) if (exp - today).days >= 7 else exp + dt.timedelta(days=14)   # Friday 10-16 days out
    cands = []
    for s in SYMS:                                                      # ---- entries
        if s in held: continue
        try: c = er.daily_frame(s, '6mo').C.dropna()
        except Exception as e: print(f"   skip {s}: {str(e)[:40]}"); continue
        if pd.Timestamp(c.index[-1]).date() == today: c = c.iloc[:-1]
        rv = float(np.log(c / c.shift()).tail(30).std() * math.sqrt(252))
        if rv < RV_MIN: continue
        why = []
        if s not in EARN: why.append('no verified earnings date')
        elif today <= EARN[s] <= exp: why.append(f'earnings {EARN[s]} before expiry {exp}')
        if why: print(f"   VC {s} RV30 {rv:.0%} REJECTED: {'; '.join(why)}"); continue
        S, age = er.live_price(s)
        if age > er.STALE_SPOT_MIN: print(f"   VC {s} REJECTED: spot {age:.0f} min old"); continue
        T = T_at(now, exp); sd = rv * math.sqrt(T); st = inc(S)
        Kc = oq.snap(s, exp, math.ceil(S * math.exp(SIG * sd) / st) * st, 'up'); Kp = oq.snap(s, exp, math.floor(S * math.exp(-SIG * sd) / st) * st, 'down')
        occ = lambda k, K: f"{s}{exp:%y%m%d}{k}{int(round(K * 1000)):08d}"
        Sq = oq.spot_at(s) or S
        qc = oq.fill(occ('C', Kc), 'buy', S, Sq, rv=rv, T=T, patient=True, spot_at_age=lambda m_, s_=s: oq.spot_at(s_, m_))
        qp = oq.fill(occ('P', Kp), 'buy', S, Sq, rv=rv, T=T, patient=True, spot_at_age=lambda m_, s_=s: oq.spot_at(s_, m_))
        if not (qc and qp and qc.get('iv_ask') and qp.get('iv_ask')): print(f"   VC {s} REJECTED: no real quote on a leg"); continue
        ivr = max(qc['iv_ask'], qp['iv_ask']) / rv; spr = max(qc.get('spread', 1), qp.get('spread', 1))
        line = (f"{s} {S:.2f} RV30 {rv:.0%} | CALL {occ('C', Kc)} ${qc['prem']:.0f} + PUT {occ('P', Kp)} ${qp['prem']:.0f} = ${qc['prem'] + qp['prem']:.0f} | "
                f"IV ask {qc['iv_ask']:.2f}/{qp['iv_ask']:.2f} = {ivr:.2f}x RV30 | spread {spr:.0%}")
        if spr > SPREAD_MAX: print(f"   VC {line} REJECTED: spread > {SPREAD_MAX:.0%}"); continue
        if ivr > IV_MAX: print(f"   VC {line} WATCH: IV {ivr:.2f}x > {IV_MAX}x"); continue
        cands.append((ivr, line, qc, qp))
    cands.sort(key=lambda x: x[0])
    for ivr, line, qc, qp in cands[:min(MAXNEW, MAXOPEN - still)]:
        print(f"*** VC ENTRY {line} | expiry {exp} | exits +50% / -50% / {MAX_SESS} sessions\n      call: REAL ASK [{qc['note']}]\n      put:  REAL ASK [{qp['note']}]")
    for ivr, line, *_ in cands[MAXNEW:]: print(f"   VC {line} SKIPPED: max {MAXNEW} new a night")
    if not cands: print('   no cheap-vol strangle tonight')


if __name__ == '__main__':
    run()
