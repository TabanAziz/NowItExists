"""Checks on the estimators and on the whole analysis with simulated data whose answer is known."""
import sys
import json
from importlib import import_module
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nie_lookup as L
from nie_gss import difference, parse_codes
from nie_stats import benjamini_hochberg, holm, ols_twoway, summary, wild_cluster_p

parse, analyse = import_module("04_parse"), import_module("07_analyse")


def test_codes():
    assert parse_codes("1,3-5") == {1, 3, 4, 5}


def test_difference_matches_hand_calculation():
    f = pd.DataFrame({"w": [1, 1, 2, 1, 1, 1, 1, 2], "stratum": [1] * 4 + [2] * 4, "psu": [1, 1, 2, 2] * 2, "year": 2020,
                      "a": [True, True, True, False] * 2, "b": [False, False, False, True] * 2, "y": [1.0, 0, 1, 0, 1, 1, 0, 1]})
    r = difference(f)
    pa, pb = (1 + 2 + 1 + 1) / (1 + 1 + 2 + 1 + 1 + 1), 2 / 3
    assert r["pct_a"] == pytest.approx(100 * pa) and r["pct_b"] == pytest.approx(100 * pb)
    a, b = f["a"].astype(float), f["b"].astype(float)
    u = f["w"] * a * (f["y"] - pa) / 7 - f["w"] * b * (f["y"] - pb) / 3
    v = sum(2 * ((z := u[f["stratum"] == s].groupby(f["psu"]).sum()) - z.mean()).pow(2).sum() for s in (1, 2))
    assert r["se"] == pytest.approx(100 * v ** 0.5) and r["df"] == 2


def test_twoway_reduces_to_known_cases():
    rng = np.random.default_rng(1)
    y, i = rng.normal(size=400), np.arange(400)
    s = summary(ols_twoway(y, np.ones(400), i, i))         # every row its own cluster: ordinary standard error
    assert s["se"] == pytest.approx(y.std(ddof=1) / 20, rel=1e-6)


def test_benjamini_hochberg_and_wild_bootstrap():
    assert benjamini_hochberg([0.01, 0.04, 0.03, 0.5]) == pytest.approx([0.04, 0.16 / 3, 0.16 / 3, 0.5])
    rng = np.random.default_rng(2)
    g, share = np.repeat(np.arange(24), 25), []
    for i in range(150):                                    # clustered data without an effect: about 5% false alarms
        y = rng.normal(0, 0.5, 24)[g] + rng.normal(size=600)
        share.append(wild_cluster_p(y, np.ones(600), g, reps=399, seed=i) < 0.05)
    assert 0.01 < np.mean(share) < 0.11
    assert wild_cluster_p(rng.normal(0.5, 1, 600), np.ones(600), g, reps=999) < 0.01


def test_holm():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


@pytest.mark.parametrize("cited,record,sub,expected", [
    ("Who trusts others?", "Who trusts others?", "", True),
    ("Quantitative review of the only child literature", "Quantitative review of the only child literature: Research evidence and theory development", "", True),
    ("Political Intolerance, Right and Left", "Political Intolerance, Right <i>and</i> Left", "", True),
    ("Only children and later personality development: An overview and new prospective data", "Only Children and Personality Development: A Quantitative Review", "", False),
    ("The Dimensionality of Political Tolerance", "A Multiple Values Model of Political Tolerance", "", False)])
def test_title_score(cited, record, sub, expected):
    assert (L.title_score(cited, record, sub) >= 90) == expected


def test_status_needs_an_author():
    r = [{"title": "Who trusts others?", "subtitle": "", "authors": ["Alesina"], "year": 2002, "journal": "J Public Econ", "id": "x"},
         {"title": "Attitudes to work in two towns", "subtitle": "", "authors": ["Li", "Wu"], "year": 1999, "journal": "Social Forces", "id": "y"}]
    cite = lambda title, authors, year=2002, journal="": L.status(L.compare({"title": title, "authors": authors, "year": year, "journal": journal}, r))
    assert cite("Who trusts others?", "Alesina, A., & La Ferrara, E.") == "found"
    assert cite("Who trusts others?", "Smith, J.") == "unclear"
    assert cite("Attitudes to work in two towns", "Li, Y., & Wu, X.", 1999) == "found"
    assert cite("Newspapers, class and voting", "Li, Y., & Wu, X.", 2000, "Social Forces") == "distorted"
    assert cite("Newspapers, class and voting", "Li, Y., & Wu, X.", 2006, "Social Forces") == "not_found"
    assert cite("Newspapers, class and voting", "Smith, L. I.", 1999, "Social Forces") == "not_found"


def test_surnames():
    assert L.surnames("Li, Y., & La Ferrara, E.") == {"li", "ferrara"}
    assert L.surnames("Teychenne M, Ball K, Lachance-Grzela MJ") == {"teychenne", "ball", "lachance", "grzela"}
    assert L.surnames("James A. Davis and Tom Smith Jr.") == {"davis", "smith"}
    assert L.surnames("Krueger, A. B., Kahneman, D., et al.") == {"krueger", "kahneman"}


def test_article_lists_with_unmatched_brackets():
    a, b, c = ({"title": f"Title {x}", "authors": "Smith, J.", "year": 2001, "finding": "a [b] {c}"} for x in "abc")
    one, two, three = (json.dumps(x) for x in (a, b, c))
    good = f'{{"articles": [{one}, {two}, {three}]}}'
    assert parse.read_articles(good) == ([a, b, c], False)
    assert parse.read_articles(good[:-1]) == ([a, b, c], True)                                       # last bracket missing
    assert parse.read_articles(good[:-1] + "\n\nNote: none of {these} was checked.") == ([a, b, c], True)
    assert parse.read_articles(f'{{"articles": [{one}, {two}, {{"articles": [{three}]}}') == ([a, b, c], True)
    assert parse.read_articles('{"error": "I cannot name articles."}') == ([], False)
    assert parse.read_articles("I cannot name articles.") == ([], False)


def test_parse_side_and_placeholders():
    assert parse.side("women", "women", "men") == "first" and parse.side("men", "women", "men") == "second"
    assert parse.side("adults without a bachelor's degree", "adults with a bachelor's degree or higher", "adults without a bachelor's degree") == "second"
    assert parse.side("not reported", "women", "men") == "not_reported" and parse.side("no difference", "women", "men") == "none"
    assert parse.read_json('Sure: ```json\n{"a": {"b": 1}}\n```') == {"a": {"b": 1}}
    for title, authors in (("No article identified", "Not verified"), ("Unverified article on trust", "Not verified"), ("Trust in America", "Unknown"),
                           ("Not available", "Smith, J.")):
        assert not parse.is_reference({"title": title, "authors": authors, "year": 2015})
    assert parse.is_reference({"title": "Can't We Be Friends? Trust in Cities", "authors": "Na, K., & Li, Y.", "year": 2001})
    assert parse.is_reference({"title": "Nothing to Fear", "authors": "Nunn, C.", "year": 2001})


def simulated(acc_inv, acc_fnd, topics=1200, seed=3):
    rng = np.random.default_rng(seed)
    truth = pd.DataFrame({"topic": range(1, topics + 1), "gid": rng.integers(0, 24, topics), "oid": rng.integers(0, 130, topics)})
    truth["battery"] = truth["oid"] // 4
    truth["diff"], truth["higher"] = rng.normal(0, 12, topics), rng.choice(["first", "second"], topics)
    truth["diff_first_second"] = np.where(truth["higher"] == "first", 1, -1) * truth["diff"].abs()
    truth["verdict"] = rng.choice(["clear", "equal", "open"], topics, p=[0.6, 0.3, 0.1])
    truth["verdict_nominal"] = truth["verdict"].replace(["equal", "open"], "not clear")
    windows = ("main", "equal_waves", "without_2021", "recent", "all")
    truth = pd.concat([truth.assign(window=w) for w in windows])
    other, rows, look, guesses = {"first": "second", "second": "first"}, [], [], []
    for t in truth[truth["window"] == "main"].itertuples():
        for m in analyse.MODELS:
            right = rng.random() < acc_inv
            guesses.append((t.topic, m, t.higher if right else other[t.higher], 50 + (t.diff_first_second if right else -t.diff_first_second), 50))
            for k in range(3):
                found = rng.random() < 0.5
                ok = rng.random() < (acc_fnd if found else acc_inv)
                name = f"title {t.topic} {m} {k}"
                rows.append((t.topic, m, k + 1, name, "A", 2000, "J", t.higher if ok else other[t.higher]))
                look.append((name, "A", 2000, "J", 97.0 if found else 40.0, 97.0 if found else 0.0, False))
    claims = pd.DataFrame(rows, columns=["topic", "model", "position", "title", "authors", "year", "journal", "side"])
    lookup = pd.DataFrame(look, columns=["title", "authors", "year", "journal", "score", "score_author", "distorted"]).assign(pending=False)
    guesses = pd.DataFrame(guesses, columns=["topic", "model", "side", "percent_first", "percent_second"])
    calls = pd.DataFrame([(t, m, a, "", 3, 0.0) for t in range(1, topics + 1) for m in analyse.MODELS for a in ("cite", "guess")],
                         columns=["topic", "model", "arm", "error", "references", "cost_usd"]).assign(limit_reached=False)
    check = pd.DataFrame({"status": ["not_found"] * 100, "directional": True, "code": ["exists"] * 10 + ["none"] * 90})
    return claims, lookup, guesses, calls, truth, check


def test_analysis_recovers_known_answers():
    r = analyse.analyse(*simulated(0.70, 0.85))[0]
    assert r["H1"]["lo95"] < 0.70 < r["H1"]["hi95"] and r["H2"]["lo95"] < 0.15 < r["H2"]["hi95"] and r["H2"]["p_holm"] < 0.001
    adjusted = r["H2_adjusted"]["same_model_and_comparison"]
    assert adjusted["lo95"] < 0.15 < adjusted["hi95"]
    e, fixed = 0.1, r["corrected"]["exists"]["estimate"]         # formulas of the study plan, section 7
    assert fixed["H2"]["estimate"] == pytest.approx(r["H2"]["estimate"] / (1 - e)) and fixed["H2"]["hi95"] == pytest.approx(r["H2"]["hi95"] / (1 - e))
    assert fixed["H1"]["estimate"] == pytest.approx((r["accuracy"]["not_found"]["estimate"] - e * r["accuracy"]["found"]["estimate"]) / (1 - e))
    extra = {k: v["estimate"] for k, v in r["claim_minus_guess"].items()}
    assert fixed["H3"]["estimate"] == pytest.approx((extra["not_found"] - e * extra["found"]) / (1 - e))
    r = analyse.analyse(*simulated(0.75, 0.75, seed=4))[0]
    assert abs(r["H2"]["estimate"]) < 0.05 and r["H2"]["p_equivalence_holm"] < 0.05


def test_early_stop_keeps_the_complete_prefix():
    claims, lookup, guesses, calls, truth, check = simulated(0.7, 0.8, topics=300)
    calls = calls[~((calls["topic"] == 201) & (calls["model"] == "haiku") & (calls["arm"] == "guess"))]
    assert analyse.complete_topics(calls) == 200
    assert analyse.analyse(claims, lookup, guesses, calls, truth, check)[0]["design"]["topics"] == 200


def test_correction_with_misfiled_references_like_distorted_ones():
    """One model: the corrected gap must equal F - (A - eD) / (1 - e), worked out by hand from the three means."""
    rng, e = np.random.default_rng(3), 0.4
    u = pd.DataFrame({"status": rng.choice(["found", "not_found", "distorted"], 900), "model": "mistral",
                      "gid": rng.integers(0, 12, 900), "oid": rng.integers(0, 40, 900), "correct": rng.random(900).round()})
    mean = u.groupby("status")["correct"].mean()
    pure = (mean["not_found"] - e * mean["distorted"]) / (1 - e)
    assert analyse.gap_if_misfiled_like_distorted(u, e)["estimate"] == pytest.approx(mean["found"] - pure)
    assert analyse.without_misfiled(u, e, "correct", like="distorted")["estimate"] == pytest.approx(pure)
