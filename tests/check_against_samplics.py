"""Compare the survey estimator with the samplics package on 50 random admissible comparisons.

Prints deviations only, no estimates. No stratum in the data has a single PSU, so the treatment of such strata plays no role.
"""
import random
import sys
import warnings
from pathlib import Path

import numpy as np

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import nie_gss as G
from samplics.estimation import TaylorEstimator
from samplics.utils.types import PopParam, SinglePSUEst

data = G.load()
groups, outcomes = G.read_design("groups").set_index("gid", drop=False), G.read_design("outcomes").set_index("oid", drop=False)
pairs = list(G.all_pairs()[["gid", "oid"]].itertuples(index=False, name=None))
worst_pct = worst_se = 0.0
for g, o in random.Random(5).sample(pairs, 50):
    f = G.pair_frame(data, groups.loc[g], outcomes.loc[o])
    r = G.difference(f)
    # The difference of two domain means is the ratio estimator of its linearised variable, so its error can be obtained from a total.
    wa, wb = (f["w"] * f["a"]).sum(), (f["w"] * f["b"]).sum()
    pa = (f["w"] * f["a"] * f["y"]).sum() / wa
    pb = (f["w"] * f["b"] * f["y"]).sum() / wb
    z = f["a"] * (f["y"] - pa) / wa - f["b"] * (f["y"] - pb) / wb
    est = TaylorEstimator(PopParam.total)
    est.estimate(y=z.to_numpy(), samp_weight=f["w"].to_numpy(), stratum=f["stratum"].to_numpy(), psu=f["stratum"].to_numpy() * 1e5 + f["psu"].to_numpy(),
                 single_psu=SinglePSUEst.skip, remove_nan=True)
    mean = TaylorEstimator(PopParam.mean)
    k = f["a"].to_numpy(bool)
    mean.estimate(y=f["y"].to_numpy()[k], samp_weight=f["w"].to_numpy()[k], stratum=f["stratum"].to_numpy()[k],
                  psu=(f["stratum"].to_numpy() * 1e5 + f["psu"].to_numpy())[k], single_psu=SinglePSUEst.skip, remove_nan=True)
    first = lambda x: float(next(iter(x.values()))) if isinstance(x, dict) else float(np.ravel(x)[0])
    worst_pct = max(worst_pct, abs(100 * first(mean.point_est) - r["pct_a"]))
    worst_se = max(worst_se, abs(100 * first(est.stderror) / r["se"] - 1))
print(f"largest deviation: percentage {worst_pct:.2e} points, standard error {100 * worst_se:.3f} %")
