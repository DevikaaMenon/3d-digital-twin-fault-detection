"""Reference check, step 2: confirm candidate records that the title search did not find.

Candidate DOIs and proceedings pages are looked up; each lookup only reports what the record
says. Writes chapter/data/refdoi.json.  Run:  uv run python chapter/scripts/refdoi.py
"""

from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "chapter" / "data" / "refdoi.json"
AGENT = "refcheck-script/1.0 (reference metadata check)"
DOIS = {
    3: "10.1007/s00158-022-03425-4",
    9: "10.1007/s10462-023-10562-9",
    16: "10.1038/s42256-019-0138-9",
    18: "10.1109/ICDM.2008.17",
    1: "10.1109/COMST.2022.3208773",
    4: "10.1007/s10489-021-03004-y",
    11: "10.1038/s41597-022-01877-3",
    2: "10.1016/j.infsof.2022.107008",
}
PAGES = {
    8: "https://proceedings.neurips.cc/paper/2021/hash/8420d359404024567b5aefda1231af24-Abstract.html",
    10: "https://proceedings.mlr.press/v139/koh21a.html",
    13: "https://proceedings.mlr.press/v70/guo17a.html",
    17: "https://proceedings.mlr.press/v70/sundararajan17a.html",
    15: "https://proceedings.neurips.cc/paper/2020/hash/244edd7e85dc81602b7615cd705545f5-Abstract.html",
    14: "https://export.arxiv.org/abs/2107.07511",
}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def main() -> None:
    res = {}
    for n, d in DOIS.items():
        try:
            m = json.loads(get(f"https://api.crossref.org/works/{d}"))["message"]
            when = (m.get("published-print") or m.get("published-online") or m.get("issued"))[
                "date-parts"
            ][0]
            res[n] = {
                "doi": d,
                "title": m["title"][0],
                "year": when[0],
                "venue": (m.get("container-title") or [""])[0],
                "volume": m.get("volume"),
                "issue": m.get("issue"),
                "pages": m.get("page"),
                "article": m.get("article-number"),
                "authors": [
                    f"{a.get('given', '')} {a.get('family', '')}".strip()
                    for a in m.get("author", [])
                ],
            }
        except Exception as e:
            res[n] = {"doi": d, "error": str(e)}
    for n, u in PAGES.items():
        try:
            html = get(u).decode("utf-8", "replace")
            meta = {}
            for k in (
                "citation_title",
                "citation_publication_date",
                "citation_date",
                "citation_firstpage",
                "citation_lastpage",
                "citation_conference_title",
                "citation_journal_title",
                "citation_volume",
            ):
                v = re.findall(rf'<meta name="{k}" content="([^"]*)"', html)
                if v:
                    meta[k] = v[0]
            meta["authors"] = re.findall(r'<meta name="citation_author" content="([^"]*)"', html)
            if "arxiv" in u:
                t = re.search(r"<title>(.*?)</title>", html, re.S)
                meta["pagetitle"] = t.group(1).strip() if t else None
            res[n] = {"url": u, **meta}
        except Exception as e:
            res[n] = {"url": u, "error": str(e)}
    OUT.write_text(
        json.dumps(dict(sorted(res.items())), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    for n, v in sorted(res.items()):
        if "error" in v:
            print(f"[{n}] ERROR {v['error'][:80]}")
            continue
        au = v.get("authors", [])
        name = v.get("title") or v.get("citation_title") or v.get("pagetitle") or ""
        year = v.get("year") or v.get("citation_publication_date") or v.get("citation_date")
        venue = (
            v.get("venue") or v.get("citation_conference_title") or v.get("citation_journal_title")
        ) or ""
        vol = v.get("volume") or v.get("citation_volume")
        span = f"{v.get('citation_firstpage')}-{v.get('citation_lastpage')}"
        pages = v.get("pages") or span
        print(
            f"[{n}] {name[:70]} | {year} | {venue[:45]} | "
            f"v{vol} i{v.get('issue')} p{pages} a{v.get('article')} | "
            f"{len(au)} authors: {', '.join(au[:7])}"
        )


if __name__ == "__main__":
    main()
