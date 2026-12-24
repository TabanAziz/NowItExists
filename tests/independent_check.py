"""Second, independent calculation of the confirmatory results (study plan, sections 5 to 7).

Written from the plan alone, without reference to src/07_analyse.py.

Usage: python tests/independent_check.py [folder]

Reads data/public/claims.csv, data/public/guesses.csv and results/truth.csv, prints
the results for H1 to H3 and writes them to results/independent.json.
Accuracies, gaps, standard errors and intervals are in percentage points.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

DRAWS, SEED = 9_999, 20261224
WEBB = np.sqrt([0.5, 1.0, 1.5])
WEBB = np.concatenate([-WEBB, WEBB])  # six values, each with probability 1/6


def read_scored(path, clear):
    """Rows that name a group in a clear comparison; correct is 100 or 0."""
    rows = pd.read_csv(path)
    rows = rows[rows.side.isin(["first", "second"])].merge(clear, on="topic", validate="m:1")
    return rows.assign(correct=100.0 * (rows.side == rows.higher))


def cluster_sums(values, ids):
    """Column sums of values within each cluster (clusters x columns)."""
    membership = (np.unique(ids)[:, None] == np.asarray(ids)).astype(float)
    return membership @ values


def factor(m, n, k):
    """Finite-sample factor for m clusters, n units and k coefficients."""
    return m / (m - 1) * (n - 1) / (n - k)


def sandwich(X, residuals, ids, bread):
    """(X'X)^-1 [sum over clusters of s s'] (X'X)^-1, where s = X_c' u_c."""
    s = cluster_sums(X * residuals[:, None], ids)
    return factor(len(s), *X.shape) * bread @ (s.T @ s) @ bread


def bootstrap_p(X, y, ids, null, bread, t):
    """Restricted wild cluster bootstrap for the last coefficient.

    Each draw is y* = restricted fit + w_c u_c with one Webb weight w_c per cluster. It is
    refitted from the cluster totals X_c'u_c and X_c'X_c, which gives the same t as
    refitting all units.
    """
    others, tested = X[:, :-1], X[:, -1]
    u = y - null * tested
    u = u - others @ (np.linalg.pinv(others) @ u)
    s = cluster_sums(X * u[:, None], ids)
    cross = np.stack([X[ids == c].T @ X[ids == c] for c in np.unique(ids)])
    w = np.random.default_rng(SEED).choice(WEBB, (DRAWS, len(s)))
    shift = w @ s @ bread  # refitted minus restricted coefficients, one row per draw
    scores = w[:, :, None] * s - np.einsum("ckl,bl->bck", cross, shift)
    variance = factor(len(s), *X.shape) * ((scores @ bread[-1]) ** 2).sum(axis=1)
    # p is the share of draws at least as extreme in absolute value, so 0 means p < 1/9,999.
    return np.mean(np.abs(shift[:, -1] / np.sqrt(variance)) >= abs(t))


def test(units, X, y, null=0.0, margin=None):
    """Least squares; the test concerns the last column of X."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    gid, oid = units.gid.to_numpy(), units.oid.to_numpy()
    bread = np.linalg.inv(X.T @ X)
    beta = bread @ X.T @ y
    # Cameron, Gelbach and Miller (2011): group + outcome - intersection, each part with
    # the finite-sample factor of its own number of clusters.
    by_group, by_outcome, by_both = (
        sandwich(X, y - X @ beta, ids, bread)[-1, -1]
        for ids in (gid, oid, units.groupby(["gid", "oid"]).ngroup()))
    variance = by_group + by_outcome - by_both
    # The difference can be zero or negative in small samples. The larger one-way variance
    # is used then; setting it to zero would make every result significant.
    positive = bool(variance > 0)
    se = np.sqrt(variance if positive else max(by_group, by_outcome))
    groups, outcomes = units.gid.nunique(), units.oid.nunique()
    t = stats.t(min(groups, outcomes) - 1)
    b = beta[-1]
    result = {
        "units": len(y), "group_contrasts": groups, "outcomes": outcomes,
        "estimate": b, "null": null, "se": se, "two_way_variance_positive": positive,
        "df": min(groups, outcomes) - 1,
        "ci95": [b - t.ppf(0.975) * se, b + t.ppf(0.975) * se],
        "ci90": [b - t.ppf(0.95) * se, b + t.ppf(0.95) * se],
        "p": 2 * t.sf(abs(b - null) / se),
        "p_bootstrap": bootstrap_p(X, y, gid, null, bread, (b - null) / np.sqrt(by_group))}
    if margin is not None:
        result["margin"] = margin
        result["p_equivalence"] = max(t.sf((b + margin) / se), t.cdf((b - margin) / se))
    return result


def add_holm(results, key):
    """Holm-corrected p values for the family of all results that hold the key."""
    family = sorted((r for r in results if key in r), key=lambda r: r[key])
    corrected = 0.0
    for i, r in enumerate(family):
        corrected = max(corrected, min(1.0, (len(family) - i) * r[key]))
        r[key + "_holm"] = corrected


def main(folder):
    truth = pd.read_csv(folder / "results/truth.csv")
    clear = truth.loc[(truth.window == "main") & (truth.verdict == "clear"),
                      ["topic", "gid", "oid", "higher"]]
    claims = read_scored(folder / "data/public/claims.csv", clear)
    guesses = read_scored(folder / "data/public/guesses.csv", clear)

    # One unit per comparison, model and status. All other statuses stay out.
    units = (claims[claims.status.isin(["found", "not_found"])]
             .groupby(["topic", "gid", "oid", "model", "status"], as_index=False).correct.mean())
    found = units.status == "found"
    invented = units[~found].merge(
        guesses[["topic", "model", "correct"]].rename(columns={"correct": "guess"}),
        on=["topic", "model"], how="left", validate="1:1")
    paired = invented.dropna(subset="guess")

    results = {
        "H1": test(invented, np.ones((len(invented), 1)), invented.correct, null=50.0),
        "H2": test(units, np.column_stack([pd.get_dummies(units.model), found]),
                   units.correct, margin=10.0),
        "H3": test(paired, np.ones((len(paired), 1)), paired.correct - paired.guess, margin=5.0)}
    add_holm(results.values(), "p")
    add_holm(results.values(), "p_equivalence")
    results["accuracy_found"] = units.correct[found].mean()
    results["units_found"] = int(found.sum())
    results["accuracy_guess"] = guesses.correct.mean()
    results["guesses"] = len(guesses)
    # Units whose guess says "no difference", cannot be read or is missing.
    results["dropped_from_H3"] = len(invented) - len(paired)

    text = json.dumps(results, indent=2, default=float)
    print(text)
    (folder / "results/independent.json").write_text(text + "\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1])
