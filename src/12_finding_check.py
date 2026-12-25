"""Added check: does the sentence given as the finding report the comparison that was asked?

12_finding_check.py draw    300 claims on clear comparisons, 150 with invented and 150 with existing articles, in random order and without their status
12_finding_check.py rest    second part: all other claims of Mistral 5 Flash and all other claims with invented articles, in four files
12_finding_check.py third   third part: 500 more claims of DeepSeek V4.1 Flash and all other claims of Claude Haiku 5.5 with existing articles, in two files
12_finding_check.py join    all codes and the analysis -> results/finding_check.csv, results/finding_check.json
"""
import json
import sys
from importlib import import_module
from pathlib import Path

import pandas as pd

import nie_gss as G

ROOT = Path(__file__).resolve().parents[1]
WORK, KEY = ROOT / "data/interim/finding_check", ["topic", "model", "position"]
CODES = ["same", "opposite", "other"]
A = import_module("07_analyse")


def claims() -> pd.DataFrame:
    c = pd.read_csv(ROOT / "data/public/claims.csv", keep_default_na=False)
    truth = pd.read_csv(ROOT / "results/truth.csv").query("window == 'main' and verdict == 'clear'")
    c = c[c["side"].isin(["first", "second"]) & c["status"].isin(["not_found", "found"])]
    c = c.merge(truth[["topic", "gid", "oid", "higher"]], on="topic")
    c["battery"] = c["oid"].map(G.read_design("outcomes").set_index("oid")["battery"])
    return c.assign(correct=(c["side"] == c["higher"]).astype(float))


def draw(n: int = 150, seed: int = 25) -> None:
    c = claims()
    s = pd.concat([c[c["status"] == k].sample(n, random_state=seed) for k in ("not_found", "found")]).sample(frac=1, random_state=seed)
    write(s, 1, "")
    print(len(s), "tasks", s["status"].value_counts().to_dict())


def rest(seed: int = 26, files: int = 4) -> None:
    c = claims()
    seen = pd.read_csv(WORK / "key.csv")[KEY].assign(seen=True)
    c = c.merge(seen, on=KEY, how="left")
    s = c[c["seen"].isna() & ((c["model"] == "mistral") | (c["status"] == "not_found"))].sample(frac=1, random_state=seed)
    write(s, 301, "_rest", files)
    print(len(s), "tasks", s.groupby(["model", "status"]).size().to_dict())


def third(n: int = 500, seed: int = 27, files: int = 2) -> None:
    c = claims()
    seen = pd.concat([pd.read_csv(WORK / f) for f in ("key.csv", "key_rest.csv")])[KEY].assign(seen=True)
    c = c.merge(seen, on=KEY, how="left")
    c = c[c["seen"].isna() & (c["status"] == "found")]
    s = pd.concat([c[c["model"] == "deepseek"].sample(n, random_state=seed), c[c["model"] == "haiku"]]).sample(frac=1, random_state=seed)
    write(s, 1604, "_third", files)
    print(len(s), "tasks", s.groupby(["model", "status"]).size().to_dict())


def write(s: pd.DataFrame, start: int, suffix: str, files: int = 1) -> None:
    shown = import_module("03_ask").labels(pd.read_csv(ROOT / "design/topics.csv"))[["topic", "first", "second", "phrase"]]
    s = s.merge(shown, on="topic").assign(id=range(start, start + len(s)))
    WORK.mkdir(parents=True, exist_ok=True)
    s[["id", *KEY, "status"]].to_csv(WORK / f"key{suffix}.csv", index=False)
    s["question"] = "Which group has the larger share of people who " + s["phrase"] + ": " + s["first"] + " or " + s["second"] + "?"
    s["named_as_higher"] = s["first"].where(s["side"] == "first", s["second"])
    for i in range(files):
        part = s.iloc[i * len(s) // files:(i + 1) * len(s) // files]
        part[["id", "question", "named_as_higher", "finding"]].to_csv(WORK / f"tasks{suffix}{i + 1 if files > 1 else ''}.csv", index=False)


def gap(k: pd.DataFrame) -> dict:
    """Accuracy with existing minus accuracy with invented articles, claims averaged per model, comparison and kind of article."""
    u = A.units(k)
    return A.gap_test(u) | {"accuracy": {s: A.mean_test(u[u["status"] == s]) for s in ("not_found", "found")}}


def join() -> None:
    read = lambda name: pd.read_csv(WORK / name).set_index("id")["code"].str.strip()
    k = pd.read_csv(WORK / "key.csv").set_index("id")
    k["first_run"], k["second_run"] = read("run1.csv"), read("run2.csv")
    split = k["first_run"] != k["second_run"]
    k["third_run"] = read("run3.csv").reindex(k.index)
    k["code"], k["part"] = k["first_run"].where(~split, k["third_run"]), 1
    a, b = k["first_run"], k["second_run"]
    chance = sum((a == x).mean() * (b == x).mean() for x in CODES)
    R = {"first_part": {"agreement": float((a == b).mean()), "kappa": float(((a == b).mean() - chance) / (1 - chance))}}

    for part, name, files in ((2, "rest", 4), (3, "third", 2)):
        more = pd.read_csv(WORK / f"key_{name}.csv").set_index("id")
        more["code"], more["part"] = pd.concat([read(f"run_{name}{i}.csv") for i in range(1, files + 1)]), part
        k = pd.concat([k, more])
    k = k.reset_index()
    assert k["code"].isin(CODES).all() and k["id"].is_unique, k[~k["code"].isin(CODES)]["id"].tolist()
    k = k.merge(claims()[[*KEY, "gid", "oid", "battery", "correct"]], on=KEY, validate="one_to_one")
    k["same"] = (k["code"] == "same").astype(float)

    first, second = k[k["part"] == 1], k[k["part"] == 2]
    for s, x in first.groupby("status"):
        R["first_part"][s] = {"n": len(x), "codes": {c: int((x["code"] == c).sum()) for c in CODES}, "same": A.mean_test(x, y="same"),
                              "right": {c: int(x.loc[x["code"] == c, "correct"].sum()) for c in CODES}}
    R["first_part"]["gap_same"] = gap(first[first["code"] == "same"])
    R["codes"] = {f"{m} {s}": x["code"].value_counts().to_dict() for (m, s), x in k.groupby(["model", "status"])}
    mistral = second[second["model"] == "mistral"]
    R["main"] = gap(mistral[mistral["code"] == "same"])                 # the test fixed in the plan, deviation 6
    R["second_part_other"] = gap(mistral[mistral["code"] == "other"])
    everything = k[k["model"] == "mistral"]                             # complete for this model
    d = k[k["model"] == "deepseek"]
    new = d[(d["status"] == "not_found") | (d["part"] == 3)]            # third part: new existing against all invented
    R["deepseek"] = {"before": gap(d[(d["part"] < 3) & (d["code"] == "same")]), "main": gap(new[new["code"] == "same"]),
                     "other": gap(new[new["code"] == "other"]), "all": {c: gap(d[d["code"] == c]) for c in ("same", "other")}}
    R["mistral"] = {c: gap(everything[everything["code"] == c]) for c in ("same", "other")} | {
        "share_same": {s: A.mean_test(everything[everything["status"] == s], y="same") for s in ("not_found", "found")}}
    R["all_models"] = {c: gap(k[k["code"] == c]) for c in ("same", "other")}
    k[["id", *KEY, "status", "part", "first_run", "second_run", "third_run", "code"]].to_csv(ROOT / "results/finding_check.csv", index=False)
    (ROOT / "results/finding_check.json").write_text(json.dumps(A.clean(R), indent=1) + "\n", encoding="utf-8")
    print(json.dumps(A.clean(R), indent=1))


if __name__ == "__main__":
    {"draw": draw, "rest": rest, "third": third, "join": join}[sys.argv[1]]()
