"""Look up every cited article.

05_lookup.py controls [draw]    control sets; draw 2 and later take references that no earlier draw used
05_lookup.py claims             the references of the main study
"""
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import nie_lookup as L

ROOT = Path(__file__).resolve().parents[1]
CACHE, OUT = ROOT / "data/raw/lookup_cache", ROOT / "data/interim"


KEYS = ["title", "authors", "year", "journal"]


def run(frame: pd.DataFrame, target: Path, workers: int = 4) -> pd.DataFrame:
    look = L.Lookup(CACHE)
    unique = frame[KEYS].drop_duplicates()
    with ThreadPoolExecutor(workers) as pool:
        done = pd.DataFrame(pool.map(lambda r: {**r, **look(r)}, unique.to_dict("records")))
    done.to_csv(target, index=False)
    print(target.name, len(done), done["status"].value_counts().to_dict(), flush=True)
    return done


def real_references(n: int = 400, seed: int = 11, used: pd.DataFrame | None = None) -> pd.DataFrame:
    """Journal references typed by human authors in open access articles whose abstract mentions the US General Social Survey."""
    base, rng = "https://www.ebi.ac.uk/europepmc/webservices/rest", np.random.default_rng(seed)
    api, rows = L.Api("www.ebi.ac.uk", 0.3, CACHE), []
    query = urllib.parse.quote('ABSTRACT:"General Social Survey" AND ABSTRACT:("United States" OR "U.S." OR US OR American OR Americans) '
                               'NOT ABSTRACT:(China OR Chinese OR Canada OR Canadian OR Korea OR Korean OR Japan OR Japanese OR Taiwan OR Poland OR Polish) '
                               'AND OPEN_ACCESS:Y AND IN_EPMC:Y')
    hits = api.get(f"/europepmc/webservices/rest/search?query={query}&format=json&pageSize=400&resultType=lite")["resultList"]["result"]
    ids = [h["pmcid"] for h in hits if h.get("pmcid")]
    ids = list(rng.permutation(ids))[:60]        # full texts are slow to load; about 40 suffice

    def fetch(pmcid: str) -> None:
        file = CACHE / f"{pmcid}.xml"
        if not file.exists() and not (CACHE / f"{pmcid}.missing").exists():
            try:
                request = urllib.request.Request(f"{base}/{pmcid}/fullTextXML", headers={"User-Agent": L.AGENT})
                file.write_bytes(urllib.request.urlopen(request, timeout=180).read())
            except OSError:
                (CACHE / f"{pmcid}.missing").touch()            # so that a repeated run uses the same articles
                print("no full text", pmcid, flush=True)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, ids))
    for pmcid in ids:
        file = CACHE / f"{pmcid}.xml"
        if not file.exists():
            continue
        found = []
        for ref in ET.fromstring(file.read_bytes()).iter("ref"):
            for c in list(ref.iter("element-citation")) + list(ref.iter("mixed-citation")):
                title, year = c.find(".//article-title"), c.find(".//year")
                names = [s.text for s in c.iter("surname") if s.text]
                if (c.get("publication-type") == "journal" and title is not None and names and c.find(".//source") is not None
                        and year is not None and re.search(r"\d{4}", year.text or "")):
                    text = re.sub(r"\s+", " ", "".join(title.itertext())).strip(" .")
                    if len(L.norm(text).split()) >= 2:
                        found.append({"title": text, "authors": ", ".join(names[:4]), "journal": c.find(".//source").text or "",
                                      "year": int(re.search(r"\d{4}", year.text).group(0)), "from": pmcid})
        if used is not None:
            found = [f for f in found if L.norm(f["title"]) not in set(used["title"].map(L.norm))]
        rows += [found[i] for i in rng.choice(len(found), min(10, len(found)), replace=False)]
        if len(rows) >= n:
            break
    return pd.DataFrame(rows[:n])


def altered_references(real: pd.DataFrame, seed: int = 12) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Two sets with titles made of the first half of one real title and the second half of another.

    garbled: authors, year and journal belong to the first title, as when a model misremembers a real article.
    false:   authors, year and journal come from three further references, so that no such work exists.
    """
    order, garbled, false = np.random.default_rng(seed).permutation(len(real)), [], []
    for i, j, *others in zip(order, *(np.roll(order, k) for k in (1, 2, 3, 4))):
        a, b = real.iloc[i], real.iloc[j]
        authors, year, journal = (real.iloc[k][key] for k, key in zip(others, KEYS[1:]))
        x, y = a["title"].split(), b["title"].split()
        if ":" in a["title"] and ":" in b["title"]:
            title = a["title"].split(":")[0] + ":" + b["title"].split(":", 1)[1]
        else:
            title = " ".join(x[:(len(x) + 1) // 2] + y[len(y) // 2:])
        garbled.append({"title": title, **a[KEYS[1:]]})
        false.append({"title": title, "authors": authors, "year": year, "journal": journal})
    return pd.DataFrame(garbled), pd.DataFrame(false)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "controls":
        draw = int(sys.argv[2]) if len(sys.argv) > 2 else 1
        earlier = [pd.read_csv(OUT / f"control_{d}_real.csv", keep_default_na=False) for d in range(1, draw)]
        real = real_references(seed=10 + draw, used=pd.concat(earlier) if earlier else None)
        print(len(real), "references from", real["from"].nunique(), "articles")
        (ROOT / f"results/controls_{draw}_articles.json").write_text(json.dumps({"articles": int(real["from"].nunique())}) + "\n", encoding="utf-8")
        garbled, false = altered_references(real.sample(min(150, len(real)), random_state=12 + draw).reset_index(drop=True), seed=11 + draw)
        sets = [run(f, OUT / f"control_{draw}_{k}.csv").assign(kind=k) for k, f in (("real", real), ("garbled", garbled), ("false", false))]
        table = pd.concat(sets).groupby("kind")["status"].value_counts().unstack(fill_value=0)
        table.to_csv(ROOT / f"results/controls_{draw}.csv")
        print(table)
    else:
        claims = pd.read_csv(OUT / "claims.csv", keep_default_na=False)
        first = claims["side"].isin(["first", "second", "none"])        # claims that enter an analysis are looked up first
        run(pd.concat([claims[first], claims[~first]]), OUT / "lookup.csv")
