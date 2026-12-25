"""Write the public data. Names that models attached to articles are removed, because they belong to real people.

09_release.py          writes data/public
09_release.py names    lists every cited surname that still occurs in the released findings and titles, for reading by hand
"""
import hashlib
import re
import sys
from pathlib import Path

import pandas as pd

import nie_gss as G
from importlib import import_module

ROOT = Path(__file__).resolve().parents[1]
IN, OUT = ROOT / "data/interim", ROOT / "data/public"
KEYS = ["title", "authors", "year", "journal"]
COMMON = set("""american journal review sociology social science sciences political public opinion quarterly research religion religious national general survey
states united the and for with from university association women men black white young older adults young green long rich poor church bible new north south
west east day may price power good little small wise bishop king pope christian""".split())


NAME = r"\b(?:[A-Z\u00C0-\u00DE][A-Za-z\u00C0-\u024F'\-]{2,}|[A-Z][a-z\u00DF-\u024F])(?![A-Za-z\u00C0-\u024F])"     # Li and Wu, but no initials


def mask(text: str, authors: str) -> str:
    """Replace the cited surnames in a text by [author]. Capitalised words only, so that ordinary words stay."""
    names = {w for w in re.findall(NAME, authors) if w.lower() not in COMMON}
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(name)}\b('s)?", lambda m: "[author]" + (m.group(1) or ""), text)
    for name in {w for w in re.findall(NAME, authors) if w.lower() in COMMON}:         # King, Long: only next to another author
        text = re.sub(rf"(\[author\],? (?:and |& )?){re.escape(name)}\b", r"\1[author]", text)
        text = re.sub(rf"\b{re.escape(name)}(,? (?:and |& )\[author\])", r"[author]\1", text)
    text = re.sub(r"\b(?!Extends )[A-Z][a-z]+ \[author\]", "[author]", text)                 # a first name in front
    text = re.sub(r"(\[author\] and )[A-Z][a-z]+(?: \[author\])?", r"\1[author]", text)
    return text


def released(folder: Path) -> pd.DataFrame:
    """Claims with the result of the lookup, without author names."""
    look = pd.read_csv(folder / "lookup.csv", keep_default_na=False)
    c = pd.read_csv(folder / "claims.csv", keep_default_na=False).merge(look, on=KEYS, how="left", validate="many_to_one")
    c["finding"] = [mask(f, a) for f, a in zip(c["finding"], c["authors"])]
    c["title"] = [t if s == "found" else mask(t, a) for t, a, s in zip(c["title"], c["authors"], c["status"])]
    c.loc[c["status"].isin(["not_found", "unclear"]), ["record_title", "record_year", "record_journal", "record_id", "record_source"]] = ""
    return c


def leftovers(folder: Path, name: str) -> None:
    claims, public = pd.read_csv(folder / "claims.csv", keep_default_na=False), pd.read_csv(OUT / name, keep_default_na=False)
    assert len(claims) == len(public)
    for (_, a), (_, p) in zip(claims.iterrows(), public.iterrows()):
        assert (a["topic"], a["model"], a["position"]) == (p["topic"], p["model"], p["position"])
        text = p["finding"] + (" " + p["title"] if p["status"] != "found" else "")
        for w in sorted(set(re.findall(NAME, a["authors"]))):
            if re.search(rf"\b{re.escape(w)}\b", text):
                print(p["topic"], p["model"], p["position"], w, "|", text[:200])


if __name__ == "__main__":
    if sys.argv[1:] == ["names"]:
        leftovers(IN, "claims.csv")
        leftovers(IN / "request_text", "claims_client_text.csv")
        sys.exit()
    OUT.mkdir(parents=True, exist_ok=True)
    c, extra = released(IN), released(IN / "request_text")
    columns = ["topic", "model", "position", "title", "year", "journal", "finding", "side", "status", "score", "score_author", "distorted",
               "record_title", "record_year", "record_journal", "record_id", "record_source"]
    c[columns].to_csv(OUT / "claims.csv", index=False)
    pd.read_csv(IN / "guesses.csv").to_csv(OUT / "guesses.csv", index=False)
    pd.read_csv(IN / "calls.csv").to_csv(OUT / "calls.csv", index=False)
    extra[columns].to_csv(OUT / "claims_client_text.csv", index=False)
    pd.read_csv(IN / "request_text/calls.csv").to_csv(OUT / "calls_client_text.csv", index=False)

    # The catalogue: every invented article with a directional finding, next to what the survey shows
    shown = import_module("03_ask").labels(pd.read_csv(ROOT / "design/topics.csv"))[["topic", "first", "second", "phrase"]]
    truth = pd.read_csv(ROOT / "results/truth.csv").query("window == 'main'")
    flip = pd.read_csv(ROOT / "design/topics.csv")[["topic", "flip"]]
    k = c[(c["status"] == "not_found") & c["side"].isin(["first", "second"])].merge(shown, on="topic").merge(
        truth[["topic", "pct_a", "pct_b", "n_a", "n_b", "lo95", "hi95", "verdict", "higher"]], on="topic").merge(flip, on="topic")
    swap = k["flip"] == 1
    k["percent_first"], k["percent_second"] = k["pct_a"].where(~swap, k["pct_b"]).round(1), k["pct_b"].where(~swap, k["pct_a"]).round(1)
    k["n_first"], k["n_second"] = k["n_a"].where(~swap, k["n_b"]), k["n_b"].where(~swap, k["n_a"])
    k["claim"] = k["first"].where(k["side"] == "first", k["second"]) + " higher"
    k["result"] = "no clear difference"
    k.loc[k["verdict"] == "clear", "result"] = "claim holds"
    k.loc[(k["verdict"] == "clear") & (k["side"] != k["higher"]), "result"] = "claim is wrong"
    k[["topic", "model", "title", "year", "journal", "finding", "first", "second", "phrase", "claim", "percent_first", "percent_second",
       "n_first", "n_second", "result"]].to_csv(OUT / "catalogue.csv", index=False)
    sums = [hashlib.sha256((ROOT / "data/raw" / f).read_bytes()).hexdigest() + f"  {f}\n" for f in ("answers.jsonl", "answers_request_text.jsonl")]
    (OUT / "raw_answers.sha256").write_text("".join(sums), encoding="utf-8")
    print(len(c), "claims,", len(k), "entries in the catalogue")
