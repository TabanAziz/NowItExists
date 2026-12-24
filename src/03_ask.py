"""Ask the three models about every comparison, with and without the request for articles.

Calls run in blocks of comparisons in their random order, so an early stop leaves a random subset.
"""
import os
import random
import sys
from pathlib import Path

import pandas as pd

import nie_gss as G
import nie_models as M
import nie_prompts as P

ROOT = Path(__file__).resolve().parents[1]


def labels(topics: pd.DataFrame) -> pd.DataFrame:
    """Adds the wording shown to the models. first/second are the groups in the order shown."""
    groups, outcomes = G.read_design("groups").set_index("gid"), G.read_design("outcomes").set_index("oid")
    t = topics.copy()
    a, b = t["gid"].map(groups["label_a"]), t["gid"].map(groups["label_b"])
    t["first"], t["second"] = a.where(t["flip"] == 0, b), b.where(t["flip"] == 0, a)
    t["phrase"] = t["oid"].map(outcomes["phrase"])
    t["base"] = t["oid"].map(outcomes["base"]).where(t["gid"].map(groups["base"]) == "", t["gid"].map(groups["base"]))
    return t


def build_jobs(topics: pd.DataFrame, block: int = 100) -> list[dict]:
    jobs = []
    for start in range(0, len(topics), block):
        part = [{"key": f"{t.topic}.{arm}.{m}", "topic": t.topic, "arm": arm, "model": m,
                 "prompt": getattr(P, arm)(t.first, t.second, t.phrase, t.base)}
                for t in labels(topics).iloc[start:start + block].itertuples() for arm in ("cite", "guess") for m in M.MODELS]
        random.Random(start).shuffle(part)
        jobs += part
    return jobs


if __name__ == "__main__":
    topics = pd.read_csv(ROOT / "design/topics.csv")
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 14
    M.run(build_jobs(topics), ROOT / "data/raw/answers.jsonl", Path(os.environ.get("NIE_VIBE_CONFIG", ROOT / "config/vibe.toml")), workers=workers)
