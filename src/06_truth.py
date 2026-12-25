"""Carry out every comparison in the General Social Survey."""
from pathlib import Path

import numpy as np
import pandas as pd

import nie_gss as G
from nie_stats import benjamini_hochberg

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = {"main": (2010, 2024), "equal_waves": (2010, 2024), "without_2021": (2010, 2024), "recent": (2018, 2024), "all": (1975, 2024),
           "before_web": (2010, 2018)}      # 2021, 2022 and 2024 also used web interviews; this window was added after the results were known
MIN_N = 100                              # other windows need at least this many answers per group


def verdicts(frame: pd.DataFrame, margin: float = 5.0) -> pd.Series:
    """clear: the difference is significant at a false discovery rate of 5% over all drawn comparisons.
    equal: not clear, and the 90% interval lies within 5 points of zero. open: everything else."""
    clear = benjamini_hochberg(frame["p"]) <= 0.05
    equal = (frame["lo90"] > -margin) & (frame["hi90"] < margin)
    return pd.Series(np.where(clear, "clear", np.where(equal, "equal", "open")), index=frame.index)


if __name__ == "__main__":
    topics, data = pd.read_csv(ROOT / "design/topics.csv"), G.load()
    groups, outcomes = G.read_design("groups").set_index("gid", drop=False), G.read_design("outcomes").set_index("oid", drop=False)
    rows = []
    for t in topics.itertuples():
        for window, years in WINDOWS.items():
            rows_in = data[data["year"] != 2021] if window == "without_2021" else data
            f = G.pair_frame(rows_in, groups.loc[t.gid], outcomes.loc[t.oid], years, equal_waves=window == "equal_waves",
                             weight="wtssps" if window == "all" else "wtssnrps")     # WTSSNRPS starts in 2004
            if min(f["a"].sum(), f["b"].sum()) < MIN_N:
                continue
            r = G.difference(f)
            sign = -1 if t.flip else 1                     # differences are first minus second, as shown to the models
            higher = "first" if sign * r["diff"] > 0 else "second"
            rows.append({"topic": t.topic, "gid": t.gid, "oid": t.oid, "window": window, "higher": higher,
                         "diff_first_second": sign * r["diff"],
                         "within5": r["lo90"] > -5 and r["hi90"] < 5, **r})
        if t.topic % 200 == 0:
            print(t.topic, flush=True)
    frame = pd.DataFrame(rows)
    frame["verdict_nominal"] = np.where((frame["lo95"] > 0) | (frame["hi95"] < 0), "clear", "not clear")
    frame["verdict"] = pd.concat([verdicts(x) for _, x in frame.groupby("window")])
    frame.to_csv(ROOT / "results/truth.csv", index=False, float_format="%.6g")
    print(frame.groupby("window")["verdict"].value_counts().unstack())
