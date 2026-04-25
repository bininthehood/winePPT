---
name: wine-ppt-uniformity-qa
description: 생성된 와인 PPT의 균일성·무결성·데이터 일관성을 검증할 때 반드시 사용. uniformity-qa 에이전트의 핵심 절차. 단건/배치 모두 다루며 텍스트 무결성·레이아웃·톤 균일성·데이터 일관성을 점검한다. "PPT QA", "균일성 검사", "PPT 검증", "배치 검증" 같은 표현에서도 트리거.
---

# wine-ppt-uniformity-qa

수백 개 와인 PPT 사이의 균일성을 검증하는 절차.

## Why

대량 생성 작업에서 가장 큰 리스크는 "한두 개만 어딘가 어긋나는 것". 사용자가 매번 100개를 일일이 보는 것은 비현실적이므로, 자동 검증으로 outlier만 골라낸다. 1개당 모든 항목 통과보다, 100개 사이의 분포가 일관된지가 더 중요할 수 있다.

## 검증 4축

1. **텍스트 무결성** (단건): 슬롯 채워졌는지, 인코딩 정상인지, 오버플로우인지
2. **레이아웃 무결성** (단건): 도형 개수/위치/폰트가 템플릿과 일치하는지
3. **데이터 일관성** (단건): merged.json의 값이 실제 PPT 텍스트와 일치하는지
4. **톤 균일성** (배치): 여러 PPT의 카피 톤이 outlier 없는지

## 1. 텍스트 무결성

### 1-1. 빈 슬롯 검출

```python
from pptx import Presentation

def find_empty_slots(pptx_path):
    prs = Presentation(pptx_path)
    issues = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            text = shape.text_frame.text.strip()
            # 템플릿 placeholder 잔존 검출
            if "{{" in text or "TODO" in text or text == "":
                if shape.name not in WHITELIST_EMPTY_SHAPES:
                    issues.append({"shape_name": shape.name, "text": text[:50]})
    return issues
```

`WHITELIST_EMPTY_SHAPES`는 의도적으로 비어있을 수 있는 도형들 (예: 게이지 빈 칸).

### 1-2. 한글 자모 분리 검출

```python
import re
JAMO_PATTERN = re.compile(r'[ᄀ-ᇿ㄰-㆏]')  # 한글 자모 영역

def check_jamo_split(text):
    return bool(JAMO_PATTERN.search(text))
```

자모 분리(예: "ㅋㅡㄹㅏㄹㅏㄴㄷㅔㄹ")는 인코딩 문제이거나 폰트 미지원 시 발생. 발견 즉시 fail.

### 1-3. 오버플로우 추정

python-pptx는 실제 렌더링 길이를 모른다. 추정만 가능:

```python
def estimate_overflow(shape, max_chars_per_line, max_lines):
    text = shape.text_frame.text
    lines = text.split("\n")
    if len(lines) > max_lines:
        return True
    for line in lines:
        if len(line) > max_chars_per_line:
            return True
    return False
```

`max_chars_per_line`은 template_map에 슬롯별로 기록. 정확한 검증은 LibreOffice 변환 후 시각 검토.

## 2. 레이아웃 무결성

### 2-1. 도형 개수 비교

```python
def compare_shape_count(template_path, output_path):
    t = Presentation(template_path).slides[0]
    o = Presentation(output_path).slides[0]
    return {
        "template_count": len(t.shapes),
        "output_count": len(o.shapes),
        "match": len(t.shapes) == len(o.shapes)
    }
```

이미지 교체 시 add_picture 후 원본 삭제 누락이면 +1 차이가 난다.

### 2-2. 폰트 화이트리스트 검사

템플릿에서 사용된 폰트를 미리 추출하여 화이트리스트로 사용:

```python
def collect_template_fonts(template_path):
    fonts = set()
    prs = Presentation(template_path)
    for slide in prs.slides:
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for para in shape.text_frame.paragraphs:
                for run in para.runs:
                    if run.font.name:
                        fonts.add(run.font.name)
    return fonts
```

출력 PPT에서 화이트리스트에 없는 폰트가 등장하면 warn.

## 3. 데이터 일관성

merged.json과 실제 PPT 텍스트 대조:

```python
def consistency_checks(merged_path, pptx_path):
    data = json.load(open(merged_path))
    text = extract_all_text(Presentation(pptx_path))
    issues = []

    # name_en은 정확히 일치하는 부분문자열로 존재해야 함
    if data["name_en"] not in text:
        issues.append({"field": "name_en", "expected": data["name_en"], "found": "absent"})

    # abv 값이 텍스트에 등장
    abv_str = f"{data['abv']}"
    if abv_str not in text and f"{data['abv']:.1f}" not in text:
        issues.append({"field": "abv", "expected": abv_str, "found": "absent"})

    # varietals 합 검증
    total_pct = sum(v["percent"] for v in data["varietals"])
    if not (99 <= total_pct <= 101):
        issues.append({"field": "varietals_sum", "expected": "100", "found": total_pct})

    return issues
```

## 4. 톤 균일성 (배치)

배치 입력은 `_workspace/*_merged.json` 묶음.

### 4-1. tagline 길이 분포

```python
import statistics

def tagline_outliers(merged_files):
    lengths = [(f, len(json.load(open(f))["tagline"])) for f in merged_files]
    mean = statistics.mean(l for _, l in lengths)
    stdev = statistics.stdev(l for _, l in lengths) if len(lengths) > 1 else 0
    threshold = 2 * stdev
    return [(f, l) for f, l in lengths if abs(l - mean) > threshold]
```

### 4-2. 종결 어미 분포

```python
ENDING_PATTERNS = {
    "함": r"함\.?$",
    "보임": r"보임\.?$",
    "어우러짐": r"어우러짐\.?$",
    "이다": r"이다\.?$",
}

def ending_distribution(merged_files):
    counts = defaultdict(int)
    for f in merged_files:
        notes = json.load(open(f))["tasting_notes_kr"]
        for note in notes:
            for name, pat in ENDING_PATTERNS.items():
                if re.search(pat, note):
                    counts[name] += 1
                    break
            else:
                counts["other"] += 1
    return dict(counts)
```

`other`가 5% 이상이면 톤 가이드 위반 와인이 섞여있다는 뜻.

### 4-3. 금칙어 검사

```python
BLACKLIST = ["최고", "최강", "넘버원", "유일무이", "맛있는", "맛난", "꼭 마셔봐야"]

def check_blacklist(merged_files):
    violations = []
    for f in merged_files:
        data = json.load(open(f))
        all_text = " ".join([data["tagline"]] + data["selling_points"]
                            + data["tasting_notes_kr"] + data["winemaking_kr"]
                            + [data["producer_story_kr"]])
        for word in BLACKLIST:
            if word in all_text:
                violations.append({"wine_code": data["wine_code"], "word": word})
    return violations
```

### 4-4. 중복 카피 검출

```python
from difflib import SequenceMatcher

def detect_near_duplicates(merged_files, threshold=0.85):
    pairs = []
    data = [(f, json.load(open(f))) for f in merged_files]
    for i in range(len(data)):
        for j in range(i+1, len(data)):
            sp_i = "".join(data[i][1]["selling_points"])
            sp_j = "".join(data[j][1]["selling_points"])
            ratio = SequenceMatcher(None, sp_i, sp_j).ratio()
            if ratio > threshold:
                pairs.append({"pair": [data[i][1]["wine_code"], data[j][1]["wine_code"]], "similarity": ratio})
    return pairs
```

같은 셀링 포인트 카피가 서로 다른 와인에 거의 동일하게 들어간 경우 (LLM의 게으름) 검출.

## LibreOffice 스크린샷 (선택)

```bash
soffice --headless --convert-to png --outdir _workspace/previews/ output/FRCD001.pptx
```

미설치면 스킵. 설치 안내: `brew install --cask libreoffice` (macOS).

## 출력 형식

단건:

```json
{
  "wine_code": "FRCD001",
  "status": "pass" | "warn" | "fail",
  "checks": {
    "text_integrity": {"status": "pass", "issues": []},
    "layout_integrity": {"status": "pass", "issues": []},
    "data_consistency": {"status": "warn", "issues": [...]}
  },
  "preview_path": "_workspace/FRCD001_preview.png"
}
```

배치:

```json
{
  "batch_size": 50,
  "summary": {"pass": 47, "warn": 2, "fail": 1},
  "outliers": {
    "tagline_length": [{"wine_code": "ITSG003", "value": 8, "batch_mean": 18.4}],
    "ending_distribution": {"함": 120, "이다": 40, "other": 12}
  },
  "blacklist_violations": [...],
  "near_duplicates": [...]
}
```

## Python으로 100% 처리 (LLM 호출 0회)

전체 검증 로직은 `src/qa.py`에 구현되어 있다. LLM 추론 없이 통계·정규식·문자열 매칭만으로 충분하다.

```bash
.venv/bin/python -m src.qa single FR0001     # 단건
.venv/bin/python -m src.qa batch             # 모든 _workspace/*_merged.json
```

QA 에이전트는 위 CLI를 Bash로 실행하고 결과 JSON을 그대로 사용자에게 보고한다. 추가 분석이 필요한 경우(예: 사용자가 "왜 outlier인지 설명")에만 LLM이 개입.

## 안티패턴

- 통과/실패만 보고 → 사용자가 무엇을 봐야 할지 모름. 항상 어떤 슬롯/필드가 문제인지 명시.
- LibreOffice 변환을 필수로 → 미설치 환경에서 전체 QA가 막힘. 선택 사항으로.
- 모든 outlier를 fail 처리 → 정상 범위 차이까지 막혀 진행 불가. statistical outlier는 warn으로.
- 자동 수정 → QA의 책임 범위 밖. 보고만 하고 해당 에이전트에게 재작업 요청.
- LLM으로 outlier 톤 분석 → 통계로 충분히 detect 가능. LLM 호출 추가 금지.
