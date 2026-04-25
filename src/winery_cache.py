"""Per-winery research cache.

Why
---
A 100-wine batch typically contains many wines from the same winery
(test_list.xlsx: 100 wines, 21 wineries). Producer story, region, and the
Korean transliteration of the winery name are identical across all wines
from the same winery. Caching them per-winery eliminates 70%+ of the
researcher's token spend on a typical batch.

Usage
-----
    from src.winery_cache import slug, get_cached, set_cached, missing_fields

    s = slug("Château Margaux")  # -> "chateau_margaux"
    cached = get_cached(s)
    if cached and not missing_fields(cached, ["producer_story_kr", "region"]):
        # Reuse — skip LLM research for these fields.
        ...
    else:
        # Research, then save:
        set_cached(s, {"producer_story_kr": ..., "region": ..., ...})
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CACHE_DIR = Path("_workspace/_cache/winery")

# Fields that are stable across wines of the same winery. Researcher should
# read these from cache when available and only fill missing pieces.
WINERY_LEVEL_FIELDS = (
    "winery_kr",
    "region",
    "producer_story_raw",
    "producer_story_kr",
    "official_url",
)


def slug(winery_name: str) -> str:
    """ASCII slug suitable for a filename. Stable across runs."""
    norm = unicodedata.normalize("NFKD", winery_name).encode("ascii", "ignore").decode("ascii")
    norm = re.sub(r"[^a-zA-Z0-9]+", "_", norm).strip("_").lower()
    return norm or "unknown"


def cache_path(winery_slug: str) -> Path:
    return CACHE_DIR / f"{winery_slug}.json"


def get_cached(winery_slug: str) -> dict[str, Any] | None:
    p = cache_path(winery_slug)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def set_cached(winery_slug: str, data: dict[str, Any], filled_for_wine: str | None = None) -> Path:
    """Merge data into the cache. Existing fields are overwritten by new values
    only when the new value is non-empty — this lets the cache grow incrementally
    as different wines fill different fields."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    p = cache_path(winery_slug)
    existing = get_cached(winery_slug) or {}
    merged = dict(existing)
    for k, v in data.items():
        if v in (None, "", [], {}):
            continue
        merged[k] = v
    merged["filled_at"] = datetime.now(tz=timezone.utc).isoformat(timespec="seconds")
    if filled_for_wine and "filled_first_for" not in merged:
        merged["filled_first_for"] = filled_for_wine
    p.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def missing_fields(cached: dict[str, Any], required: list[str]) -> list[str]:
    """Return the list of `required` fields that are missing or empty in `cached`."""
    out: list[str] = []
    for f in required:
        v = cached.get(f)
        if v in (None, "", [], {}):
            out.append(f)
    return out


def apply_to_research(research: dict[str, Any], cached: dict[str, Any]) -> dict[str, Any]:
    """Copy winery-level fields from cache into a research dict, but never
    overwrite a non-empty existing value. Returns the (possibly-mutated)
    research dict for convenience."""
    for f in WINERY_LEVEL_FIELDS:
        v = cached.get(f)
        if v in (None, "", [], {}):
            continue
        if research.get(f) in (None, "", [], {}):
            research[f] = v
    return research


# CLI utility — list cache state and let humans inspect quickly.
if __name__ == "__main__":
    import sys

    if len(sys.argv) >= 2 and sys.argv[1] == "list":
        if not CACHE_DIR.exists():
            print("(cache empty)")
            sys.exit(0)
        for p in sorted(CACHE_DIR.glob("*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            present = [f for f in WINERY_LEVEL_FIELDS if d.get(f) not in (None, "", [], {})]
            print(f"{p.stem}: {len(present)}/{len(WINERY_LEVEL_FIELDS)} fields ({', '.join(present)})")
        sys.exit(0)

    if len(sys.argv) >= 3 and sys.argv[1] == "slug":
        print(slug(sys.argv[2]))
        sys.exit(0)

    print("Usage:")
    print("  python -m src.winery_cache list")
    print("  python -m src.winery_cache slug 'Château Margaux'")
