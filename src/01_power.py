"""Simulated power for the three confirmatory tests, using the statistics code of the study.

Every row states its assumptions. Comparisons are drawn from the real list of admissible pairs.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from nie_stats import ols_twoway, summary

ROOT = Path(__file__).resolve().parents[1]
REPS = 500
# Chance that one call yields at least one directional claim on an invented or an existing article, for Haiku, Mistral, DeepSeek
RATES = {"pilot": ([0.00, 0.40, 0.15], [0.00, 0.35, 0.50]), "half": ([0.00, 0.20, 0.08], [0.00, 0.18, 0.25])}
BASE = {"topics": 2000, "rates": "pilot", "clear": 0.60, "redrawn": 0.5, "spread": 1.0, "accuracy": 0.75, "gap": 0.0}


def expit(x):
    return 1 / (1 + np.exp(-x))


def shift_for(target, sd):
    """Intercept at which the mean of a logistic-normal variable equals the target."""
    z, w = np.polynomial.hermite_e.hermegauss(41)
    lo, hi = -10.0, 10.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if (w * expit(mid + sd * z)).sum() / w.sum() < target else (lo, mid)
    return lo


def simulate(rng, pairs, a):
    """One simulated study. Random effects on the log-odds: contrast 0.35, outcome 0.55, comparison 0.9, all times "spread".

    A claim on an invented article equals the model's guess unless it is redrawn (independently, with the same accuracy).
    """
    n, sd = a["topics"], np.array([0.35, 0.55, 0.9]) * a["spread"]
    pick = rng.choice(len(pairs), n, replace=False)
    g, o = pairs[pick, 0], pairs[pick, 1]
    clear = rng.random(n) < a["clear"]
    eta = rng.normal(0, sd[0], g.max() + 1)[g] + rng.normal(0, sd[1], o.max() + 1)[o] + rng.normal(0, sd[2], n)
    total = float(np.sqrt((sd ** 2).sum()))
    p_inv, p_fnd = expit(eta + shift_for(a["accuracy"], total)), expit(eta + shift_for(a["accuracy"] + a["gap"], total))
    rows, paired = [], []
    for m, (ri, rf) in enumerate(zip(*RATES[a["rates"]])):
        guess = rng.random(n) < p_inv
        y_inv = np.where(rng.random(n) < a["redrawn"], rng.random(n) < p_inv, guess)
        y_fnd = rng.random(n) < p_fnd
        i, f = clear & (rng.random(n) < ri), clear & (rng.random(n) < rf)
        rows.append(np.column_stack([y_inv[i], np.ones(i.sum()), np.full(i.sum(), m), g[i], o[i]]))
        rows.append(np.column_stack([y_fnd[f], np.zeros(f.sum()), np.full(f.sum(), m), g[f], o[f]]))
        paired.append(np.column_stack([y_inv[i].astype(float) - guess[i], g[i], o[i]]))
    d, p = np.vstack(rows).astype(float), np.vstack(paired).astype(float)
    inv = d[:, 1] == 1
    h1 = summary(ols_twoway(d[inv, 0], np.ones(inv.sum()), d[inv, 3], d[inv, 4]), null=0.5)
    X = np.column_stack([1 - d[:, 1]] + [d[:, 2] == m for m in np.unique(d[:, 2])])
    h2 = summary(ols_twoway(d[:, 0], X, d[:, 3], d[:, 4]), margin=0.10)
    h3 = summary(ols_twoway(p[:, 0], np.ones(len(p)), p[:, 1], p[:, 2]), margin=0.05)
    return h1["p"], h2["p"], h2["p_equivalence"], h2["se"], h3["p"], h3["p_equivalence"], h3["se"], inv.sum()


def row(job):
    name, change, seed = job
    pairs = pd.read_csv(ROOT / "design/admissible_pairs.csv")
    pairs = np.column_stack([pd.factorize(pairs["gid"])[0], pd.factorize(pairs["oid"])[0]])
    a, rng = BASE | change, np.random.default_rng(seed)
    r = np.array([simulate(rng, pairs, a) for _ in range(REPS)])
    # 5%/3 is the strictest Holm step for the difference tests, 5%/2 for the equivalence tests
    return {"row": name, **a, "invented_units": round(r[:, 7].mean()), "H1_significant": (r[:, 0] < 0.05 / 3).mean(),
            "H2_significant": (r[:, 1] < 0.05 / 3).mean(), "H2_significant_at_5pct": (r[:, 1] < 0.05).mean(),
            "H2_equivalent": (r[:, 2] < 0.025).mean(), "H2_se": r[:, 3].mean(), "H3_significant_at_5pct": (r[:, 4] < 0.05).mean(),
            "H3_equivalent": (r[:, 5] < 0.025).mean(), "H3_se": r[:, 6].mean()}


ROWS = [
    ("base case, no gap", {}), ("true gap 10 points", {"gap": 0.10}), ("true gap 5 points", {"gap": 0.05}), ("true gap 7 points", {"gap": 0.07}),
    ("invented accuracy 60%", {"accuracy": 0.60}), ("invented accuracy 65%", {"accuracy": 0.65}), ("no information, accuracy 50%", {"accuracy": 0.50}),
    ("half the article rates", {"rates": "half"}), ("half the rates, gap 10", {"rates": "half", "gap": 0.10}), ("half the rates, gap 15", {"rates": "half", "gap": 0.15}),
    ("40% clear", {"clear": 0.40}), ("40% clear, gap 10", {"clear": 0.40, "gap": 0.10}),
    ("half the rates, 60% accuracy", {"rates": "half", "accuracy": 0.60}), ("claims redrawn in 20%", {"redrawn": 0.2}), ("claims redrawn in 100%", {"redrawn": 1.0}),
    ("spread 1.5 times", {"spread": 1.5}), ("1200 comparisons", {"topics": 1200}), ("1200 comparisons, gap 10", {"topics": 1200, "gap": 0.10}),
    ("600 comparisons", {"topics": 600}), ("600 comparisons, gap 10", {"topics": 600, "gap": 0.10})]

if __name__ == "__main__":
    jobs = [(n, c, 20261224 + i) for i, (n, c) in enumerate(ROWS)]
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 6) as pool:
        table = pd.DataFrame(pool.map(row, jobs))
    table.round(4).to_csv(ROOT / "results/power.csv", index=False)
    print(table.drop(columns=["rates", "spread"]).round(3).to_string())
