---
name: pptx-template-binding
description: python-pptx로 templates/template.pptx에 데이터·와인이미지·와이너리로고를 삽입하여 output/{wine_code}.pptx를 생성할 때 반드시 사용. ppt-builder 에이전트의 핵심 절차. 텍스트 슬롯 교체, 이미지/로고 교체, 게이지 도형 채우기를 다룬다. ".pptx 생성", "PPT 빌드", "템플릿 바인딩", "python-pptx" 같은 표현에서도 트리거.
---

# pptx-template-binding

PPT 템플릿의 레이아웃·폰트·색상을 보존하면서 데이터만 안전하게 삽입하는 패턴.

## Why

shape를 새로 만들거나, paragraph 자체를 교체하거나, run 구조를 무시하고 text를 통째로 set하면 폰트/색상/굵기/들여쓰기가 다 날아간다. python-pptx에서 안전한 교체는 "기존 run의 .text만 바꾼다"가 유일한 정답이다.

## 안전한 텍스트 교체 패턴

### 단일 run paragraph

```python
from pptx import Presentation
prs = Presentation("templates/template.pptx")
slide = prs.slides[0]
for shape in slide.shapes:
    if not shape.has_text_frame:
        continue
    for para in shape.text_frame.paragraphs:
        for run in para.runs:
            if run.text == "{{tagline}}":
                run.text = "오브리옹의 정신을 담아낸 와인"
```

### 다중 run paragraph (스타일 보존)

```python
def replace_paragraph_text(para, new_text):
    if not para.runs:
        return
    para.runs[0].text = new_text
    for run in para.runs[1:]:
        run.text = ""
```

## Placeholder 매칭 — template_map.json

템플릿의 어떤 shape가 어떤 데이터 슬롯에 대응하는지 사전 매핑한다. 첫 실행 시 자동 분석해 `src/template_map.json` 초안을 만들고, **사용자 검토를 받은 뒤 잠금**.

### 자동 분석 절차 (first run)

```python
def analyze_template(template_path):
    prs = Presentation(template_path)
    slide = prs.slides[0]
    candidates = []
    for idx, shape in enumerate(slide.shapes):
        if shape.has_text_frame:
            text = shape.text_frame.text
            candidates.append({
                "shape_idx": idx,
                "shape_name": shape.name,
                "left_emu": shape.left, "top_emu": shape.top,
                "width_emu": shape.width, "height_emu": shape.height,
                "text_preview": text[:80],
                "suggested_field": guess_field(text),
            })
        elif shape.shape_type == 13:
            candidates.append({
                "shape_idx": idx,
                "shape_name": shape.name,
                "type": "picture",
                "size_emu": (shape.width, shape.height),
            })
    return candidates
```

### template_map.json 형식

이 프로젝트는 **이미지가 2종류**: 와인 이미지(상품) + 와이너리 로고. 신동와인 푸터 로고는 템플릿에 박혀있어 교체 안 함.

```json
{
  "template_version": "v1",
  "template_path": "templates/template.pptx",
  "slots": {
    "name_kr_en": { "shape_idx": 3, "method": "replace_paragraph", "format": "{name_kr}\n{name_en}" },
    "tagline": { "shape_idx": 5, "method": "replace_paragraph" },
    "selling_points": { "shape_idx": 9, "method": "replace_text_frame_lines", "line_count": 2 },
    "producer_story": { "shape_idx": 12, "method": "replace_text_frame", "para_count": 4 },
    "region_text": { "shape_idx": 15, "method": "replace_paragraph", "format": "{country_kr} (>{subregion_kr}" },
    "varietals_text": { "shape_idx": 18, "method": "replace_text_frame_lines", "format_per_item": "{name_kr} ({name_en}) {percent}%" },
    "tasting_notes": { "shape_idx": 25, "method": "replace_text_frame_lines", "line_count": 3 },
    "winemaking": { "shape_idx": 28, "method": "replace_text_frame_lines", "line_count": 3 },
    "ratings": { "shape_idx": 30, "method": "replace_paragraph", "format": "{critic}({year}) {score}점" },
    "abv": { "shape_idx": 22, "method": "replace_paragraph", "format": "{abv}%" },
    "sweetness_gauge": { "shape_idx": 40, "method": "gauge", "scale": 5, "style": "fill_n_of_5", "shape_indices": [40,41,42,43,44] },
    "acidity_gauge": { "shape_idx": 45, "method": "gauge", "scale": 5, "style": "fill_n_of_5", "shape_indices": [45,46,47,48,49] },
    "body_gauge": { "shape_idx": 50, "method": "gauge", "scale": 5, "style": "fill_n_of_5", "shape_indices": [50,51,52,53,54] },
    "wine_image": { "shape_idx": 1, "method": "replace_picture", "source_field": "wine_image_path" },
    "winery_logo": { "shape_idx": 2, "method": "replace_picture", "source_field": "winery_logo_path" }
  }
}
```

`source_field`로 데이터 모델의 어떤 키를 사용할지 명시 — 와인 이미지(`wine_image_path`)와 와이너리 로고(`winery_logo_path`)를 분리.

## 이미지 교체 패턴

```python
def replace_picture(slide, shape_idx, new_image_path):
    old = slide.shapes[shape_idx]
    left, top, width, height = old.left, old.top, old.width, old.height
    sp = old._element
    sp.getparent().remove(sp)
    slide.shapes.add_picture(new_image_path, left, top, width, height)
```

이 프로젝트의 이미지 사양:
- 와인 이미지: 600x900 (2:3 세로) — 와인병 사진. 슬롯 종횡비도 세로 추정.
- 와이너리 로고: 500x500 (1:1) — 와이너리 엠블럼. 슬롯 종횡비도 정사각 추정.

비율 불일치 시 contain 처리 (이미지 잘림 방지). 첫 빌드 시 사용자가 결과 확인 후 필요하면 cover 방식으로 변경 가능.

## 게이지 도형 채우기 (당도/산도/바디)

`shape_indices`에 도형 5개 인덱스를 미리 매핑. value(1~5)만큼 진하게 채움:

```python
def fill_n_of_5(slide, shape_indices, n):
    for i, idx in enumerate(shape_indices):
        shape = slide.shapes[idx]
        shape.fill.solid()
        if i < n:
            shape.fill.fore_color.rgb = RGBColor(0x80, 0x00, 0x00)  # 와인색
        else:
            shape.fill.fore_color.rgb = RGBColor(0xCC, 0xCC, 0xCC)  # 회색
```

## 빌드 함수 시그니처

`src/ppt_builder.py`:

```python
def build(merged_data_path: str,
          template_path: str = "templates/template.pptx",
          output_path: str = None,
          template_map_path: str = "src/template_map.json") -> dict:
    """
    Returns: {"status": "success"|"warn"|"error", "warnings": [...], "output": "output/FR0001.pptx"}
    """
    import json
    from pptx import Presentation

    data = json.load(open(merged_data_path))
    tmap = json.load(open(template_map_path))
    prs = Presentation(template_path)
    slide = prs.slides[0]
    warnings = []

    for slot_name, slot_def in tmap["slots"].items():
        try:
            apply_slot(slide, slot_name, slot_def, data)
        except Exception as e:
            warnings.append({"slot": slot_name, "error": str(e)})

    output_path = output_path or f"output/{data['wine_code']}.pptx"
    prs.save(output_path)
    return {"status": "warn" if warnings else "success",
            "warnings": warnings, "output": output_path}
```

`apply_slot`은 method별 dispatcher:
- `replace_paragraph` / `replace_text_frame` / `replace_text_frame_lines`
- `replace_picture` (`source_field`로 wine_image_path / winery_logo_path 구분)
- `gauge`

## 빈티지 처리

`vintage`가 null이면 PPT의 빈티지 슬롯에 "NV" 표시. `name_en` 형식도 `"{product_name}"`만 사용 (vintage 없음).

## 안티패턴

- `shape.text_frame.text = "..."` (전체 교체) → 폰트 등 모든 스타일 소실
- 와인 이미지와 와이너리 로고를 같은 source_field로 매핑 → 한 슬라이드에 같은 이미지 2개
- 템플릿에 박힌 푸터 로고(신동와인)를 와이너리 로고로 잘못 교체 → 푸터 변형
- 게이지 도형의 fill 색상을 매번 다르게 → 균일성 파괴 (와인색 + 회색 두 색만 사용)

## 참조

- python-pptx docs: https://python-pptx.readthedocs.io
- 첫 실행 분석 결과는 사용자 검토 필수. 검토 없이 자동 진행 금지.
