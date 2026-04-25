"""Re-run builder + QA without touching the LLM-driven research/write phases.

Why
---
Once a wine has been fully researched and the Korean copy written
(producing `_workspace/{code}_merged.json`), all subsequent rebuilds
— template tweaks, gauge color changes, image swaps — are pure
deterministic operations. This CLI lets you regenerate any subset of
PPTs at near-zero token cost.

Usage
-----
    python -m src.regenerate FR0001                # one wine
    python -m src.regenerate all                   # every merged.json present
    python -m src.regenerate FR0001 IT0023 NZ0098  # selected list
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from src.ppt_builder import build
from src.qa import single_qa, batch_qa

WORKSPACE = Path("_workspace")


def _all_codes() -> list[str]:
    return sorted(p.stem.replace("_merged", "") for p in WORKSPACE.glob("*_merged.json"))


def regenerate(codes: list[str]) -> dict:
    summary = {"built": 0, "qa_pass": 0, "qa_warn": 0, "qa_fail": 0, "missing": []}
    per_wine: list[dict] = []

    for code in codes:
        merged = WORKSPACE / f"{code}_merged.json"
        if not merged.exists():
            summary["missing"].append(code)
            continue
        build_result = build(str(merged))
        qa_result = single_qa(code)
        # persist qa
        (WORKSPACE / f"{code}_qa.json").write_text(
            json.dumps(qa_result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        summary["built"] += 1
        summary[f"qa_{qa_result['status']}"] += 1
        per_wine.append({"wine_code": code, "build": build_result["status"],
                         "qa": qa_result["status"]})

    if len(codes) > 1:
        batch_result = batch_qa()
        (WORKSPACE / "batch_qa.json").write_text(
            json.dumps(batch_result, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    return {"summary": summary, "per_wine": per_wine}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    if sys.argv[1] == "all":
        codes = _all_codes()
    else:
        codes = sys.argv[1:]
    if not codes:
        print("No merged.json found in _workspace/. Run the full pipeline first.")
        sys.exit(1)
    result = regenerate(codes)
    print(json.dumps(result, ensure_ascii=False, indent=2))
