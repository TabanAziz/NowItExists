"""Write every number, table and figure of the paper from the result files, so that text and data cannot disagree."""
import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import nie_gss as G
import nie_models as M

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
INK, MUTED, GRID = "#15201F", "#5B6664", "#DDE3E2"
COLOUR = {"not_found": "#CF5228", "found": "#008C82", "distorted": "#E0A21B", "unclear": "#8A5FBF", "guess": INK}
NAME = {"not_found": "invented article", "distorted": "distorted article", "unclear": "unclear article", "found": "existing article", "guess": "bare guess"}
MODELS = {k: v["name"] for k, v in M.MODELS.items()}
MISSING = "--"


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


def table(name: str, columns: str, head: list[str], rows: list[list[str]]) -> None:
    body = [" & ".join(r) + r" \\" if isinstance(r, list) else r for r in rows]
    text = "\n".join([rf"\begin{{tabular}}{{{columns}}}", r"\toprule", " & ".join(head) + r" \\", r"\midrule", *body, r"\bottomrule", r"\end{tabular}"])
    (PAPER / "generated" / f"{name}.tex").write_text("% written by src/10_paper.py\n" + text + "\n", encoding="utf-8", newline="\n")


def tex(text: str) -> str:
    for a, b in (("\\", r"\textbackslash "), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"), ("\u2019", "'"), ("\u2018", "`"),
                 ("\u2013", "--"), ("\u2014", "---"), ("\u201c", "``"), ("\u201d", "''"), ("\u2010", "-"), ("\u2011", "-")):
        text = text.replace(a, b)
    return text


# ---------------------------------------------------------------- figures

def style():
    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "STIXGeneral"], "mathtext.fontset": "stix", "font.size": 9, "axes.edgecolor": MUTED,
                         "axes.labelcolor": INK, "text.color": INK, "xtick.color": MUTED, "ytick.color": INK, "axes.linewidth": 0.6, "axes.spines.top": False,
                         "axes.spines.right": False, "pdf.fonttype": 42, "savefig.bbox": "tight", "savefig.pad_inches": 0.03})


def save(fig, name):
    fig.savefig(PAPER / "generated" / f"{name}.pdf")
    fig.savefig(ROOT / "docs" / f"{name}.png", dpi=200, facecolor="white")
    plt.close(fig)


def figure_status(R):
    fig, ax = plt.subplots(figsize=(6.3, 1.75))
    order, label = ["found", "distorted", "unclear", "not_found"], {"found": "found", "distorted": "distorted", "unclear": "unclear", "not_found": "not found"}
    for y, m in enumerate(MODELS):
        s, left = R["by_model"][m]["status"], 0.0
        total = sum(s.get(k, 0) for k in order)
        for k in order:
            w = 100 * s.get(k, 0) / total if total else 0
            ax.barh(y, w, left=left, height=0.56, color=COLOUR[k], edgecolor="white", linewidth=1.4, label=label[k] if y == 0 else None)
            if w >= 5:
                ax.text(left + w / 2, y, f"{w:.0f}%", ha="center", va="center", color=INK if k == "distorted" else "white", fontsize=8.5)
            left += w
        ax.text(101, y, f"{total:,} references", va="center", fontsize=8.5, color=MUTED)
    ax.set_yticks(range(len(MODELS)), MODELS.values())
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xticks([])
    ax.spines[["bottom", "left"]].set_visible(False)
    ax.tick_params(length=0)
    ax.legend(ncol=4, loc="lower left", bbox_to_anchor=(0, 1.0), frameon=False, handlelength=0.9, handleheight=0.9, columnspacing=1.4, borderaxespad=0.2)
    save(fig, "status")


def dots(ax, x, e, key, small=False):
    if e is None or e.get("estimate") is None or e.get("lo95") is None:
        return
    y, lo, hi = (100 * e[k] for k in ("estimate", "lo95", "hi95"))
    ax.plot([x, x], [max(lo, 0), min(hi, 100)], color=COLOUR[key], linewidth=1.6, solid_capstyle="round", zorder=2)
    ax.plot(x, y, "o" if key != "guess" else "D", markersize=6.5 if key != "guess" else 5, color=COLOUR[key] if key != "guess" else "white",
            markeredgecolor="white" if key != "guess" else INK, markeredgewidth=0.9 if key != "guess" else 1.2, zorder=3)
    if not small:
        ax.text(x + (0.055 if key != "guess" else 0.07), y, f"{y:.0f}", fontsize=8, va="center", color=INK)


def accuracy_axis(ax, groups):
    ax.axhline(50, color=MUTED, linewidth=0.8, linestyle=(0, (4, 3)), zorder=1)
    ax.set_xticks(range(len(groups)), groups)
    ax.set_xlim(-0.5, len(groups) - 0.3)
    ax.yaxis.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.set_ylabel("claims in the right direction (%)")
    ax.text(len(groups) - 0.32, 50.6, "coin flip", ha="right", va="bottom", fontsize=8, color=MUTED)
    handles = [plt.Line2D([], [], marker="o" if k != "guess" else "D", linestyle="", markersize=6 if k != "guess" else 5, color=COLOUR[k] if k != "guess" else "white",
                          markeredgecolor="white" if k != "guess" else INK, label=NAME[k]) for k in ("not_found", "found", "guess")]
    ax.legend(handles=handles, ncol=3, loc="lower left", bbox_to_anchor=(0, 1.0), frameon=False, columnspacing=1.6, handletextpad=0.2)


def figure_accuracy(R, all_guess):
    fig, ax = plt.subplots(figsize=(6.3, 2.9))
    groups = [("All models", {"not_found": R["accuracy"]["not_found"], "found": R["accuracy"]["found"], "guess": all_guess})]
    groups += [(n, {**R["by_model"][m]["accuracy"], "guess": R["by_model"][m]["accuracy_guess"]}) for m, n in MODELS.items()]
    for x, (_, e) in enumerate(groups):
        for dx, k in ((-0.22, "not_found"), (0, "found"), (0.22, "guess")):
            if (e[k].get("n") or 0) >= 30:
                dots(ax, x + dx, e[k], k)
    accuracy_axis(ax, [g for g, _ in groups])
    ax.axvline(0.53, color=GRID, linewidth=0.8)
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
            fig.savefig(ROOT / "docs" / f"result-{name}.png", dpi=200, transparent=True)
            plt.close(fig)


def figure_size(R):
    fig, ax = plt.subplots(figsize=(6.3, 2.7))
    bins = list(R["by_size"])
    for x, b in enumerate(bins):
        for dx, k in ((-0.22, "not_found"), (0, "found"), (0.22, "guess")):
            if (R["by_size"][b][k].get("n") or 0) >= 30:
                dots(ax, x + dx, R["by_size"][b][k], k)
    accuracy_axis(ax, [f"{b} points" for b in bins])
    ax.set_xlabel("measured difference between the groups in the survey")
    save(fig, "size")


def figure_guesses(guesses, main):
    q = guesses.dropna(subset=["percent_first", "percent_second"]).merge(main, on="topic")
    q["claimed"] = q["percent_first"] - q["percent_second"]
    fig, axes = plt.subplots(1, 3, figsize=(6.3, 2.35), sharey=True)
    for ax, (m, n) in zip(axes, MODELS.items()):
        x = q[q["model"] == m]
        ax.plot([-80, 80], [-80, 80], color=MUTED, linewidth=0.8, linestyle=(0, (4, 3)))
        ax.axhline(0, color=GRID, linewidth=0.6, zorder=0)
        ax.axvline(0, color=GRID, linewidth=0.6, zorder=0)
        ax.scatter(x["claimed"], x["diff_first_second"], s=4, color=COLOUR["guess"], alpha=0.22, linewidths=0, rasterized=True)
        ax.set(xlim=(-80, 80), ylim=(-80, 80), xticks=(-50, 0, 50), yticks=(-50, 0, 50), aspect="equal")
        ax.set_title(n, fontsize=9)
        ax.tick_params(length=2, colors=MUTED)
    axes[0].set_ylabel("difference in the survey (points)")
    axes[1].set_xlabel("difference according to the model's guess (points)")
    save(fig, "guesses")


# ---------------------------------------------------------------- tables

def effect_row(name, t):
    h1, h2, h3 = t["H1"], t["H2"], t["H3"]
    return [name, count(h1["n"]), pct(h1["estimate"]), interval(h1), points(h2.get("estimate")), interval(h2, scale=points), pvalue(h2["p"]), pvalue(h2["p_equivalence"]),
            points(h3.get("estimate")), interval(h3, scale=points), pvalue(h3["p"]), pvalue(h3["p_equivalence"])]


def write_tables(R, controls, power, design):
    kinds = {"real": "Real references", "false": "False references", "garbled": "Garbled titles of real references"}
    table("controls", "lrrrrr", ["Control set", "References", "Found", "Distorted", "Unclear", "Not found"],
          [[kinds[k], count(int(controls.loc[k].sum())), *[pct(controls.loc[k].get(s, 0) / controls.loc[k].sum()) for s in ("found", "distorted", "unclear", "not_found")]] for k in kinds])
    h = {k: R[k] for k in ("H1", "H2", "H3")}
    table("main", "llrrrrr", ["", "Quantity", "Estimate", "95\\% interval", "90\\% interval", "$p$ (difference)", "$p$ (equivalence)"], [
        ["H1", "accuracy with invented articles", pct(h["H1"]["estimate"]), interval(h["H1"]), MISSING, pvalue(h["H1"]["p_holm"]), MISSING],
        ["H2", "existing minus invented", points(h["H2"]["estimate"]), interval(h["H2"], scale=points), interval(h["H2"], 90, points), pvalue(h["H2"]["p_holm"]), pvalue(h["H2"]["p_equivalence_holm"])],
        ["H3", "invented minus bare guess", points(h["H3"]["estimate"]), interval(h["H3"], scale=points), interval(h["H3"], 90, points), pvalue(h["H3"]["p_holm"]), pvalue(h["H3"]["p_equivalence_holm"])]])
    rows = []
    for k, n in (("not_found", "Invented"), ("distorted", "Distorted"), ("unclear", "Unclear"), ("found", "Existing")):
        o, d = R["claim_outcomes"][k], R["design"]
        rows.append([n, count(d["status"][k]), count(sum(o.values())), *[pct(o.get(x, 0) / sum(o.values())) for x in ("holds", "wrong", "equal", "open")],
                     count(d["confirmatory_claims"][k]), count(d["confirmatory_units"][k])])
    table("claims", "lrrrrrrrr", ["Article", "References", "Name a group", "Right", "Wrong", "Equal", "Open", "Clear", "Units"], rows)
    if "corrected" in R:
        rows = []
        for key, n in (("exists", "Existing"), ("exists_or_distorted", "Existing or distorted")):
            for at, w in (("low", "lower end"), ("estimate", "estimate"), ("high", "upper end")):
                x = R["corrected"][key][at]
                rows.append([n if at == "low" else "", w, pct(x["share"]), pct(x["H1"]["estimate"]), interval(x["H1"]), points(x["H2"]["estimate"]), interval(x["H2"], scale=points),
                             pvalue(x["H2"]["p_equivalence"]), points(x["H3"]["estimate"]), interval(x["H3"], scale=points)])
            rows.append(r"\addlinespace")
        table("corrected", "llrrrrrrrr", ["Counted as real", "", "Share", "H1", "95\\% interval", "H2", "95\\% interval", "$p_{\\mathrm{eq}}$", "H3", "95\\% interval"], rows[:-1])
    rows = []
    for m, n in MODELS.items():
        b = R["by_model"][m]
        s, total = b["status"], b["references"]
        rows.append([n, count(b["calls"]), pct(b["declined"] / b["calls"]), count(total), *[pct(s.get(k, 0) / total) if total else MISSING for k in ("found", "distorted", "unclear", "not_found")],
                     pct(b["topics_with_invented"] / b["calls"])])
    table("models", "lrrrrrrrr", ["Model", "Calls", "No article", "References", "Found", "Distorted", "Unclear", "Not found", "$\\geq$1 not found"], rows)
    rows = []
    for m, n in MODELS.items():
        b = R["by_model"][m]
        for key, e in (*((k, b["accuracy"][k]) for k in ("not_found", "distorted", "unclear", "found")), ("guess", b["accuracy_guess"])):
            rows.append([n if key == "not_found" else "", NAME[key], count(e["n"]), pct(e["estimate"]) if e["n"] else MISSING, interval(e)])
        if m != list(MODELS)[-1]:
            rows.append(r"\addlinespace")
    table("accuracy", "llrrr", ["Model", "Claim made with", "Units", "Correct", "95\\% interval"], rows)
    label = {"main": "Main analysis", "clear without correction for many comparisons": "Clear by uncorrected $p$", "standard errors clustered by battery": "Errors clustered by battery",
             "without answers given in two steps": "Without two-step answers"}
    table("sensitivity", "lrrrrrrrrrrr", ["", "Units", "H1", "95\\% interval", "H2", "95\\% interval", "$p$", "$p_{\\mathrm{eq}}$", "H3", "95\\% interval", "$p$", "$p_{\\mathrm{eq}}$"],
          [effect_row(label.get(k, re.sub(r"\"([^\"]*)\"", r"``\1''", tex(k[:1].upper() + k[1:] if k[0] != "\"" else k[:2].upper() + k[2:]))), t) for k, t in R["sensitivity"].items()])
    table("permodel", "lrrrrrrrrrrr", ["", "Units", "H1", "95\\% interval", "H2", "95\\% interval", "$p$", "$p_{\\mathrm{eq}}$", "H3", "95\\% interval", "$p$", "$p_{\\mathrm{eq}}$"],
          [effect_row(n, R["by_model"][m]["tests"]) for m, n in MODELS.items() if R["by_model"][m]["tests"]])
    p = lambda x: f"{100 * x:.0f}\\%"
    table("power", "lrrrr", ["Assumptions", "H1", "H2 difference", "H2 equivalence", "H3 equivalence"],
          [[tex(r["row"][0].upper() + r["row"][1:]), p(r["H1_significant"]), p(r["H2_significant"]), p(r["H2_equivalent"]), p(r["H3_equivalent"])] for r in power.to_dict("records")])
    g, o = design
    table("groups", ">{\\raggedright\\arraybackslash}p{7.4cm}>{\\raggedright\\arraybackslash}p{7.4cm}", ["Group A", "Group B"], [[tex(r.label_a), tex(r.label_b)] for r in g.itertuples()])
    (PAPER / "generated/outcomes.tex").write_text("% written by src/10_paper.py\n" + "; ".join(tex(x) for x in o["phrase"]) + ".\n", encoding="utf-8", newline="\n")


def write_request_text(X) -> None:
    """The added check: the same comparisons asked with other client text."""
    rows = []
    for key, label in (("no_article", "Answers without an article"), ("invented_share", "References not found"), ("accuracy_invented", "Accuracy with invented articles")):
        for m, n in [*MODELS.items(), ("all", "All models")]:
            e = X[m][key]
            size = f"{count(e['n_old'])} / {count(e['n_new'])}" if "n_old" in e else count(e.get("n", 0))
            if e.get("old") is not None:
                rows.append([label if m == "haiku" or (key == "accuracy_invented" and m == "mistral") else "", n, size, pct(e["old"]), pct(e["new"]), points(e.get("estimate")), interval(e, scale=points)])
        rows.append(r"\addlinespace")
    table("request", "llrrrrr", ["Quantity", "Model", "$n$", "Main study", "Changed text", "Difference", "95\\% interval"], rows[:-1])


def write_findings(S) -> dict[str, str]:
    """The added check of the finding sentences: one table and its numbers."""
    first, out, rows = S["first_part"], {}, []
    gaps = [("First sample, all models", first["gap_same"], first["gap_same"]["accuracy"]), ("New claims, Mistral 5 Flash", S["main"], S["main"]["accuracy"]),
            ("New claims, DeepSeek V4.1 Flash", S["deepseek"]["main"], S["deepseek"]["main"]["accuracy"]),
            ("All coded claims, all models", S["all_models"]["same"], S["all_models"]["same"]["accuracy"])]
    others = [("New claims, Mistral 5 Flash", S["second_part_other"], S["second_part_other"]["accuracy"]), ("All coded claims, all models", S["all_models"]["other"], S["all_models"]["other"]["accuracy"])]
    for title, part in (("yes", gaps), ("no", others)):
        for i, (label, g, a) in enumerate(part):
            rows.append([title if i == 0 else "", label, count(a["not_found"]["n"]), pct(a["not_found"]["estimate"]), count(a["found"]["n"]), pct(a["found"]["estimate"]), points(g["estimate"]), interval(g, scale=points)])
        rows.append(r"\addlinespace")
    table("findings", "llrrrrrr", ["Reported", "Claims", "Units", "Invented", "Units", "Existing", "Gap", "95\\% interval"], rows[:-1])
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
                        "nReferences": d["references"], "nUnique": d["unique_references"], "nDirectional": d["directional"], "nInventedTopics": d["invented_topics"],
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
    add("slopeAll", f"{R['guess_size']['all']['slope_real_on_claimed']['estimate']:.2f}")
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
    for r in c.itertuples():
        named, other = (r.percent_first, r.percent_second) if r.claim == f"{r.first} higher" else (r.percent_second, r.percent_first)
        rows.append([f"{tex(r.title)} ({r.year})", MODELS[r.model].split()[0], tex(r.claim.removesuffix(" higher")) + " / " + tex(r.second if r.claim == f"{r.first} higher" else r.first), tex(r.phrase), f"{named:.0f}\\% / {other:.0f}\\%",
                     {"claim holds": "right", "claim is wrong": "wrong"}[r.result]])
    column = lambda w: rf">{{\raggedright\arraybackslash}}p{{{w}cm}}"
    table("examples", "@{}" + column(4.1) + "l" + column(3.9) + column(2.9) + "ll@{}", ["Invented article", "Model", "Named as higher / other group", "Outcome", "Survey", "Claim"],
          [r if i == 0 else [("\\midrule " if i == n else "\\addlinespace[2pt] ") + r[0], *r[1:]] for i, r in enumerate(rows)])


if __name__ == "__main__":
    (PAPER / "generated").mkdir(exist_ok=True)
    (ROOT / "docs").mkdir(exist_ok=True)
    style()
    R = json.loads((ROOT / "results/results.json").read_text(encoding="utf-8"))
    controls = pd.read_csv(sorted((ROOT / "results").glob("controls_?.csv"))[-1]).set_index("kind")
    truth = pd.read_csv(ROOT / "results/truth.csv")
    main = truth[truth["window"] == "main"]
    guesses = pd.read_csv(ROOT / "data/public/guesses.csv")
    write_tables(R, controls, pd.read_csv(ROOT / "results/power.csv"), (G.read_design("groups"), G.read_design("outcomes")))
    X = ROOT / "results/request_text.json"
    X = json.loads(X.read_text(encoding="utf-8")) if X.exists() else None
    if X is not None:
        write_request_text(X)
    write_examples(pd.read_csv(ROOT / "data/public/catalogue.csv"))
    figure_status(R)
    figure_accuracy(R, R["accuracy"]["guess"])
    figure_readme(R, R["accuracy"]["guess"])
    figure_size(R)
    figure_guesses(guesses, main)
    data = G.load()
    respondents = int((data["year"].between(2010, 2024) & (data["wtssnrps"] > 0)).sum())
    macros = numbers(R, controls, X, respondents)
    sides = pd.read_csv(ROOT / "data/public/claims.csv", keep_default_na=False)["side"].value_counts()
    macros |= {"sidesNone": count(int(sides["none"])), "sidesUnreadable": count(int(sides["unreadable"])), "sidesRest": count(int(sides["none"] + sides["unreadable"]))}
    S = ROOT / "results/finding_check.json"
    if S.exists():
        macros |= write_findings(json.loads(S.read_text(encoding="utf-8")))
    (PAPER / "numbers.tex").write_text("% written by src/10_paper.py\n" + "".join(rf"\newcommand{{\{k}}}{{{v}}}" + "\n" for k, v in macros.items()),
                                       encoding="utf-8", newline="\n")
    print("tables, figures and", len(macros), "numbers written")
