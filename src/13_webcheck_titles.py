"""How close are the related works of the web check to the invented titles?

For every reference that was not found and got the code `distorted`, the title of the real work is read from the evidence address: from Crossref if the
address holds a DOI, from Europe PMC for PubMed and PMC addresses, otherwise from the title field of the page. Pages that refuse a plain request, or whose
title field does not hold the title of the work, are left out. Added after the results were known.

Writes results/webcheck_titles.csv (similarity by id, without the titles, because the address leads to the people named) and results/webcheck_titles.json.
Needs data/interim/webcheck_tasks.csv and the control sets in data/interim, which are not released.
"""
import html
import json
import re
import statistics
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

import nie_lookup as L

ROOT = Path(__file__).resolve().parents[1]
KEYS = ["title", "authors", "year", "journal"]
NO_TITLE = re.compile(r"^(verifying your browser|client challenge|bibliography|opinion surveys|WA support for marijuana|researcher examines generational)\b", re.I)          # read by hand: no title of a work, or the headline of a news page about it
AROUND = (r"^Scholars@Duke publication: ", r"^The Social Science Library\W+", r" \| (Office of Justice|Penn State|Carolina Population|Harvard).*$", r" - Institute for Social.*$")
FIELDS = (r'<meta[^>]+name=["\'](?:citation_title|dc\.title|dcterms\.title)["\'][^>]+content="([^"]+)"', r'<meta[^>]+content="([^"]+)"[^>]+name=["\'](?:citation_title|dc\.title)["\']',
          r'<meta[^>]+property=["\']og:title["\'][^>]+content="([^"]+)"', r"<title[^>]*>([^<]+)</title>")


def get(url: str) -> str:
    """The page, or nothing after two refusals."""
    for wait in (0, 5):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "title-check/1.0"}), timeout=30) as r:
                return r.read(3_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
        except (OSError, ValueError, LookupError):
            continue
    return ""


def clean(title: str) -> str:
    title = re.sub(r"<[^>]+>", " ", html.unescape(title))
    for pattern in AROUND:
        title = re.sub(pattern, "", title)
    return re.sub(r"\s+", " ", title).strip(" .")


def real_title(url: str) -> tuple[str, str]:
    """The title behind an address and where it was read; empty if there is none."""
    plain = urllib.parse.unquote(url)
    doi, pubmed, pmc = re.search(r"10\.\d{4,9}/[^\s?#&]+", plain), re.search(r"(?:pubmed\.ncbi\.nlm\.nih\.gov/|ext_id:)(\d+)", plain), re.search(r"PMC\d+", plain)
    if doi and "repec" not in plain:
        answer = get("https://api.crossref.org/works/" + urllib.parse.quote(doi[0].rstrip("/"), safe="/"))
        if answer:
            work = json.loads(answer)["message"]
            return clean(": ".join([*(work.get("title") or [""])[:1], *(work.get("subtitle") or [])[:1]])), "crossref"
    elif pubmed or pmc:
        query = f"ext_id:{pubmed[1]} AND src:med" if pubmed else f"PMCID:{pmc[0]}"
        answer = get("https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&query=" + urllib.parse.quote(query))
        found = json.loads(answer)["resultList"]["result"] if answer else []
        if found:
            return clean(found[0]["title"]), "europepmc"
    page = get(url)
    for field in FIELDS:
        m = re.search(field, page, re.I)
        if m:
            title = clean(m[1])
            return ("", "") if NO_TITLE.match(title) else (title, "page")
    return "", ""


if __name__ == "__main__":
    check = pd.read_csv(ROOT / "results/webcheck.csv")
    check = check[(check["status"] == "not_found") & (check["code"] == "distorted")]
    cited = pd.read_csv(ROOT / "data/interim/webcheck_tasks.csv").set_index("id")["title"]
    rows = []
    for r in check.itertuples():
        title, source = real_title(r.url)
        rows.append({"id": r.id, "read_from": source, "real": title})
        time.sleep(0.4)
    all_rows = pd.DataFrame(rows)
    read = all_rows[all_rows["real"] != ""].copy()
    read["similarity"] = [round(L.title_score(cited[r.id], r.real), 1) for r in read.itertuples()]
    # yardstick: the same real titles against the invented titles of the other references
    other = [L.title_score(cited[a.id], b.real) for a in read.itertuples() for b in read.itertuples() if a.real != b.real]
    # yardstick: the garbled titles of the control set, which keep half of a real title, against that title
    garbled, real = (pd.read_csv(ROOT / f"data/interim/control_1_{x}.csv", keep_default_na=False)[KEYS] for x in ("garbled", "real"))
    pairs = garbled.reset_index().merge(real, on=KEYS[1:], suffixes=("", "_real"))
    pairs["similarity"] = [L.title_score(a, b) for a, b in zip(pairs["title"], pairs["title_real"])]
    control = pairs.groupby("index")["similarity"].max()            # two real references share authors, year and journal: the title that was used is the closer one
    assert len(control) == len(garbled)
    out = {"related_works": len(all_rows), "titles_read": len(read), "median": statistics.median(read["similarity"]), "max": float(read["similarity"].max()),
           "at_least_60": int((read["similarity"] >= 60).sum()), "at_least_80": int((read["similarity"] >= 80).sum()), "median_other_pairs": round(statistics.median(other), 1),
           "most_references_to_one_work": int(read["real"].value_counts().iloc[0]),
           "garbled_controls": len(control), "garbled_median": round(statistics.median(control), 1), "garbled_at_least_60": int((control >= 60).sum())}
    all_rows[["id", "read_from"]].merge(read[["id", "similarity"]], on="id", how="left").to_csv(ROOT / "results/webcheck_titles.csv", index=False, lineterminator="\n")
    (ROOT / "results/webcheck_titles.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    read.to_csv(ROOT / "data/interim/webcheck_real_titles.csv", index=False)
    print(out)
