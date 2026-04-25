# Wine PPT Automation

xlsx 와인 리스트 + 와인 이미지 + 와이너리 로고 → 균일한 포맷의 한국어 와인 상품 PPT 대량 생성.

## 하네스: 와인 PPT 자동화

**목표:** `templates/template.pptx` 포맷에 맞춰 수백 종 와인의 PPT를 균일한 톤으로 자동 생성한다.

**에이전트 팀:**

| 에이전트 | 역할 |
|---------|------|
| wine-researcher | xlsx의 winery/product_name/vintage 기반 부가 팩트(지역·품종·도수·평가) 웹 수집 |
| content-writer | 한국어 마케팅 카피 작성 (균일 톤) |
| schema-validator | 입력·필수 필드·길이·이미지 존재 검증 게이트 |
| ppt-builder | python-pptx로 텍스트·와인이미지·와이너리로고 바인딩 |
| uniformity-qa | 단건 무결성 + 배치 균일성 검증 |

**스킬:**

| 스킬 | 용도 | 사용 에이전트 |
|------|------|-------------|
| wine-data-research | 출처 우선순위, 검색 쿼리, sweetness/acidity/body 매핑 | wine-researcher |
| korean-wine-copywriting | 신동와인 스타일 톤 가이드, 음차 규칙, 길이 압축 | content-writer |
| wine-schema | xlsx 컬럼 매핑, 통합 스키마, 검증 절차 | schema-validator |
| pptx-template-binding | python-pptx 안전 패턴, 와인이미지/와이너리로고 분리 매핑 | ppt-builder |
| wine-ppt-uniformity-qa | 4축 검증(텍스트/레이아웃/일관성/톤), outlier 검출 | uniformity-qa |
| wine-ppt-pipeline (오케스트레이터) | xlsx 파싱 + 5단계 파이프라인 + 부분 재실행 + 배치 모드 | 전체 |

**실행 규칙:**

- 와인 PPT 생성/재생성/부분 수정/QA 요청 시 `wine-ppt-pipeline` 스킬을 통해 에이전트 팀으로 처리.
- 단일 단계 요청은 해당 에이전트만 직접 호출 가능.
- 모든 에이전트는 `model: "opus"` 사용.
- 중간 산출물: `_workspace/`. 재실행 시 `_workspace_prev/`로 백업.
- 최종 산출물: `output/{wine_code}.pptx`.
- 첫 와인 처리 시 `src/template_map.json` 미존재면 ppt-builder가 분석 후 **사용자 검토를 받고 확정**. 검토 없는 자동 진행 금지.

**입력 규약:**

- 와인 리스트: `data/wines/test_list.xlsx` (또는 같은 형식 .xlsx)
  - 컬럼: 제품코드 / 와이너리명 / 제품명 / 빈티지 / 와인이미지 / 와이너리로고 (한글 헤더)
  - 제품코드 형식: `^[A-Z]{2}\d{4}$` (국가 2자 + 일련번호 4자)
- 와인 이미지: `data/images/{xlsx의 와인이미지 컬럼 값}` (600x900 권장)
- 와이너리 로고: `data/logos/{xlsx의 와이너리로고 컬럼 값}` (500x500 권장, 와이너리별 다수)
- 신동와인 푸터 로고: `templates/template.pptx`에 박혀있어 별도 제공 불요
- 빈티지 누락 시 NV(Non-Vintage)로 처리

**디렉토리 구조:**

```
.
├── CLAUDE.md
├── README.md
├── requirements.txt
├── .gitignore
├── .claude/
│   ├── agents/
│   │   ├── wine-researcher.md
│   │   ├── content-writer.md
│   │   ├── schema-validator.md
│   │   ├── ppt-builder.md
│   │   └── uniformity-qa.md
│   └── skills/
│       ├── wine-data-research/SKILL.md
│       ├── korean-wine-copywriting/SKILL.md
│       ├── wine-schema/SKILL.md
│       ├── pptx-template-binding/SKILL.md
│       ├── wine-ppt-uniformity-qa/SKILL.md
│       └── wine-ppt-pipeline/SKILL.md     ← 오케스트레이터
├── templates/
│   └── template.pptx
├── data/
│   ├── wines/test_list.xlsx               # 와인 입력
│   ├── images/{wine_image_filename}       # 와인별 이미지
│   └── logos/{winery_logo_filename}       # 와이너리별 로고
├── scripts/
│   └── generate_test_data.py              # 100개 테스트 데이터 생성기
├── src/
│   ├── ppt_builder.py                     # 첫 실행 시 생성
│   └── template_map.json                  # 첫 실행 시 생성, 사용자 검토 후 확정
├── output/                                # 생성 PPT
└── _workspace/                            # 중간 산출물
```

**Python 헬퍼 (LLM 호출 최소화):**

| 모듈 | 역할 |
|------|------|
| `src/winery_cache.py` | 와이너리 단위 producer_story / region 캐시. 21개 와이너리 × 100건이면 79회 LLM 호출 절약 |
| `src/wiki_fetcher.py` | Wikipedia REST/API로 region/founded/varietals 결정적 추출 |
| `src/writer_helpers.py` | winemaking_kr / selling_points / region_text 자동 생성 (정규식·dict) |
| `src/qa.py` | uniformity-qa 100% Python 구현 (단건 + 배치) |
| `src/regenerate.py` | merged.json 기반 builder+qa 재실행 (LLM 0회) |
| `src/ppt_builder.py` | python-pptx 빌드 |

**변경 이력:**

| 날짜 | 변경 내용 | 대상 | 사유 |
|------|----------|------|------|
| 2026-04-25 | 초기 하네스 구성 | 전체 | 와인 PPT 자동화 사이드 프로젝트 시작 |
| 2026-04-25 | xlsx 입력 형식 + 와이너리별 로고로 재구성 | 스킬 4개 + 에이전트 3개 | 실제 입력 데이터(test_list.xlsx 한글 컬럼, 와이너리별 로고 21종)에 맞춰 정확히 매핑 |
| 2026-04-25 | 토큰 최적화 — 와이너리 캐시 / Wikipedia fetch / writer 헬퍼 / Python QA / regenerate CLI | src/* 5개 신규 + 관련 스킬 3개 | Pro 플랜 토큰 한도 대비 100건 배치 가능하도록 와인당 ~150K → ~25~40K |
