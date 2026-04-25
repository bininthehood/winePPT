# Wine PPT Automation

xlsx 와인 리스트와 이미지·로고만으로, 균일한 포맷의 한국어 와인 상품 PPT를 대량 생성합니다.

`templates/template.pptx`(클라랑델 루즈 2018 슬라이드 포맷)를 마스터로 삼아, 수백 종 와인의 PPT를 동일한 톤·레이아웃으로 자동 생성합니다.

> Claude Code의 **하네스(에이전트 팀 + 스킬)** 로 동작합니다. 코딩 없이 자연어로 호출합니다.

---

## 어떻게 동작하나요?

```
xlsx ──┐
이미지 ├─→  [에이전트 팀 5명]  ─→  output/{wine_code}.pptx
로고  ─┘
```

xlsx에 이미 명시된 정보(와이너리명/제품명/빈티지/이미지파일/로고파일)는 그대로 사용하고, 부가 정보(지역·품종·도수·평가·스토리·노트)만 웹에서 수집하여 한국어 카피로 변환한 뒤 PPT에 삽입합니다.

5명의 전문 에이전트가 협업합니다:

1. **wine-researcher** — 웹 검색으로 부가 팩트 수집 (xlsx의 winery/product_name/vintage가 검색 키)
2. **content-writer** — 한국어 마케팅 카피 작성 (균일 톤)
3. **schema-validator** — 누락/길이/타입/이미지 존재 검증 게이트
4. **ppt-builder** — `python-pptx`로 템플릿에 텍스트·와인이미지·와이너리로고 삽입
5. **uniformity-qa** — 단건 무결성 + 배치 균일성 검증

오케스트레이터(`wine-ppt-pipeline` 스킬)가 5단계를 자동 진행합니다.

---

## 설치 (1회만)

### 1. 사전 요구사항

- macOS / Linux / Windows (WSL 권장)
- Python 3.10 이상
- [Claude Code](https://claude.com/claude-code) 설치 완료
- (선택) [LibreOffice](https://www.libreoffice.org/) — QA 미리보기 PNG 변환에 사용. 미설치 시 해당 단계만 스킵

### 2. 레포 클론 및 의존성 설치

```bash
git clone git@github.com:bininthehood/winePPT.git
cd winePPT

python -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. 템플릿 확인

`templates/template.pptx`가 마스터 슬라이드입니다. 신동와인 푸터 로고는 이 템플릿에 이미 박혀있어 별도 제공 불요. 다른 디자인을 쓰고 싶다면 같은 위치에 동일 파일명으로 교체 (단, 첫 빌드 시 `src/template_map.json`을 새로 만들어야 함).

---

## 입력 데이터 준비

### (1) 와인 리스트 — `data/wines/test_list.xlsx`

엑셀 파일의 첫 시트에 다음 한글 헤더로 작성:

| 컬럼 A | 컬럼 B | 컬럼 C | 컬럼 D | 컬럼 E | 컬럼 F |
|--------|--------|--------|--------|--------|--------|
| 제품코드 | 와이너리명 | 제품명 | 빈티지 | 와인이미지 | 와이너리로고 |
| `FR0001` | `Château Margaux` | `Château Margaux Grand Vin` | `2015` | `FR0001.png` | `chateau_margaux.png` |
| `IT0023` | `Antinori` | `Tignanello` | `2019` | `IT0023.png` | `antinori.png` |
| `NZ0098` | `Cloudy Bay` | `Cloudy Bay Sauvignon Blanc` | `2022` | `NZ0098.png` | `cloudy_bay.png` |

**컬럼 규칙:**

| 컬럼 | 형식 | 설명 |
|------|------|------|
| 제품코드 | `^[A-Z]{2}\d{4}$` | 국가코드 2자 + 일련번호 4자. PPT 파일명 키 |
| 와이너리명 | 영문 | 검색·로고 매칭 키 |
| 제품명 | 영문 | 검색 정확도 결정 |
| 빈티지 | 정수 또는 빈 값 | 빈 값은 NV(Non-Vintage) |
| 와인이미지 | 파일명 | `data/images/` 하위 |
| 와이너리로고 | 파일명 | `data/logos/` 하위, 와이너리별 공유 |

### (2) 와인 이미지 — `data/images/`

xlsx의 `와인이미지` 컬럼 값을 파일명으로 배치:

```
data/images/
├── FR0001.png    ← 600x900 권장 (2:3 세로)
├── IT0023.png
└── NZ0098.png
```

지원 포맷: `.png`, `.jpg`, `.jpeg`. 와인병 형태에 맞춰 세로 비율 권장.

### (3) 와이너리 로고 — `data/logos/`

xlsx의 `와이너리로고` 컬럼 값을 파일명으로 배치 (와이너리별 1개, 같은 와이너리의 여러 와인이 공유):

```
data/logos/
├── chateau_margaux.png    ← 500x500 권장 (정사각)
├── antinori.png
└── cloudy_bay.png
```

투명 배경 PNG 권장. 슬라이드의 와이너리 로고 슬롯에 삽입됩니다.

### 빠른 시작: 100개 테스트 데이터 생성

본인 데이터 없이 빠르게 시도하고 싶다면:

```bash
python scripts/generate_test_data.py
```

→ 100개 와인의 placeholder 이미지/로고와 `data/wines/test_list.xlsx`가 생성됩니다.

---

## 사용법

### Step 1. Claude Code로 호출

프로젝트 디렉토리에서 Claude Code를 실행하고 자연어로 요청합니다.

#### 단건 생성

```
FR0001 PPT 만들어줘
```

#### 전체 배치 생성

```
test_list.xlsx에 있는 와인들 전부 PPT 만들어줘
```

또는

```
와인 PPT 배치 생성
```

#### 부분 재실행

| 요청 예시 | 실행되는 것 |
|----------|------------|
| `FR0001 카피만 다시 써줘` | content-writer → validator → builder → qa |
| `FR0001 PPT만 다시 빌드` | ppt-builder → qa |
| `FR0001 QA만 다시` | uniformity-qa |
| `FR0001 톤이 너무 딱딱해, 다시 써줘` | content-writer (톤 가이드 재학습) → 이후 |

### Step 2. 첫 실행 — 템플릿 매핑 검토 (1회만)

처음 PPT를 빌드할 때, `ppt-builder`가 `templates/template.pptx`를 분석하여 슬롯 매핑(`src/template_map.json`) 초안을 생성합니다. 다음과 같이 검토 요청이 옵니다:

```
템플릿 분석 결과:
- shape[5] → tagline
- shape[12] → producer_story
- shape[40-44] → sweetness_gauge (5칸 fill_n_of_5 방식)
- shape[1] → wine_image (source: wine_image_path)
- shape[2] → winery_logo (source: winery_logo_path)
- ...
이 매핑이 맞나요? (y/n)
```

검토 후 확정하면 이후 모든 빌드는 이 매핑을 재사용합니다. **이 단계는 1번만 거치면 됩니다.**

> 매핑이 틀린 채로 진행하면 모든 출력 PPT에 같은 오류가 전파되니, 처음에만 신중히 확인해주세요. 특히 와인 이미지 슬롯과 와이너리 로고 슬롯이 뒤바뀌지 않았는지 확인.

### Step 3. 결과 확인

```
output/
├── FR0001.pptx
├── IT0023.pptx
└── NZ0098.pptx
```

`_workspace/`에 중간 산출물(research/content/merged/qa JSON)이 보존되어 디버깅에 유용합니다.

배치 모드 마지막 리포트:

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

---

## 친구와 공유하는 법 (private repo)

이 레포는 private입니다. 친구와 공유하려면 **GitHub Collaborator**로 추가:

1. https://github.com/bininthehood/winePPT/settings/access 접속
2. **Add people** 클릭
3. 친구의 GitHub 사용자명/이메일 입력 → **Add to repository**
4. 친구가 이메일 초대 수락하면 clone/push 가능

> Private 레포의 collaborator는 GitHub Free에서도 무제한입니다.

친구가 받은 후:

```bash
git clone git@github.com:bininthehood/winePPT.git
cd winePPT
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# data/wines/test_list.xlsx, data/images/, data/logos/ 본인 데이터로 채우기
# Claude Code 실행
```

**주의**: `data/wines/`, `data/images/`, `data/logos/`는 `.gitignore`로 추적 안 함. 각자 자기 데이터로 사용 가능.

---

## 트러블슈팅

### `python-pptx` 또는 `openpyxl` import 실패

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

### xlsx 헤더 매칭 오류

```
Header mismatch. Got: ['code', 'winery', ...]
```

xlsx 첫 행이 한글 헤더 `제품코드/와이너리명/제품명/빈티지/와인이미지/와이너리로고` 순서인지 확인.

### 첫 빌드의 슬롯 매핑이 이상함

`src/template_map.json` 삭제 후 재실행:

```bash
rm src/template_map.json
```

### 와인 이미지/와이너리 로고 위치가 뒤바뀜

`src/template_map.json`의 `wine_image` / `winery_logo` 슬롯의 `source_field` 값이 각각 `"wine_image_path"` / `"winery_logo_path"`인지 확인. 뒤바뀌어 있으면 수정 후 재빌드.

### 한글이 깨져 보임 (자모 분리)

- 시스템에 한글 폰트 설치 확인 (`AppleGothic`, `Noto Sans KR`)
- 템플릿 폰트가 시스템에 없으면 fallback되며 자모가 분리될 수 있음 (LibreOffice 미리보기에서만 발생, PowerPoint에서는 정상인 경우 다수)

### "wine-researcher가 not_found 반환"

- xlsx의 `제품명`이 부정확할 가능성. 생산자 공식 페이지에서 정확한 영문명 확인
- 빈티지를 빼고 재시도해보세요 (해당 행의 `빈티지` 컬럼 비우기)

### 톤이 일관되지 않음

`_workspace/batch_qa.json`의 `outliers` / `near_duplicates`에 어떤 와인이 튀는지 표시됨. 해당 와인만 `{wine_code} 카피만 다시 써줘`로 부분 재실행.

### LibreOffice 미설치

QA 미리보기 PNG만 스킵됩니다. 다른 검증은 정상 동작.

```bash
brew install --cask libreoffice    # macOS
sudo apt install libreoffice       # Ubuntu
```

---

## 디렉토리 구조

```
.
├── CLAUDE.md                              # Claude Code용 하네스 컨텍스트
├── README.md                              # 이 파일
├── requirements.txt
├── .gitignore
├── .claude/
│   ├── agents/                            # 에이전트 5명 정의
│   └── skills/                            # 스킬 6개 (5 + 오케스트레이터)
├── templates/
│   └── template.pptx                      # 마스터 슬라이드
├── data/
│   ├── wines/test_list.xlsx               # 와인 입력 (gitignore)
│   ├── images/                            # 와인별 이미지 (gitignore)
│   └── logos/                             # 와이너리별 로고 (gitignore)
├── scripts/
│   └── generate_test_data.py              # 100개 테스트 데이터 생성기
├── src/
│   ├── ppt_builder.py                     # python-pptx 빌드
│   ├── template_map.json                  # 첫 실행 시 생성, 검토 후 확정
│   ├── winery_cache.py                    # 와이너리 단위 정보 캐시
│   ├── wiki_fetcher.py                    # Wikipedia 결정적 fetch
│   ├── writer_helpers.py                  # winemaking/selling_points 자동 생성
│   ├── qa.py                              # 단건+배치 QA (LLM 무관)
│   └── regenerate.py                      # builder+qa 재실행 CLI
├── output/                                # 생성된 PPT (gitignore)
└── _workspace/                            # 중간 산출물 (gitignore)
```

---

## 토큰 최적화 (Pro 플랜으로도 100건 처리)

LLM 호출을 최소화하기 위한 5가지 Python 헬퍼:

| 모듈 | 역할 | 효과 |
|------|------|------|
| `src/winery_cache.py` | 와이너리 단위 정보 캐시 | 100건 = 21와이너리 → producer_story LLM 호출 79회 절약 |
| `src/wiki_fetcher.py` | Wikipedia에서 region/founded/varietals 결정적 추출 | researcher 검색 1~2회 절약/와인 |
| `src/writer_helpers.py` | winemaking/selling_points/region_text 자동 생성 | content-writer 슬롯 3개 LLM 무관 |
| `src/qa.py` | 정규식·통계 기반 단건+배치 QA | uniformity-qa 100% Python (LLM 0회) |
| `src/regenerate.py` | merged.json 기반 builder+qa 재실행 | 템플릿 수정 후 재빌드 시 LLM 0회 |

### 와인당 토큰 추정

| 시나리오 | 와인당 평균 | 100건 합 |
|----------|---------|---------|
| 최적화 전 | ~150K | ~15M |
| 최적화 후 (현재) | ~25~40K | ~2.5~4M |
| 재실행 (`regenerate.py`) | ~3K | ~300K |

### 캐시 사용 예시

```bash
python -m src.winery_cache list           # 캐시된 와이너리 목록
python -m src.winery_cache slug "Antinori"  # 슬러그 확인
python -m src.wiki_fetcher "Antinori"      # Wiki에서 직접 fetch
python -m src.qa batch                     # 모든 와인 일괄 QA
python -m src.regenerate all               # 모든 PPT 재빌드 (LLM 0회)
```

---

## 동작 원리 더 알아보기

각 에이전트의 책임 범위와 데이터 흐름은 [`CLAUDE.md`](./CLAUDE.md) 참조.

스킬별 상세:
- [`.claude/skills/wine-data-research/SKILL.md`](./.claude/skills/wine-data-research/SKILL.md)
- [`.claude/skills/korean-wine-copywriting/SKILL.md`](./.claude/skills/korean-wine-copywriting/SKILL.md)
- [`.claude/skills/wine-schema/SKILL.md`](./.claude/skills/wine-schema/SKILL.md)
- [`.claude/skills/pptx-template-binding/SKILL.md`](./.claude/skills/pptx-template-binding/SKILL.md)
- [`.claude/skills/wine-ppt-uniformity-qa/SKILL.md`](./.claude/skills/wine-ppt-uniformity-qa/SKILL.md)
- [`.claude/skills/wine-ppt-pipeline/SKILL.md`](./.claude/skills/wine-ppt-pipeline/SKILL.md)

---

## 라이선스 / 사용 범위

내부 사용 / 사이드 프로젝트 용도. `templates/template.pptx`의 디자인 권리는 원 소유자(신동와인)에게 있습니다.
