---
name: wine-schema
description: 와인 데이터 JSON(research + content)을 통합 스키마로 검증할 때 반드시 사용. schema-validator 에이전트의 핵심 절차. 필수 필드 누락 / 길이 제약 위반 / 타입 오류를 검출하고 ppt-builder로 진행 가능 여부를 판정한다. "스키마 검증", "데이터 검증", "필드 누락 확인" 같은 표현에서도 트리거.
---

# wine-schema

PPT 빌드 전 데이터를 검증하는 단일 진실 공급원(schema definition + validator).

## Why

검증 게이트가 없으면, 조용히 빈 placeholder가 들어가거나 텍스트가 슬롯을 넘쳐 디자인이 깨진 PPT가 양산된다. 빌드 후 발견하면 처음부터 다시 만들어야 한다.

## 통합 데이터 스키마 (merged.json)

```json
{
  "wine_code": "string (FRCD001 형식, 영문 4자 + 숫자 3자)",
  "name_kr": "string (1~30자)",
  "name_en": "string (1~60자)",
  "vintage": "integer (1900 ≤ x ≤ 현재년도) | null (NV의 경우)",

  "region": {
    "country_kr": "string",
    "country_en": "string",
    "subregion_kr": "string",
    "subregion_en": "string",
    "appellation_kr": "string | null",
    "appellation_en": "string | null"
  },

  "varietals": [
    {
      "name_kr": "string",
      "name_en": "string",
      "percent": "integer (1~100)"
    }
  ],

  "abv": "number (0 < x ≤ 25)",
  "sweetness": "integer (1~5)",
  "acidity": "integer (1~5)",
  "body": "integer (1~5)",

  "ratings": [
    { "critic": "string", "year": "integer", "score": "integer (50~100)" }
  ],

  "tagline": "string (≤ 25자)",
  "selling_points": ["string (≤ 80자)", ...],
  "tasting_notes_kr": ["string (≤ 60자)", ...],
  "winemaking_kr": ["string (≤ 40자)", ...],
  "producer_story_kr": "string (≤ 280자)",

  "image_path": "string (data/images/{wine_code}.* 또는 data/images/{wine_code}/main.*)",
  "logo_path": "string (data/logos/shindongwine.png)",

  "sources": ["url", ...]
}
```

## 검증 단계

### Step 1: 파일 로드 및 병합

```python
research = json.load(open(f"_workspace/{wine_code}_research.json"))
content = json.load(open(f"_workspace/{wine_code}_content.json"))
merged = {**research, **content}
```

content가 research를 덮어쓴다. 단, 팩트 필드(`abv`/`vintage`/`varietals`/`region`)는 research 우선이며 content가 이를 덮어쓰면 type_error로 보고.

### Step 2: 필수 필드 존재 검증

다음이 누락되거나 null이면 `missing_fields`에 추가:

- `wine_code`, `name_kr`, `name_en`, `vintage`
- `region.country_kr`, `region.subregion_kr`
- `varietals[0].name_kr`, `varietals[0].percent`
- `abv`, `sweetness`, `acidity`, `body`
- `tagline`, `selling_points[0]`, `tasting_notes_kr[0]`, `winemaking_kr[0]`
- `producer_story_kr`
- `image_path` (파일 존재 확인 포함)

### Step 3: 길이 제약 검증

| 필드 | 최대 길이 |
|------|---------|
| name_kr | 30 |
| name_en | 60 |
| tagline | 25 |
| selling_points[i] | 80 |
| tasting_notes_kr[i] | 60 |
| winemaking_kr[i] | 40 |
| producer_story_kr | 280 |

위반 시 `length_violations`에 `{field, actual, max}` 추가.

### Step 4: 타입/값 검증

- `vintage`: integer 또는 null. null이면 NV(Non-Vintage) 처리.
- `abv`: 0 < x ≤ 25. 정수/실수 모두 허용.
- `sweetness`/`acidity`/`body`: 1~5 정수.
- `varietals[].percent` 합이 99~101 범위 안에 있어야 함 (반올림 허용).
- `ratings[].score`: 50~100.

### Step 5: 이미지 존재 검증

```python
import os, glob
candidates = glob.glob(f"data/images/{wine_code}.*") + glob.glob(f"data/images/{wine_code}/main.*")
if not candidates:
    missing_fields.append("image_path")
else:
    merged["image_path"] = candidates[0]

if not os.path.exists("data/logos/shindongwine.png"):
    missing_fields.append("logo_path")
else:
    merged["logo_path"] = "data/logos/shindongwine.png"
```

## 검증 결과 (validation.json)

```json
{
  "wine_code": "FRCD001",
  "status": "pass" | "warn" | "fail",
  "missing_fields": ["..."],
  "length_violations": [{"field": "tagline", "actual": 32, "max": 25}],
  "type_errors": [{"field": "abv", "expected": "number 0~25", "found": "string"}],
  "image_check": "ok" | "missing",
  "merged_data_path": "_workspace/FRCD001_merged.json",
  "next_action": "ppt-builder" | "content-writer-recompress" | "wine-researcher-refetch"
}
```

`next_action`은 fail의 가장 큰 원인에 따라:
- `length_violations`만 → content-writer-recompress
- `missing_fields`에 팩트 필드(varietals, region 등) → wine-researcher-refetch
- `missing_fields`에 카피 필드(tagline 등) → content-writer-rewrite
- `image_check: missing` → 사용자에게 이미지 추가 요청

## 검증 스크립트 (참조 구현)

`scripts/validate.py`로 번들링 가능. 각 필드 검사를 함수로 분리하여 재사용성 확보.

## 안티패턴

- 자동 보정: 검증자가 길이 초과 텍스트를 잘라서 통과시키는 것 금지. 정보 손실 책임은 content-writer가 진다.
- silently null 처리: 누락을 빈 문자열로 메우고 통과 → fail-soft. 명확하게 fail로 표시.
- 단일 출처 신뢰: research와 content가 충돌할 때 한쪽을 임의로 채택 → 출처별로 분리 보고.
