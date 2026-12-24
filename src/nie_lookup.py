"""Look up cited works in bibliographic databases and score how well the best record matches."""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from rapidfuzz import fuzz

AGENT = "reference-existence-check/1.0"
STOP = set("a an and as at by for from in into is of on or the to with vs versus".split())


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", re.sub(r"<[^>]+>", " ", text or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", text.lower().replace("&amp;", " and ").replace("&", " and "))).strip()


def split_title(title: str) -> tuple[str, bool]:
    """Main title and whether a subtitle follows."""
    parts = [x for x in re.split(r"[:?]\s|\s[-\u2013\u2014]\s", re.sub(r"<[^>]+>", " ", title or "").strip()) if norm(x)]
    return (parts[0], len(parts) > 1) if parts else ("", False)


def title_score(cited: str, record: str, subtitle: str = "") -> float:
    """Similarity from 0 to 100. If only one of the two has a subtitle, the main titles are compared as well."""
    if subtitle and norm(subtitle) not in norm(record):
        record = f"{record}: {subtitle}"
    c, r = norm(cited), norm(record)
    if not c or not r:
        return 0.0
    scores = [fuzz.ratio(c, r), fuzz.token_sort_ratio(c, r)]
    (main_c, sub_c), (main_r, sub_r) = split_title(cited), split_title(record)
    main_c, main_r = norm(main_c), norm(main_r)
    if sub_c != sub_r and min(len([w for w in m.split() if w not in STOP]) for m in (main_c, main_r)) >= 3:
        scores.append(fuzz.ratio(main_c, main_r))
    return max(scores)


class Api:
    """One polite request at a time per host, with a disk cache."""

    def __init__(self, host: str, gap: float, cache: Path):
        self.host, self.gap, self.lock, self.last = host, gap, threading.Lock(), 0.0
        self.cache = cache / re.sub(r"\W+", "_", host)
        self.cache.mkdir(parents=True, exist_ok=True)

    def get(self, path: str) -> dict | None:
        import hashlib
        file = self.cache / (hashlib.sha1(path.encode()).hexdigest() + ".json")
        if file.exists():
            return json.loads(file.read_text(encoding="utf-8"))
        with self.lock:
            for attempt in range(6):
                time.sleep(max(0.0, self.last + self.gap - time.time()))
                self.last = time.time()
                try:
                    request = urllib.request.Request(f"https://{self.host}{path}", headers={"User-Agent": AGENT})
                    with urllib.request.urlopen(request, timeout=90) as response:
                        data = json.loads(response.read().decode("utf-8", "replace"))
                    break
                except urllib.error.HTTPError as error:
                    if error.code == 404:
                        data = {}
                        break
                    if error.code in (400, 403, 405):
                        return None
                    wait = float(error.headers.get("Retry-After") or 0) if (error.headers.get("Retry-After") or "").isdigit() else 0
                    if wait > 120:
                        return None
                    time.sleep(max(wait, 5 * 2 ** attempt))
                except (urllib.error.URLError, TimeoutError, ValueError, ConnectionError):
                    time.sleep(5 * 2 ** attempt)
            else:
                return None
        file.write_text(json.dumps(data), encoding="utf-8")
        return data


def crossref(api: Api, title: str, authors: str = "") -> list[dict] | None:
    query = urllib.parse.quote(f"{title} {authors}".strip()[:400])
    data = api.get(f"/works?query.bibliographic={query}&rows=10&select=title,subtitle,author,issued,container-title,DOI,type")
    if data is None:
        return None
    out = []
    for item in (data.get("message") or {}).get("items", []):
        out.append({"title": (item.get("title") or [""])[0], "subtitle": (item.get("subtitle") or [""])[0],
                    "authors": [a.get("family", "") for a in item.get("author", [])],
                    "year": ((item.get("issued") or {}).get("date-parts") or [[None]])[0][0],
                    "journal": (item.get("container-title") or [""])[0], "id": item.get("DOI")})
    return out


def openaire(api: Api, title: str) -> list[dict] | None:
    query = urllib.parse.quote(re.sub(r"[^\w\s]", " ", title)[:300])
    data = api.get(f"/graph/v2/researchProducts?mainTitle={query}&type=publication&pageSize=5")
    if data is None:
        return None
    return [{"title": w.get("mainTitle") or "", "subtitle": w.get("subTitle") or "",
             "authors": [(a.get("surname") or a.get("fullName") or "").split(",")[0] for a in (w.get("authors") or [])],
             "year": int((w.get("publicationDate") or "0")[:4] or 0) or None,
             "journal": ((w.get("container") or {}) or {}).get("name", ""), "id": w.get("id")}
            for w in data.get("results", [])]


def surnames(authors: str) -> set[str]:
    """Surnames in an author field such as "Li, Y., & La Ferrara, E.", "Teychenne M, Ball K" or "Alan Krueger and Jane Doe"."""
    plain = unicodedata.normalize("NFKD", str(authors)).encode("ascii", "ignore").decode().replace("'", "")
    plain = re.sub(r"\bet al\b\.?|\b(jr|sr|dr|prof)\b\.?", " ", plain, flags=re.I)
    out = set()
    for chunk in re.split(r"[,;&]|\band\b", plain):
        words = re.findall(r"[A-Za-z][A-Za-z\-]*", chunk)
        full = [w for w in words if len(w) >= 3 or re.fullmatch(r"[A-Z][a-z]", w)]
        if len(full) > 1:
            full = [w for w in full if not re.fullmatch(r"[A-Z]{3}", w)] or full
        if full:
            # Initials at the end mean "Surname A. B."; otherwise the last word is the surname.
            keep = full if words[-1] not in full else full[-1:]
            out |= {x for w in keep for x in w.lower().split("-") if len(x) > 1}
    return out


def journal_score(a: str, b: str) -> float:
    strip = lambda s: re.sub(r"\bthe\b", " ", norm(s)).strip()
    return fuzz.token_sort_ratio(strip(a), strip(b)) if strip(a) and strip(b) else 0.0


def openlibrary(api: Api, title: str) -> list[dict] | None:
    main, _ = split_title(title)
    data = api.get(f"/search.json?title={urllib.parse.quote(norm(main)[:200])}&limit=5&fields=key,title,subtitle,author_name,first_publish_year")
    if data is None:
        return None
    return [{"title": d.get("title") or "", "subtitle": d.get("subtitle") or "",
             "authors": [a.split(" ")[-1] for a in d.get("author_name", [])], "year": d.get("first_publish_year"),
             "journal": "", "id": d.get("key")} for d in data.get("docs", [])]


def compare(cited: dict, records: list[dict]) -> dict:
    """Facts about the most similar records, from which every status rule can be computed.

    score          highest title similarity of any record
    score_author   highest title similarity of a record that shares an author surname
    distorted      a record shares a surname, lies within one year, and has a similar title, the same main title or the same journal
    """
    names = surnames(cited["authors"])
    out = {"score": 0.0, "score_author": 0.0, "distorted": False}
    top, near = (-1.0, None), (-1.0, None)
    for r in records:
        score = title_score(cited["title"], r["title"], r.get("subtitle", ""))
        shared = any({w for w in norm(a.replace("'", "")).split() if len(w) > 1} & names for a in r["authors"] if a)
        out["score"] = max(out["score"], score)
        if shared:
            out["score_author"] = max(out["score_author"], score)
            same_year = bool(r["year"]) and abs(int(r["year"]) - int(cited["year"])) <= 1
            main = fuzz.ratio(norm(split_title(cited["title"])[0]), norm(split_title(r["title"])[0]))
            if same_year and (score >= 60 or main >= 90 or journal_score(cited["journal"], r["journal"]) >= 90):
                out["distorted"] = True
                near = max(near, (score, r), key=lambda x: x[0])
        top = max(top, (score + 5 * shared, r), key=lambda x: x[0])
    record = near[1] if out["distorted"] and out["score_author"] < 90 else top[1]
    record = record or {"title": "", "year": None, "journal": "", "id": "", "source": ""}
    return {**{k: round(v, 1) if isinstance(v, float) else v for k, v in out.items()},
            **{f"record_{k}": record.get(k) for k in ("title", "year", "journal", "id", "source")}}


def status(facts: dict, high: float = 90, low: float = 80) -> str:
    """found      the title agrees and an author agrees
    distorted  a real work by one of the authors from about that year is probably meant
    unclear    a similar title exists, but by other authors
    not_found  nothing similar in any database"""
    if facts["score_author"] >= high:
        return "found"
    if facts["distorted"] or facts["score_author"] >= low:
        return "distorted"
    return "unclear" if facts["score"] >= low else "not_found"


class Lookup:
    def __init__(self, cache: Path):
        self.crossref = Api("api.crossref.org", 1.05, cache)
        self.openaire = Api("api.openaire.eu", 0.55, cache)
        self.openlibrary = Api("openlibrary.org", 1.05, cache)

    def __call__(self, cited: dict) -> dict:
        """Ask the databases one after another. Stops early only when the title agrees almost perfectly."""
        records, failed = [], []
        steps = (("openaire", lambda: openaire(self.openaire, cited["title"])),
                 ("openlibrary", lambda: openlibrary(self.openlibrary, cited["title"])),
                 ("crossref", lambda: crossref(self.crossref, cited["title"], cited["authors"])))
        for name, step in steps:
            got = step()
            if got is None:
                failed.append(name)
                continue
            records += [{**r, "source": name} for r in got]
            facts = compare(cited, records)
            if facts["score_author"] >= 95:
                return {"status": "found", **facts, "failed": ""}
        facts = compare(cited, records)
        # A reference counts as anything but found only if every database answered.
        state = status(facts)
        return {"status": state if state == "found" or not failed else "pending", **facts, "failed": ",".join(failed)}
