# LESSONS.md — what 6 months of paper trading taught us

Source: the v1 options system (June–December 2026, repo `longansoju/options`). Every finding below was measured,
usually with in-sample / out-of-sample splits and real bid/ask quotes. Read this before proposing any strategy.
Numbers are per trade after costs unless stated. "σ" = the option's distance in standard deviations of the
stock's move to expiry, `|ln(K/S)| / (vol · √T)`.

## 1. The big picture

1. **No strategy in v1 showed a demonstrated edge after real costs.** Real-quote fills: −$570 over 55 trades
   (Nov–Dec 2026). The book only looked positive because of model-priced (Black-Scholes) rows. Never let model
   prices into the track record.
2. **Direction cannot be forecast from price and volume.** 5-minute direction: 51.0–51.2% hit (31k bars).
   Open direction: AUC 0.514. Bounce model with 16 features: AUC 0.51–0.57, no P&L gain. Adding sector
   lead-lag, relative strength, breadth, Bollinger bands, streaks: nothing.
3. **Timing of big moves IS forecastable — direction of them is not.** Event radar (volume, range, event
   nights): overnight big-gap AUC 0.58–0.60, open spike AUC 0.59–0.61. Up- and down-tail odds rise together.
4. **Costs decide everything.** About one point of return lost per point of bid-ask spread. A 10% spread puts
   a −20% stop only ~10% of mid-movement away. Real 2-week spreads: median 7%; MSFT/COHR/MU 13–18%.
5. **Who is overpaying matters more than which way the stock goes.** Real quotes vs what followed
   (`vrp_quotes.py`, 2,245 quotes): same-day options priced at 1.22× the following realised move, 1–6 day
   options 1.58× (dear), 14+ day options 0.64× (cheap — but that window held a crash). Short-dated option
   BUYERS overpay. This is the main lead for v2: defined-risk premium SELLING short-dated, buying 2+ weeks.

## 2. Entries

6. **Strike distance is the biggest lever for option buyers.** Book by σ at entry: 0–0.4σ +46.6%,
   0.4–0.7σ −7.4%, 0.7–1.0σ −45.1%, **>1σ 0-for-10 at −79.6%**. Use 0.2–0.6σ. Far-OTM "lottery" tickets lose
   ~30% a night on average even though 5x+ nights happen 1–2% of the time.
7. **Whipsaw gate** (reject if big up days ≈ big down days over 30 sessions, with ≥4 big days): every flagged
   trade in the early book lost (6 of 6, −64%). Confirmed out-of-sample on intraday data.
8. **Counter-trend gate** (no put if the last 3 sessions are up; no call if down; threshold ±1%): flagged 11
   early trades, all lost. Every later review: the blocked signals were a coin flip or worse after costs.
9. **Earnings check before every multi-day entry.** Options expiring before a report get no earnings vega;
   holding through a report is a coin flip (AMZN −, DELL +). Verify dates; re-check any date that passes
   without a report (VRT, XOM, NBIS date errors all caused bad signals).
10. **A scan candidate is not an entry.** "At the level with volume" ≠ "broke and held". Confirmation =
    level held 10 consecutive 1-minute closes. The confirmation print is often the top on gap-ups.
11. **Overbought is not a short signal; oversold is not a long.** A put needs a name-specific reason to fall
    and divergence from the market.
12. **Only one multi-week entry survived:** a call on a close above the 20-day high, SMH above its 50-day
    average, volume ≥ 1.5×, 2-week 0.2σ, trailing exit: +7.9% at IV 1.15× RV (IS +4.6 / OOS +12.0, n=156,
    5 years). The mirror for puts failed out-of-sample. Held puts lose in every cut. 2 weeks beats 3.

## 3. Exits

13. **Exits are worth more than entry scoring.** Same entries, exits varied: −47% (what we did) → −10.5%
    with +50% target / −50% stop. Five of eight +50% touches were handed back before the rule existed.
14. **Trailing exit beats a fixed target for multi-day trades:** after +50%, exit 30% off the peak; −50% stop.
    Better in both halves for all five expiry/strike combinations tested.
15. **Exits must be resting broker orders placed at entry.** The user is in Singapore (GMT+8); every big
    round-trip (AMZN P250 +335% → −35%, MU 700P $6.40 → $0 on 12-04) happened while nobody could act.
16. **Same-day options need price exits, not confirmation exits.** Sell into spikes (half at 2×), treat a
    failed breakdown as the sell signal, time-stop if no follow-through.
17. **Holding intraday entries longer loses more**, not less (−3.7% same-day vs −12.5% held to 2 DTE).

## 4. Strategies tested and rejected (do not rebuild without new evidence)

| Idea | Result |
|---|---|
| Intraday opening-range breakout day trades | −3% to −6%/trade after spread; best variants just hold less |
| Same-day (0DTE) tickets at confirmed breaks | −32%/ticket, negative every period |
| Nightly far-OTM lottery puts/calls | −28% to −37%/ticket; profitable 2 of 23 months |
| Overnight / event strangles | Positive only if options cost ≤ ~1.05–1.13× RV; real IV is above that |
| Peer-report (SK Hynix) night strangles | A few fat-tail nights; MU alone negative even at IV = RV |
| Buy the bounce after selloffs | Underlying drifts up slowly; calls lose to vol + chop |
| Opening-spike scalp | Zero expectancy before costs, negative after |
| Split entry (early VWAP reclaim + confirmation) | Loses in every period |
| Debit spreads for over-budget names | Two spreads of friction, too slow for ±20% |
| Sector cap, SMH filter, no-trades-after-noon, Bollinger gate | Each worse out-of-sample |
| P(+50% harvest) metric replacing P(ITM) | AUC 0.525 vs 0.767 |

## 5. Data and engineering

18. **Free data is not good enough for live decisions.** Yahoo: ~15-minute delayed quotes, HTTP 429 rate
    limits, garbage IV column (solve IV yourself), volume spikes that are feed errors (NVDA "3.5B shares"),
    daily bars rebuilt ~30 min stale, prior-close mismatches.
19. **Snap to LISTED strikes and expiries.** v1 invented strikes (NVDA 194, NBIS 133) and Thursday expiries
    that do not exist. Mega-caps list Mon/Wed/Fri only.
20. **Guard every input:** stale spot (> 10 min) → reject; relvol ≥ 4× on a quiet day → suspect; spread > 25%
    → not a market; holidays and half-days in every calendar function.
21. **A backtest showing +90%/night is a bug until proven otherwise** (overnight time was priced at zero).
22. **A chat session is not a runtime.** Containers reset, monitors expire every 30 minutes, scheduled starts
    arrived 90 minutes late. Run the platform as a service; use AI to build and review it.
23. **Book state must live in a real database**, not a CSV synced through git.

## 6. Process

24. **Pre-register every test.** Fix the rule and the adoption criterion before looking at results.
    Adopt only if better in BOTH halves (and all thirds where tested). About 25 cuts → expect a few false
    positives; reject cutoff-shopping.
25. **A losing day is not evidence for a rule change.** Each "obvious fix" after the 10-08 loss made the
    backtest worse. A winning month is not evidence of an edge either (October's day-trade win was the regime).
26. **Check every "improvement" for leaks** (late entries closed one bar later; perfect-hindsight exits).
27. **Review rejected signals regularly.** They were almost always right to be rejected — but the review
    found real rule errors twice (day-trade earnings gate, ambiguous earnings dates).
28. **Reducing exposure is not an edge.** If the best variant is the one that trades least, there is no entry
    edge — losing less is not winning.
29. **Never present a scan result as advice.** Label it "watch — pending trigger"; state risks first.
