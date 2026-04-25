---
name: wine-schema
description: 와인 데이터 JSON(research + content)을 통합 스키마로 검증할 때 반드시 사용. schema-validator 에이전트의 핵심 절차. xlsx 입력 컬럼 매핑, 필수 필드 누락·길이 제약·타입 오류를 검출하고 ppt-builder로 진행 가능 여부를 판정한다. "스키마 검증", "데이터 검증", "필드 누락 확인", "xlsx 컬럼 매핑" 같은 표현에서도 트리거.
---

# wine-schema

PPT 빌드 전 데이터를 검증하는 단일 진실 공급원(schema definition + validator).

## Why

검증 게이트가 없으면 빈 placeholder가 들어가거나 텍스트가 슬롯을 넘쳐 디자인이 깨진 PPT가 양산된다. 빌드 후 발견하면 처음부터 다시 만들어야 한다.

## 입력 형식 (xlsx)

`data/wines/test_list.xlsx` (또는 같은 형식의 다른 .xlsx).

| 컬럼 | 한글 헤더 | 내부 키 | 예시 | 비고 |
|------|---------|--------|------|------|
| A | 제품코드 | `wine_code` | `FR0001` | 국가코드 2자 + 일련번호 4자. 파일명 키 |
| B | 와이너리명 | `winery` | `Château Margaux` | 영문 고유명사. researcher 검색 키 |
| C | 제품명 | `product_name` | `Château Margaux Grand Vin` | researcher 검색 키 |
| D | 빈티지 | `vintage` | `2015` 또는 빈 값(NV) | integer 또는 null |
| E | 와인이미지 | `wine_image_filename` | `FR0001.png` | `data/images/` 하위 파일명 |
| F | 와이너리로고 | `winery_logo_filename` | `chateau_margaux.png` | `data/logos/` 하위 파일명 |

xlsx 헤더의 한글 그대로 사용. 컬럼 순서는 고정이지만 헤더명으로 매칭하는 것을 권장.

## 통합 데이터 스키마 (merged.json)

xlsx 입력 + research(웹) + content(카피)의 병합 결과.

```json
{
  "wine_code": "string (^[A-Z]{2}\\d{4}$ 형식)",
  "winery": "string (xlsx 입력)",
  "product_name": "string (xlsx 입력)",
  "vintage": "integer (1900~현재년도) | null (NV)",

  "name_kr": "string (1~30자, content-writer가 음차)",
  "name_en": "string (보통 product_name + ' ' + vintage)",

  "region": {
    "country_kr": "string",
    "country_en": "string",
    "subregion_kr": "string",
    "subregion_en": "string",
    "appellation_kr": "string | null",
    "appellation_en": "string | null"
  },

  "varietals": [
    { "name_kr": "string", "name_en": "string", "percent": "integer (1~100)" }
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

  "wine_image_path": "string (data/images/{wine_image_filename})",
  "winery_logo_path": "string (data/logos/{winery_logo_filename})",

  "sources": ["url", ...]
}
```

## 검증 단계

### Step 1: xlsx 로드 및 행 추출

```python
import openpyxl, json

def load_xlsx(path="data/wines/test_list.xlsx"):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    headers = [cell.value for cell in ws[1]]
    expected = ["제품코드", "와이너리명", "제품명", "빈티지", "와인이미지", "와이너리로고"]
    assert headers == expected, f"Header mismatch: {headers}"
    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0] is None: continue
        rows.append({
            "wine_code": row[0],
            "winery": row[1],
            "product_name": row[2],
            "vintage": row[3],
            "wine_image_filename": row[4],
            "winery_logo_filename": row[5],
        })
    return rows
```

### Step 2: 입력 행 검증 (researcher 호출 전)

xlsx 한 행에 대해 ppt 생성 전 다음을 검증:

- `wine_code` 정규식 `^[A-Z]{2}\d{4}$` 준수
- `winery`, `product_name`이 비어있지 않음
- `vintage`가 정수이거나 null (빈 값이면 NV로 처리)
- `data/images/{wine_image_filename}` 파일 존재
- `data/logos/{winery_logo_filename}` 파일 존재

이 단계 통과해야 wine-researcher 호출.

### Step 3: 병합 데이터 검증 (researcher + writer 호출 후)

```python
research = json.load(open(f"_workspace/{wine_code}_research.json"))
content = json.load(open(f"_workspace/{wine_code}_content.json"))
xlsx_input = ...  # 위 Step 1에서 추출
merged = {**xlsx_input, **research, **content}
```

xlsx 입력 필드(`wine_code`, `winery`, `product_name`, `vintage`, `wine_image_filename`, `winery_logo_filename`)는 우선순위 최상위. 다른 단계가 덮어쓰면 type_error로 보고.

### Step 4: 필수 필드 검증 (누락 시 fail)

xlsx에서 온 것:
- `wine_code`, `winery`, `product_name`, `wine_image_path`, `winery_logo_path`
- `vintage` (NV는 null 허용)

researcher가 채울 것:
- `region.country_kr`, `region.subregion_kr`
- `varietals[0].name_kr`, `varietals[0].percent`
- `abv`
- `sweetness`, `acidity`, `body`

content-writer가 채울 것:
- `name_kr`
- `tagline`, `selling_points[0]`, `tasting_notes_kr[0]`
- `winemaking_kr[0]`, `producer_story_kr`

### Step 5: 길이 제약 (위반 시 fail)

| 필드 | 최대 길이 |
|------|---------|
| name_kr | 30 |
| tagline | 25 |
| selling_points[i] | 80 |
| tasting_notes_kr[i] | 60 |
| winemaking_kr[i] | 40 |
| producer_story_kr | 280 |

### Step 6: 타입/값 검증

- `vintage`: integer 또는 null. null이면 PPT의 빈티지 슬롯을 "NV"로 표시.
- `abv`: 0 < x ≤ 25.
- `sweetness/acidity/body`: 1~5 정수.
- `varietals[].percent` 합 99~101.
- `ratings[].score`: 50~100.

## 검증 결과 (validation.json)

```json
{
  "wine_code": "FR0001",
  "status": "pass" | "warn" | "fail",
  "missing_fields": ["..."],
  "length_violations": [{"field": "tagline", "actual": 32, "max": 25}],
  "type_errors": [{"field": "abv", "expected": "number 0~25", "found": "string"}],
  "image_check": {"wine_image": "ok", "winery_logo": "ok"},
  "merged_data_path": "_workspace/FR0001_merged.json",
  "next_action": "ppt-builder" | "content-writer-recompress" | "wine-researcher-refetch" | "user-add-image"
}
```

`next_action` 결정:
- `length_violations` 만 → `content-writer-recompress`
- `missing_fields`에 팩트 필드(varietals, region 등) → `wine-researcher-refetch`
- `missing_fields`에 카피 필드(tagline 등) → `content-writer-rewrite`
- `image_check` 실패 → `user-add-image`

## 안티패턴

- 헤더 순서로만 매칭 → 사용자가 헤더 위치를 바꾸면 깨짐. 한글 헤더명으로 매칭.
- 빈티지 빈 값을 0이나 빈 문자열로 채움 → NV(Non-Vintage) 와인 표현 오류. null 유지.
- 자동 보정: 길이 초과 텍스트를 검증자가 잘라서 통과 → 정보 손실 책임을 검증자가 짊. 금지.
- xlsx에서 받은 winery/product_name을 researcher가 다른 값으로 덮어씀 → 데이터 신뢰도 훼손.
