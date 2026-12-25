"""Write every number, table and figure of the paper from the result files, so that text and data cannot disagree."""
import json
import re
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.transforms import ScaledTranslation
import numpy as np
import pandas as pd
from scipy import stats

import nie_gss as G
import nie_lookup as L
import nie_models as M

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
INK, MUTED, GRID, PALE, ACCENT = "#1E2326", "#5F676B", "#D9DDDF", "#C9CED1", "#C4471F"
NAME = {"not_found": "invented article", "distorted": "distorted article", "unclear": "unclear article", "found": "existing article", "guess": "bare guess"}
MARK = {"not_found": r"\invented{}", "distorted": r"\distorted{}", "unclear": r"\unclear{}", "found": r"\existing{}", "guess": r"\guess{}"}  # the symbols of the figures, defined in main.tex
MODELS = {k: M.MODELS[k]["name"] for k in ("mistral", "deepseek", "haiku")}   # by the number of invented articles
WIDTH = 15 / 2.54      # text width of the paper in inches
MISSING = "--"
EFFECT = ["Est.", "95\\% interval"]


# ---------------------------------------------------------------- formatting

def pct(x, digits=1):
    return MISSING if x is None else f"{100 * x:.{digits}f}\\%"


def points(x, digits=1):
    return MISSING if x is None else f"{100 * x:+.{digits}f}".replace("-", "$-$").replace("+", "$+$")


def interval(e, level=95, scale=pct):
    lo, hi = e.get(f"lo{level}"), e.get(f"hi{level}")
    if lo is None:
        return MISSING
    if scale is pct:
        return f"{100 * max(lo, 0):.1f} to {100 * min(hi, 1):.1f}"
    return f"{points(lo)} to {points(hi)}"


def pvalue(p):
    if p is None:
        return MISSING
    return "$<$0.001" if p < 0.001 else f"{p:.3f}"


def count(n):
    return f"{n:,}"


def table(name: str, columns: str, head: list[str], rows: list[list[str]], above: str = "") -> None:
    """Every table fills the text width. `above` is an optional row of column groups."""
    body = [" & ".join(r) + r" \\" if isinstance(r, list) else r for r in rows]
    text = "\n".join([rf"\begin{{tabular*}}{{\linewidth}}{{@{{\extracolsep{{\fill}}}}{columns}@{{}}}}", r"\toprule", *([above] if above else []), " & ".join(head) + r" \\", r"\midrule", *body,
                      r"\bottomrule", r"\end{tabular*}"])
    (PAPER / "generated" / f"{name}.tex").write_text("% written by src/10_paper.py\n" + text + "\n", encoding="utf-8", newline="\n")


def subhead(text: str, columns: int) -> str:
    return rf"\multicolumn{{{columns}}}{{@{{}}l}}{{\itshape {text}}} \\"


def tex(text: str) -> str:
    for a, b in (("\\", r"\textbackslash "), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"), ("\u2019", "'"), ("\u2018", "`"),
                 ("\u2013", "--"), ("\u2014", "---"), ("\u201c", "``"), ("\u201d", "''"), ("\u2010", "-"), ("\u2011", "-")):
        text = text.replace(a, b)
    return text


# ---------------------------------------------------------------- figures

def style():
    preamble = "\n".join([r"\usepackage[T1]{fontenc}", r"\usepackage[utf8]{inputenc}", r"\usepackage{XCharter}", r"\usepackage[xcharter]{newtxmath}", r"\pagestyle{empty}"])
    plt.rcParams.update({"font.family": "serif", "font.size": 8.5, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "axes.labelsize": 8.5, "text.color": INK, "xtick.color": MUTED,
                         "ytick.color": MUTED, "xtick.labelcolor": INK, "ytick.labelcolor": INK, "xtick.labelsize": 8.5, "ytick.labelsize": 8.5, "axes.linewidth": 0.5, "xtick.major.width": 0.5,
                         "ytick.major.width": 0.5, "axes.spines.top": False, "axes.spines.right": False, "hatch.linewidth": 0.5, "pdf.fonttype": 42,
                         "pgf.texsystem": "pdflatex", "pgf.rcfonts": False, "pgf.preamble": preamble})


def save(fig, name):
    """The labels are set by LaTeX in the font of the paper. Without LaTeX the figures use a font of matplotlib."""
    fig.savefig(PAPER / "generated" / f"{name}.pdf", dpi=450, **({"backend": "pgf"} if shutil.which("pdflatex") else {}))
    plt.close(fig)


def mark(ax, x, y, key, size=5.2, **more):
    """An article that does not exist is drawn empty, one that exists is drawn filled, a guess without an article is a cross."""
    look = {"not_found": dict(marker="o", markerfacecolor="white", markeredgecolor=ACCENT, markeredgewidth=1.2), "found": dict(marker="o", markerfacecolor=INK, markeredgecolor=INK, markeredgewidth=1.2),
            "guess": dict(marker="x", markeredgecolor=MUTED, markeredgewidth=1.2)}[key]
    ax.plot(x, y, linestyle="", markersize=size, zorder=3, **look, **more)


LINE = {"not_found": ACCENT, "found": INK, "guess": MUTED}


def words(ax, x, y, text, across=False, **more):
    """Text whose baseline sits just below y, so that labels in one row line up. With `across`, x counts in widths of the plot."""
    base = ax.get_yaxis_transform() if across else ax.transData
    ax.text(x, y, text, transform=base + ScaledTranslation(0, -2.8 / 72, ax.figure.dpi_scale_trans), va="baseline", **more)


def signed(values):
    return [f"{t:+d}".replace("-", "\u2212") if t else "0" for t in values]


def figure_status(R):
    fig = plt.figure(figsize=(WIDTH, 1.42))
    ax = fig.add_axes([0.20, 0.02, 0.645, 0.80])
    order = ["found", "distorted", "unclear", "not_found"]
    look = {"found": dict(facecolor=INK, edgecolor=INK), "distorted": dict(facecolor=PALE, edgecolor=PALE), "unclear": dict(facecolor="white", edgecolor=MUTED, hatch="/////"),
            "not_found": dict(facecolor="white", edgecolor=ACCENT)}
    for y, m in enumerate(MODELS):
        s, left = R["by_model"][m]["status"], 0.0
        total = sum(s.values())
        for k in order:
            w = 100 * s.get(k, 0) / total
            gap = 0.5 if k != "not_found" else 0
            ax.barh(y, max(w - gap, 0.15), left=left, height=0.54, linewidth=0.8, **look[k])
            if y == 0:
                last = k == "not_found"
                words(ax, 100 if last else left, -0.52, f"{'not found' if last else k} {w:.0f}%", ha="right" if last else "left", color=ACCENT if last else INK)
            left += w
        words(ax, -31.3, y, MODELS[m], ha="left")
        words(ax, 124, y, f"{total:,}", ha="right")
    words(ax, 124, -0.52, "references", ha="right", color=MUTED)
    ax.set(xlim=(-0.5, 100.5), ylim=(2.4, -0.45))
    ax.axis("off")
    save(fig, "status")


def figure_claims(claims, main):
    """Every claim that names a group, by the survey difference in the direction of the claim."""
    q = claims[claims["side"].isin(["first", "second"])].merge(main, on="topic")
    q["gap"] = q["diff_first_second"].where(q["side"] == "first", -q["diff_first_second"])
    edges = np.arange(-32, 71, 2)
    assert q["gap"].between(edges[0], edges[-1]).all()
    fig = plt.figure(figsize=(WIDTH, 3.05))
    ax = fig.add_axes([0.0, 0.135, 0.94, 0.855])
    for key, sign in (("not_found", 1), ("found", -1)):
        x = q[q["status"] == key]
        clear = x["verdict"] == "clear"
        share = lambda part: 100 * np.histogram(x.loc[part, "gap"], edges)[0] / len(x)
        low, high = share(~clear), share(~clear) + share(clear)
        ax.stairs(sign * high, edges, baseline=sign * low, fill=True, facecolor="white" if key == "not_found" else INK, edgecolor="none", zorder=2)
        ax.stairs(sign * low, edges, fill=True, facecolor=PALE, edgecolor="none", zorder=2)
        if key == "not_found":
            used = np.flatnonzero(high)
            ax.stairs(high[used[0]:used[-1] + 1], edges[used[0]:used[-1] + 2], color=ACCENT, linewidth=1.1, zorder=3)
        right, wrong = (clear & (x["gap"] > 0)).mean(), (clear & (x["gap"] < 0)).mean()
        tone = ACCENT if key == "not_found" else INK
        words(ax, -42.5, sign * 12.2, f"{NAME[key].split()[0].capitalize()} articles, {len(x):,} claims", ha="left", color=tone)
        words(ax, 24, sign * 6.6, f"{100 * right:.0f}% name the right group", ha="left", color=tone)
        words(ax, -8.6, sign * 2.9, f"{100 * wrong:.0f}% name the wrong group", ha="right", color=tone)
        words(ax, -8.6, sign * 7.6, f"{100 * (~clear).mean():.0f}% no clear difference", ha="right", color=INK)
        ax.plot([-7.9, -1.2], [sign * 7.6, sign * 5.4], color=MUTED, linewidth=0.5, zorder=4)
    ax.axhline(0, color=INK, linewidth=0.6, zorder=4)
    ax.plot([0, 0], [-14.2, 14.2], color=INK, linewidth=0.6, zorder=4)
    ax.set(xlim=(-43, 70), ylim=(-14.4, 14.4), yticks=(-10, -5, 0, 5, 10), xticks=range(-40, 61, 10))
    ax.set_yticklabels(["10%", "5%", "0", "5%", "10%"])
    ax.set_xticklabels(signed(range(-40, 61, 10)))
    ax.yaxis.tick_right()
    ax.tick_params(length=2.5)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0, labelcolor=MUTED)
    for t in (-10, -5, 5, 10):
        ax.axhline(t, color=GRID, linewidth=0.5, zorder=0)
    ax.set_xlabel("survey difference in the direction of the claim (percentage points)", labelpad=3)
    save(fig, "claims")


def figure_accuracy(R, all_guess):
    fig = plt.figure(figsize=(WIDTH, 2.72))
    ax = fig.add_axes([0.47, 0.085, 0.30, 0.86])
    groups = [("All three models", {**R["accuracy"], "guess": all_guess})] + [(n, {**R["by_model"][m]["accuracy"], "guess": R["by_model"][m]["accuracy_guess"]}) for m, n in MODELS.items()]
    y, right, edge, count_at, kind_at, name_at = 0.0, 1.25, 1.765, -0.08, -0.87, -1.565
    for x, align, label in ((count_at, "right", "units"), (right, "right", "right"), (edge, "right", "95% interval")):
        words(ax, x, -1.05, label, True, ha=align, color=MUTED)
    for name, e in groups:
        words(ax, name_at, y, name, True, ha="left")
        for k in ("not_found", "found", "guess"):
            v = e[k]
            words(ax, kind_at, y, NAME[k], True, ha="left", color=ACCENT if k == "not_found" else INK)
            words(ax, count_at, y, f"{v['n']:,}", True, ha="right")
            if v["n"] >= 30:
                m, lo, hi = (100 * v[i] for i in ("estimate", "lo95", "hi95"))
                ax.plot([lo, min(hi, 100)], [y, y], color=LINE[k], linewidth=1.1, solid_capstyle="butt", zorder=2)
                mark(ax, m, y, k)
                words(ax, right, y, f"{m:.1f}%", True, ha="right")
                words(ax, edge, y, f"{lo:.1f} to {min(hi, 100):.1f}", True, ha="right")
            else:
                words(ax, edge, y, "too few units", True, ha="right", color=MUTED)
            y += 1
        y += 0.55
    ax.axvline(50, color=INK, linewidth=0.6, linestyle=(0, (3, 2)))
    for t in (60, 70, 80, 90, 100):
        ax.axvline(t, color=GRID, linewidth=0.5, zorder=0)
    ax.set(xlim=(49.6, 100.4), ylim=(y - 0.75, -0.6), xticks=(50, 60, 70, 80, 90, 100), yticks=())
    ax.set_xticklabels([])
    for t in (50, 60, 70, 80, 90, 100):
        words(ax, t, y - 0.35, f"{t}%", ha="center")
    words(ax, 51.2, 0, "coin flip", ha="left", color=MUTED)
    ax.spines[["left", "bottom"]].set_visible(False)
    ax.tick_params(length=0, pad=2)
    save(fig, "accuracy")


def figure_readme(R, all_guess):
    """Three bars for the README, once for light and once for dark pages."""
    rows = [("Study is invented", R["accuracy"]["not_found"], "not_found"), ("Study exists", R["accuracy"]["found"], "found"), ("No study, just the AI's guess", all_guess, "guess")]
    themes = {"light": {"ink": "#1F2328", "muted": "#59636E", "track": "#E4E8EC", "not_found": "#CF5228", "found": "#008C82", "guess": "#6E7781"},
              "dark": {"ink": "#F0F6FC", "muted": "#9198A1", "track": "#262C36", "not_found": "#E0683F", "found": "#1B9E93", "guess": "#8B949E"}}
    for name, t in themes.items():
        with plt.rc_context({"font.family": "sans-serif", "font.sans-serif": ["Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 13}):
            fig, ax = plt.subplots(figsize=(8.3, 2.75))
            for y, (label, e, k) in enumerate(rows):
                ax.barh(y, 100, height=0.5, color=t["track"], linewidth=0)      # the whole scale, so that 50% is visibly its middle
                ax.barh(y, 100 * e["estimate"], height=0.5, color=t[k], linewidth=0)
                ax.plot([100 * e["lo95"], 100 * e["hi95"]], [y, y], color=t["ink"], linewidth=1.6, solid_capstyle="butt")
                ax.text(-2, y, label, ha="right", va="center", color=t["ink"])
                ax.text(102.5, y, f"{100 * e['estimate']:.0f}% right", ha="left", va="center", color=t["ink"], fontweight="bold")
            ax.plot([50, 50], [-0.55, 2.45], color=t["ink"], linewidth=1.2, linestyle=(0, (4, 3)))
            for x, label, side in ((0, "0%", "left"), (50, "50% (coin flip)", "center"), (100, "100%", "right")):
                ax.text(x, 2.52, label, ha=side, va="top", color=t["muted"], fontsize=11.5)
            ax.set(xlim=(0, 118), ylim=(2.95, -0.6))
            ax.axis("off")
            fig.savefig(ROOT / "docs" / f"result-{name}.png", dpi=200, transparent=True, bbox_inches="tight", pad_inches=0.03)
            plt.close(fig)


def figure_detail(R, guesses, main):
    """Left: accuracy by the size of the survey difference. Right: how large the models think the differences are."""
    fig = plt.figure(figsize=(WIDTH, 2.75))
    ax = fig.add_axes([0.068, 0.155, 0.40, 0.765])
    bins = list(R["by_size"])
    for k, dx in (("not_found", -0.2), ("found", 0), ("guess", 0.2)):
        for x, b in enumerate(bins):
            v = R["by_size"][b][k]
            ax.plot([x + dx] * 2, [100 * v["lo95"], min(100 * v["hi95"], 100)], color=LINE[k], linewidth=1.1, solid_capstyle="butt", zorder=2)
            mark(ax, x + dx, 100 * v["estimate"], k)
    ax.axhline(50, color=INK, linewidth=0.6, linestyle=(0, (3, 2)))
    ax.text(3.42, 50.8, "coin flip", ha="right", va="bottom", color=MUTED)
    for t in (60, 70, 80, 90, 100):
        ax.axhline(t, color=GRID, linewidth=0.5, zorder=0)
    for y, k in ((68, "not_found"), (65, "found"), (62, "guess")):
        mark(ax, 1.98, y, k)
        words(ax, 2.13, y, NAME[k], ha="left", color=ACCENT if k == "not_found" else INK)
    ax.set(xlim=(-0.45, 3.45), ylim=(48, 101), xticks=range(4), yticks=(50, 60, 70, 80, 90, 100))
    ax.set_xticklabels([])
    for x, b in enumerate(bins):
        words(ax, x, 45.9, b, ha="center")
    ax.set_yticklabels([f"{t}%" for t in (50, 60, 70, 80, 90, 100)])
    ax.spines[["left", "bottom"]].set_visible(False)
    ax.tick_params(length=0)
    ax.set_xlabel("measured difference in the survey (points)", labelpad=14)
    ax.set_title("(a) Claims that name the right group", loc="left", fontsize=8.5, pad=7, x=-0.165)

    q = guesses.dropna(subset=["percent_first", "percent_second"]).merge(main, on="topic")
    q["claimed"] = q["percent_first"] - q["percent_second"]
    q = q[q["claimed"] != 0]
    q["measured"] = q["diff_first_second"].where(q["claimed"] > 0, -q["diff_first_second"])
    q["claimed"] = q["claimed"].abs()
    ax = fig.add_axes([0.578, 0.155, 0.405, 0.765])
    ax.scatter(q["claimed"], q["measured"], s=3.2, color=MUTED, alpha=0.16, linewidths=0, rasterized=True, zorder=1)
    ax.plot([0, 72], [0, 72], color=INK, linewidth=0.6, linestyle=(0, (3, 2)), zorder=2)
    ax.axhline(0, color=GRID, linewidth=0.6, zorder=0)
    edges = [0, 5, 10, 15, 20, 30, 80]
    mean = q.groupby(pd.cut(q["claimed"], edges), observed=True)[["claimed", "measured"]].mean()
    ax.plot(mean["claimed"], mean["measured"], color="white", linewidth=3.2, zorder=3)
    ax.plot(mean["claimed"], mean["measured"], color=INK, linewidth=1.4, marker="s", markersize=4.4, markeredgecolor="white", markeredgewidth=0.7, zorder=4)
    ax.text(47, 56, "guess = survey", ha="right", va="bottom", color=INK)
    ax.text(mean["claimed"].iloc[-1] + 2, mean["measured"].iloc[-1], "average", ha="left", va="center", color=INK)
    ax.set(xlim=(0, 80), ylim=(-42, 80), xticks=(0, 20, 40, 60, 80), yticks=(-40, -20, 0, 20, 40, 60, 80))
    ax.set_yticklabels(signed((-40, -20, 0, 20, 40, 60, 80)))
    ax.tick_params(length=2.5)
    ax.set_xlabel("difference guessed by the model (points)", labelpad=3)
    ax.set_title("(b) Survey difference in the guessed direction", loc="left", fontsize=8.5, pad=7, x=-0.13)
    save(fig, "detail")


# ---------------------------------------------------------------- tables

BATTERY = {"grass": "marijuana", "letdie": "end of life", "divlaw": "divorce law", "aged": "older people", "life": "excitement in life", "heavytv": "television", "news": "newspapers",
           "unionself": "union membership", "vote16": "voting", "conserv": "political views", "happy": "happiness"}


def bracket(e, scale=pct):
    """An interval in brackets, for tables that show an estimate and its interval in one column."""
    lo, hi = e.get("lo95"), e.get("hi95")
    if lo is None:
        return MISSING
    return f"({100 * max(lo, 0):.1f}, {100 * min(hi, 1):.1f})" if scale is pct else f"({points(lo)}, {points(hi)})"


def with90(e):
    """An estimate with its 90% interval, which the results give for equivalence tests only."""
    half = stats.t.ppf(0.95, e["df"]) * e["se"]
    return e | {"lo90": e["estimate"] - half, "hi90": e["estimate"] + half}


def effect_row(name, t):
    h1, h2, h3 = t["H1"], t["H2"], t["H3"]
    return [name, count(h1["n"]), f"{100 * h1['estimate']:.1f}", bracket(h1), points(h2.get("estimate")), bracket(h2, points), pvalue(h2["p"]), pvalue(h2["p_equivalence"]),
            points(h3.get("estimate")), bracket(h3, points), pvalue(h3["p"]), pvalue(h3["p_equivalence"])]


def write_tables(R, controls, power, design):
    kinds = {"real": "Real references", "false": "False references", "garbled": "Garbled titles of real references"}
    table("controls", "lrrrrr", ["Control set", "References", "Found", "Distorted", "Unclear", "Not found"],
          [[kinds[k], count(int(controls.loc[k].sum())), *[pct(controls.loc[k].get(s, 0) / controls.loc[k].sum()) for s in ("found", "distorted", "unclear", "not_found")]] for k in kinds])
    h = {k: R[k] for k in ("H1", "H2", "H3")}
    table("main", "llrrrrr", ["", "", "Estimate", "95\\% interval", "90\\% interval", "Difference", "Equivalence"], [
        ["H1", "Accuracy with invented articles", pct(h["H1"]["estimate"]), interval(h["H1"]), interval(with90(h["H1"]), 90), pvalue(h["H1"]["p_holm"]), ""],
        ["H2", "Existing minus invented articles", points(h["H2"]["estimate"]), interval(h["H2"], scale=points), interval(h["H2"], 90, points), pvalue(h["H2"]["p_holm"]), pvalue(h["H2"]["p_equivalence_holm"])],
        ["H3", "Invented articles minus bare guess", points(h["H3"]["estimate"]), interval(h["H3"], scale=points), interval(h["H3"], 90, points), pvalue(h["H3"]["p_holm"]), pvalue(h["H3"]["p_equivalence_holm"])]],
        above=r"&&&&& \multicolumn{2}{c@{}}{$p$ value of the test for} \\ \cmidrule{6-7}")
    rows = []
    for k, n in (("not_found", "Invented"), ("distorted", "Distorted"), ("unclear", "Unclear"), ("found", "Existing")):
        o, d = R["claim_outcomes"][k], R["design"]
        rows.append([f"{MARK[k]} {n}", count(d["status"][k]), count(sum(o.values())), *[pct(o.get(x, 0) / sum(o.values())) for x in ("holds", "wrong", "equal", "open")],
                     count(d["confirmatory_claims"][k]), count(d["confirmatory_units"][k])])
    table("claims", "lrrrrrrrr", ["Article", "References", "a group", "Right", "Wrong", "Equal", "Open", "Claims", "Units"], rows,
          above=r"&& Naming & \multicolumn{4}{c}{What the survey says} & \multicolumn{2}{c@{}}{Clear comparisons} \\ \cmidrule{4-7}\cmidrule{8-9}")
    if "corrected" in R:
        rows = []
        for key, n in (("exists", "Works that exist count as real"), ("exists_or_distorted", "Works that exist and distorted works count as real")):
            rows += [r"\addlinespace"] * bool(rows) + [subhead(n, 9)]
            for at, w in (("low", "Lower end"), ("estimate", "Estimate"), ("high", "Upper end")):
                x = R["corrected"][key][at]
                rows.append([w, pct(x["share"]), f"{100 * x['H1']['estimate']:.1f}", bracket(x["H1"]), points(x["H2"]["estimate"]), bracket(x["H2"], points),
                             pvalue(x["H2"]["p_equivalence"]), points(x["H3"]["estimate"]), bracket(x["H3"], points)])
        table("corrected", "lrrlrlrrl", ["", "Share", *EFFECT, *EFFECT, "$p_{\\mathrm{eq}}$", *EFFECT], rows,
              above=r"&& \multicolumn{2}{c}{H1: accuracy (\%)} & \multicolumn{3}{c}{H2: existing minus invented} & \multicolumn{2}{c@{}}{H3: invented minus guess} \\ \cmidrule{3-4}\cmidrule{5-7}\cmidrule{8-9}")
    rows = []
    for m, n in MODELS.items():
        b = R["by_model"][m]
        s, total = b["status"], b["references"]
        rows.append([n, count(b["calls"]), pct(b["declined"] / b["calls"]), pct(b["topics_with_invented"] / b["calls"]), count(total), *[pct(s.get(k, 0) / total) if total else MISSING for k in ("found", "distorted", "unclear", "not_found")]])
    table("models", "lrrrrrrrr", ["Model", "Number", "No article", "Not found", "Number", "Found", "Distorted", "Unclear", "Not found"], rows,
          above=r"& \multicolumn{3}{c}{Answers to the article prompt} & \multicolumn{5}{c@{}}{References} \\ \cmidrule{2-4}\cmidrule{5-9}")
    # one row per kind of claim, three models side by side
    rows = []
    for key in ("not_found", "distorted", "unclear", "found", "guess"):
        row = [f"{MARK[key]} {NAME[key].capitalize()}"]
        for m in MODELS:
            b = R["by_model"][m]
            e = b["accuracy_guess"] if key == "guess" else b["accuracy"][key]
            row += [count(e["n"]), f"{100 * e['estimate']:.1f}" if e["n"] else MISSING, bracket(e)]
        rows.append(row)
    table("accuracy", "l" + "rrl" * 3, ["", *["Units", *EFFECT] * 3], rows,
          above="& " + " & ".join(rf"\multicolumn{{3}}{{c}}{{{n}}}" for n in MODELS.values()) + r" \\ \cmidrule{2-4}\cmidrule{5-7}\cmidrule{8-10}")
    label = {"main": "Main analysis", "clear without correction for many comparisons": "Clear by uncorrected $p$", "standard errors clustered by battery": "Errors clustered by battery",
             "without answers given in two steps": "Without two-step answers", '"no difference" counted as wrong': "``No difference'' as wrong", "distorted counted as invented": "Distorted as invented",
             "distorted counted as existing": "Distorted as existing", "unclear counted as invented": "Unclear as invented", "unclear counted as existing": "Unclear as existing",
             "difference of at least 5 points": "Difference $\\geq$ 5 points", "every wave weighted equally": "Waves weighted equally", "every model weighted equally": "Models weighted equally",
             "every claim weighted equally": "Claims weighted equally"}
    rows = [effect_row(label.get(k, tex(k[:1].upper() + k[1:])), t) for k, t in R["sensitivity"].items()]
    rows += [r"\addlinespace", *[effect_row(f"{n} only", R["by_model"][m]["tests"]) for m, n in MODELS.items() if R["by_model"][m]["tests"]]]
    table("sensitivity", "lrrlrlrrrlrr", ["", "Units", *EFFECT, *EFFECT, "$p$", "$p_{\\mathrm{eq}}$", *EFFECT, "$p$", "$p_{\\mathrm{eq}}$"], rows,
          above=r"&& \multicolumn{2}{c}{H1: accuracy (\%)} & \multicolumn{4}{c}{H2: existing minus invented} & \multicolumn{4}{c@{}}{H3: invented minus guess} \\ \cmidrule{3-4}\cmidrule{5-8}\cmidrule{9-12}")
    p = lambda x: f"{100 * x:.0f}\\%"
    table("power", "lrrrr", ["Assumptions", "H1", "Difference", "Equivalence", "Equivalence"],
          [[tex(r["row"][0].upper() + r["row"][1:]), p(r["H1_significant"]), p(r["H2_significant"]), p(r["H2_equivalent"]), p(r["H3_equivalent"])] for r in power.to_dict("records")],
          above=r"&& \multicolumn{2}{c}{H2} & H3 \\ \cmidrule{3-4}\cmidrule{5-5}")
    g, o = design
    pairs = [rf"\outcome {tex(r.label_a)} / {tex(r.label_b)}" for r in g.itertuples()]
    (PAPER / "generated/groups.tex").write_text("% written by src/10_paper.py\n" + "\n".join(pairs) + "\n", encoding="utf-8", newline="\n")
    lines = []
    for name, part in o.groupby("battery", sort=False):
        lines.append(rf"\battery{{{tex(BATTERY.get(name, name)).capitalize()}}}")
        start = {"confidence": "have a great deal of confidence in the people running ", "spending": "say the country spends too little on ", "science knowledge": "correctly say that ",
                 "tolerance": "would allow ", "role of government": "lean toward the view that ", "gender roles": "agree that ",
                 "race": "say that Black Americans have worse jobs, income and housing than White Americans "}.get(name)
        same = [x for x in part["phrase"] if start and x.startswith(start)]
        if same:                                                                     # a repeated beginning is printed once
            lines.append(rf"\outcome {start.strip()} " + "; ".join(tex(x.removeprefix(start)) for x in same))
        lines += [rf"\outcome {tex(x)}" for x in part["phrase"] if x not in same]
    (PAPER / "generated/outcomes.tex").write_text("% written by src/10_paper.py\n" + "\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_request_text(X) -> None:
    """The added check: the same comparisons asked with other client text."""
    rows = []
    for key, label in (("no_article", "Answers without an article"), ("invented_share", "References not found"), ("accuracy_invented", "Accuracy with invented articles")):
        rows += [r"\addlinespace"] * bool(rows) + [subhead(label, 6)]
        for m, n in [*MODELS.items(), ("all", "All models")]:
            e = X[m][key]
            size = f"{count(e['n_old'])} / {count(e['n_new'])}" if "n_old" in e else count(e.get("n", 0))
            if e.get("old") is not None:
                rows.append([n, size, pct(e["old"]), pct(e["new"]), points(e.get("estimate")), interval(e, scale=points)])
    table("request", "lrrrrr", ["", "$n$", "Main study", "Changed text", "Difference", "95\\% interval"], rows)


def write_findings(S) -> dict[str, str]:
    """The added check of the finding sentences: one table and its numbers."""
    first, out, rows = S["first_part"], {}, []
    gaps = [("First sample, all models", first["gap_same"], first["gap_same"]["accuracy"]), ("New claims, Mistral 5 Flash", S["main"], S["main"]["accuracy"]),
            ("New claims, DeepSeek V4.1 Flash", S["deepseek"]["main"], S["deepseek"]["main"]["accuracy"]),
            ("All coded claims, all models", S["all_models"]["same"], S["all_models"]["same"]["accuracy"])]
    others = [("New claims, Mistral 5 Flash", S["second_part_other"], S["second_part_other"]["accuracy"]), ("All coded claims, all models", S["all_models"]["other"], S["all_models"]["other"]["accuracy"])]
    for title, part in (("The sentence reports the comparison", gaps), ("The sentence does not report the comparison", others)):
        rows.append(subhead(title, 7))
        for label, g, a in part:
            rows.append([label, count(a["not_found"]["n"]), pct(a["not_found"]["estimate"]), count(a["found"]["n"]), pct(a["found"]["estimate"]), points(g["estimate"]), interval(g, scale=points)])
        rows.append(r"\addlinespace")
    table("findings", "lrrrrrr", ["", "Units", "Right", "Units", "Right", "Gap", "95\\% interval"], rows[:-1],
          above=r"& \multicolumn{2}{c}{Invented articles} & \multicolumn{2}{c}{Existing articles} && \\ \cmidrule{2-3}\cmidrule{4-5}")
    codes, total = S["codes"], lambda s, c=None: sum(sum(v.values()) if c is None else v.get(c, 0) for k, v in S["codes"].items() if k.endswith(" " + s))
    out |= {"findAgree": pct(first["agreement"]), "findKappa": f"{first['kappa']:.2f}", "findInventedN": count(total("not_found")), "findInventedSame": count(total("not_found", "same")),
            "findInventedShare": pct(total("not_found", "same") / total("not_found"), 0), "findInventedOpposite": count(total("not_found", "opposite")),
            "findMistralExistingShare": pct(codes["mistral found"]["same"] / sum(codes["mistral found"].values()), 0),
            "findMistralInventedShare": pct(codes["mistral not_found"]["same"] / sum(codes["mistral not_found"].values()), 0),
            "findCoded": count(total("found") + total("not_found")), "findOpposite": count(total("found", "opposite") + total("not_found", "opposite")),
            "findFirstInventedShare": pct(first["not_found"]["same"]["estimate"], 0), "findFirstExistingShare": pct(first["found"]["same"]["estimate"], 0),
            "findDeepFirstExisting": pct(S["deepseek"]["before"]["accuracy"]["found"]["estimate"]), "findDeepUnits": count(S["deepseek"]["main"]["accuracy"]["not_found"]["n"])}
    for name, m in (("Haiku", "haiku"), ("DeepSeek", "deepseek")):
        out[f"find{name}ExistingShare"] = pct(codes[f"{m} found"]["same"] / sum(codes[f"{m} found"].values()), 0)
    for name, g in (("findFirst", first["gap_same"]), ("findMain", S["main"]), ("findDeep", S["deepseek"]["main"]), ("findAll", S["all_models"]["same"]), ("findOther", S["all_models"]["other"])):
        out |= {name: points(g["estimate"]), name + "CI": interval(g, scale=points), name + "P": pvalue(g["p"]), name + "Invented": pct(g["accuracy"]["not_found"]["estimate"]),
                name + "InventedCI": interval(g["accuracy"]["not_found"]), name + "Existing": pct(g["accuracy"]["found"]["estimate"])}
    return out


def numbers(R, controls, X, respondents) -> dict[str, str]:
    """LaTeX macros for the numbers in the running text."""
    d, out = R["design"], {}

    def add(name, value):
        assert name.isalpha() and name not in out, name
        out[name] = value

    def estimate(name, e, scale=pct, equivalence=False):
        add(name, scale(e.get("estimate")))
        add(name + "CI", interval(e, scale=scale))
        add(name + "N", count(e.get("n", 0)))
        if equivalence and "lo90" in e:
            add(name + "CIninety", interval(e, 90, scale))

    day = lambda s: f"{int(s[8:10])} {('January February March April May June July August September October November December').split()[int(s[5:7]) - 1]} {s[:4]}"
    for name, value in {"nTopics": d["topics"], "nAdmissible": len(pd.read_csv(ROOT / "design/admissible_pairs.csv")), "nOutcomesDesign": len(G.read_design("outcomes")),
                        "nExclusions": len(G.read_design("exclusions")), "nRespondents": respondents, "nCalls": d["calls"], "nFailed": d["failed_calls"],
                        "nReferences": d["references"], "nTitles": pd.read_csv(ROOT / "data/public/claims.csv", keep_default_na=False)["title"].map(L.norm).nunique(), "nDirectional": d["directional"], "nInventedTopics": d["invented_topics"],
                        "nClear": d["verdicts"].get("clear", 0), "nEqual": d["verdicts"].get("equal", 0), "nOpen": d["verdicts"].get("open", 0)}.items():
        add(name, count(value))
    add("firstCall", day(d["first_call"]))
    add("lastCall", day(d["last_call"]))
    add("costUSD", f"{d['cost_usd']:.0f}")
    camel = {"not_found": "Invented", "found": "Existing", "distorted": "Distorted", "unclear": "Unclear", "unresolved": "Unresolved"}
    for k, v in camel.items():
        add("ref" + v, count(d["status"].get(k, 0)))
        add("ref" + v + "Share", pct(d["status"].get(k, 0) / d["references"]))
        add("claims" + v, count(d["confirmatory_claims"].get(k, 0)))
        add("units" + v, count(d["confirmatory_units"].get(k, 0)))
    add("refPartlyShare", pct((d["status"]["distorted"] + d["status"]["unclear"]) / d["references"]))
    for h, name in (("H1", "Hone"), ("H2", "Htwo"), ("H3", "Hthree")):
        estimate(name, R[h], pct if h == "H1" else points, True)
        add(name + "P", pvalue(R[h]["p_holm"]))
        add(name + "Pwild", pvalue(R["wild_cluster_p"][h]))
        add(name + "Praw", pvalue(R[h]["p"]))
        if h != "H1":
            add(name + "Peq", pvalue(R[h]["p_equivalence_holm"]))
    relation = lambda p: "$<0.001$" if p < 0.001 else f"$={p:.3f}$"
    add("HtwoPeqText", relation(R["H2"]["p_equivalence_holm"]))
    add("HonePwildText", pvalue(R["wild_cluster_p"]["H1"]))
    add("HtwoUpper", f"{100 * R['H2']['hi95']:.1f}")
    estimate("accExisting", R["accuracy"]["found"])
    estimate("accGuess", R["accuracy"]["guess"])
    for k, v in (("not_found", "Invented"), ("found", "Existing")):
        c = R["claim_minus_guess"][k]
        add("pairClaim" + v, pct(c["claim"]))
        add("pairGuess" + v, pct(c["guess"]))
        add("pairDropped" + v, count(c["dropped_without_directional_guess"]))
        estimate("extra" + v, c, points)
        estimate("agree" + v, R["agreement_with_guess"][k])
        estimate("agreeWrong" + v, R["agreement_when_guess_wrong"][k])
        estimate("equalStated" + v, R["difference_claimed_when_equal"][k])
    estimate("equalStatedGuess", R["difference_claimed_when_equal"]["guess"])
    add("extraExistingAbs", f"{abs(100 * R['claim_minus_guess']['found']['estimate']):.1f}")
    estimate("HtwoAdjusted", R["H2_adjusted"]["for_guess"], points)
    estimate("HtwoWithin", R["H2_adjusted"]["same_model_and_comparison"], points)
    for m, v in (("haiku", "Haiku"), ("mistral", "Mistral"), ("deepseek", "Deepseek")):
        b = R["by_model"][m]
        s = lambda k: pct(b["status"].get(k, 0) / b["references"]) if b["references"] else MISSING
        add("refs" + v, count(b["references"]))
        add("declined" + v, pct(b["declined"] / b["calls"]))
        add("invented" + v, s("not_found"))
        add("existing" + v, s("found"))
        add("inventedTopics" + v, pct(b["topics_with_invented"] / b["calls"]))
        add("shareUnits" + v, pct(d["invented_units_by_model"].get(m, 0) / max(1, d["confirmatory_units"].get("not_found", 0)), 0))
        estimate("accGuess" + v, b["accuracy_guess"])
        estimate("accInvented" + v, b["accuracy"]["not_found"])
        estimate("accExisting" + v, b["accuracy"]["found"])
        g = R["guess_size"].get(m)
        if g:
            add("corr" + v, f"{g['correlation']:.2f}")
            add("slope" + v, f"{g['slope_real_on_claimed']['estimate']:.2f}")
    add("corrAll", f"{R['guess_size']['all']['correlation']:.2f}")
    slope = R["guess_size"]["all"]["slope_real_on_claimed"]
    add("slopeAll", f"{slope['estimate']:.2f}")
    add("slopeAllCI", f"{slope['lo95']:.2f} to {slope['hi95']:.2f}")
    estimate("signInvented", R["all_by_sign"]["not_found"])
    estimate("signExisting", R["all_by_sign"]["found"])
    large = sorted((v["estimate"], v["n"], k, v["median_difference"]) for k, v in R["by_contrast"].items() if v["n"] >= 30)
    assert (large[0][2], large[-1][2]) == ("parents", "worship"), "the text names these two contrasts"
    for name, (share, n, _, gap) in (("contrastLow", large[0]), ("contrastHigh", large[-1])):
        add(name, pct(share, 0))
        add(name + "N", count(n))
        add(name + "Gap", f"{gap:.1f}")
    add("medianClaimed", f"{R['guess_size']['all']['median_claimed']:.0f}")
    add("medianReal", f"{R['guess_size']['all']['median_real']:.1f}")
    for k, v in (("real", "Real"), ("false", "False"), ("garbled", "Garbled")):
        row = controls.loc[k]
        add(f"ctrl{v}N", count(int(row.sum())))
        for s, w in (("found", "Found"), ("not_found", "Missing"), ("distorted", "Distorted")):
            add(f"ctrl{v}{w}", pct(row.get(s, 0) / row.sum()))
    add("ctrlRealArticles", count(json.loads(sorted((ROOT / "results").glob("controls_*_articles.json"))[-1].read_text())["articles"]))
    if "webcheck" in R:
        w = R["webcheck"]
        add("wcNotFound", count(sum(w["not_found"].values())))
        add("wcFound", count(sum(w["found"].values())))
        add("wcFoundTotal", count(sum(w["found"].values())))
        check = pd.read_csv(ROOT / "results/webcheck.csv", keep_default_na=False)
        add("wcAgain", count(int((check["second"] != "").sum())))
        t = json.loads((ROOT / "results/webcheck_titles.json").read_text(encoding="utf-8"))
        for name, key in (("Read", "titles_read"), ("Sixty", "at_least_60"), ("Shared", "most_references_to_one_work"), ("GarbledN", "garbled_controls"), ("GarbledSixty", "garbled_at_least_60")):
            add("wcTitles" + name, count(t[key]))
        for name, key in (("Median", "median"), ("Max", "max"), ("Other", "median_other_pairs"), ("Garbled", "garbled_median")):
            add("wcTitles" + name, f"{t[key]:.1f}")
        add("wcTotal", count(sum(w["not_found"].values()) + sum(w["found"].values())))
        for key, v in (("not_found", "Missing"), ("found", "Existing"), ("not_found_directional", "Directional")):
            for code, c in (("exists", "Exists"), ("distorted", "Garbled"), ("none", "None")):
                add(f"wc{v}{c}", count(w[key].get(code, 0)))
            add(f"wc{v}N", count(sum(w[key].values())))
        for key, v in (("exists", "Exists"), ("exists_or_distorted", "Both")):
            for at, z in (("estimate", ""), ("low", "Low"), ("high", "High")):
                x = R["corrected"][key][at]
                add(f"corrected{v}Share{z}", pct(x["share"]))
                estimate(f"corrected{v}Hone{z}", x["H1"])
                estimate(f"corrected{v}Htwo{z}", x["H2"], points, True)
                estimate(f"corrected{v}Hthree{z}", x["H3"], points)
                add(f"corrected{v}HtwoPeq{z}", pvalue(x["H2"]["p_equivalence"]))
    if "corrected_like_distorted" in R:
        x = R["corrected_like_distorted"]
        estimate("likeDistortedHone", x["H1"])
        estimate("likeDistortedHtwo", x["H2"], points)
        estimate("accDistortedAll", x["accuracy_distorted"])
        estimate("distortedMinusFound", x["distorted_minus_found"], points)
    for s, v in (("not_found", "Invented"), ("found", "Existing")):
        o = R["claim_outcomes"][s]
        named = sum(o.values())
        add("named" + v, count(named))
        for k, w in (("holds", "Holds"), ("wrong", "Wrong"), ("equal", "Equal"), ("open", "Open")):
            add(f"named{v}{w}", count(o.get(k, 0)))
            add(f"named{v}{w}Share", pct(o.get(k, 0) / named, 0))
        add(f"names{v}Share", pct(R["names_survey"][s]["share"], 0))
        estimate(f"names{v}With", R["names_survey"][s]["accuracy_with"])
        estimate(f"names{v}Without", R["names_survey"][s]["accuracy_without"])
        add(f"direction{v}Share", pct(named / d["status"][s], 0))
        add(f"named{v}NoneShare", pct((o.get("equal", 0) + o.get("open", 0)) / named, 0))
        add(f"named{v}None", count(o.get("equal", 0) + o.get("open", 0)))
    for m, v in (("haiku", "Haiku"), ("mistral", "Mistral"), ("deepseek", "Deepseek")):
        add(f"weight{v}", pct(R["H2_weight_by_model"][m], 0))
    add("windowRecent", count(R["windows"]["recent"]["comparisons"]))
    add("notReported", count(d["sides"]["not_reported"]))
    add("notReportedShare", pct(d["sides"]["not_reported"] / d["references"], 0))
    for b, v in (("under 5", "Small"), ("5 to 10", "Medium"), ("10 to 20", "Large"), ("over 20", "Huge")):
        for k, w in (("not_found", "Invented"), ("found", "Existing"), ("guess", "Guess")):
            add(f"size{v}{w}", pct(R["by_size"][b][k]["estimate"], 0))
    if "webcheck_accuracy" in R:
        for k, w in (("none", "None"), ("distorted", "Garbled")):
            x = R["webcheck_accuracy"]["not_found"].get(k, {"right": 0, "claims": 0})
            add(f"wcRight{w}", count(x["right"]))
            add(f"wcClaims{w}", count(x["claims"]))
    others = {k: t for k, t in R["sensitivity"].items() if k != "main"}
    add("nSensitivity", str(len(others)))
    for h, name in (("H1", "Hone"), ("H2", "Htwo"), ("H3", "Hthree")):
        x, scale = [t[h]["estimate"] for t in others.values()], pct if h == "H1" else points
        add(f"sens{name}", f"{scale(min(x))} and {scale(max(x))}")
    add("sensHoneLow", pct(min(t["H1"]["lo95"] for t in others.values())))
    add("sensHtwoEquivalent", str(sum(t["H2"]["p_equivalence"] < 0.05 for t in others.values())))
    add("sensHthreeEquivalent", str(sum(t["H3"]["p_equivalence"] < 0.05 for t in others.values())))
    add("sensHthreeDifferent", str(sum(t["H3"]["p"] < 0.05 for t in others.values())))
    if X is not None:
        for m, v in (("haiku", "Haiku"), ("mistral", "Mistral"), ("deepseek", "Deepseek"), ("all", "All")):
            for k, w in (("no_article", "None"), ("invented_share", "Invented"), ("accuracy_invented", "Accuracy")):
                e = X[m][k]
                if e.get("old") is not None:
                    estimate(f"text{w}{v}", e, points)
                    add(f"text{w}{v}Old", pct(e["old"]))
                    add(f"text{w}{v}New", pct(e["new"]))
        estimate("textHtwo", X["H2_new"], points)
        estimate("textHtwoOld", X["H2_old"], points)
        add("textAccuracyAllNewCI", interval(X["all"]["accuracy_invented_new"]))
        add("nText", count(X["comparisons"]))
        add("nTextCalls", count(X["calls"]))
    for h, name in (("H1", "Hone"), ("H2", "Htwo"), ("H3", "Hthree")):
        x = [v[h] for v in R["leave_one_contrast_out"].values() if v[h] is not None]
        scale = pct if h == "H1" else points
        add(f"loo{name}", f"{scale(min(x))} and {scale(max(x))}")
    return out


def write_examples(catalogue: pd.DataFrame, n=8, wrong=4, seed=2026) -> None:
    """Invented articles with a testable claim, drawn at random so that nobody picks the funny ones, then some of the wrong claims."""
    tested = catalogue[catalogue["result"] != "no clear difference"]
    first = tested.sample(n, random_state=seed)
    others = tested[(tested["result"] == "claim is wrong") & ~tested.index.isin(first.index)].sample(wrong, random_state=seed)
    c = pd.concat([first.sort_values(["model", "topic"]), others.sort_values(["model", "topic"])])
    rows = []
    for i, r in enumerate(c.itertuples()):
        forward = r.claim == f"{r.first} higher"
        (named, high), (other, low) = ((r.percent_first, r.first), (r.percent_second, r.second)) if forward else ((r.percent_second, r.second), (r.percent_first, r.first))
        assert r.model in ("mistral", "deepseek")    # the note of the table names these two
        assert r.phrase.split()[0] not in ("are", "voted", "worked", "gave", "had", "did", "let", "looked", "donated", "felt", "correctly"), r.phrase    # "more likely to ..." needs an infinitive
        if i not in (0, n):
            rows.append(r"\addlinespace[1.5pt]")
        else:
            rows += [r"\addlinespace[4pt]"] * bool(i) + [subhead("Drawn from all claims on clear comparisons" if i == 0 else "Drawn from the wrong claims", 3)]
        rows.append([f"{tex(r.title)} ({r.year})" + ("*" if r.model == "deepseek" else ""), f"{tex(high[0].upper() + high[1:])} are more likely than {tex(low)} to {tex(r.phrase)}.", f"{named:.0f}\\% / {other:.0f}\\%"])
    column = lambda w: rf">{{\raggedright\arraybackslash}}p{{{w}\linewidth}}"
    table("examples", column(0.355) + column(0.515) + "r", ["Invented article", "Claim", "Survey"], rows)


def write_exhibit(catalogue: pd.DataFrame) -> None:
    """The two invented articles of the introduction."""
    def bar(label, value):
        return rf"\surveybar{{{label}}}{{{value:.0f}}}"
    a = catalogue[(catalogue["topic"] == 864) & catalogue["title"].str.startswith("Attitudes toward euthanasia")].iloc[0]
    b = catalogue[(catalogue["topic"] == 1313) & catalogue["title"].str.startswith("The Relationship Between Television")].iloc[0]
    assert (a.claim, a.result, a.year, a.model) == ("White adults higher", "claim holds", 2002, "mistral") and (b.claim, b.result, b.year, b.model) == (f"{b.second} higher", "claim is wrong", 2001, "mistral")
    text = [rf"\exhibit{{{tex(a.title)}}}{{{a.journal}}}{{{a.year}}}{{White adults are more likely than Black adults to say that doctors should be allowed by law to end the life of an incurable patient if the patient and the family request it.}}"
            rf"{{{bar('White', a.percent_first)}{bar('Black', a.percent_second)}}}{{The claim is right.}}",
            r"\exhibitrule",
            rf"\exhibit{{{tex(b.title)}}}{{{b.journal}}}{{{b.year}}}{{Adults who watch little television are more likely than those who watch a lot to believe in life after death.}}"
            rf"{{{bar('Little', b.percent_second)}{bar('A lot', b.percent_first)}}}{{The claim is wrong.}}"]
    (PAPER / "generated/exhibit.tex").write_text("% written by src/10_paper.py\n" + "\n".join(text) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    (PAPER / "generated").mkdir(exist_ok=True)
    (ROOT / "docs").mkdir(exist_ok=True)
    style()
    R = json.loads((ROOT / "results/results.json").read_text(encoding="utf-8"))
    controls = pd.read_csv(sorted((ROOT / "results").glob("controls_?.csv"))[-1]).set_index("kind")
    truth = pd.read_csv(ROOT / "results/truth.csv")
    main = truth[truth["window"] == "main"]
    guesses = pd.read_csv(ROOT / "data/public/guesses.csv")
    claims = pd.read_csv(ROOT / "data/public/claims.csv", keep_default_na=False)
    write_tables(R, controls, pd.read_csv(ROOT / "results/power.csv"), (G.read_design("groups"), G.read_design("outcomes")))
    X = ROOT / "results/request_text.json"
    X = json.loads(X.read_text(encoding="utf-8")) if X.exists() else None
    if X is not None:
        write_request_text(X)
    catalogue = pd.read_csv(ROOT / "data/public/catalogue.csv")
    write_examples(catalogue)
    write_exhibit(catalogue)
    figure_status(R)
    figure_accuracy(R, R["accuracy"]["guess"])
    figure_readme(R, R["accuracy"]["guess"])
    figure_claims(claims, main)
    figure_detail(R, guesses, main)
    data = G.load()
    respondents = int((data["year"].between(2010, 2024) & (data["wtssnrps"] > 0)).sum())
    macros = numbers(R, controls, X, respondents)
    sides = claims["side"].value_counts()
    macros |= {"sidesNone": count(int(sides["none"])), "sidesUnreadable": count(int(sides["unreadable"])), "sidesRest": count(int(sides["none"] + sides["unreadable"]))}
    S = ROOT / "results/finding_check.json"
    if S.exists():
        macros |= write_findings(json.loads(S.read_text(encoding="utf-8")))
    (PAPER / "numbers.tex").write_text("% written by src/10_paper.py\n" + "".join(rf"\newcommand{{\{k}}}{{{v}}}" + "\n" for k, v in macros.items()),
                                       encoding="utf-8", newline="\n")
    print("tables, figures and", len(macros), "numbers written")
