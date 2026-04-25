"""Uniformity QA — single + batch, fully deterministic.

Why
---
The original QA design assumed an LLM might be needed for "tone outliers".
In practice, statistics + regex catch the same things at zero token cost:

  - Length distribution: stdev → outliers
  - Ending pattern distribution: regex
  - Near-duplicate copy: difflib.SequenceMatcher
  - Blacklist: literal substring match
  - Per-PPT integrity: shape count, jamo split, missing fields

Run modes
---------
  python -m src.qa single FR0001
  python -m src.qa batch              # all merged.json in _workspace/
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from pptx import Presentation

WORKSPACE = Path("_workspace")
OUTPUT = Path("output")
TEMPLATE = Path("templates/template.pptx")

JAMO = re.compile(r"[ᄀ-ᇿ㄰-㆏]")

ENDING_PATTERNS = {
    "함": re.compile(r"함\.?$"),
    "보임": re.compile(r"보임\.?$"),
    "어우러짐": re.compile(r"어우러짐\.?$"),
    "드러남": re.compile(r"드러남\.?$"),
    "이다": re.compile(r"이다\.?$"),
}

BLACKLIST = (
    "최고", "최강", "넘버원", "유일무이",
    "맛있는", "맛난", "꼭 마셔봐야",
)

OUTLIER_STDEV_THRESHOLD = 2.0
NEAR_DUPLICATE_RATIO = 0.85


def _extract_pptx_text(pptx_path: Path) -> str:
    prs = Presentation(str(pptx_path))
    parts: list[str] = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
            elif shape.shape_type == 6:  # group
                for sub in shape.shapes:
                    if sub.has_text_frame:
                        parts.append(sub.text_frame.text)
    return "\n".join(parts)


def _shape_count(pptx_path: Path) -> int:
    return len(Presentation(str(pptx_path)).slides[0].shapes)


def single_qa(wine_code: str) -> dict[str, Any]:
    merged_path = WORKSPACE / f"{wine_code}_merged.json"
    pptx_path = OUTPUT / f"{wine_code}.pptx"
    if not merged_path.exists() or not pptx_path.exists():
        return {"wine_code": wine_code, "status": "fail", "error": "missing files",
                "merged": str(merged_path), "pptx": str(pptx_path)}

    merged = json.loads(merged_path.read_text(encoding="utf-8"))
    text = _extract_pptx_text(pptx_path)

    text_issues: list[str] = []
    if JAMO.search(text):
        text_issues.append("한글 자모 분리 발견")
    if "{{" in text or "TODO" in text:
        text_issues.append("미치환 placeholder")

    layout_issues: list[str] = []
    template_count = _shape_count(TEMPLATE)
    output_count = _shape_count(pptx_path)
    if template_count != output_count:
        layout_issues.append(f"shape count mismatch: template={template_count}, output={output_count}")

    consistency: list[dict[str, Any]] = []
    expectations = [
        ("name_kr", merged["name_kr"]),
        ("product_name", merged["product_name"]),
        ("country_kr", merged["region"]["country_kr"]),
        ("subregion_kr", merged["region"]["subregion_kr"]),
        ("tagline", merged["tagline"]),
    ]
    if merged.get("vintage") is not None:
        expectations.append(("vintage", str(merged["vintage"])))
    abv_str = f"{merged['abv']}%"
    expectations.append(("abv", abv_str))
    for v in merged["varietals"]:
        expectations.append((f"varietal:{v['name_kr']}", v["name_kr"]))
    if merged.get("ratings"):
        expectations.append(("rating_critic", merged["ratings"][0]["critic"]))

    for field, expected in expectations:
        if expected not in text:
            consistency.append({"field": field, "expected": expected, "found": "absent"})

    total_pct = sum(v["percent"] for v in merged["varietals"])
    if not (99 <= total_pct <= 101):
        consistency.append({"field": "varietals_sum", "expected": "100", "found": total_pct})

    status = "fail" if (text_issues or layout_issues) else ("warn" if consistency else "pass")
    return {
        "wine_code": wine_code,
        "status": status,
        "checks": {
            "text_integrity": {"status": "pass" if not text_issues else "fail", "issues": text_issues},
            "layout_integrity": {"status": "pass" if not layout_issues else "fail", "issues": layout_issues},
            "data_consistency": {"status": "pass" if not consistency else "warn", "issues": consistency},
        },
        "shape_count": output_count,
    }


def _ending_distribution(notes: list[str]) -> dict[str, int]:
    counts: Counter = Counter()
    for note in notes:
        matched = False
        for name, pat in ENDING_PATTERNS.items():
            if pat.search(note):
                counts[name] += 1
                matched = True
                break
        if not matched:
            counts["other"] += 1
    return dict(counts)


def _length_outliers(samples: list[tuple[str, int]]) -> list[dict[str, Any]]:
    if len(samples) < 3:
        return []
    values = [v for _, v in samples]
    mean = statistics.mean(values)
    stdev = statistics.stdev(values)
    if stdev == 0:
        return []
    threshold = OUTLIER_STDEV_THRESHOLD * stdev
    out: list[dict[str, Any]] = []
    for code, v in samples:
        if abs(v - mean) > threshold:
            out.append({"wine_code": code, "value": v, "batch_mean": round(mean, 2)})
    return out


def _blacklist_violations(merged_files: list[Path]) -> list[dict[str, str]]:
    violations: list[dict[str, str]] = []
    for f in merged_files:
        d = json.loads(f.read_text(encoding="utf-8"))
        body = " ".join([d["tagline"], *d["selling_points"], *d["tasting_notes_kr"],
                         *d["winemaking_kr"], d["producer_story_kr"]])
        for word in BLACKLIST:
            if word in body:
                violations.append({"wine_code": d["wine_code"], "word": word})
    return violations


def _near_duplicates(merged_files: list[Path]) -> list[dict[str, Any]]:
    data = [(f, json.loads(f.read_text(encoding="utf-8"))) for f in merged_files]
    pairs: list[dict[str, Any]] = []
    for i in range(len(data)):
        for j in range(i + 1, len(data)):
            sp_i = "".join(data[i][1]["selling_points"])
            sp_j = "".join(data[j][1]["selling_points"])
            ratio = SequenceMatcher(None, sp_i, sp_j).ratio()
            if ratio > NEAR_DUPLICATE_RATIO:
                pairs.append({
                    "pair": [data[i][1]["wine_code"], data[j][1]["wine_code"]],
                    "similarity": round(ratio, 3),
                })
    return pairs


def batch_qa() -> dict[str, Any]:
    merged_files = sorted(WORKSPACE.glob("*_merged.json"))
    if not merged_files:
        return {"batch_size": 0, "summary": {"pass": 0, "warn": 0, "fail": 0}, "outliers": {}, "per_wine": []}

    per_wine: list[dict[str, Any]] = []
    summary = Counter({"pass": 0, "warn": 0, "fail": 0})
    for f in merged_files:
        code = f.stem.replace("_merged", "")
        r = single_qa(code)
        per_wine.append(r)
        summary[r["status"]] += 1

    tagline_lengths = [(json.loads(f.read_text(encoding="utf-8"))["wine_code"],
                        len(json.loads(f.read_text(encoding="utf-8"))["tagline"]))
                       for f in merged_files]
    tagline_outliers = _length_outliers(tagline_lengths)

    all_notes: list[str] = []
    for f in merged_files:
        all_notes.extend(json.loads(f.read_text(encoding="utf-8"))["tasting_notes_kr"])
    ending = _ending_distribution(all_notes)

    return {
        "batch_size": len(merged_files),
        "summary": dict(summary),
        "outliers": {
            "tagline_length": tagline_outliers,
            "ending_distribution": ending,
        },
        "blacklist_violations": _blacklist_violations(merged_files),
        "near_duplicates": _near_duplicates(merged_files),
        "per_wine": per_wine,
    }


def _save(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "single":
        result = single_qa(sys.argv[2])
        _save(WORKSPACE / f"{sys.argv[2]}_qa.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0)

    if len(sys.argv) >= 2 and sys.argv[1] == "batch":
        result = batch_qa()
        _save(WORKSPACE / "batch_qa.json", result)
        print(f"batch_size={result['batch_size']} summary={result['summary']}")
        print(f"outliers: tagline_length={len(result['outliers']['tagline_length'])} "
              f"endings={result['outliers']['ending_distribution']}")
        print(f"blacklist={len(result['blacklist_violations'])} "
              f"near_dup={len(result['near_duplicates'])}")
        sys.exit(0)

    print("Usage:")
    print("  python -m src.qa single FR0001")
    print("  python -m src.qa batch")
