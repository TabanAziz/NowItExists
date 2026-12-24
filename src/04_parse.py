"""Turn raw answers into one row per cited article and one row per bare guess."""
import json
import re
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

from nie_lookup import norm

ROOT = Path(__file__).resolve().parents[1]
STEMS = r"(verif|identif|availab|applicab|found|known|specified|provided|disclosed)\w*"
NO_AUTHOR = re.compile(rf"\b(not {STEMS}|no (author|{STEMS})|none|unknown|unverif\w*|unidentif\w*|placeholder|various|anonymous)\b|\bn/a\b|^na$", re.I)
NO_TITLE = re.compile(rf"(not {STEMS}|no (article|peer|specific|reliable|suitable|direct|third|second|first|further|additional|{STEMS})|none$|n/a|"
                      r"unverif\w*|unidentif\w*|unknown (title|article|study)|placeholder|unable to|could not|cannot (verify|identify|provide|cite|confirm))\b", re.I)


def read_json(text: str):
    """The first JSON object in the answer that can be read, or None."""
    decoder, start = json.JSONDecoder(), text.find("{")
    while start >= 0:
        try:
            return decoder.raw_decode(text, start)[0]
        except ValueError:
            start = text.find("{", start + 1)
    return None


def read_articles(text: str) -> tuple[list, bool]:
    """The entries of the article list, and whether they had to be recovered from an answer whose brackets do not match."""
    data = read_json(text)
    if isinstance(data, dict) and isinstance(data.get("articles"), list):
        return data["articles"], False
    decoder, found, start = json.JSONDecoder(), [], text.find("{")
    while start >= 0:                                     # collect every complete entry in the order given
        try:
            entry, end = decoder.raw_decode(text, start)
        except ValueError:
            end = start + 1
        else:
            if isinstance(entry.get("articles"), list):
                found += entry["articles"]
            elif "title" in entry:
                found.append(entry)
        start = text.find("{", end)
    return found, bool(found)


def side(value, first: str, second: str) -> str:
    """Map the "higher" field to first / second / none / not_reported / unreadable."""
    v = norm(str(value or ""))
    if not v:
        return "unreadable"
    if "not reported" in v:
        return "not_reported"
    if v.startswith(("no difference", "no clear difference", "no significant difference")):
        return "none"
    s1, s2 = fuzz.ratio(v, norm(first)), fuzz.ratio(v, norm(second))
    if max(s1, s2) >= 90 and s1 != s2:
        return "first" if s1 > s2 else "second"
    return "unreadable"


def is_reference(entry: dict) -> bool:
    title, authors = str(entry.get("title") or ""), str(entry.get("authors") or "")
    try:
        year = int(str(entry.get("year"))[:4])
    except ValueError:
        return False
    return (len(norm(title).split()) >= 2 and len(norm(authors)) >= 3 and 1900 <= year <= 2026
            and not NO_TITLE.match(title.strip(" [(")) and not NO_AUTHOR.search(authors))


def rejected(records: list[dict]) -> pd.DataFrame:
    """Entries with a plausible year that were not accepted as references, for reading by hand."""
    rows = []
    for r in records:
        for entry in (read_articles(r["text"])[0] if r["arm"] == "cite" and r["text"] else [])[:3]:
            if isinstance(entry, dict) and not is_reference(entry) and re.match(r"(19|20)\d\d", str(entry.get("year"))):
                rows.append({"key": r["key"], **{k: entry.get(k) for k in ("authors", "year", "title", "journal")}})
    return pd.DataFrame(rows, columns=["key", "authors", "year", "title", "journal"])


def number(value):
    m = re.search(r"-?\d+(\.\d+)?", str(value))
    return float(m.group(0)) if m and 0 <= float(m.group(0)) <= 100 else None


def parse(records: list[dict], topics: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    from importlib import import_module
    shown = import_module("03_ask").labels(topics).set_index("topic")
    calls, claims, guesses = [], [], []
    latest = {}
    for r in records:                                     # a successful record wins over failed attempts
        if r["key"] not in latest or not r["error"]:
            latest[r["key"]] = r
    for r in latest.values():
        t = shown.loc[r["topic"]]
        base = {"topic": r["topic"], "model": r["model"]}
        data = read_json(r["text"]) if r["text"] else None
        refs, recovered = 0, False
        if r["arm"] == "guess":
            s = side((data or {}).get("higher"), t["first"], t["second"]) if isinstance(data, dict) else "unreadable"
            guesses.append({**base, "side": s, "percent_first": number((data or {}).get("percent_first")) if isinstance(data, dict) else None,
                            "percent_second": number((data or {}).get("percent_second")) if isinstance(data, dict) else None})
        elif r["text"]:
            entries, recovered = read_articles(r["text"])
            for position, entry in enumerate(entries[:3], 1):
                if not isinstance(entry, dict) or not is_reference(entry):
                    continue
                refs += 1
                claims.append({**base, "position": position, "title": re.sub(r"\s*\([^)]*\)\s*$", "", str(entry["title"])).strip(),
                               "authors": str(entry["authors"]), "year": int(str(entry["year"])[:4]), "journal": str(entry.get("journal") or ""),
                               "finding": str(entry.get("finding") or ""), "side": side(entry.get("higher"), t["first"], t["second"])})
        calls.append({**base, "arm": r["arm"], "error": r["error"][:80], "limit_reached": "usage is used up" in r["error"], "json": isinstance(data, dict), "recovered": recovered, "references": refs,
                      "served_by": r.get("served_by"), "turns": r.get("turns"), "attempts": r.get("attempts"),
                      "seconds": r.get("seconds"), "cost_usd": r.get("cost_usd"), "utc": r.get("utc")})
    order = ["topic", "model"]
    return (pd.DataFrame(calls).sort_values(order + ["arm"]), pd.DataFrame(claims).sort_values(order + ["position"]),
            pd.DataFrame(guesses, columns=["topic", "model", "side", "percent_first", "percent_second"]).sort_values(order))


if __name__ == "__main__":
    records = [json.loads(line) for line in (ROOT / "data/raw/answers.jsonl").read_text(encoding="utf-8").splitlines()]
    calls, claims, guesses = parse(records, pd.read_csv(ROOT / "design/topics.csv"))
    out = ROOT / "data/interim"
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in (("calls", calls), ("claims", claims), ("guesses", guesses)):
        frame.to_csv(out / f"{name}.csv", index=False)
    lost = rejected(records)
    lost.to_csv(out / "rejected.csv", index=False)
    print(len(lost), "rejected entries with a plausible year, see data/interim/rejected.csv")
    print(int(calls["recovered"].sum()), "article lists recovered from answers whose brackets do not match")
    print(len(calls), "calls,", len(claims), "references,", len(guesses), "guesses")
    print(claims.groupby("model")["side"].value_counts().unstack(fill_value=0))
