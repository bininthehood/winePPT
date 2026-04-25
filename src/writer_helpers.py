"""Rule-based copy generators that reduce LLM workload.

Why
---
Three of the five copy slots have enough structure that we can generate
high-quality drafts deterministically:

  1. winemaking_kr — extract aging months / oak type / fermentation method
     from the English raw text via regex, then format into the standard
     3-line schema. The LLM is reserved for cases where extraction fails.

  2. selling_points — at least one slot is a function of the data:
     "{critic} {score}점, {region} 그랑크뤼" type templates.

  3. region_text formatting — pure dict lookup.

The LLM-driven `content-writer` agent should call these helpers first,
review the output, and only invoke the LLM for fields the helpers
returned `None` for, or for the genuinely creative slots
(tagline, tasting_notes_kr).
"""
from __future__ import annotations

import re
from typing import Any

OAK_PATTERNS = [
    (re.compile(r"100%\s*new\s*French\s*oak", re.I), "프렌치 뉴 오크 100%"),
    (re.compile(r"new\s*French\s*oak", re.I), "프렌치 뉴 오크"),
    (re.compile(r"French\s*oak", re.I), "프렌치 오크"),
    (re.compile(r"American\s*oak", re.I), "아메리칸 오크"),
    (re.compile(r"oak\s*barrels?", re.I), "오크"),
    (re.compile(r"stainless\s*steel", re.I), "스테인리스 스틸"),
    (re.compile(r"concrete", re.I), "콘크리트"),
    (re.compile(r"amphora|amphorae", re.I), "암포라"),
]

AGING_MONTHS_RE = re.compile(r"(\d{1,2})(?:\s*-\s*\d{1,2})?\s*months?", re.I)
PARCELS_RE = re.compile(r"(\d{2,3})\s*(?:individual\s*)?(?:vineyard\s*)?parcels?", re.I)
HAND_HARVEST_RE = re.compile(r"hand[- ]?harvest", re.I)
TEMP_FERM_RE = re.compile(r"temperature[- ]?controlled\s*(?:fermentation|vats?|tanks?)", re.I)
CELLAR_YEARS_RE = re.compile(r"cellar(?:ed|ing)?\s*(?:potential\s*of\s*)?(\d+)\+?\s*years?", re.I)


def _first(*candidates: str | None) -> str | None:
    for c in candidates:
        if c:
            return c
    return None


def extract_winemaking_kr(raw_en: str) -> list[str] | None:
    """Return 3 short Korean winemaking lines, or None if extraction failed."""
    if not raw_en:
        return None

    text = raw_en

    # Line 1: harvest / parcel selection
    line1 = None
    parcels = PARCELS_RE.search(text)
    if parcels and HAND_HARVEST_RE.search(text):
        line1 = f"{parcels.group(1)}개 구획별 손수확 선별"
    elif parcels:
        line1 = f"{parcels.group(1)}개 구획별 정밀 선별"
    elif HAND_HARVEST_RE.search(text):
        line1 = "손수확 후 정밀 선별"

    # Line 2: fermentation
    line2 = None
    if TEMP_FERM_RE.search(text):
        line2 = "온도 제어 발효"

    # Line 3: aging
    line3 = None
    oak_kr = None
    for pat, kr in OAK_PATTERNS:
        if pat.search(text):
            oak_kr = kr
            break
    months = AGING_MONTHS_RE.search(text)
    if oak_kr and months:
        n = int(months.group(1))
        line3 = f"{oak_kr}에서 {n}개월 이상 숙성"
    elif oak_kr:
        line3 = f"{oak_kr} 숙성"
    elif months:
        n = int(months.group(1))
        line3 = f"{n}개월 이상 숙성"

    lines = [line1, line2, line3]
    if all(line is None for line in lines):
        return None

    # Fill any remaining None with neutral lines so the slot is complete.
    fallback = ["엄선된 포도 사용", "전통 양조 방식", "충분한 숙성 후 출품"]
    out = [_first(l, fallback[i]) for i, l in enumerate(lines)]
    # Length cap: 40
    return [s[:40] for s in out if s is not None]


REGION_TIER = {
    # Bordeaux Premier Cru
    ("France", "Bordeaux"): "보르도 그랑크뤼",
    # Burgundy Grand Cru — coarse default
    ("France", "Burgundy"): "부르고뉴",
    ("France", "Bourgogne"): "부르고뉴",
    # Tuscany Super Tuscan / Brunello
    ("Italy", "Tuscany"): "토스카나",
    ("Italy", "Toscana"): "토스카나",
    ("Italy", "Piedmont"): "피에몬테",
    ("Italy", "Piemonte"): "피에몬테",
    ("Spain", "Rioja"): "리오하",
    ("Spain", "Ribera del Duero"): "리베라 델 두에로",
    ("USA", "Napa Valley"): "나파 밸리",
    ("Australia", "Barossa Valley"): "바로사 밸리",
    ("New Zealand", "Marlborough"): "말보로",
    ("Argentina", "Mendoza"): "멘도자",
}


def selling_point_from_rating(ratings: list[dict[str, Any]] | None) -> str | None:
    """`James Suckling 100점, Wine Spectator 95점을 받은 빈티지` style line."""
    if not ratings:
        return None
    parts: list[str] = []
    for r in ratings[:2]:  # top two only — keep within 80 chars
        critic = r.get("critic")
        score = r.get("score")
        if not critic or not score:
            continue
        parts.append(f"{critic} {score}점")
    if not parts:
        return None
    return ", ".join(parts) + "을 받은 빈티지"


def selling_point_from_region(region: dict[str, Any] | None) -> str | None:
    if not region:
        return None
    key = (region.get("country_en"), region.get("subregion_en"))
    tier = REGION_TIER.get(key)
    if not tier:
        return None
    return f"{tier}의 기품을 만나볼 수 있는 와인"


def auto_selling_points(merged_or_research: dict[str, Any]) -> list[str]:
    """Generate up to 2 selling points deterministically. The LLM should
    review and replace either with a higher-quality alternative if available."""
    out: list[str] = []
    sp1 = selling_point_from_rating(merged_or_research.get("ratings"))
    if sp1:
        out.append(sp1)
    sp2 = selling_point_from_region(merged_or_research.get("region"))
    if sp2:
        out.append(sp2)
    return [s[:80] for s in out]


def format_region_text(region: dict[str, Any]) -> str:
    """`프랑스 (France) > 보르도 (Bordeaux)` style. Pure formatting, no LLM."""
    parts = [f"{region['country_kr']} ({region['country_en']})"]
    if region.get("subregion_kr"):
        parts.append(f"{region['subregion_kr']} ({region['subregion_en']})")
    if region.get("appellation_kr"):
        parts.append(f"{region['appellation_kr']} ({region['appellation_en']})")
    return " > ".join(parts)


if __name__ == "__main__":
    # Smoke test against FR0001 raw text.
    import json
    from pathlib import Path

    p = Path("_workspace/FR0001_research.json")
    if p.exists():
        r = json.loads(p.read_text(encoding="utf-8"))
        print("winemaking_kr (auto):", extract_winemaking_kr(r.get("winemaking_raw", "")))
        print("selling_points (auto):", auto_selling_points(r))
        print("region_text:", format_region_text(r["region"]))
