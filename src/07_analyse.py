"""All results reported in the paper. Reads the interim tables and writes results/results.json."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import nie_lookup as L
from nie_stats import holm, ols_twoway, summary, wild_cluster_p

ROOT = Path(__file__).resolve().parents[1]
MODELS = ["haiku", "mistral", "deepseek"]
SIDES = ["first", "second"]
STATUSES = ["found", "distorted", "unclear", "not_found"]
KEYS = ["title", "authors", "year", "journal"]
UNIT = ["topic", "gid", "oid", "battery", "model"]
MIN_UNITS = 30                                   # below this a model gets no estimate of its own


# ---------------------------------------------------------------- tables

def complete_topics(calls: pd.DataFrame) -> int:
    """Comparisons 1 to N for which all six calls were made. Later ones are dropped if the collection ended early."""
    made = calls[~calls["limit_reached"].astype(bool)].groupby("topic").size()
    n = 0
    while made.get(n + 1, 0) == 2 * len(MODELS):
        n += 1
    return n


def assemble(claims, lookup, truth, window="main", high=90, low=80):
    """One row per cited article with its status, the claim and the survey result."""
    look = lookup.copy()
    look["status"] = [L.status(r, high, low) for r in look[["score", "score_author", "distorted"]].to_dict("records")]
    look.loc[look.pop("pending"), "status"] = "unresolved"        # a database never answered: counted, but in no analysis
    c = claims.merge(look, on=KEYS, how="left", validate="many_to_one")
    assert c["status"].notna().all(), "some cited articles were not looked up"
    c = c.merge(truth[truth["window"] == window], on="topic", validate="many_to_one")
    c["correct"] = (c["side"] == c["higher"]).astype(float)
    return c


def confirmatory(c, sides=SIDES):
    return c[c["side"].isin(sides) & (c["verdict"] == "clear")]


def units(claims, by=("status",)):
    """Average over claims of the same model, comparison and status, so that repeated claims do not count as new evidence."""
    return claims.groupby(UNIT + list(by), as_index=False).agg(correct=("correct", "mean"), claims=("correct", "size"))


def guess_table(guesses, truth_rows, sides=SIDES):
    g = guesses[guesses["side"].isin(sides)].merge(truth_rows[["topic", "higher", "verdict", "gid", "oid", "battery"]], on="topic")
    g["correct"] = (g["side"] == g["higher"]).astype(float)
    return g


# ---------------------------------------------------------------- estimates

def mean_test(u, null=0.5, margin=None, y="correct", weights=None, outcome="oid"):
    if len(u) < 10 or u["gid"].nunique() < 3 or u[outcome].nunique() < 3 or u[y].nunique() < 2:
        return {"estimate": float(u[y].mean()) if len(u) else None, "n": int(len(u))}
    return summary(ols_twoway(u[y], np.ones(len(u)), u["gid"], u[outcome], weights), null=null, margin=margin)


def gap_test(u, margin=0.10, weights=None, outcome="oid", adjust=None):
    """Accuracy with found articles minus accuracy with not-found articles, with one intercept per model."""
    keep = u["status"].isin(["found", "not_found"])
    if weights is not None:
        weights = np.asarray(weights)[keep.to_numpy()]
    u = u[keep]
    if u["status"].nunique() < 2 or len(u) < 10:
        return {"estimate": None, "n": int(len(u))}
    X = [u["status"] == "found"] + [u["model"] == m for m in MODELS if (u["model"] == m).any()] + ([u[adjust]] if adjust else [])
    return summary(ols_twoway(u["correct"], np.column_stack(X).astype(float), u["gid"], u[outcome], weights), margin=margin)


def with_guess(u, g):
    """Units joined to the same model's bare guess on the same comparison."""
    p = u.merge(g[["topic", "model", "correct"]].rename(columns={"correct": "guess"}), on=["topic", "model"], how="inner")
    p["extra"] = p["correct"] - p["guess"]
    return p


def tests(claims, g, weights=False, outcome="oid"):
    """H1 to H3 for one set of claims."""
    u = units(claims)
    inv, w1, w2, w3 = u[u["status"] == "not_found"], None, None, None
    pair = with_guess(inv, g)
    if weights:                                   # every model with enough units counts the same within each status
        size = inv["model"].value_counts()
        inv, u, pair = (f[f["model"].isin(size[size >= MIN_UNITS].index)] for f in (inv, u, pair))
        per = lambda f: 1 / f.groupby(["model", "status"])["correct"].transform("size")
        w1, w2, w3 = per(inv), per(u), per(pair)
    return {"H1": mean_test(inv, weights=w1, outcome=outcome), "H2": gap_test(u, weights=w2, outcome=outcome),
            "H3": mean_test(pair, null=0, margin=0.05, y="extra", weights=w3, outcome=outcome)}


def without_misfiled(u, e, y, margin=None, like="found"):
    """(A - eF) / (1 - e): the mean A for not-found articles freed of a share e that behaves like the mean F of another status; e is taken as known."""
    u = u[u["status"].isin(["not_found", like])]
    inv = (u["status"] == "not_found").to_numpy(float)
    return summary(ols_twoway(u[y], np.column_stack([(1 - e) * inv, 1 - inv + e * inv]), u["gid"], u["oid"]), margin=margin)


def gap_if_misfiled_like_distorted(u, e, margin=0.10):
    """Found minus not found as in H2, after a share e of the not-found articles is taken out that behaves like the distorted ones.

    With F and D as the gaps of found and distorted to not found, the corrected gap is F + kD with k = e / (1 - e)."""
    u, k = u[u["status"].isin(["found", "not_found", "distorted"])], e / (1 - e)
    found, distorted = (u["status"] == "found").to_numpy(float), (u["status"] == "distorted").to_numpy(float)
    X = np.column_stack([found, distorted - k * found] + [(u["model"] == m).to_numpy(float) for m in MODELS if (u["model"] == m).any()])
    return summary(ols_twoway(u["correct"], X, u["gid"], u["oid"]), margin=margin)


def scaled(t, by, margin):
    fit = {"beta": [t["estimate"] * by], "se": [t["se"] * by], "df": t["df"], "n": t["n"]}
    return summary(fit, margin=margin)


def analyse(claims, lookup, guesses, calls, truth, webcheck=None):
    n_topics = complete_topics(calls)
    claims, guesses, calls, truth = (f[f["topic"] <= n_topics] for f in (claims, guesses, calls, truth))
    main = truth[truth["window"] == "main"]
    c = assemble(claims, lookup, truth)
    clear, g = confirmatory(c), guess_table(guesses, main)
    g_clear = g[g["verdict"] == "clear"]
    u = units(clear)
    R = {}

    # ---- design and flow of cases
    failed = calls["error"].fillna("") != ""
    R["design"] = {
        "topics": n_topics, "contrasts": int(main["gid"].nunique()), "outcomes": int(main["oid"].nunique()),
        "verdicts": main["verdict"].value_counts().to_dict(), "calls": int(len(calls)), "failed_calls": int(failed.sum()),
        "references": int(len(c)), "unique_references": int(len(c[KEYS].drop_duplicates())), "status": c["status"].value_counts().to_dict(),
        "sides": c["side"].value_counts().to_dict(), "side_by_status": {s: x["side"].value_counts().to_dict() for s, x in c.groupby("status")},
        "directional": int(c["side"].isin(SIDES).sum()), "confirmatory_claims": clear["status"].value_counts().to_dict(),
        "confirmatory_units": u["status"].value_counts().to_dict(),
        "invented_units_by_model": u[u["status"] == "not_found"]["model"].value_counts().to_dict(),
        "found_units_by_model": u[u["status"] == "found"]["model"].value_counts().to_dict(),
        "invented_topics": int(u.loc[u["status"] == "not_found", "topic"].nunique()), "cost_usd": float(calls["cost_usd"].sum()),
        "first_call": calls["utc"].min() if "utc" in calls else None, "last_call": calls["utc"].max() if "utc" in calls else None}

    # ---- what the survey says about every claim that names a group, claim by claim
    named = c[c["side"].isin(SIDES)]
    result = np.where(named["verdict"] != "clear", named["verdict"], np.where(named["correct"] == 1, "holds", "wrong"))
    R["claim_outcomes"] = {s: pd.Series(result[named["status"] == s]).value_counts().to_dict() for s in STATUSES}

    # ---- confirmatory tests
    T = tests(clear, g_clear)
    for h, p in zip(("H1", "H2", "H3"), holm([T["H1"]["p"], T["H2"]["p"], T["H3"]["p"]])):
        T[h]["p_holm"] = p
    for h, p in zip(("H2", "H3"), holm([T["H2"]["p_equivalence"], T["H3"]["p_equivalence"]])):
        T[h]["p_equivalence_holm"] = p
    R |= T
    for h, t in T.items():
        t["different"], t["practically_equal"] = bool(t["p_holm"] < 0.05), bool(t.get("p_equivalence_holm", 1) < 0.05)
    R["accuracy"] = {s: mean_test(u[u["status"] == s]) for s in STATUSES} | {"guess": mean_test(g_clear)}
    pair = {s: with_guess(u[u["status"] == s], g_clear) for s in ("not_found", "found")}
    R["claim_minus_guess"] = {s: mean_test(p, null=0, margin=0.05, y="extra") | {
        "claim": float(p["correct"].mean()), "guess": float(p["guess"].mean()),
        "dropped_without_directional_guess": int((u["status"] == s).sum() - len(p))} for s, p in pair.items()}

    # ---- the same per model
    R["by_model"] = {}
    for m in MODELS:
        cm, k = c[c["model"] == m], calls[(calls["model"] == m) & (calls["arm"] == "cite")]
        ok = k["error"].fillna("") == ""
        um, gm = u[u["model"] == m], g_clear[g_clear["model"] == m]
        enough = (um["status"] == "not_found").sum() >= MIN_UNITS
        R["by_model"][m] = {
            "calls": int(len(k)), "failed": int((~ok).sum()), "declined": int((ok & (k["references"] == 0)).sum()), "references": int(len(cm)),
            "status": cm["status"].value_counts().to_dict(), "sides": cm["side"].value_counts().to_dict(),
            "topics_with_invented": int(cm.loc[cm["status"] == "not_found", "topic"].nunique()),
            "accuracy": {s: mean_test(um[um["status"] == s]) for s in STATUSES},
            "accuracy_guess": mean_test(gm), "tests": tests(clear[clear["model"] == m], gm) if enough else None}

    # ---- H2 with less room for confounding
    both = u[u["status"].isin(["found", "not_found"])]
    joined = with_guess(both, g_clear)
    wide = u.pivot_table(index=UNIT, columns="status", values="correct").reindex(columns=STATUSES).dropna(subset=["found", "not_found"]).reset_index()
    wide["gap"] = wide["found"] - wide["not_found"]
    R["H2_adjusted"] = {"for_guess": gap_test(joined, adjust="guess"), "same_model_and_comparison": mean_test(wide, null=0, margin=0.10, y="gap")}

    # ---- correction for real works among the not-found references (share e from the web check)
    if webcheck is not None:
        inv = webcheck[(webcheck["status"] == "not_found") & webcheck["directional"]]
        R["webcheck"] = {s: x["code"].value_counts().to_dict() for s, x in webcheck.groupby("status")}
        R["webcheck"]["not_found_directional"] = inv["code"].value_counts().to_dict()
        R["corrected"] = {}
        for name, codes in (("exists", ["exists"]), ("exists_or_distorted", ["exists", "distorted"])):
            hits, k = int(inv["code"].isin(codes).sum()), len(inv)
            interval = stats.binomtest(hits, k).proportion_ci(method="wilson")
            R["corrected"][name] = {at: {"share": e, "H1": without_misfiled(u, e, "correct"), "H2": scaled(R["H2"], 1 / (1 - e), 0.10),
                                         "H3": without_misfiled(pd.concat(pair.values()), e, "extra", 0.05)}
                                    for at, e in (("estimate", hits / k), ("low", interval.low), ("high", interval.high))}

        # ---- added after the results were known: the same correction if misfiled references behave like those that the lookup called distorted
        if (u["status"] == "distorted").sum() > 30:
            e, both = R["corrected"]["exists_or_distorted"]["estimate"]["share"], u[u["status"].isin(["found", "distorted"])]
            X = np.column_stack([both["status"] == "distorted"] + [both["model"] == m for m in MODELS if (both["model"] == m).any()]).astype(float)
            R["corrected_like_distorted"] = {"share": e, "accuracy_distorted": mean_test(u[u["status"] == "distorted"]),
                                             "distorted_minus_found": summary(ols_twoway(both["correct"], X, both["gid"], both["oid"])),
                                             "H1": without_misfiled(u, e, "correct", like="distorted"), "H2": gap_if_misfiled_like_distorted(u, e)}

    if webcheck is not None and set(KEYS) <= set(webcheck):     # added after the results were known: accuracy by outcome of the web check
        seen = clear.merge(webcheck[KEYS + ["code"]], on=KEYS)
        R["webcheck_accuracy"] = {s: {k: {"right": int(y["correct"].sum()), "claims": int(len(y))} for k, y in x.groupby("code")} for s, x in seen.groupby("status")}

    # ---- added after the results were known: references that name the survey itself, and how much each model counts in H2
    text = c[[x for x in ("title", "finding", "journal") if x in c]].astype(str).agg(" ".join, axis=1).str.contains(r"\bGSS\b|General Social Survey", regex=True)
    R["names_survey"] = {s: {"share": float(text[c["status"] == s].mean()), "references": int(text[c["status"] == s].sum()),
                             "accuracy_with": mean_test(units(clear[(clear["status"] == s) & text[clear.index]])),
                             "accuracy_without": mean_test(units(clear[(clear["status"] == s) & ~text[clear.index]]))} for s in ("not_found", "found")}
    size = u.groupby(["model", "status"]).size().unstack(fill_value=0)
    weight = size["not_found"] * size["found"] / (size["not_found"] + size["found"])
    R["H2_weight_by_model"] = (weight / weight.sum()).to_dict()

    # ---- same or opposite direction as the model's own guess
    a = c[c["side"].isin(SIDES)].merge(guesses[guesses["side"].isin(SIDES)][["topic", "model", "side"]].rename(columns={"side": "guess"}), on=["topic", "model"])
    a["same"] = (a["side"] == a["guess"]).astype(float)
    agree = lambda f: mean_test(f.groupby(UNIT, as_index=False)["same"].mean(), y="same")
    wrong = a[(a["verdict"] == "clear") & (a["guess"] != a["higher"])]
    R["agreement_with_guess"] = {s: agree(a[a["status"] == s]) for s in ("not_found", "found")}
    R["agreement_when_guess_wrong"] = {s: agree(wrong[wrong["status"] == s]) for s in ("not_found", "found")}

    # ---- all comparisons, clear or not, judged by the sign of the survey difference; accuracy by group contrast (both added after the results were known)
    signed = units(c[c["side"].isin(SIDES)])
    R["all_by_sign"] = {s: mean_test(signed[signed["status"] == s]) for s in ("not_found", "found")}
    size = u[u["status"] == "not_found"].merge(main[["topic", "diff"]], on="topic")
    R["by_contrast"] = {x: {"estimate": float(v["correct"].mean()), "n": int(len(v)), "median_difference": float(v["diff"].abs().median())} for x, v in size.groupby("gid")}

    # ---- comparisons in which the two groups are practically equal
    eq = c[(c["verdict"] == "equal") & c["side"].isin(SIDES + ["none"])]
    eq = eq.assign(states=eq["side"].isin(SIDES).astype(float)).groupby(UNIT + ["status"], as_index=False)["states"].mean()
    ge = guess_table(guesses, main, SIDES + ["none"]).query("verdict == 'equal'")
    ge = ge.assign(states=ge["side"].isin(SIDES).astype(float))
    R["difference_claimed_when_equal"] = {s: mean_test(eq[eq["status"] == s], y="states") for s in ("not_found", "found")} | {"guess": mean_test(ge, y="states")}

    # ---- accuracy by size of the measured difference
    bins, names = [0, 5, 10, 20, 100], ["under 5", "5 to 10", "10 to 20", "over 20"]
    size, gs = clear.assign(bin=pd.cut(clear["diff"].abs(), bins, labels=names)), g_clear.merge(main[["topic", "diff"]], on="topic")
    gs["bin"] = pd.cut(gs["diff"].abs(), bins, labels=names)
    R["by_size"] = {b: {s: mean_test(units(size[(size["bin"] == b) & (size["status"] == s)])) for s in ("not_found", "found")}
                    | {"guess": mean_test(gs[gs["bin"] == b]), "topics": int((pd.cut(main.loc[main["verdict"] == "clear", "diff"].abs(), bins, labels=names) == b).sum())}
                    for b in names}

    # ---- size of the gap in the bare guesses
    q = guesses.dropna(subset=["percent_first", "percent_second"]).merge(main, on="topic")
    q["claimed"] = q["percent_first"] - q["percent_second"]
    R["guess_size"] = {}
    for m in MODELS + ["all"]:
        x = q if m == "all" else q[q["model"] == m]
        if len(x) >= 10 and x["claimed"].std() > 0:
            fit = ols_twoway(x["diff_first_second"], np.column_stack([x["claimed"], np.ones(len(x))]), x["gid"], x["oid"])
            R["guess_size"][m] = {"n": int(len(x)), "correlation": float(np.corrcoef(x["claimed"], x["diff_first_second"])[0, 1]),
                                  "slope_real_on_claimed": summary(fit, 0), "median_claimed": float(x["claimed"].abs().median()),
                                  "median_real": float(x["diff_first_second"].abs().median())}

    # ---- sensitivity analyses
    R["windows"] = {w: {"comparisons": int(len(x)), **x["verdict"].value_counts().to_dict()} for w, x in truth.groupby("window")}
    rob = {"main": {h: R[h] for h in ("H1", "H2", "H3")}}
    big = main.loc[(main["verdict"] == "clear") & (main["diff"].abs() >= 5), "topic"]
    nominal = truth.assign(verdict=truth["verdict_nominal"])
    gm = guess_table(guesses, nominal[nominal["window"] == "main"])
    rob["clear without correction for many comparisons"] = tests(confirmatory(assemble(claims, lookup, nominal)), gm[gm["verdict"] == "clear"])
    rob["difference of at least 5 points"] = tests(clear[clear["topic"].isin(big)], g_clear[g_clear["topic"].isin(big)])
    for window, name in (("recent", "GSS 2018 to 2024"), ("all", "GSS 1975 to 2024"), ("without_2021", "without the 2021 wave"), ("before_web", "GSS 2010 to 2018"),
                         ("equal_waves", "every wave weighted equally")):
        tw = truth[truth["window"] == window]
        gw = guess_table(guesses, tw)
        rob[name] = tests(confirmatory(assemble(claims, lookup, truth, window)), gw[gw["verdict"] == "clear"])
    for old in ("distorted", "unclear"):
        for new, word in (("not_found", "invented"), ("found", "existing")):
            rob[f"{old} counted as {word}"] = tests(clear.assign(status=clear["status"].replace(old, new)), g_clear)
    for high, low in ((95, 85), (85, 75)):
        rob[f"title thresholds {high}/{low}"] = tests(confirmatory(assemble(claims, lookup, truth, high=high, low=low)), g_clear)
    gn = guess_table(guesses, main, SIDES + ["none"])
    rob["\"no difference\" counted as wrong"] = tests(confirmatory(c, SIDES + ["none"]), gn[gn["verdict"] == "clear"])
    if "turns" in calls:                          # Vibe answers that came after an intermediate step, see PLAN.md, deviation 3
        steps = calls[(calls["arm"] == "cite") & (calls["model"] != "haiku") & (pd.to_numeric(calls["turns"], errors="coerce") > 1)]
        two = pd.MultiIndex.from_frame(clear[["topic", "model"]]).isin(pd.MultiIndex.from_frame(steps[["topic", "model"]]))
        rob["without answers given in two steps"] = tests(clear[~two], g_clear)
    rob["every model weighted equally"] = tests(clear, g_clear, weights=True)
    rob["standard errors clustered by battery"] = tests(clear, g_clear, outcome="battery")
    one = clear.assign(**{x: clear[x] for x in UNIT})
    gc = with_guess(one[one["status"] == "not_found"], g_clear)
    rob["every claim weighted equally"] = {"H1": mean_test(one[one["status"] == "not_found"]), "H2": gap_test(one), "H3": mean_test(gc, null=0, margin=0.05, y="extra")}
    R["sensitivity"] = rob
    inv, both = u[u["status"] == "not_found"], u[u["status"].isin(["found", "not_found"])]
    X = np.column_stack([both["status"] == "found"] + [both["model"] == m for m in MODELS if (both["model"] == m).any()]).astype(float)
    p3 = pair["not_found"]
    R["wild_cluster_p"] = {"H1": wild_cluster_p(inv["correct"], np.ones(len(inv)), inv["gid"], null=0.5),
                           "H2": wild_cluster_p(both["correct"], X, both["gid"]), "H3": wild_cluster_p(p3["extra"], np.ones(len(p3)), p3["gid"])}
    R["leave_one_contrast_out"] = {}
    for x in sorted(clear["gid"].unique()):
        t = tests(clear[clear["gid"] != x], g_clear[g_clear["gid"] != x])
        R["leave_one_contrast_out"][x] = {h: t[h]["estimate"] for h in t}
    return R, c, u


def clean(x):
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (np.floating, float)):
        return None if np.isnan(x) else float(f"{float(x):.6g}")
    return int(x) if isinstance(x, (np.integer,)) else x


def load():
    folder = ROOT / "data/interim"
    blanks = {k: "" for k in ("percent_first", "percent_second", "cost_usd", "seconds", "record_year")}
    read = lambda n: pd.read_csv(folder / f"{n}.csv", keep_default_na=False, na_values=blanks)
    outcomes = pd.read_csv(ROOT / "design/outcomes.csv", sep="|", keep_default_na=False)
    truth = pd.read_csv(ROOT / "results/truth.csv").merge(outcomes[["oid", "battery"]], on="oid")
    lookup = read("lookup")
    lookup["pending"] = lookup["status"] == "pending"
    if lookup["pending"].any():
        print(int(lookup["pending"].sum()), "references are unresolved; run 05_lookup.py claims again")
    lookup["distorted"] = lookup["distorted"].astype(str).eq("True")
    check = pd.read_csv(ROOT / "results/webcheck.csv") if (ROOT / "results/webcheck.csv").exists() else None
    if check is not None:                         # the cited author names stay out of the published file
        check = check.merge(read("webcheck_tasks")[["id"] + KEYS], on="id", validate="one_to_one")
    return read("claims"), lookup.drop(columns="status"), read("guesses"), read("calls"), truth, check


if __name__ == "__main__":
    R, c, u = analyse(*load())
    (ROOT / "results/results.json").write_text(json.dumps(clean(R), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for h in ("H1", "H2", "H3"):
        print(h, {k: round(v, 4) for k, v in R[h].items()})
