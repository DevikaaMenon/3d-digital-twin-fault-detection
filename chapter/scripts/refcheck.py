"""Reference check, step 1: look up every bibliography entry of chapter/report.docx in Crossref.

Sends only the title (and first author surname) of each published reference to the public
Crossref API. Writes chapter/data/refcheck.json with the report's entry next to the best
Crossref match (title, authors, year, venue, volume, pages, DOI). Judging the match and whether
the paper supports the citing sentence is done by hand in chapter/refcheck.md.

Run from the repo root:  uv run --with python-docx python chapter/scripts/refcheck.py
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import docx

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "chapter" / "report.docx"
OUT = ROOT / "chapter" / "data" / "refcheck.json"
API = "https://api.crossref.org/works"
AGENT = "refcheck-script/1.0 (reference metadata check)"


def entries() -> list[tuple[int, str]]:
    doc = docx.Document(str(SRC))
    refs = []
    for p in doc.paragraphs:
        m = re.match(r"^\[(\d+)\]\s*(.+)$", p.text.strip())
        if m:
            refs.append((int(m.group(1)), m.group(2)))
    return refs


def title(text: str) -> str | None:
    m = re.search(r"[\u201c\"](.+?)[\u201d\"]", text)
    return m.group(1).rstrip(",") if m else None


def lookup(t: str, first: str | None) -> list[dict]:
    q = {"query.bibliographic": t, "rows": "3"}
    if first:
        q["query.author"] = first
    url = API + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        items = json.load(r)["message"]["items"]
    out = []
    for it in items:
        when = it.get("published-print") or it.get("published-online") or it.get("issued") or {}
        parts = when.get("date-parts", [[None]])[0]
        out.append(
            {
                "title": (it.get("title") or [""])[0],
                "authors": [
                    f"{a.get('given', '')} {a.get('family', '')}".strip()
                    for a in it.get("author", [])
                ],
                "year": parts[0] if parts else None,
                "venue": (it.get("container-title") or [""])[0],
                "volume": it.get("volume"),
                "issue": it.get("issue"),
                "pages": it.get("page"),
                "article": it.get("article-number"),
                "doi": it.get("DOI"),
                "type": it.get("type"),
            }
        )
    return out


def main() -> None:
    res = []
    for n, text in entries():
        t = title(text)
        m = re.search(r"([A-Z][\w\-]+)(?:,| et al| and)", text)
        first = None
        if m and not text.startswith(("Microsoft", "ANSI")):
            # surname = last word of the first author before the first comma
            head = text.split(",")[0]
            first = head.split()[-1] if head else None
        hits = []
        if t and not text.startswith("ANSI"):
            try:
                hits = lookup(t, first)
            except Exception as e:  # network or API error: record it, keep going
                hits = [{"error": str(e)}]
            time.sleep(1)
        res.append({"n": n, "report": text, "title": t, "firstauthor": first, "crossref": hits})
        top = hits[0] if hits and "error" not in hits[0] else {}
        print(
            f"[{n}] {(t or text)[:60]!r} -> {top.get('title', '-')[:60]!r} "
            f"{top.get('year')} {top.get('venue', '')[:40]} v{top.get('volume')} "
            f"p{top.get('pages')} a{top.get('article')} {top.get('doi')}"
        )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
