"""Survey estimates from the General Social Survey (GSS).

Every quantity is a weighted percentage in two groups and their difference.
Standard errors come from Taylor linearisation with strata (VSTRAT) and
primary sampling units (VPSU), the approach recommended by NORC.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
DTA = ROOT / "data/raw/GSS_stata/gss7224_r3a.dta"
CACHE = ROOT / "data/raw/gss_subset.pkl"
EMPLOYED = {1, 2, 3}


def parse_codes(text: str) -> set[int]:
    """'1,3-5' -> {1, 3, 4, 5}"""
    out: set[int] = set()
    for part in str(text).split(","):
        lo, _, hi = part.strip().partition("-")
        out |= set(range(int(lo), int(hi or lo) + 1))
    return out


def read_design(name: str) -> pd.DataFrame:
    return pd.read_csv(ROOT / "design" / f"{name}.csv", sep="|", dtype=str, keep_default_na=False)


def load(refresh: bool = False) -> pd.DataFrame:
    if CACHE.exists() and not refresh:
        return pd.read_pickle(CACHE)
    import pyreadstat

    columns = {"year", "id", "wtssps", "wtssnrps", "vstrat", "vpsu", "wrkstat", "childs"}
    columns |= set(read_design("groups")["var"]) | set(read_design("outcomes")["var"])
    frame, _ = pyreadstat.read_dta(str(DTA), usecols=sorted(columns), encoding="LATIN1")
    frame = frame.apply(pd.to_numeric, errors="coerce")
    frame.to_pickle(CACHE)
    return frame


def member(series: pd.Series, codes: str) -> pd.Series:
    return series.isin(parse_codes(codes))


def pair_frame(data: pd.DataFrame, group: pd.Series, outcome: pd.Series,
               years: tuple[int, int] = (2010, 2024), weight: str = "wtssnrps", equal_waves: bool = False) -> pd.DataFrame:
    """Rows of the design with indicators for group A, group B and the answer counted as yes.

    The full design is kept (domain estimation): respondents outside both groups stay in with zero influence.
    """
    d = data[data["year"].between(*years) & data[weight].notna() & (data[weight] > 0)]
    a, b = member(d[group["var"]], group["a_codes"]), member(d[group["var"]], group["b_codes"])
    valid = member(d[outcome["var"]], outcome["valid_codes"])
    if "employed" in (outcome["base"], group["base"]):
        valid &= d["wrkstat"].isin(EMPLOYED)
    if outcome["base"] == "parents":
        valid &= d["childs"] >= 1
    w = d[weight]
    if equal_waves:                      # every wave counts the same, however many respondents it has
        w = w / w.groupby(d["year"]).transform("sum")
    return pd.DataFrame({
        "w": w, "stratum": d["year"] * 1e5 + d["vstrat"], "psu": d["vpsu"], "year": d["year"],
        "a": a & valid, "b": b & valid, "y": member(d[outcome["var"]], outcome["yes_codes"]).astype(float),
    })


def difference(frame: pd.DataFrame) -> dict:
    """Weighted percentages in A and B, their difference (A minus B) and its design-based standard error."""
    w, y = frame["w"].to_numpy(float), frame["y"].to_numpy(float)
    a, b = frame["a"].to_numpy(float), frame["b"].to_numpy(float)
    wa, wb = (w * a).sum(), (w * b).sum()
    pa, pb = (w * a * y).sum() / wa, (w * b * y).sum() / wb
    influence = w * a * (y - pa) / wa - w * b * (y - pb) / wb
    cells = pd.DataFrame({"s": frame["stratum"].to_numpy(), "p": frame["psu"].to_numpy(), "u": influence,
                          "used": (a + b) > 0})
    psu = cells.groupby(["s", "p"], sort=False).agg(u=("u", "sum"), used=("used", "any")).reset_index()
    by = psu.groupby("s")["u"]
    m, mean = by.transform("size"), by.transform("mean")
    # A stratum with one PSU is centred at the grand mean, as in Stata's singleunit(centered).
    centre = mean.where(m > 1, psu["u"].mean())
    factor = (m / (m - 1)).where(m > 1, 1.0)
    variance = float((factor * (psu["u"] - centre) ** 2).sum())
    used = psu[psu.groupby("s")["used"].transform("any")]
    df = max(len(used) - used["s"].nunique(), 1)
    se, crit = variance ** 0.5, stats.t.ppf(0.975, df)
    diff = pa - pb
    crit90 = stats.t.ppf(0.95, df)
    return {
        "n_a": int(a.sum()), "n_b": int(b.sum()), "pct_a": 100 * pa, "pct_b": 100 * pb, "diff": 100 * diff,
        "se": 100 * se, "df": df, "p": float(2 * stats.t.sf(abs(diff) / se, df)), "lo95": 100 * (diff - crit * se), "hi95": 100 * (diff + crit * se),
        "lo90": 100 * (diff - crit90 * se), "hi90": 100 * (diff + crit90 * se),
        "years": int(frame.loc[(frame["a"] | frame["b"]), "year"].nunique()),
    }


def all_pairs(min_n: int = 300) -> pd.DataFrame:
    """Every admissible group-by-outcome pair with its group sizes. Uses no information on the answers."""
    data, groups, outcomes = load(), read_design("groups"), read_design("outcomes")
    banned = {(r.gid, r.oid) for r in read_design("exclusions").itertuples()}
    rows = []
    for _, g in groups.iterrows():
        for _, o in outcomes.iterrows():
            if (g["gid"], o["oid"]) in banned:
                continue
            f = pair_frame(data, g, o)
            n_a, n_b = int(f["a"].sum()), int(f["b"].sum())
            if min(n_a, n_b) >= min_n:
                rows.append({"gid": g["gid"], "oid": o["oid"], "n_a": n_a, "n_b": n_b})
    return pd.DataFrame(rows)
