---
name: wine-ppt-pipeline
description: 와인 명 리스트와 이미지를 받아 균일한 한국어 와인 PPT를 단건/배치로 생성할 때 반드시 사용. wine-researcher → content-writer → schema-validator → ppt-builder → uniformity-qa 5명의 에이전트 팀을 오케스트레이션하는 메인 워크플로우. "와인 PPT 생성", "와인 PPT 만들어줘", "와인 슬라이드 자동화", "PPT 배치 생성", "다시 만들어줘", "재실행", "방금 PPT 수정", "균일성 다시 검증" 같은 표현에서 트리거.
---

# wine-ppt-pipeline

와인 PPT 자동화의 메인 오케스트레이터. 단건/배치 모두 지원하며, 부분 재실행도 처리한다.

## 입력 형식

### 단건

```
wine_code: FRCD001
wine_name: Clarendelle Rouge 2018
```

이미지: `data/images/FRCD001.{png|jpg|jpeg}` 또는 `data/images/FRCD001/main.{ext}`

### 배치 (CSV)

`data/wines/list.csv`:

```csv
wine_code,wine_name,vintage_hint
FRCD001,Clarendelle Rouge,2018
ITSG003,Antinori Tignanello,2019
...
```

## Phase 0: 컨텍스트 확인

워크플로우 시작 시 기존 산출물 상태를 점검하여 실행 모드를 결정한다.

| 상태 | 사용자 요청 | 모드 |
|------|------------|------|
| `_workspace/{wine_code}_*.json` 없음 | 새 와인 처리 | **초기 실행** |
| `_workspace/{wine_code}_*.json` 있음 | 같은 와인 재처리 + 이미지/이름 변경 | **새 실행** (`_workspace_prev/`로 이동) |
| `_workspace/{wine_code}_*.json` 있음 | "카피만 다시", "QA만 다시" 등 부분 요청 | **부분 재실행** (해당 에이전트만) |
| `_workspace/{wine_code}_qa.json`이 fail | 문제 항목 수정 요청 | **타겟 재실행** (qa의 next_action 따라) |

부분 재실행 매트릭스:

| 사용자 요청 | 실행할 에이전트 |
|----------|---------------|
| "리서치 다시" | wine-researcher → 이후 전체 |
| "카피만 다시" | content-writer → schema-validator → ppt-builder → qa |
| "PPT만 다시" | ppt-builder → qa |
| "QA만 다시" | uniformity-qa |
| "톤이 어색해" | content-writer (강조: 톤 가이드 재학습) → 이후 |

## Phase 1: 팀 구성

```
TeamCreate(
  team_name: "wine-ppt-team-{batch_id}",
  members: [
    "wine-researcher",
    "content-writer",
    "schema-validator",
    "ppt-builder",
    "uniformity-qa"
  ]
)
```

배치 모드에서 와인 수가 10개 미만이면 팀 1개로 순차 처리. 10개 이상이면 wine-researcher와 content-writer만 병렬화 (이미지 I/O와 PPT 빌드는 순차).

## Phase 2: 작업 분배 (단건)

```
TaskCreate(researcher: "FRCD001 리서치", → wine-researcher)
TaskCreate(writer: "FRCD001 카피", blockedBy: [researcher], → content-writer)
TaskCreate(validate: "FRCD001 검증", blockedBy: [writer], → schema-validator)
TaskCreate(build: "FRCD001 빌드", blockedBy: [validate], → ppt-builder)
TaskCreate(qa: "FRCD001 QA", blockedBy: [build], → uniformity-qa)
```

각 단계 완료 후 다음 에이전트가 자동 실행된다 (의존성 기반).

## Phase 2-B: 작업 분배 (배치)

배치는 두 단계로 나눈다:

**Stage A — 데이터 준비 (병렬):**
N개 와인 각각에 대해 (researcher → writer → validator) 파이프라인을 병렬 실행.

**Stage B — 빌드/QA (순차 또는 부분 병렬):**
검증 통과한 와인부터 ppt-builder 실행. 모든 빌드 완료 후 uniformity-qa는 **배치 모드**로 1회 실행 (개별 + 배치 분포 동시 검사).

```
[Stage A 병렬]
wine_1: researcher → writer → validator
wine_2: researcher → writer → validator
...

[Stage B]
ppt-builder(빌드 통과한 와인들)
uniformity-qa(batch mode)
```

## Phase 3: 데이터 흐름

| 산출물 | 생성자 | 사용자 |
|-------|-------|-------|
| `_workspace/{code}_research.json` | wine-researcher | content-writer, schema-validator |
| `_workspace/{code}_content.json` | content-writer | schema-validator |
| `_workspace/{code}_merged.json` | schema-validator | ppt-builder, uniformity-qa |
| `_workspace/{code}_validation.json` | schema-validator | 오케스트레이터(분기), uniformity-qa |
| `output/{code}.pptx` | ppt-builder | uniformity-qa, 사용자 |
| `_workspace/{code}_build.json` | ppt-builder | uniformity-qa |
| `_workspace/{code}_qa.json` | uniformity-qa | 사용자 |
| `_workspace/batch_qa.json` | uniformity-qa | 사용자 (배치 모드) |

중간 산출물(`_workspace/`)은 보존. `_workspace_prev/`로 자동 백업되며 후속 비교/감사에 사용.

## Phase 4: 에러 핸들링

| 에러 | 행동 |
|------|------|
| wine-researcher가 `not_found` 반환 | 사용자에게 와인명 확인 요청, 다음 와인으로 진행 (배치 시) |
| schema-validator가 fail (length만) | content-writer 재호출 (압축 강도 1단계 상승) |
| schema-validator가 fail (필수 필드 누락) | wine-researcher 재호출 (출처 추가 검색) |
| schema-validator가 fail (이미지 누락) | 사용자에게 `data/images/{code}.*` 추가 요청, 해당 와인 보류 |
| ppt-builder warn (1개 슬롯 실패) | 진행. uniformity-qa가 최종 판단 |
| ppt-builder fail (전체 실패) | 1회 재시도. 재실패 시 `template_map.json` 검토 필요 표시 |
| uniformity-qa fail | 어느 단계로 돌아가야 하는지 보고 (next_action). 자동 재실행은 1회까지만. |

재시도 한계:
- 같은 에이전트 같은 작업: 2회 (초회 + 재시도 1회)
- 그 이상은 사용자 개입 요청. 무한 루프 방지.

## Phase 5: 사용자 보고

작업 완료 후:

```
✓ 처리 완료: 50건 중 47건 성공, 2건 경고, 1건 실패

성공 (47): 
- output/ 디렉토리에서 확인 가능

경고 (2):
- ITSG003: tagline 길이 outlier (8자, 평균 18자)
- FRBD012, FRBD013: 셀링포인트 유사도 0.91 (중복 의심)

실패 (1):
- ESRJ005: wine-researcher가 'not_found' 반환. 와인명 확인 필요.

전체 보고: _workspace/batch_qa.json
```

## 테스트 시나리오

### 정상 흐름 (단건)

입력: `wine_code=FRCD001, wine_name="Clarendelle Rouge 2018"`, 이미지 제공됨.

기대 결과:
1. `_workspace/FRCD001_research.json`에 7개 이상 필드 채워짐 (region, varietals, abv 포함).
2. `_workspace/FRCD001_content.json`에 tagline ≤25자, tasting_notes 3줄, winemaking 3줄.
3. `_workspace/FRCD001_validation.json`이 `status: "pass"`.
4. `output/FRCD001.pptx` 생성. python-pptx로 열어 슬라이드 수 == 1, 텍스트 추출 시 와인명/품종/도수 모두 등장.
5. `_workspace/FRCD001_qa.json`이 `status: "pass"` 또는 `warn` (warn은 단건 데이터 일관성 미세 차이만).

### 에러 흐름 (이미지 누락)

입력: `wine_code=XXFOO, wine_name="..."`, `data/images/XXFOO.*` 부재.

기대 결과:
1. 리서치/카피는 정상 진행.
2. schema-validator가 `image_check: "missing"`으로 fail.
3. 오케스트레이터가 사용자에게 이미지 추가 요청. ppt-builder 미실행. 다른 와인은 영향 없이 계속.

### 부분 재실행

기존 `_workspace/FRCD001_*.json` 모두 존재 + 사용자: "FRCD001 카피 톤이 너무 딱딱해, 다시 써줘".

기대 결과:
1. Phase 0이 "부분 재실행: content-writer만"으로 분기.
2. content-writer가 기존 `_workspace/FRCD001_research.json`을 읽고 새로 카피 작성.
3. `_workspace/FRCD001_content.json`이 갱신됨 (`_prev` 백업 생성).
4. schema-validator → ppt-builder → uniformity-qa가 자동 후속 실행.
5. `output/FRCD001.pptx` 갱신.

## 주의

- 빌드 환경에 `python-pptx`가 설치되어 있어야 함. 없으면 첫 실행 시 `pip install python-pptx`를 안내.
- 첫 와인 처리 시 `src/template_map.json`이 없으면 ppt-builder가 분석 후 사용자 검토 요청. 검토 없이 자동 진행 금지 (잘못된 매핑이 모든 출력에 전파됨).
- 배치 시작 전 1건을 dry-run으로 먼저 처리하여 매핑 확정 후 본격 배치 진행 권장.
