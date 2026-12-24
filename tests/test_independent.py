"""The analysis and the independent calculation must agree, also on data with gaps."""
import numpy as np
import pytest

import independent_check
from test_pipeline import analyse, simulated


@pytest.mark.parametrize("seed", [1, 2])
def test_both_programs_agree(tmp_path, seed):
    claims, lookup, guesses, calls, truth, check = simulated(0.68, 0.75, topics=500)
    r = np.random.default_rng(seed)
    lookup["distorted"] = r.random(len(lookup)) < 0.1
    lookup.loc[r.random(len(lookup)) < 0.05, "score"] = 85.0
    lookup["pending"] = r.random(len(lookup)) < 0.03
    claims.loc[r.random(len(claims)) < 0.3, "side"] = "not_reported"
    claims.loc[r.random(len(claims)) < 0.05, "side"] = "none"
    claims = claims[(claims["model"] != "haiku") | (r.random(len(claims)) < 0.05)]
    guesses.loc[r.random(len(guesses)) < 0.08, "side"] = "none"
    # The other survey windows must not matter
    other = truth["window"] != "main"
    truth.loc[other, "higher"] = r.choice(["first", "second"], other.sum())
    truth.loc[other, "verdict"] = r.choice(["clear", "open"], other.sum())

    R, table, _ = analyse.analyse(claims, lookup, guesses, calls, truth, check)
    for folder in ("data/public", "results"):
        (tmp_path / folder).mkdir(parents=True)
    table[["topic", "model", "position", "side", "status"]].to_csv(tmp_path / "data/public/claims.csv", index=False)
    guesses.to_csv(tmp_path / "data/public/guesses.csv", index=False)
    truth.to_csv(tmp_path / "results/truth.csv", index=False)
    I = independent_check.main(tmp_path)
    for h in ("H1", "H2", "H3"):
        for mine, theirs, scale in (("estimate", "estimate", 100), ("se", "se", 100), ("p", "p", 1), ("p_holm", "p_holm", 1), ("n", "units", 1)):
            assert R[h][mine] * scale == pytest.approx(I[h][theirs], rel=1e-8)
        assert R["wild_cluster_p"][h] == pytest.approx(I[h]["p_bootstrap"], abs=0.025)
    for h in ("H2", "H3"):
        assert R[h]["p_equivalence_holm"] == pytest.approx(I[h]["p_equivalence_holm"], rel=1e-8)
    assert 100 * R["accuracy"]["guess"]["estimate"] == pytest.approx(I["accuracy_guess"])
    assert R["claim_minus_guess"]["not_found"]["dropped_without_directional_guess"] == I["dropped_from_H3"] > 0
