# Wine PPT Automation

와인 명 리스트와 이미지만으로, 균일한 포맷의 한국어 와인 상품 PPT를 대량 생성합니다.

`templates/template.pptx`(클라랑델 루즈 2018 슬라이드 포맷)를 마스터로 삼아, 수백 종의 와인 PPT를 동일한 톤·레이아웃으로 자동 생성합니다.

> Claude Code의 **하네스(에이전트 팀 + 스킬)** 로 동작합니다. 코딩 없이 자연어로 호출합니다.

## 어떻게 동작하나요?

```
와인 명 ─┐
이미지   ├─→  [에이전트 팀 5명]  ─→  output/{wine_code}.pptx
로고     ─┘
```

5명의 전문 에이전트가 순서대로 협업합니다:

1. **wine-researcher** — 웹 검색으로 와인 팩트(지역·품종·도수·평가) 수집
2. **content-writer** — 한국어 마케팅 카피 작성 (균일 톤)
3. **schema-validator** — 누락/길이/타입 검증 게이트
4. **ppt-builder** — `python-pptx`로 템플릿에 데이터·이미지 삽입
5. **uniformity-qa** — 단건 무결성 + 배치 균일성 검증

오케스트레이터(`wine-ppt-pipeline` 스킬)가 이 5단계를 자동 진행합니다.

---

## 설치 (1회만)

### 1. 사전 요구사항

- macOS / Linux / Windows (WSL 권장)
- Python 3.10 이상
- [Claude Code](https://claude.com/claude-code) 설치 완료
- (선택) [LibreOffice](https://www.libreoffice.org/) — QA 미리보기 PNG 변환에 사용. 미설치 시 해당 단계만 스킵됨

### 2. 레포 클론 및 의존성 설치

```bash
git clone git@github.com:bininthehood/winePPT.git
cd winePPT
pip install -r requirements.txt
```

### 3. 템플릿 확인

`templates/template.pptx`가 마스터 슬라이드입니다. 이 형식이 모든 출력 PPT의 레이아웃 기준이 됩니다.

다른 디자인을 쓰고 싶다면 같은 위치에 동일 파일명으로 교체하시면 됩니다 (단, 첫 빌드 시 `src/template_map.json`을 새로 만들어야 합니다).

---

## 사용법

### Step 1. 입력 준비

#### (1) 와인 리스트 (CSV)

`data/wines/list.csv`를 만듭니다 (`list.example.csv`를 복사해서 시작하세요):

```csv
wine_code,wine_name,vintage_hint
FRCD001,Clarendelle Rouge,2018
ITSG003,Antinori Tignanello,2019
ESRJ005,Marqués de Cáceres Reserva,2017
```

| 컬럼 | 설명 | 예시 |
|------|------|------|
| `wine_code` | 영문 4자 + 숫자 3자 (자유 부여, 파일명에 사용) | `FRCD001` |
| `wine_name` | 검색 시작점이 되는 와인 영문명 | `Clarendelle Rouge` |
| `vintage_hint` | 빈티지 (NV는 비워두기) | `2018` |

> **wine_code 작명 팁**: 국가 2자 + 와이너리 약자 2자 + 일련번호 3자 추천. 예: `FR`(France) + `CD`(Clarence Dillon) + `001` = `FRCD001`. 100개 이상이어도 알아보기 쉽습니다.

#### (2) 와인 이미지

각 와인 코드별로 와인병/라벨 이미지를 배치합니다:

```
data/images/
├── FRCD001.png
├── ITSG003.jpg
└── ESRJ005.jpeg
```

또는 디렉토리 형태(여러 이미지를 와인별로 묶고 싶을 때):

```
data/images/
└── FRCD001/
    ├── main.png      ← 이게 사용됨
    └── back.png
```

지원 포맷: `.png`, `.jpg`, `.jpeg`. 권장 비율: 세로 4:5 또는 9:16 (와인병 형태에 맞춤).

#### (3) 브랜드 로고

```
data/logos/shindongwine.png
```

모든 슬라이드의 푸터에 동일하게 들어갑니다. 투명 배경 PNG 권장.

---

### Step 2. Claude Code로 호출

프로젝트 디렉토리에서 Claude Code를 실행하고 자연어로 요청합니다:

#### 단건 생성

```
FRCD001 PPT 만들어줘
```

또는

```
Clarendelle Rouge 2018 와인 PPT 생성해줘. 코드는 FRCD001.
```

#### 배치 생성

```
data/wines/list.csv에 있는 와인들 전부 PPT 만들어줘
```

또는

```
와인 PPT 배치 생성
```

#### 부분 재실행

이미 한 번 생성된 후 일부만 다시 작업할 때:

| 요청 예시 | 실행되는 것 |
|----------|------------|
| `FRCD001 카피만 다시 써줘` | content-writer → validator → builder → qa |
| `FRCD001 PPT만 다시 빌드` | ppt-builder → qa |
| `FRCD001 QA만 다시` | uniformity-qa |
| `FRCD001 톤이 너무 딱딱해, 다시 써줘` | content-writer (톤 가이드 재학습) → 이후 |

오케스트레이터가 자동으로 어떤 단계부터 다시 실행할지 판단합니다.

---

### Step 3. 첫 실행 — 템플릿 매핑 검토 (1회만 필요)

처음 PPT를 빌드할 때, `ppt-builder`가 `templates/template.pptx`를 분석해서 슬롯 매핑(`src/template_map.json`)을 자동 생성합니다.

이때 다음과 같이 **사용자에게 검토 요청**이 옵니다:

```
템플릿 분석 결과:
- shape[5] → tagline (텍스트: "오브리옹의 정신을 담아낸 와인")
- shape[12] → producer_story (텍스트: "1934년 클라랑스 딜롱이...")
- shape[40,41,42,43,44] → sweetness_gauge (도형 5개, fill_n_of_5 방식)
- shape[1] → wine_image (PICTURE 타입)
- ...

이 매핑이 맞나요? (y/n)
```

검토 후 확정하면 이후 모든 빌드는 이 매핑을 재사용합니다. **이 단계는 1번만 거치면 됩니다.**

> 매핑이 틀린 채로 진행하면 모든 출력 PPT에 같은 오류가 전파되니, 처음에만 신중히 확인해주세요.

---

### Step 4. 결과 확인

```
output/
├── FRCD001.pptx
├── ITSG003.pptx
└── ESRJ005.pptx
```

`_workspace/` 디렉토리에는 중간 산출물(리서치 JSON, 카피 JSON, QA 리포트)이 남아있어 감사·디버깅 시 유용합니다.

배치 모드 시 마지막에 다음과 같은 리포트가 출력됩니다:

```
✓ 처리 완료: 50건 중 47건 성공, 2건 경고, 1건 실패

성공 (47): output/ 디렉토리 확인
경고 (2):
  - ITSG003: tagline 길이 outlier (8자, 평균 18자)
  - FRBD012, FRBD013: 셀링포인트 유사도 0.91 (중복 의심)
실패 (1):
  - ESRJ005: wine-researcher가 'not_found' 반환. 와인명 확인 필요.

전체 보고: _workspace/batch_qa.json
```

---

## 친구와 공유하는 법 (private repo)

이 레포는 private입니다. 친구와 공유하려면 **GitHub Collaborator**로 추가하세요:

1. https://github.com/bininthehood/winePPT/settings/access 접속
2. **Add people** 클릭
3. 친구의 GitHub 사용자명 또는 이메일 입력 → **Add to repository**
4. 친구는 이메일 초대를 수락하면 clone/push 가능

> Private 레포의 collaborator는 GitHub Free 플랜에서도 **무제한**입니다.

친구가 받은 후 해야 할 것:

```bash
git clone git@github.com:bininthehood/winePPT.git
cd winePPT
pip install -r requirements.txt
# data/ 안에 본인 와인 리스트, 이미지, 로고 배치
# Claude Code 실행
```

**주의**: `data/wines/*.csv`, `data/images/`, `data/logos/`는 `.gitignore`에 들어 있으므로, 친구의 와인 데이터는 본인 로컬에만 남고 push되지 않습니다. 각자 자기 데이터로 사용 가능합니다.

---

## 트러블슈팅

### `python-pptx` import 실패

```bash
pip install -r requirements.txt
```

가상환경 사용을 권장합니다:

```bash
python -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 첫 빌드에서 슬롯 매핑이 이상함

`src/template_map.json`을 삭제하고 다시 실행하면 재분석됩니다:

```bash
rm src/template_map.json
```

이후 Claude Code에서 다시 PPT 생성을 요청하면 분석부터 다시 시작합니다.

### 한글이 깨져 보임 (자모 분리)

- 시스템에 한글 폰트가 설치되어 있는지 확인 (`AppleGothic`, `Noto Sans KR` 등)
- 템플릿 PPT의 폰트가 시스템에 없으면 폰트가 fallback되며 자모가 분리될 수 있음
- LibreOffice 미리보기에서만 발생하면 무시해도 됨 (PowerPoint에서 정상)

### "wine-researcher가 not_found 반환"

- `wine_name` 컬럼의 영문명이 부정확할 가능성. 생산자 공식 페이지에서 정확한 이름 확인
- 빈티지 정보를 빼고 재시도해보세요 (`vintage_hint` 비우고)

### 톤이 일관되지 않음

- `_workspace/batch_qa.json`을 확인. `outliers` 또는 `near_duplicates` 항목에 어떤 와인이 튀는지 표시됨
- 해당 와인만 `{wine_code} 카피만 다시 써줘`로 부분 재실행

### LibreOffice 미설치

QA 미리보기 PNG 생성만 스킵됩니다. 다른 검증은 정상 동작.

```bash
# macOS
brew install --cask libreoffice
# Ubuntu
sudo apt install libreoffice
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
│   ├── wines/list.example.csv             # 와인 리스트 예시
│   ├── images/                            # 와인별 이미지 (gitignore)
│   └── logos/                             # 로고 (gitignore)
├── src/
│   ├── ppt_builder.py                     # python-pptx 빌드 함수 (첫 실행 시 생성)
│   └── template_map.json                  # 템플릿 슬롯 매핑 (첫 실행 시 생성)
├── output/                                # 생성된 PPT (gitignore)
└── _workspace/                            # 중간 산출물 (gitignore)
```

---

## 동작 원리 더 알아보기

각 에이전트의 책임 범위와 데이터 흐름은 [`CLAUDE.md`](./CLAUDE.md) 참조.

스킬별 상세 절차:
- [`.claude/skills/wine-data-research/SKILL.md`](./.claude/skills/wine-data-research/SKILL.md) — 출처 우선순위, 검색 패턴
- [`.claude/skills/korean-wine-copywriting/SKILL.md`](./.claude/skills/korean-wine-copywriting/SKILL.md) — 톤 가이드
- [`.claude/skills/wine-schema/SKILL.md`](./.claude/skills/wine-schema/SKILL.md) — 데이터 스키마
- [`.claude/skills/pptx-template-binding/SKILL.md`](./.claude/skills/pptx-template-binding/SKILL.md) — python-pptx 패턴
- [`.claude/skills/wine-ppt-uniformity-qa/SKILL.md`](./.claude/skills/wine-ppt-uniformity-qa/SKILL.md) — 균일성 검증
- [`.claude/skills/wine-ppt-pipeline/SKILL.md`](./.claude/skills/wine-ppt-pipeline/SKILL.md) — 오케스트레이터

---

## 라이선스 / 사용 범위

내부 사용 / 사이드 프로젝트 용도. `templates/template.pptx`의 디자인 권리는 원 소유자(신동와인)에게 있습니다.
