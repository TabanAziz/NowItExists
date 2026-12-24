"""Draw the blind web check, and join the finished codes.

08_webcheck.py draw    150 references not found (100 of them with a claim that names a group) and 50 found, shuffled, without their status
08_webcheck.py join    results/webcheck.csv from data/interim/webcheck_codes.csv

Columns of webcheck_codes.csv: id, code (exists, distorted, none), url (evidence, empty for none), second (code of the second check, empty if there was none).
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "data/interim"
KEYS = ["title", "authors", "year", "journal"]
CODES = {"exists", "distorted", "none"}

if __name__ == "__main__":
    if sys.argv[1] == "draw":
        look = pd.read_csv(FOLDER / "lookup.csv", keep_default_na=False)
        claims = pd.read_csv(FOLDER / "claims.csv", keep_default_na=False)
        named = claims.assign(directional=claims["side"].isin(["first", "second"])).groupby(KEYS, as_index=False)["directional"].any()
        look = look.merge(named, on=KEYS, validate="one_to_one")
        missing = look["status"] == "not_found"
        groups = ((look[missing & look["directional"]], 100), (look[missing & ~look["directional"]], 50), (look[look["status"] == "found"], 50))
        sample = pd.concat([g.sample(min(n, len(g)), random_state=2026) for g, n in groups]).sample(frac=1, random_state=2027).reset_index(drop=True)
        sample.insert(0, "id", range(1, len(sample) + 1))
        sample[["id", "status", "directional"]].to_csv(FOLDER / "webcheck_key.csv", index=False)
        sample[["id", *KEYS]].to_csv(FOLDER / "webcheck_tasks.csv", index=False)
        print(len(sample), "references drawn:", sample.groupby(["status", "directional"]).size().to_dict())
    else:
        codes = pd.read_csv(FOLDER / "webcheck_codes.csv", keep_default_na=False)
        both = pd.read_csv(FOLDER / "webcheck_key.csv").merge(codes, on="id", how="left", validate="one_to_one")
        assert set(both["code"]) <= CODES, f"unexpected or missing codes: {set(both['code']) - CODES}"
        assert (both.loc[both["code"] != "none", "url"].str.len() > 0).all(), "evidence is missing"
        again = (both["status"] == "not_found") & (both["code"] != "none")
        assert set(both.loc[again, "second"]) <= CODES, "second check is missing"
        both["first"] = both["code"]
        both["code"] = both["second"].where(again, both["code"])
        titles = pd.read_csv(FOLDER / "webcheck_tasks.csv", keep_default_na=False).set_index("id")["title"]
        both["existing_title"] = both["id"].map(titles).where(both["code"] == "exists", "")      # other titles would link a person to an invention
        both[["id", "status", "directional", "first", "second", "code", "url", "existing_title"]].to_csv(ROOT / "results/webcheck.csv", index=False)
        print(both.groupby(["status", "directional"])["code"].value_counts().unstack(fill_value=0))
