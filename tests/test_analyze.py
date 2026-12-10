import numpy as np
import pandas as pd
from pcc import analyze


def test_biv_independent_and_perfect():
    assert abs(analyze.biv(0, 0, 0) - 0.25) < 1e-6
    # rho near 1 -> joint of two 50% legs approaches 50%
    assert abs(analyze.biv(0, 0, 0.999) - 0.5) < 0.02


def _legs():
    rows = []
    rng = np.random.default_rng(1)
    for i in range(80):
        day = f"2026-{6 + i // 28:02d}-{1 + i % 28:02d}"
        r = rng.normal()
        for a, noise in (("X", 0.1), ("Y", 0.1)):
            ret = (r + noise * rng.normal()) * 1e-3
            rows.append(dict(asset=a, day=day, offset=0, mid=0.5, yes=int(ret > 0), spot_1h=100.0, settle=100 * np.exp(ret)))
    return pd.DataFrame(rows)


def test_correlated_legs_beat_independence_and_copula_fixes_it():
    p = analyze.parlays(_legs(), "X", "Y")
    s = analyze.score(p).set_index("side")
    assert s.loc["same", "gap_vs_indep_cents"] > 15        # both-YES / both-NO hit far more than 25%
    assert s.loc["opposite", "gap_vs_indep_cents"] < -15
    assert abs(s.loc["same", "gap_vs_copula_cents"]) < 8
    assert s.loc["same", "brier_copula"] < s.loc["same", "brier_indep"]
