---
name: wine-ppt-pipeline
description: data/wines/test_list.xlsx와 이미지·로고를 입력으로 균일한 한국어 와인 PPT를 단건/배치로 생성할 때 반드시 사용. wine-researcher → content-writer → schema-validator → ppt-builder → uniformity-qa 5명의 에이전트 팀을 오케스트레이션하는 메인 워크플로우. xlsx 컬럼(제품코드/와이너리명/제품명/빈티지/와인이미지/와이너리로고)을 파싱하여 처리한다. "와인 PPT 생성", "와인 PPT 만들어줘", "와인 슬라이드 자동화", "PPT 배치 생성", "다시 만들어줘", "재실행", "방금 PPT 수정", "균일성 다시 검증", "xlsx 처리" 같은 표현에서 트리거.
---

# wine-ppt-pipeline

와인 PPT 자동화 메인 오케스트레이터. xlsx 입력 + 이미지 디렉토리 → 균일한 한국어 PPT 일괄 생성.

## 입력 형식

### 기본 입력 (xlsx)

`data/wines/test_list.xlsx` (또는 같은 형식의 다른 .xlsx):

| 컬럼 | 한글 헤더 | 예시 |
|------|---------|------|
| A | 제품코드 | `FR0001` |
| B | 와이너리명 | `Château Margaux` |
| C | 제품명 | `Château Margaux Grand Vin` |
| D | 빈티지 | `2015` 또는 빈 값(NV) |
| E | 와인이미지 | `FR0001.png` (data/images/ 하위 파일명) |
| F | 와이너리로고 | `chateau_margaux.png` (data/logos/ 하위 파일명) |

### 이미지/로고 디렉토리

```
data/images/{wine_image_filename}     # 와인병/라벨 (600x900 권장)
data/logos/{winery_logo_filename}     # 와이너리 엠블럼 (500x500 권장)
```

신동와인 푸터 로고는 templates/template.pptx 내부에 박혀있어 별도 제공 불요.

## Phase 0: 컨텍스트 확인

기존 산출물 상태로 실행 모드 결정.

| 상태 | 사용자 요청 | 모드 |
|------|------------|------|
| `_workspace/{wine_code}_*.json` 없음 | 새 와인 처리 | **초기 실행** |
| `_workspace/{wine_code}_*.json` 있음 | 같은 와인 재처리 + 입력 변경 | **새 실행** (`_workspace_prev/`로 백업) |
| `_workspace/{wine_code}_*.json` 있음 | "카피만 다시", "QA만 다시" | **부분 재실행** |
| `_workspace/{wine_code}_qa.json`이 fail | 문제 항목 수정 요청 | **타겟 재실행** (qa의 next_action 따라) |

부분 재실행 매트릭스:

| 사용자 요청 | 실행 |
|----------|------|
| "리서치 다시" | wine-researcher → 이후 전체 |
| "카피만 다시" | content-writer → validator → builder → qa |
| "PPT만 다시" | ppt-builder → qa |
| "QA만 다시" | uniformity-qa |
| "톤이 어색해" | content-writer (톤 가이드 재학습) → 이후 |

## Phase 1: xlsx 파싱

```python
import openpyxl
from pathlib import Path

def load_input_xlsx(path="data/wines/test_list.xlsx"):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    headers = [c.value for c in ws[1]]
    expected = ["제품코드","와이너리명","제품명","빈티지","와인이미지","와이너리로고"]
    if headers != expected:
        raise ValueError(f"Header mismatch. Got: {headers}")
    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0] is None:
            continue
        rows.append({
            "wine_code": row[0],
            "winery": row[1],
            "product_name": row[2],
            "vintage": row[3],
            "wine_image_filename": row[4],
            "winery_logo_filename": row[5],
            "wine_image_path": f"data/images/{row[4]}",
            "winery_logo_path": f"data/logos/{row[5]}",
        })
    return rows
```

검증:
- 모든 행에 대해 `data/images/{wine_image_filename}`, `data/logos/{winery_logo_filename}` 존재 확인
- 누락된 행은 사용자에게 보고하고 해당 행만 스킵 (배치는 계속 진행)

## Phase 2: 팀 구성

```
TeamCreate(
  team_name: "wine-ppt-team-{batch_id}",
  members: ["wine-researcher", "content-writer", "schema-validator", "ppt-builder", "uniformity-qa"]
)
```

배치 < 10건: 순차. ≥ 10건: researcher/writer 단계만 병렬화.

## Phase 3: 작업 분배

### 단건

```
TaskCreate(researcher: "{wine_code} 리서치", → wine-researcher, input: xlsx 행)
TaskCreate(writer: "{wine_code} 카피", blockedBy: [researcher], → content-writer)
TaskCreate(validate: "{wine_code} 검증", blockedBy: [writer], → schema-validator)
TaskCreate(build: "{wine_code} 빌드", blockedBy: [validate], → ppt-builder)
TaskCreate(qa: "{wine_code} QA", blockedBy: [build], → uniformity-qa)
```

### 배치

**Stage A (병렬)**: 각 와인에 대해 researcher → writer → validator 파이프라인
**Stage B (순차/부분 병렬)**: 검증 통과한 와인부터 ppt-builder. 모두 완료 후 uniformity-qa **배치 모드** 1회.

## Phase 4: 데이터 흐름

| 산출물 | 생성자 | 사용자 |
|-------|-------|-------|
| `_workspace/_xlsx_input.json` | 오케스트레이터 (xlsx 파싱) | 모든 에이전트 |
| `_workspace/{code}_research.json` | wine-researcher | content-writer, validator |
| `_workspace/{code}_content.json` | content-writer | validator |
| `_workspace/{code}_merged.json` | validator | ppt-builder, qa |
| `_workspace/{code}_validation.json` | validator | 오케스트레이터(분기), qa |
| `output/{code}.pptx` | ppt-builder | qa, 사용자 |
| `_workspace/{code}_build.json` | ppt-builder | qa |
| `_workspace/{code}_qa.json` | qa (단건) | 사용자 |
| `_workspace/batch_qa.json` | qa (배치) | 사용자 |

## Phase 5: 에러 핸들링

| 에러 | 행동 |
|------|------|
| xlsx 헤더 불일치 | 즉시 fail. 사용자에게 헤더 형식 안내 |
| 이미지/로고 파일 누락 | 해당 행 스킵, 사용자에게 `data/images/{filename}` 추가 요청 |
| researcher `not_found` | 1회 재시도 (product_name 단순화). 재실패 시 해당 와인만 스킵 |
| validator fail (length) | content-writer 재호출 (압축 강도 ↑) |
| validator fail (필수 필드) | researcher 재호출 (출처 추가 검색) |
| ppt-builder warn (1개 슬롯) | 진행. qa가 최종 판단 |
| ppt-builder fail (전체) | 1회 재시도. 재실패 시 template_map.json 검토 요청 |
| qa fail | next_action에 따라 해당 단계로 되돌림. 자동 재실행 1회까지 |

재시도 한계: 같은 작업 2회 (초회 + 1회). 그 이상은 사용자 개입.

## Phase 6: 사용자 보고

```
✓ 처리 완료: 100건 중 95건 성공, 3건 경고, 2건 실패

성공 (95): output/ 디렉토리 확인
경고 (3):
  - IT0023: tagline 길이 outlier (8자, 평균 18자)
  - FR0012, FR0013: 셀링포인트 유사도 0.91 (중복 의심)
실패 (2):
  - ES0040: 와인이미지 'ES0040.png' 누락
  - NZ0099: wine-researcher 'not_found'

전체 보고: _workspace/batch_qa.json
```

## 테스트 시나리오

### 정상 흐름 (단건)

입력: xlsx 행 `(FR0001, Château Margaux, Château Margaux Grand Vin, 2015, FR0001.png, chateau_margaux.png)`. 두 이미지 파일 존재.

기대:
1. `_workspace/FR0001_research.json` — region(France/Bordeaux/Margaux), varietals, abv, sweetness/acidity/body 채워짐
2. `_workspace/FR0001_content.json` — tagline ≤25자, tasting/winemaking 3줄
3. `_workspace/FR0001_validation.json` — `pass`
4. `output/FR0001.pptx` 생성. 와인 이미지 + 와이너리 로고 둘 다 교체됨
5. `_workspace/FR0001_qa.json` — `pass` 또는 `warn`

### 에러 흐름 (이미지 누락)

xlsx에 `wine_image_filename: "XXFOO.png"` 있는데 파일 부재.

기대:
1. Phase 1 검증에서 `image_check: missing` fail
2. researcher/writer 호출 안 됨
3. 사용자에게 `data/images/XXFOO.png` 추가 요청
4. 다른 와인은 영향 없이 진행

### 부분 재실행

기존 `_workspace/FR0001_*.json` 있음. 사용자: "FR0001 카피 톤이 너무 딱딱해, 다시".

기대:
1. Phase 0 → "부분 재실행: content-writer"
2. content-writer가 기존 research.json을 읽고 새로 카피 작성
3. content.json 갱신 (`_prev` 백업 생성)
4. validator → builder → qa 자동 후속
5. `output/FR0001.pptx` 갱신

## 주의

- `python-pptx`, `openpyxl`, `requests` 필요. `pip install -r requirements.txt`
- 첫 와인 처리 시 `src/template_map.json` 미존재면 ppt-builder가 분석 후 **사용자 검토 요청**. 검토 없는 자동 진행 금지.
- 배치 시작 전 1건 dry-run으로 매핑 확정 후 본격 배치 진행 권장.
- xlsx 파일 경로는 기본 `data/wines/test_list.xlsx`. 사용자가 다른 파일 지정하면 그것 사용.

## 토큰 최적화 모드 (권장)

Python 헬퍼를 적극 활용하여 LLM 호출을 최소화한다.

| 도구 | 역할 | LLM 대체 |
|------|------|---------|
| `src/winery_cache.py` | 와이너리 단위 정보 캐시 (21개 와이너리에 100건 처리해도 producer_story 21회만 작성) | 79회 LLM 호출 절약 |
| `src/wiki_fetcher.py` | Wikipedia에서 region/founded/varietals 결정적 추출 | researcher 검색 1~2회 절약 |
| `src/writer_helpers.py` | winemaking/selling_points/region_text 자동 생성 | content-writer 부분 대체 |
| `src/qa.py` | 단건+배치 검증 (정규식·통계·diff) | uniformity-qa 100% Python |
| `src/regenerate.py` | merged.json 기반 builder+qa 재실행 | 템플릿 수정 시 LLM 호출 0회 |

### 권장 실행 흐름

1. **신규 배치 (초기 실행)**:
   - 각 와인 처리 전 캐시 확인 → wiki fetch → 부족분만 LLM 검색
   - content-writer는 헬퍼로 winemaking/selling_points/region_text 우선 채우고, 비창의 슬롯에만 LLM 사용
   - 캐시 갱신
2. **재빌드 (템플릿/매핑 수정 후)**:
   - `python -m src.regenerate all` — LLM 0회, 모든 PPT 재생성
3. **부분 와인 추가**:
   - 새 와인만 신규 흐름. 기존 와인은 캐시·merged.json에서 즉시 사용

### 예상 토큰 (100건, 21 와이너리 가정)

| 모드 | 와인당 평균 | 총합 |
|------|---------|------|
| 최적화 전 (Opus 단일) | ~150K | ~15M |
| 캐시 + Wiki + Python 헬퍼 적용 | ~25~40K | ~2.5~4M |
| 재실행 (regenerate) | ~3K | ~300K |
