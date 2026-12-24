"""Least squares with standard errors clustered in two crossed dimensions, and equivalence tests."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def _meat(scores: np.ndarray, codes: np.ndarray) -> tuple[np.ndarray, int]:
    n = int(codes.max()) + 1
    sums = np.zeros((n, scores.shape[1]))
    np.add.at(sums, codes, scores)
    return sums.T @ sums, n


def ols_twoway(y, X, g, o, weights=None) -> dict:
    """OLS (or weighted least squares) with Cameron-Gelbach-Miller two-way clustering by g and o; t reference with min(G, O) - 1 df."""
    y, X = np.asarray(y, float), np.asarray(X, float)
    X = X[:, None] if X.ndim == 1 else X
    n, k = X.shape
    if weights is not None:
        root = np.sqrt(np.asarray(weights, float))
        y, X = y * root, X * root[:, None]
    bread = np.linalg.pinv(X.T @ X)
    beta = bread @ X.T @ y
    scores = X * (y - X @ beta)[:, None]
    g, o = pd.factorize(pd.Series(g))[0], pd.factorize(pd.Series(o))[0]
    both = pd.factorize(pd.Series(g.astype(np.int64) * (o.max() + 1) + o))[0]
    total, sizes = np.zeros((k, k)), []
    for codes, sign in ((g, 1), (o, 1), (both, -1)):
        meat, m = _meat(scores, codes)
        sizes.append(m)
        total += sign * m / (m - 1) * (n - 1) / (n - k) * bread @ meat @ bread
    # If the difference of matrices is not positive, fall back to the larger one-way variance.
    diag = np.diag(total).copy()
    for j in range(k):
        one_way = []
        for codes in (g, o):
            meat, m = _meat(scores, codes)
            one_way.append((m / (m - 1) * (n - 1) / (n - k) * bread @ meat @ bread)[j, j])
        if diag[j] <= 0:
            diag[j] = max(one_way)
    se, df = np.sqrt(diag), min(sizes[0], sizes[1]) - 1
    return {"beta": beta, "se": se, "df": df, "n": n, "G": sizes[0], "O": sizes[1]}


def summary(fit: dict, j: int = 0, null: float = 0.0, margin: float | None = None) -> dict:
    b, se, df = fit["beta"][j], fit["se"][j], fit["df"]
    crit = stats.t.ppf(0.975, df)
    out = {"estimate": b, "se": se, "lo95": b - crit * se, "hi95": b + crit * se,
           "p": 2 * stats.t.sf(abs(b - null) / se, df), "df": df, "n": fit["n"]}
    if margin is not None:
        crit90 = stats.t.ppf(0.95, df)
        out |= {"lo90": b - crit90 * se, "hi90": b + crit90 * se,
                "p_equivalence": max(stats.t.sf((b + margin) / se, df), stats.t.sf((margin - b) / se, df))}
    return out


def benjamini_hochberg(pvalues) -> np.ndarray:
    """Adjusted p values that control the false discovery rate."""
    p = np.asarray(pvalues, float)
    order = np.argsort(p)[::-1]
    out = np.empty(len(p))
    out[order] = np.minimum(1, np.minimum.accumulate(p[order] * len(p) / np.arange(len(p), 0, -1)))
    return out


def wild_cluster_p(y, X, g, null: float = 0.0, reps: int = 9999, seed: int = 1) -> float:
    """Restricted wild cluster bootstrap p value for the first coefficient, clustered by g, with Webb's six-point weights."""
    y, X = np.asarray(y, float), np.asarray(X, float)
    X = X[:, None] if X.ndim == 1 else X
    g = pd.factorize(pd.Series(g))[0]
    a = np.linalg.pinv(X.T @ X) @ X.T                           # coefficients = a @ y
    base, rest = null * X[:, 0], X[:, 1:]
    fitted = base + (rest @ np.linalg.lstsq(rest, y - base, rcond=None)[0] if rest.shape[1] else 0)
    by_cluster = lambda M: np.stack([np.bincount(g, m) for m in M])    # rows of M summed within clusters
    fit_part, res_part = by_cluster(a * fitted), by_cluster(a * (y - fitted))
    x_part = by_cluster(a[0] * X.T)

    def t_values(W):                                            # one column of cluster weights per bootstrap sample
        beta = fit_part.sum(axis=1)[:, None] + res_part @ W
        sums = fit_part[0][:, None] + res_part[0][:, None] * W - x_part.T @ beta
        return (beta[0] - null) / np.sqrt((sums ** 2).sum(axis=0))

    observed = abs(t_values(np.ones((g.max() + 1, 1)))[0])
    webb = np.array([-(1.5 ** .5), -1, -(0.5 ** .5), 0.5 ** .5, 1, 1.5 ** .5])
    W = np.random.default_rng(seed).choice(webb, size=(g.max() + 1, reps))
    return (int((np.abs(t_values(W)) >= observed).sum()) + 1) / (reps + 1)


def holm(pvalues: list[float]) -> list[float]:
    order, m, running, out = np.argsort(pvalues), len(pvalues), 0.0, [0.0] * len(pvalues)
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * pvalues[i])
        out[i] = min(1.0, running)
    return out
