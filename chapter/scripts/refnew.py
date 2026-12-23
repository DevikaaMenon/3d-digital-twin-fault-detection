"""Confirm the metadata of references added to the chapter draft, from their DOI records.

Each DOI is looked up on Crossref (DataCite for the UCI dataset). Writes chapter/data/refnew.json.
Run from the repo root:  uv run python chapter/scripts/refnew.py
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any

OUT = Path(__file__).resolve().parents[2] / "chapter" / "data" / "refnew.json"
HDR = {"User-Agent": "chapter-refcheck/1.0"}
DOIS = {
    "breiman": "10.1023/A:1010933404324",
    "chen": "10.1145/2939672.2939785",
    "hochreiter": "10.1162/neco.1997.9.8.1735",
    "cho": "10.3115/v1/D14-1179",
    "sadinle": "10.1080/01621459.2017.1395341",
    "vovk": "10.1007/b106715",
    "zadrozny": "10.1145/775047.775151",
    "sakurada": "10.1145/2689746.2689747",
    "clopper": "10.1093/biomet/26.4.404",
    "efron": "10.1214/aos/1176344552",
    "davari": "10.1109/DSAA53316.2021.9564181",
    "ivanovdolgui": "10.1080/09537287.2020.1768450",
    "ivanovripple": "10.1080/00207543.2018.1488086",
    "hendricks": "10.1111/j.1937-5956.2005.tb00008.x",
}
DATACITE = {"metropt3": "10.24432/C5VW3R"}


def get(url: str) -> Any:
    req = urllib.request.Request(url, headers=HDR)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def crossref(doi: str) -> dict[str, Any]:
    m = get("https://api.crossref.org/works/" + doi)["message"]
    year = (m.get("issued", {}).get("date-parts") or [[None]])[0][0]
    return {
        "doi": doi,
        "title": (m.get("title") or [""])[0],
        "authors": [
            f"{a.get('given', '')} {a.get('family', '')}".strip() for a in m.get("author", [])
        ],
        "editors": [
            f"{a.get('given', '')} {a.get('family', '')}".strip() for a in m.get("editor", [])
        ],
        "year": year,
        "venue": (m.get("container-title") or [""])[0],
        "publisher": m.get("publisher"),
        "volume": m.get("volume"),
        "issue": m.get("issue"),
        "pages": m.get("page"),
        "type": m.get("type"),
    }


def datacite(doi: str) -> dict[str, Any]:
    a = get("https://api.datacite.org/dois/" + doi)["data"]["attributes"]
    return {
        "doi": doi,
        "title": a["titles"][0]["title"],
        "authors": [c.get("name") for c in a.get("creators", [])],
        "year": a.get("publicationYear"),
        "publisher": a.get("publisher"),
        "type": a.get("types", {}).get("resourceTypeGeneral"),
    }


def main() -> None:
    res: dict[str, Any] = {}
    for k, d in DOIS.items():
        try:
            res[k] = crossref(d)
        except Exception as e:
            res[k] = {"doi": d, "error": str(e)}
    for k, d in DATACITE.items():
        try:
            res[k] = datacite(d)
        except Exception as e:
            res[k] = {"doi": d, "error": str(e)}
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    for k, v in res.items():
        print(k, json.dumps(v, ensure_ascii=False)[:400])


if __name__ == "__main__":
    main()
