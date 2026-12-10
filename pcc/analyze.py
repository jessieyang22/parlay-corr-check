"""Price two-leg parlays three ways and check each against what actually settled.

For each pair of assets and each day both legs trade, every combination of the five strikes per leg
(and both YES/NO sides) is one parlay. Prices use the Kalshi mid at T-55 minutes.

  independent : p1 * p2 (what you get if you multiply the legs)
  copula      : bivariate normal with rho = correlation of the two assets' 2pm->3pm ET moves over the
                previous 60 trading days of this same data (walk-forward, no peeking)
  realized    : 1 if both legs settled the way the parlay needs
"""
import json, sys
import numpy as np
import pandas as pd
from scipy.stats import norm, multivariate_normal

PAIRS = [("BTC", "ETH"), ("SPX", "NDX"), ("BTC", "SPX")]
LOOKBACK = 60
MIN_HIST = 30


def biv(z1, z2, rho):
    if abs(rho) < 1e-9:
        return norm.cdf(z1) * norm.cdf(z2)
    return multivariate_normal(mean=[0, 0], cov=[[1, rho], [rho, 1]]).cdf([z1, z2])


def daily_moves(legs):
    d = legs.drop_duplicates(["asset", "day"])[["asset", "day", "spot_1h", "settle"]].copy()
    d["ret"] = np.log(d.settle / d.spot_1h)
    return d.pivot(index="day", columns="asset", values="ret").sort_index()


def parlays(legs, a, b):
    mv = daily_moves(legs)
    L = legs[(legs.mid > 0.03) & (legs.mid < 0.97)]
    A, B = L[L.asset == a], L[L.asset == b]
    days = sorted(set(A.day) & set(B.day))
    out = []
    for day in days:
        hist = mv.loc[mv.index < day, [a, b]].dropna().tail(LOOKBACK)
        rho = hist[a].corr(hist[b]) if len(hist) >= MIN_HIST else np.nan
        for x in A[A.day == day].itertuples():
            for y in B[B.day == day].itertuples():
                for s1 in (1, 0):
                    for s2 in (1, 0):
                        p1 = x.mid if s1 else 1 - x.mid
                        p2 = y.mid if s2 else 1 - y.mid
                        hit = int((x.yes == s1) and (y.yes == s2))
                        # P(leg YES) = P(Z > -z) so z = Phi^-1(p) on the side we hold, sign flips the correlation
                        z1, z2 = norm.ppf(p1), norm.ppf(p2)
                        r = rho if s1 == s2 else -rho
                        cop = biv(z1, z2, r) if not np.isnan(rho) else np.nan
                        out.append(dict(pair=f"{a}/{b}", day=day, rho=rho, side=("same" if s1 == s2 else "opposite"),
                                        sides=f"{'Y' if s1 else 'N'}{'Y' if s2 else 'N'}", p1=p1, p2=p2,
                                        indep=p1 * p2, copula=cop, hit=hit))
    return pd.DataFrame(out)


def score(df):
    d = df.dropna(subset=["copula"])
    rows = []
    for (pair, side), g in d.groupby(["pair", "side"]):
        days = g.day.nunique()
        # day-clustered bootstrap for the realized - independent gap
        rng = np.random.default_rng(0)
        per_day = g.groupby("day").agg(hit=("hit", "sum"), ind=("indep", "sum"), cop=("copula", "sum"), n=("hit", "size"))
        boots = []
        idx = np.arange(len(per_day))
        for _ in range(1000):
            s = per_day.iloc[rng.choice(idx, len(idx))]
            boots.append((s.hit.sum() - s.ind.sum()) / s.n.sum())
        rows.append(dict(pair=pair, side=side, days=days, parlays=len(g),
                         avg_indep=round(g.indep.mean(), 4), avg_copula=round(g.copula.mean(), 4), hit_rate=round(g.hit.mean(), 4),
                         gap_vs_indep_cents=round(100 * (g.hit.mean() - g.indep.mean()), 2),
                         gap_ci95=[round(100 * np.percentile(boots, 2.5), 2), round(100 * np.percentile(boots, 97.5), 2)],
                         gap_vs_copula_cents=round(100 * (g.hit.mean() - g.copula.mean()), 2),
                         brier_indep=round(((g.indep - g.hit) ** 2).mean(), 5), brier_copula=round(((g.copula - g.hit) ** 2).mean(), 5),
                         median_rho=round(g.drop_duplicates("day").rho.median(), 3)))
    return pd.DataFrame(rows)


def main():
    legs = pd.read_csv("data/processed/legs.csv")
    allp = pd.concat([parlays(legs, a, b) for a, b in PAIRS], ignore_index=True)
    allp.to_csv("data/processed/parlays.csv.gz", index=False)
    sc = score(allp)
    sc.to_csv("samples/scores.csv", index=False)
    print(sc.to_string())
    return sc


if __name__ == "__main__":
    main()
