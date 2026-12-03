"""November bankroll (user 2026-11-01: "be stricter with the budget. we will only use $1000 to trade
for the month. make sure to make the most out of it").

Interpretation: a $1,000 CASH account for the month. Every funded paper trade (book=paper, created
on/after START) is paid from it; proceeds come back when it closes, so wins compound and losses
shrink the next trade. A new entry needs its premium <= available cash AND <= its strategy's cap,
and caps are a fraction of current EQUITY (so they shrink after losses and grow after wins):
  day trade   <= 25% of equity (a -20% stop = 5% of equity at most; was 50% until 11-13, user: "apply it"), max 2 open at once
  1-day pair  <= 10% of equity per pair, max 2 pairs a night (premium can go to zero)
  trend-hold  <= 50% of equity, max 1 open (a -50% stop = 25% of equity at most)
  same-day    <= 2% of equity, 1 ticket a day (user 11-03 'fund a tiny slot'; backtest -32%/ticket)
  strangles   not funded - logged as book=watch so the forward test keeps its data
Book fills stay model prices (no spread); `summary()` also reports an after-cost estimate.
"""

from __future__ import annotations

import pandas as pd

START, CAPITAL = "2026-11-02", 1000.0
UNCAPPED = True   # user 11-28 "uncap the paper book": no premium / equity / cash ceilings; max-open counts and every quality rule stay
CAP = {"daytrade": 0.25, "lottery": 0.10, "trendhold": 0.50, "zerodte": 0.02, "revticket": 0.05, "strangle": 0.10, "trendhold20": 0.50}   # strangle slot B 11-24: <= 10% of equity per pair, 1 pair; revticket: 11-21, tiered in the engine: <= 5% of equity at IV <= 1.0x RV30, 2.5% at 1.0-1.1x
MAX_OPEN = {"daytrade": 1, "trendhold": 1, "zerodte": 1, "revticket": 2, "strangle": 2, "trendhold20": 1}   # trendhold20 = 20d-switch variant (12-03); strangle: 2 legs = 1 pair
COST = {"daytrade": 0.04, "lottery": 0.10, "zerodte": 0.10, "revticket": 0.10, "trendhold": 0.04, "strangle": 0.04}   # round-trip spread estimate
BOOK = "/home/user/options/data/recommendations.csv"


def _funded(book: pd.DataFrame) -> pd.DataFrame:
    return book[(book.book == "paper") & (book.created_date >= START)]


def state(book: pd.DataFrame | None = None, unbooked: float = 0.0) -> dict:
    """Equity / cash from the durable book. `unbooked` = premium of engine positions not yet
    written to the CSV (so a just-fired entry is not double-spent)."""
    book = pd.read_csv(BOOK) if book is None else book
    f = _funded(book)
    closed, open_ = f[f.status == "closed"], f[f.status == "open"]
    realized = float((closed.exit_premium - closed.entry_premium).sum())
    equity = CAPITAL + realized
    cash = equity - float(open_.entry_premium.sum()) - unbooked
    n_open = open_.strategy.value_counts().to_dict()
    return dict(equity=equity, cash=cash, realized=realized, open_premium=float(open_.entry_premium.sum()),
                n_open=n_open, closed=len(closed))


def budget(strategy: str, book: pd.DataFrame | None = None, unbooked: float = 0.0, open_now: int | None = None) -> float:
    """Largest premium a new `strategy` entry may cost right now (0 = no entry)."""
    s = state(book, unbooked)
    n = s["n_open"].get(strategy, 0) if open_now is None else open_now
    if strategy not in CAP or n >= MAX_OPEN.get(strategy, 10 ** 6):
        return 0.0
    if UNCAPPED:
        return 1e9
    return max(0.0, min(CAP[strategy] * s["equity"], s["cash"]))


def summary(book: pd.DataFrame | None = None) -> str:
    book = pd.read_csv(BOOK) if book is None else book
    s = state(book)
    c = _funded(book)
    c = c[c.status == "closed"]
    # 11-24: the old "after ~spread" line charged a spread estimate on EVERY closed trade, but since 11-04 real fills
    # already pay the spread (ask in, bid out) - it double-counted those and still credited model-priced gains (the
    # 11-03 AAPL ticket at a model $11 was ~$170 real). Report the two parts separately instead.
    src = c.price_source.fillna("").str.lower()
    real = src.str.contains("real") & ~src.str.contains("model")
    pl = c.exit_premium - c.entry_premium
    return (f"November $1,000 book: equity ${s['equity']:,.0f} ({s['realized']:+,.0f} on {s['closed']} closed) | "
            f"real-quote fills {pl[real].sum():+,.0f} on {int(real.sum())} trades, model-priced {pl[~real].sum():+,.0f} on "
            f"{int((~real).sum())} | cash ${s['cash']:,.0f}, open premium ${s['open_premium']:,.0f}")


if __name__ == "__main__":
    print(summary())
    for k in CAP:
        print(f"  {k:10s} next entry may cost up to ${budget(k):,.0f}")
