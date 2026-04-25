---
name: pptx-template-binding
description: python-pptx로 templates/template.pptx에 데이터·이미지를 삽입하여 output/{wine_code}.pptx를 생성할 때 반드시 사용. ppt-builder 에이전트의 핵심 절차. 텍스트 슬롯 교체, 이미지 교체, 게이지 도형 채우기를 다룬다. ".pptx 생성", "PPT 빌드", "템플릿 바인딩", "python-pptx" 같은 표현에서도 트리거.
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

paragraph 안에 여러 run이 있을 때(예: "<b>품종</b> 메를로 83%"), **첫 번째 run에 새 텍스트 전체를 넣고 나머지 run들은 빈 문자열로 만든다**:

```python
def replace_paragraph_text(para, new_text):
    if not para.runs:
        return
    # 첫 run의 스타일을 보존하며 텍스트 교체
    para.runs[0].text = new_text
    # 나머지 run은 비움 (xml 노드는 유지하여 스타일 잃지 않음)
    for run in para.runs[1:]:
        run.text = ""
```

이 함수의 부작용: 첫 run이 굵게/기울임이고 나머지가 일반체였다면 전체가 첫 run 스타일이 된다. 의도한 결과가 아니면 paragraph를 분리해서 처리.

## Placeholder 매칭 — template_map.json

템플릿의 어떤 shape가 어떤 데이터 슬롯에 대응하는지 사전 매핑한다. 첫 실행 시 자동 분석하여 `src/template_map.json`에 저장하고, 이후 빌드는 이 매핑을 재사용.

### 자동 분석 절차 (first run)

```python
def analyze_template(template_path):
    """템플릿의 모든 shape와 텍스트를 추출해 매핑 후보를 출력"""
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
                "suggested_field": guess_field(text)
            })
        elif shape.shape_type == 13:  # PICTURE
            candidates.append({
                "shape_idx": idx,
                "shape_name": shape.name,
                "type": "picture",
                "size_emu": (shape.width, shape.height)
            })
    return candidates
```

`guess_field(text)`는 휴리스틱:
- "당도|산도|바디" 포함 → gauge slot
- 길이 < 30, 단일 줄, "와인" 또는 영문 대문자 다수 → tagline
- 길이 100~300, 줄바꿈 다수 → producer_story
- "지역|품종|도수|노트|양조" 등 라벨 키워드 → 라벨 (값 아님)
- 등등

자동 분석 결과를 사용자에게 보여주고 매핑 확정. 한 번 확정한 `template_map.json`은 잠금(version 필드로 변경 추적).

### template_map.json 형식

```json
{
  "template_version": "v1",
  "template_path": "templates/template.pptx",
  "slots": {
    "tagline": { "shape_idx": 5, "method": "replace_paragraph", "para_idx": 0 },
    "producer_story": { "shape_idx": 12, "method": "replace_text_frame", "para_count": 4 },
    "name_kr_en": { "shape_idx": 3, "method": "replace_paragraph", "para_idx": 0 },
    "abv": { "shape_idx": 22, "method": "replace_paragraph", "para_idx": 0, "format": "{value}%" },
    "varietals": { "shape_idx": 18, "method": "replace_text_frame", "para_per_item": 1 },
    "tasting_notes": { "shape_idx": 25, "method": "replace_text_frame_lines", "line_count": 3 },
    "winemaking": { "shape_idx": 28, "method": "replace_text_frame_lines", "line_count": 3 },
    "selling_points": { "shape_idx": 9, "method": "replace_text_frame_lines", "line_count": 2 },
    "ratings": { "shape_idx": 30, "method": "replace_paragraph", "format": "{critic}({year}) {score}점" },
    "sweetness_gauge": { "shape_idx": 40, "method": "gauge", "scale": 5, "style": "fill_n_of_5" },
    "acidity_gauge": { "shape_idx": 41, "method": "gauge", "scale": 5, "style": "fill_n_of_5" },
    "body_gauge": { "shape_idx": 42, "method": "gauge", "scale": 5, "style": "fill_n_of_5" },
    "wine_image": { "shape_idx": 1, "method": "replace_picture" },
    "logo": { "shape_idx": 50, "method": "replace_picture" }
  }
}
```

## 이미지 교체 패턴

```python
def replace_picture(slide, shape_idx, new_image_path):
    """기존 picture shape의 위치/크기를 보존하며 이미지만 교체"""
    old_shape = slide.shapes[shape_idx]
    left, top, width, height = old_shape.left, old_shape.top, old_shape.width, old_shape.height
    sp = old_shape._element
    sp.getparent().remove(sp)
    slide.shapes.add_picture(new_image_path, left, top, width, height)
```

비율 불일치는 contain 처리(이미지 잘림 방지). 중요한 부분이 잘리면 원본 이미지를 사전에 정사각형/세로 비율로 자른 후 제공받는 것이 깔끔함 — 이 부분은 README의 "이미지 준비 가이드"에 명시.

## 게이지 도형 채우기

당도/산도/바디는 1~5 정수. 템플릿의 표현 방식에 따라:

### 방식 A: N개의 작은 도형 중 N개를 진하게

```python
def fill_n_of_5(slide, shape_indices, n):
    """shape_indices = [40, 41, 42, 43, 44] (5개 도형)
       n = 3 이면 처음 3개를 fill 색상으로, 나머지는 light 색상으로"""
    for i, idx in enumerate(shape_indices):
        shape = slide.shapes[idx]
        if i < n:
            shape.fill.solid()
            shape.fill.fore_color.rgb = RGBColor(0x80, 0x00, 0x00)  # 진한 와인색
        else:
            shape.fill.solid()
            shape.fill.fore_color.rgb = RGBColor(0xCC, 0xCC, 0xCC)  # 회색
```

### 방식 B: 단일 막대의 width 조정

```python
def set_bar_width(slide, shape_idx, value, max_value=5, full_width_emu=...):
    shape = slide.shapes[shape_idx]
    shape.width = int(full_width_emu * value / max_value)
```

템플릿이 어느 방식인지 첫 분석에서 판별하여 `template_map.json`에 기록.

## 빌드 함수 시그니처

`src/ppt_builder.py`:

```python
def build(merged_data_path: str, template_path: str, output_path: str, template_map_path: str = "src/template_map.json") -> dict:
    import json
    from pptx import Presentation

    data = json.load(open(merged_data_path))
    tmap = json.load(open(template_map_path))
    prs = Presentation(template_path)
    slide = prs.slides[0]
    warnings = []

    # 각 슬롯 처리
    for slot_name, slot_def in tmap["slots"].items():
        try:
            apply_slot(slide, slot_name, slot_def, data)
        except Exception as e:
            warnings.append({"slot": slot_name, "error": str(e)})

    prs.save(output_path)
    return {"status": "success" if not warnings else "warn",
            "warnings": warnings, "output": output_path}
```

`apply_slot`은 method별 dispatcher (replace_paragraph / replace_text_frame_lines / replace_picture / gauge).

## 멱등성

같은 입력으로 빌드를 두 번 실행하면 같은 결과가 나와야 한다. python-pptx 자체는 결정적이지만:
- 임시 파일명에 timestamp 사용 금지
- shape z-order 변경 금지

## 안티패턴

- `shape.text_frame.text = "..."` (전체 교체) → 폰트 등 모든 스타일 소실
- 템플릿의 placeholder를 사용하지 않고 매번 textbox `add_textbox`로 새로 그림 → 위치 미세 어긋남
- 이미지를 add_picture만 하고 원본 picture를 안 지움 → 두 이미지 겹침
- 빈 문자열 대신 None을 run.text에 할당 → ValueError
- 게이지를 매번 텍스트로 표현("★★★☆☆") → 폰트에 따라 깨짐. 도형 사용 권장.

## 참조

- python-pptx docs: https://python-pptx.readthedocs.io
- 첫 실행 분석 결과는 사용자가 검토 후 확정. 검토 없이 자동 진행하면 wrong slot 매핑이 모든 출력에 전파된다.
