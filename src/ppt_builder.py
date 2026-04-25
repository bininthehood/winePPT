"""Build a single wine PPT from merged data + template + template_map.

Usage:
    python -m src.ppt_builder _workspace/FR0001_merged.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu


def _hex_to_rgb(hex_str: str) -> RGBColor:
    return RGBColor(int(hex_str[0:2], 16), int(hex_str[2:4], 16), int(hex_str[4:6], 16))


def _replace_paragraph_text(para, new_text: str) -> None:
    """Replace paragraph text while preserving the first run's style."""
    if not para.runs:
        return
    para.runs[0].text = new_text
    for run in para.runs[1:]:
        run.text = ""


def _replace_text_frame_lines(text_frame, lines: list[str]) -> None:
    """Replace each existing paragraph with the corresponding line.
    If existing paragraphs < lines, the trailing lines are appended to the last paragraph.
    """
    paras = text_frame.paragraphs
    for i, para in enumerate(paras):
        if i < len(lines):
            _replace_paragraph_text(para, lines[i])
        else:
            _replace_paragraph_text(para, "")


def _replace_text_frame_single_paragraph(text_frame, value: str) -> None:
    """Replace the first paragraph and clear the rest."""
    paras = text_frame.paragraphs
    if not paras:
        return
    _replace_paragraph_text(paras[0], value)
    for para in paras[1:]:
        _replace_paragraph_text(para, "")


def _format_with_data(template: str, data: dict) -> str:
    """Light templating: {field} or {field[0]} or {field.subfield} or {a[0].b}."""
    import re

    def resolve(path: str) -> Any:
        cur = data
        # split on . or [...]
        tokens = re.findall(r"[^.\[\]]+|\[\d+\]", path)
        for tok in tokens:
            if tok.startswith("[") and tok.endswith("]"):
                idx = int(tok[1:-1])
                cur = cur[idx]
            else:
                cur = cur[tok] if isinstance(cur, dict) else getattr(cur, tok)
        return cur

    def repl(match):
        return str(resolve(match.group(1)))

    return re.sub(r"\{([^}]+)\}", repl, template)


def _vintage_str(data: dict) -> str:
    v = data.get("vintage")
    return str(v) if v is not None else "NV"


def _replace_picture(slide, shape_idx: int, new_image_path: str) -> None:
    old = slide.shapes[shape_idx]
    left, top, width, height = old.left, old.top, old.width, old.height
    sp = old._element
    sp.getparent().remove(sp)
    slide.shapes.add_picture(new_image_path, left, top, width, height)


def _gauge_fill(group_shape, rect_names: list[str], n: int, fill_color, empty_color, sort_by_left: bool):
    rects = []
    for sub in group_shape.shapes:
        if sub.name in rect_names:
            rects.append(sub)
    if sort_by_left:
        rects.sort(key=lambda s: s.left or 0)
    for i, rect in enumerate(rects):
        rect.fill.solid()
        rect.fill.fore_color.rgb = fill_color if i < n else empty_color


def _replace_paragraph_in_group(group_shape, child_name: str, new_text: str) -> bool:
    for sub in group_shape.shapes:
        if sub.name == child_name and sub.has_text_frame:
            tf = sub.text_frame
            paras = tf.paragraphs
            if paras:
                _replace_paragraph_text(paras[0], new_text)
                return True
    return False


def build(merged_data_path: str,
          template_path: str = "templates/template.pptx",
          output_path: str | None = None,
          template_map_path: str = "src/template_map.json") -> dict:
    data = json.load(open(merged_data_path, encoding="utf-8"))
    tmap = json.load(open(template_map_path, encoding="utf-8"))

    # 빈티지 문자열 사전 계산 (포맷 치환용)
    data["vintage_str"] = _vintage_str(data)
    # region 평면화 (포맷 치환에서 dot access 단순화)
    region = data.get("region", {})
    for k, v in region.items():
        data.setdefault(k, v)

    prs = Presentation(template_path)
    slide = prs.slides[0]
    shapes = list(slide.shapes)
    warnings: list[dict] = []

    for slot_name, sd in tmap["slots"].items():
        try:
            method = sd["method"]
            if method == "replace_paragraph":
                shape = shapes[sd["shape_idx"]]
                tf = shape.text_frame
                paras = tf.paragraphs
                txt = _format_with_data(sd["format"], data)
                _replace_paragraph_text(paras[sd.get("para_idx", 0)], txt)

            elif method == "replace_text_frame_single_paragraph":
                shape = shapes[sd["shape_idx"]]
                _replace_text_frame_single_paragraph(shape.text_frame, data[sd["value_field"]])

            elif method == "replace_text_frame_lines":
                shape = shapes[sd["shape_idx"]]
                if "lines_template" in sd:
                    lines = [_format_with_data(t, data) for t in sd["lines_template"]]
                elif "lines_field" in sd:
                    lines = list(data[sd["lines_field"]])
                elif "items_field" in sd:
                    fmt = sd["format_per_item"]
                    lines = [_format_with_data(fmt, item) for item in data[sd["items_field"]]]
                else:
                    raise ValueError(f"slot {slot_name}: no lines source")
                _replace_text_frame_lines(shape.text_frame, lines)

            elif method == "replace_paragraph_in_group":
                group = shapes[sd["group_idx"]]
                txt = _format_with_data(sd["format"], data)
                ok = _replace_paragraph_in_group(group, sd["child_name"], txt)
                if not ok:
                    warnings.append({"slot": slot_name, "warn": "child not found"})

            elif method == "gauge_fill_n_of_5":
                group = shapes[sd["group_idx"]]
                value = int(data[sd["value_field"]])
                _gauge_fill(
                    group,
                    sd["rect_names"],
                    value,
                    _hex_to_rgb(sd["fill_color_hex"]),
                    _hex_to_rgb(sd["empty_color_hex"]),
                    sd.get("sort_by_left", True),
                )

            elif method == "replace_picture":
                _replace_picture(slide, sd["shape_idx"], data[sd["source_field"]])

            else:
                warnings.append({"slot": slot_name, "warn": f"unknown method: {method}"})

        except Exception as e:
            warnings.append({"slot": slot_name, "error": str(e)})

    output_path = output_path or f"output/{data['wine_code']}.pptx"
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    prs.save(output_path)

    result = {
        "status": "warn" if warnings else "success",
        "output": output_path,
        "warnings": warnings,
    }
    Path(f"_workspace/{data['wine_code']}_build.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m src.ppt_builder _workspace/FR0001_merged.json")
        sys.exit(1)
    print(json.dumps(build(sys.argv[1]), ensure_ascii=False, indent=2))
