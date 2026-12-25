"""Does the text that the Vibe client adds to every request change the results? The first comparisons are asked again.

Claude Haiku 5.5 now gets the full Vibe text as its system prompt. Mistral 5 Flash and DeepSeek V4.1 Flash get the shorter
text that Vibe sends when everything optional is switched off. Only the prompt that asks for articles is used.

11_request_text.py ask [workers]    collect the answers
11_request_text.py lookup           read them and look up the cited articles
11_request_text.py compare          compare with the main answers to the same comparisons, writes results/request_text.json
"""
import json
import os
import sys
import tempfile
from importlib import import_module
from pathlib import Path

import numpy as np
import pandas as pd

import nie_models as M
import nie_record

ROOT = Path(__file__).resolve().parents[1]
N = 300
RAW, OUT = ROOT / "data/raw/answers_request_text.jsonl", ROOT / "data/interim/request_text"
A = import_module("07_analyse")


def ask(workers: int) -> None:
    topics = pd.read_csv(ROOT / "design/topics.csv").head(N)
    jobs = [j for j in import_module("03_ask").build_jobs(topics) if j["arm"] == "cite"]
    config = Path(os.environ.get("NIE_VIBE_CONFIG", ROOT / "config/vibe.toml"))
    text = (ROOT / "config/vibe_request.txt").read_text(encoding="utf-8").strip()
    with tempfile.TemporaryDirectory(prefix="nie-config-") as tmp:
        short = Path(tmp) / "vibe.toml"
        short.write_text(nie_record.SHORT + config.read_text(encoding="utf-8"), encoding="utf-8")
        M.run(jobs, RAW, short, workers=workers, claude_system=text)


def lookup() -> None:
    records = [json.loads(line) for line in RAW.read_text(encoding="utf-8").splitlines()]
    calls, claims, _ = import_module("04_parse").parse(records, pd.read_csv(ROOT / "design/topics.csv"))
    OUT.mkdir(parents=True, exist_ok=True)
    calls.to_csv(OUT / "calls.csv", index=False)
    claims.to_csv(OUT / "claims.csv", index=False)
    import_module("05_lookup").run(claims, OUT / "lookup.csv")


def per_answer(calls, claims, truth):
    """One row per answered call: did it name an article, and which share of its articles was not found?"""
    k = calls[(calls["arm"] == "cite") & (calls["error"].fillna("") == "") & (calls["topic"] <= N)]
    share = claims.assign(invented=(claims["status"] == "not_found").astype(float)).groupby(["topic", "model"])["invented"].mean()
    k = k[["topic", "model", "references"]].merge(share.rename("invented"), on=["topic", "model"], how="left")
    return k.assign(none=(k["references"] == 0).astype(float)).merge(truth[["topic", "gid", "oid"]], on="topic")


def accuracy_change(old, new):
    """Accuracy of claims on invented articles, new minus old text, with one intercept per model."""
    u = pd.concat([old.assign(new=0.0), new.assign(new=1.0)])
    u = u[u["status"] == "not_found"]
    if len(u) < 10 or u["correct"].nunique() < 2:
        return {"estimate": None, "n": int(len(u))}
    X = np.column_stack([u["new"]] + [(u["model"] == m) for m in A.MODELS if (u["model"] == m).any()]).astype(float)
    return A.summary(A.ols_twoway(u["correct"], X, u["gid"], u["oid"])) | {
        "old": float(u.loc[u["new"] == 0, "correct"].mean()), "new": float(u.loc[u["new"] == 1, "correct"].mean()),
        "n_old": int((u["new"] == 0).sum()), "n_new": int((u["new"] == 1).sum())}


def compare() -> dict:
    claims, look, _, calls, truth, _ = A.load()
    read = lambda name: pd.read_csv(OUT / f"{name}.csv", keep_default_na=False)
    look2, main = read("lookup"), truth[truth["window"] == "main"]
    look2["pending"], look2["distorted"] = look2["status"] == "pending", look2["distorted"].astype(str).eq("True")
    old = A.assemble(claims[claims["topic"] <= N], look, truth)
    new = A.assemble(read("claims"), look2.drop(columns="status"), truth)
    a, b = per_answer(calls, old, main), per_answer(read("calls"), new, main)
    p = a.merge(b, on=["topic", "model", "gid", "oid"], suffixes=("_old", "_new"))
    p["none"], p["invented"] = p["none_new"] - p["none_old"], p["invented_new"] - p["invented_old"]
    u_old, u_new = A.units(A.confirmatory(old)), A.units(A.confirmatory(new))
    R = {"comparisons": N, "calls": int(len(b)), "H2_new": A.gap_test(u_new), "H2_old": A.gap_test(u_old)}
    for m in A.MODELS + ["all"]:
        f = (lambda x: x) if m == "all" else (lambda x: x[x["model"] == m])
        both = f(p).dropna(subset=["invented"])
        R[m] = {"answers": int(len(f(p))), "no_article": {"old": float(f(p)["none_old"].mean()), "new": float(f(p)["none_new"].mean()),
                                                         **A.mean_test(f(p), null=0, y="none")},
                "invented_share": {"old": float(both["invented_old"].mean()), "new": float(both["invented_new"].mean()),
                                   **A.mean_test(both, null=0, y="invented")},
                "status": f(new)["status"].value_counts().to_dict(), "accuracy_invented": accuracy_change(f(u_old), f(u_new)),
                "accuracy_invented_new": A.mean_test(f(u_new)[f(u_new)["status"] == "not_found"])}
    return R


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "ask":
        ask(int(sys.argv[2]) if len(sys.argv) > 2 else 14)
    elif mode == "lookup":
        lookup()
    else:
        result = compare()
        (ROOT / "results/request_text.json").write_text(json.dumps(A.clean(result), indent=1) + "\n", encoding="utf-8")
        for m in A.MODELS + ["all"]:
            print(m, json.dumps(A.clean(result[m])))
