# Wine PPT Automation

와인 명 리스트 + 이미지 → 균일한 포맷의 한국어 와인 상품 PPT 대량 생성.

## 하네스: 와인 PPT 자동화

**목표:** `templates/template.pptx` 포맷에 맞춰 수백 종 와인의 PPT를 균일한 톤으로 자동 생성한다.

**에이전트 팀:**

| 에이전트 | 역할 |
|---------|------|
| wine-researcher | 웹 서치 기반 와인 팩트 수집 (지역·품종·도수·평가) |
| content-writer | 한국어 마케팅 카피 작성 (균일 톤) |
| schema-validator | 필수 필드/길이/타입 검증 게이트 |
| ppt-builder | python-pptx로 템플릿 바인딩하여 .pptx 생성 |
| uniformity-qa | 단건 무결성 + 배치 균일성 검증 |

**스킬:**

| 스킬 | 용도 | 사용 에이전트 |
|------|------|-------------|
| wine-data-research | 출처 우선순위, 검색 패턴, sweetness/acidity/body 매핑 | wine-researcher |
| korean-wine-copywriting | 신동와인 스타일 톤 가이드, 음차 규칙, 길이 압축 | content-writer |
| wine-schema | 통합 데이터 스키마 + 검증 절차 | schema-validator |
| pptx-template-binding | python-pptx 안전 패턴, template_map.json | ppt-builder |
| wine-ppt-uniformity-qa | 4축 검증(텍스트/레이아웃/일관성/톤), outlier 검출 | uniformity-qa |
| wine-ppt-pipeline (오케스트레이터) | 5단계 파이프라인 + 부분 재실행 + 배치 모드 | 전체 |

**실행 규칙:**

- 와인 PPT 생성 / 재생성 / 부분 수정 / QA 요청 시 `wine-ppt-pipeline` 스킬을 통해 에이전트 팀으로 처리하라.
- "와인 정보만 조사" 같은 단일 단계 요청은 해당 에이전트(wine-researcher)만 직접 호출 가능.
- 모든 에이전트는 `model: "opus"` 사용.
- 중간 산출물: `_workspace/`. 재실행 시 `_workspace_prev/`로 백업.
- 최종 산출물: `output/{wine_code}.pptx`.
- 첫 와인 처리 시 `src/template_map.json`이 없으면 ppt-builder가 템플릿 분석 후 **사용자 검토를 받고 확정**한다. 검토 없는 자동 진행 금지.

**입력 규약:**

- 와인 명: CSV (`data/wines/list.csv`) — 컬럼 `wine_code, wine_name, vintage_hint`
- 와인 이미지: `data/images/{wine_code}.{png|jpg|jpeg}` 또는 `data/images/{wine_code}/main.{ext}`
- 브랜드 로고: `data/logos/shindongwine.png` (전체 공통)
- 텍스트 콘텐츠는 웹 서치 기반 자동 수집. 사용자가 별도 제공할 필요 없음.

**디렉토리 구조:**

```
.
├── CLAUDE.md                # 이 파일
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
│   └── template.pptx        # 클라랑델 루즈 슬라이드 (마스터 템플릿)
├── data/
│   ├── wines/list.csv
│   ├── images/{wine_code}.png
│   └── logos/shindongwine.png
├── src/
│   ├── ppt_builder.py       # python-pptx 빌드 함수
│   └── template_map.json    # 템플릿 슬롯 매핑 (첫 실행 시 생성, 사용자 검토 후 확정)
├── output/                  # 생성된 PPT (.gitignore)
└── _workspace/              # 중간 산출물 (.gitignore)
```

**변경 이력:**

| 날짜 | 변경 내용 | 대상 | 사유 |
|------|----------|------|------|
| 2026-04-25 | 초기 하네스 구성 | 전체 | 와인 PPT 자동화 사이드 프로젝트 시작 |
