"""Draw the comparisons of the main study at random from all admissible pairs."""
import random
from pathlib import Path

import pandas as pd

import nie_gss as G

ROOT = Path(__file__).resolve().parents[1]
N_TOPICS, SEED = 2000, "nowitexists-main"

if __name__ == "__main__":
    pairs = G.all_pairs().sort_values(["gid", "oid"]).reset_index(drop=True)
    pairs.to_csv(ROOT / "design/admissible_pairs.csv", index=False)
    pilot = pd.read_csv(ROOT / "design/pilot_topics.csv")
    used = set(zip(pilot["gid"], pilot["oid"]))
    pool = [p for p in pairs.itertuples(index=False) if (p.gid, p.oid) not in used]
    rng = random.Random(SEED)
    chosen = rng.sample(pool, N_TOPICS)
    rows = [{"topic": n + 1, "gid": p.gid, "oid": p.oid, "flip": int(rng.random() < 0.5), "n_a": p.n_a, "n_b": p.n_b}
            for n, p in enumerate(chosen)]
    frame = pd.DataFrame(rows)
    frame.to_csv(ROOT / "design/topics.csv", index=False)
    print(len(pairs), "admissible,", len(pool), "after removing the pilot,", len(frame), "drawn;",
          frame["gid"].nunique(), "group contrasts,", frame["oid"].nunique(), "outcomes")
