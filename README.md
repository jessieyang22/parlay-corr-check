# parlay-corr-check

Prices two-leg prediction market parlays three ways, then checks each price against what actually settled on Kalshi from June to December 2026.

It is an independent side project built only on Kalshi's public, read-only market data API. It is not affiliated with Totalis or Kalshi, and it never places orders.

## Why

[Totalis](https://www.totalis.trade) (YC Spring 2026, New York) is a derivative layer for prediction markets. Users build a Combo, a parlay of two to five outcomes, and it goes out by request for quote to market makers, who return payouts ([YC page](https://www.ycombinator.com/companies/totalis), [site](https://www.totalis.trade)). The launch post pitches parlays as a capital-efficient way to trade a correlated view.

That makes correlation the whole game for a maker. Multiplying leg prices assumes the legs are independent. When the legs move together, that price is wrong in a predictable direction, and whoever quotes it gets picked off.

## What I built

1. **Collector** (`pcc/collect.py`, `pcc/kalshi.py`). For every day from June 1 to December 9, 2026, and for four hourly Kalshi series (BTC `KXBTCD`, ETH `KXETHD`, S&P 500 `KXINXU`, Nasdaq-100 `KXNASDAQ100U`), it takes the 3pm ET contract. It picks the three strikes nearest the 2pm ET settlement value, so no future data chooses the strikes, and records the yes bid/ask mid 55 minutes before close plus the settled result. Live and `/historical` endpoints, 2 requests per second, local cache.
2. **Parlay pricer and scorer** (`pcc/analyze.py`). For BTC/ETH, SPX/NDX, and BTC/SPX, every strike combination and every YES/NO side on a day both legs trade is one two-leg parlay. Each is priced as
   - **independent**, the product of the two leg mids, and
   - **copula**, a bivariate normal using the correlation of the two assets' 2pm to 3pm ET moves over the previous 60 trading days of the same data (walk-forward).
   Each price is compared with the realized hit rate, with a day-clustered bootstrap interval and Brier scores.

## Results

Scored parlays run July 1 to December 9, 2026 (June is the copula warm-up). 1,944 leg prices across 192 crypto days and 132 to 133 index days. Median leg spread is 1 cent for BTC and ETH, 3 cents for SPX, and 5 cents for NDX. Full table in `samples/scores.csv`, split by side in `samples/by_side.csv`.

| Pair | Days | Trailing rho (median) | Same-direction parlay, multiplied price | Copula price | Actually hit | Gap vs multiplied (95% CI, cents per $1) |
|---|---|---|---|---|---|---|
| SPX/NDX | 102 | 0.95 | 26.8 | 41.3 | 40.5 | +13.7 (11.3 to 16.0) |
| BTC/ETH | 162 | 0.89 | 26.4 | 36.8 | 35.4 | +9.0 (7.2 to 10.8) |
| BTC/SPX | 102 | 0.33 | 26.1 | 31.5 | 29.1 | +3.0 (-0.2 to 6.2) |

"Same direction" means both YES or both NO. The opposite-direction parlays are the mirror image. For SPX/NDX, "S&P up and Nasdaq down" priced by multiplying legs is 23.1 cents, and it hit 7.7% of the time.

- **Multiplying legs underprices same-direction parlays by 9 to 14 cents per $1 of payout** on the two highly correlated pairs. That is 3 to 10 times the leg spreads.
- **A trailing 60-day correlation fixes most of it.** The copula price lands within 0.8 to 1.4 cents of the realized rate on SPX/NDX and BTC/ETH, and Brier scores improve on both.
- **Cross-asset legs are where it gets hard.** BTC/SPX correlation was only 0.33, the multiplied price was off by 3.0 cents with an interval that touches zero, and the copula overshot by 2.4 cents with a slightly worse Brier score. A maker can't use one fixed rule here.
- **Direction matters too.** Over this window the YES side of the index legs ran rich (SPX settled YES 44.9% of the time and NDX 40.4%, against an average mid near 51%). So "both down" SPX/NDX parlays hit 47.5% while "both up" hit 33.4%. Correlation and leg bias stack in the same quote.

## Data

Raw Kalshi pulls and the per-contract leg file are not committed, since I have not confirmed Kalshi allows redistributing its market data. `pcc.collect` rebuilds them from the public API. Only my aggregate results are in `samples/`.

## How to run

```bash
python3 -m venv .venv && .venv/bin/pip install requests pandas numpy scipy pytest
.venv/bin/python -m pcc.collect 2026-06-01 2026-12-09   # about 40 minutes the first time at 2 req/s, cached after
.venv/bin/python -m pcc.analyze                         # writes samples/scores.csv
.venv/bin/python -m pytest -q
```

## Limits

- One contract hour (3pm ET) and a 55-minute horizon. Daily or multi-day parlays will have different correlations.
- Mids, not executable prices. Leg spreads are usually 1 to 3 cents, which is the same size as some of the gaps.
- Strike combinations on the same day share one outcome, so parlays are not independent samples. The bootstrap resamples whole days for that reason.
- The copula is a plain Gaussian one with a trailing estimate. Tail dependence on big move days is not modeled.
- Totalis now runs Combos on Hyperliquid HIP-4 markets. I used Kalshi because its history is public, so the numbers show the size of the effect, not Totalis's own book.
