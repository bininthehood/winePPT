"""Deterministic winery fact extraction via the Wikipedia REST API.

Why
---
Wikipedia hits two birds with one stone:

  1. The MediaWiki API is free, predictable, and returns clean JSON —
     no LLM needed to parse search results.
  2. Famous wineries usually have a structured infobox with region,
     varietals, and founding year. Extracting these via regex/parsing is
     reliable enough to short-circuit the LLM researcher for the
     winery-level fields.

This fetcher is best-effort. It returns whatever it can, and lets the
researcher fill in the rest. Always check `unresolved` in the result.

Endpoints
---------
  GET https://en.wikipedia.org/api/rest_v1/page/summary/{title}
  GET https://en.wikipedia.org/w/api.php?action=parse&page={title}&format=json
"""
from __future__ import annotations

import json
import re
import sys
from typing import Any

import requests

USER_AGENT = "winePPT/0.1 (https://github.com/bininthehood/winePPT)"
WIKI_REST = "https://en.wikipedia.org/api/rest_v1"
WIKI_API = "https://en.wikipedia.org/w/api.php"
TIMEOUT_SEC = 8

_session = requests.Session()
_session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})


def _http_get_json(url: str, params: dict | None = None) -> dict | list | None:
    try:
        r = _session.get(url, params=params, timeout=TIMEOUT_SEC)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


def search_title(query: str) -> str | None:
    """Find the most likely Wikipedia page title for a winery name."""
    data = _http_get_json(WIKI_API, params={
        "action": "opensearch", "format": "json", "limit": 3, "search": query
    })
    if not data or not isinstance(data, list):
        return None
    titles = data[1] if len(data) >= 2 else []
    if not titles:
        return None
    # Prefer titles that contain "winery", "estate", "château", "domaine"
    keywords = ("winery", "estate", "château", "chateau", "domaine", "vineyard", "wine", "tenuta")
    for t in titles:
        low = t.lower()
        if any(k in low for k in keywords):
            return t
    return titles[0]


def fetch_summary(title: str) -> dict | None:
    """Plaintext summary + canonical URL."""
    return _http_get_json(f"{WIKI_REST}/page/summary/{requests.utils.quote(title, safe='')}")


def fetch_html(title: str) -> str | None:
    data = _http_get_json(WIKI_API, params={
        "action": "parse", "format": "json", "page": title, "prop": "text", "redirects": 1
    })
    if not data:
        return None
    try:
        return data["parse"]["text"]["*"]
    except (KeyError, TypeError):
        return None


# ---------- infobox parsing ----------

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_INFOBOX_RE = re.compile(
    r"<table[^>]*class=\"[^\"]*infobox[^\"]*\"[^>]*>(.*?)</table>",
    re.DOTALL | re.IGNORECASE,
)
_ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL | re.IGNORECASE)
_CELL_RE = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.DOTALL | re.IGNORECASE)


def _strip_html(s: str) -> str:
    s = _TAG_RE.sub(" ", s)
    s = s.replace("&nbsp;", " ").replace("&amp;", "&")
    return _WS_RE.sub(" ", s).strip()


def _parse_infobox(html: str) -> dict[str, str]:
    m = _INFOBOX_RE.search(html or "")
    if not m:
        return {}
    rows = _ROW_RE.findall(m.group(1))
    out: dict[str, str] = {}
    for row in rows:
        cells = _CELL_RE.findall(row)
        if len(cells) < 2:
            continue
        key = _strip_html(cells[0]).lower().rstrip(":")
        val = _strip_html(cells[1])
        if key and val:
            out[key] = val
    return out


COUNTRY_KR = {
    "France": "프랑스", "Italy": "이탈리아", "Spain": "스페인",
    "United States": "미국", "USA": "미국",
    "Australia": "호주", "New Zealand": "뉴질랜드",
    "Argentina": "아르헨티나", "Chile": "칠레",
    "Germany": "독일", "Portugal": "포르투갈",
    "South Africa": "남아프리카공화국",
}

REGION_KR = {
    "Bordeaux": "보르도", "Burgundy": "부르고뉴", "Bourgogne": "부르고뉴",
    "Tuscany": "토스카나", "Toscana": "토스카나",
    "Piedmont": "피에몬테", "Piemonte": "피에몬테",
    "Veneto": "베네토",
    "Rioja": "리오하", "Ribera del Duero": "리베라 델 두에로",
    "Napa Valley": "나파 밸리", "Sonoma": "소노마",
    "Barossa Valley": "바로사 밸리", "McLaren Vale": "맥라렌 베일",
    "Marlborough": "말보로", "Central Otago": "센트럴 오타고",
    "Mendoza": "멘도자",
}


def _split_country_region(location_text: str) -> tuple[str | None, str | None]:
    """Heuristic: 'Margaux, Bordeaux, France' → ('France', 'Bordeaux')."""
    parts = [p.strip() for p in location_text.split(",")]
    country = None
    region = None
    for p in parts:
        if p in COUNTRY_KR:
            country = p
            break
    for p in parts:
        if p in REGION_KR:
            region = p
            break
    return country, region


def fetch_winery(name: str) -> dict[str, Any]:
    """Best-effort structured fetch.

    Returns:
        {
          "title": "Château Margaux",
          "wikipedia_url": "...",
          "summary": "First two sentences...",
          "country_en": "France", "country_kr": "프랑스",
          "subregion_en": "Bordeaux", "subregion_kr": "보르도",
          "founded": "1572",
          "infobox": {...raw key/value...},
          "unresolved": [...fields we couldn't resolve...]
        }
    """
    out: dict[str, Any] = {"unresolved": []}
    title = search_title(name)
    if not title:
        return {"unresolved": ["wikipedia_title"], "query": name}
    out["title"] = title

    summary = fetch_summary(title)
    if summary:
        out["wikipedia_url"] = summary.get("content_urls", {}).get("desktop", {}).get("page")
        # First two sentences are usually a clean producer story seed.
        extract = summary.get("extract", "")
        if extract:
            sentences = re.split(r"(?<=[.!?])\s+", extract)
            out["summary"] = " ".join(sentences[:3])

    html = fetch_html(title)
    if html:
        infobox = _parse_infobox(html)
        out["infobox"] = infobox
        loc = infobox.get("location") or infobox.get("region")
        if loc:
            country_en, region_en = _split_country_region(loc)
            if country_en:
                out["country_en"] = country_en
                out["country_kr"] = COUNTRY_KR.get(country_en)
            if region_en:
                out["subregion_en"] = region_en
                out["subregion_kr"] = REGION_KR.get(region_en)
        if "founded" in infobox:
            out["founded"] = infobox["founded"]
    else:
        out["unresolved"].append("infobox")

    # Fallback: scan the summary text for country/region keywords. Works when
    # the infobox is missing or non-standard. The order matches search priority
    # (subregion before country) so "Bordeaux, France" picks both.
    summary_text = out.get("summary", "")
    if "country_en" not in out:
        for c_en in COUNTRY_KR:
            if c_en in summary_text:
                out["country_en"] = c_en
                out["country_kr"] = COUNTRY_KR[c_en]
                break
    if "subregion_en" not in out:
        for r_en in REGION_KR:
            if r_en in summary_text:
                out["subregion_en"] = r_en
                out["subregion_kr"] = REGION_KR[r_en]
                break

    out["unresolved"] = [
        f for f in ("country_en", "country_kr", "subregion_en", "subregion_kr")
        if f not in out
    ]
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m src.wiki_fetcher 'Château Margaux'")
        sys.exit(1)
    result = fetch_winery(" ".join(sys.argv[1:]))
    print(json.dumps(result, ensure_ascii=False, indent=2))
