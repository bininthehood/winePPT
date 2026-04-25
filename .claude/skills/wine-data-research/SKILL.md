---
name: wine-data-research
description: 와인 한 종에 대한 팩트성 정보(지역·품종·도수·평가)를 웹에서 수집할 때 반드시 사용. wine-researcher 에이전트의 핵심 절차. xlsx에서 받은 와이너리명·제품명·빈티지를 검색 키로 활용하여 정확도를 높인다. "와인 정보 조사", "와인 데이터 수집", "와인 팩트 채우기" 같은 표현에서도 트리거.
---

# wine-data-research

xlsx에서 받은 식별 정보(winery, product_name, vintage)를 활용해 추가 팩트를 웹에서 수집하는 절차.

## Why

xlsx에 와이너리명/제품명/빈티지가 이미 명시되어 있어 검색 정확도가 매우 높다. researcher의 책임은 "와인이 뭔지 추측"이 아니라, 명확히 식별된 와인에 대한 **부가 팩트**(지역/품종/도수/평가/스토리/노트/양조)를 정확하게 가져오는 것.

환각보다 빈칸이 낫다. 출처가 불확실하면 채우지 않고 `unresolved`에 기록한다.

## 입력으로 이미 받은 것 (검색 키)

| 필드 | 출처 | 사용 |
|------|------|------|
| `winery` | xlsx 컬럼 B | 검색 쿼리 1순위 |
| `product_name` | xlsx 컬럼 C | 검색 쿼리 2순위 |
| `vintage` | xlsx 컬럼 D | 빈티지별 평가 점수 매칭 키 |
| `wine_code` | xlsx 컬럼 A | 식별자 (검색 무관) |

이 값들을 그대로 신뢰. 검색에서 다른 와이너리명/제품명이 나오면 무시.

## 검색해서 채워야 할 것

| 필드 | 우선순위 | 비고 |
|------|---------|------|
| `region` | 필수 | country / subregion / appellation |
| `varietals` | 필수 | 품종명 + 비율 |
| `abv` | 필수 | 도수 |
| `sweetness/acidity/body` | 필수 | 1~5 매핑 |
| `ratings` | 권장 | 빈티지별 평가 점수 |
| `producer_story_raw` | 필수 | 생산자/브랜드 스토리 (원어) |
| `tasting_notes_raw` | 필수 | 빈티지별 테이스팅 노트 (원어) |
| `winemaking_raw` | 필수 | 양조 정보 (원어) |

## 출처 신뢰도 (높음 → 낮음)

1. **생산자 공식 페이지** — `winery` 검색해서 공식 사이트 우선. 품종 비율, 양조법, 공식 노트 출처.
2. **Wine-Searcher** (wine-searcher.com) — 가격/지역/빈티지별 평가 통합
3. **Vivino** (vivino.com) — 사용자 평점, 일반 정보 (critic score는 아님)
4. **전문 매체**: James Suckling, Wine Spectator, Decanter, Wine Advocate — `ratings` 출처
5. **수입사 페이지** (한국): 신동와인, 나라셀라, 와인앤모어 — 한국어 표기 참고
6. **블로그/리테일러** — 보조용. 단독 출처 채택 금지.

규칙: 동일 필드 2개 이상의 출처에서 교차 확인. 충돌 시 더 높은 신뢰도 채택, 충돌 사실은 `notes`에 기록.

## 검색 쿼리 패턴

xlsx 입력을 그대로 활용:

| 목적 | 쿼리 예시 |
|------|----------|
| 기본 정보 | `"{winery}" "{product_name}" {vintage} region varietal abv` |
| 품종 비율 | `"{product_name}" {vintage} blend composition percentage` |
| 평가 점수 | `"{product_name}" {vintage} "James Suckling" OR "Wine Spectator" score` |
| 양조 정보 | `"{winery}" "{product_name}" winemaking aging fermentation` |
| 한국어 표기 | `"{product_name}" 시음 노트 site:shindongwine.com OR site:naracellar.com` |
| 공식 페이지 | `"{winery}" official site` (도메인 식별 후 직접 fetch) |

검색 0건이면 변형:
- 빈티지 제거: `"{winery}" "{product_name}"` (전체 빈티지 통합 페이지)
- product_name 단순화: `"Pavillon Rouge du Château Margaux"` → `"Pavillon Rouge"`
- winery 영문 → 원어: `Antinori` → `Marchesi Antinori` (이탈리아 공식명)

## 빈티지 처리

- xlsx의 vintage가 null/빈 값: NV(Non-Vintage). `vintage: null`로 유지. 평가 점수는 NV 페이지 검색.
- vintage가 있으면: `ratings`는 반드시 해당 빈티지 기준만 채택. 다른 빈티지 점수는 사용 금지.
- 한 와이너리에 같은 product_name + 다른 vintage가 여러 개 있으면 (xlsx에서 흔함): 각 빈티지마다 별도 research.json 생성. 공통 정보(생산자 스토리)는 동일하게 채워도 OK.

## Sweetness / Acidity / Body 매핑 (1~5)

| 영문 | sweetness | acidity | body |
|------|-----------|---------|------|
| bone dry / very low | 1 | — | — |
| dry / low | 2 | 2 | 2 |
| off-dry / medium-low | 3 | 3 | 3 |
| sweet / medium-high | 4 | 4 | 4 |
| very sweet / high | 5 | 5 | 5 |
| crisp / bright | — | 4 | — |
| flabby / low (acidity) | — | 1 | — |
| light-bodied | — | — | 1~2 |
| medium-bodied | — | — | 3 |
| full-bodied / robust | — | — | 4~5 |

레드 기본값(정보 부족 시): sweetness=1, acidity=3, body=3
화이트 드라이 기본값: sweetness=1, acidity=4, body=2
스파클링 기본값: sweetness=2, acidity=4, body=2
디저트 와인 기본값: sweetness=4, acidity=3, body=3

기본값 적용 시 `notes`에 "default values applied due to insufficient data" 기록.

## 한국어 표기 규칙

- 음차 우선, 의역 회피.
- 외래어 표기법 준수: "Bordeaux" → "보르도", "Tuscany" → "토스카나"
- 관용 표기 우선: "Château" → "샤또", "Domaine" → "도멘"
- winery는 가급적 영문 유지하되, 한국어 표기가 정착된 경우만 한글:
  - "Château Margaux" → "샤또 마고"
  - "Antinori" → "안티노리"
  - "Penfolds" → "펜폴즈"

## 출력 스키마

```json
{
  "wine_code": "FR0001",
  "_input": {
    "winery": "Château Margaux",
    "product_name": "Château Margaux Grand Vin",
    "vintage": 2015,
    "wine_image_filename": "FR0001.png",
    "winery_logo_filename": "chateau_margaux.png"
  },
  "winery_kr": "샤또 마고",
  "region": {
    "country_kr": "프랑스", "country_en": "France",
    "subregion_kr": "보르도", "subregion_en": "Bordeaux",
    "appellation_kr": "마고", "appellation_en": "Margaux"
  },
  "varietals": [
    {"name_kr": "카베르네 소비뇽", "name_en": "Cabernet Sauvignon", "percent": 90},
    {"name_kr": "메를로", "name_en": "Merlot", "percent": 7}
  ],
  "abv": 13.5,
  "sweetness": 1, "acidity": 3, "body": 5,
  "ratings": [
    {"critic": "James Suckling", "year": 2017, "score": 100}
  ],
  "producer_story_raw": "Château Margaux is a Premier Cru ...",
  "tasting_notes_raw": "Deep ruby color with ...",
  "winemaking_raw": "Aged 18-24 months in 100% new French oak ...",
  "sources": ["url1", "url2"],
  "unresolved": [],
  "notes": []
}
```

`producer_story_raw`/`tasting_notes_raw`/`winemaking_raw`는 **원어 그대로** 저장. content-writer가 한국어 카피로 변환.

## 절차 (토큰 최적화 적용)

각 단계에서 **결정적 소스 우선 → 캐시 → 마지막 LLM 검색** 순서로 진행한다. 같은 와이너리의 다른 와인은 대부분 LLM 호출 없이 처리된다.

### Step 0: 와이너리 캐시 확인 (LLM 무관)

```python
from src.winery_cache import slug, get_cached, apply_to_research
s = slug(input["winery"])
cached = get_cached(s)
research = {"_input": input, "wine_code": input["wine_code"]}
if cached:
    apply_to_research(research, cached)  # winery_kr, region, producer_story 채워짐
```

캐시에서 채워진 필드(`winery_kr`, `region`, `producer_story_raw`, `producer_story_kr`, `official_url`)는 추가 검색 불요.

### Step 1: Wikipedia 직접 fetch (LLM 무관)

```python
from src.wiki_fetcher import fetch_winery
wiki = fetch_winery(input["winery"])
# region/country가 캐시에 없으면 wiki 결과로 채움
if research.get("region", {}).get("country_en") is None:
    research["region"] = {
        "country_en": wiki.get("country_en"), "country_kr": wiki.get("country_kr"),
        "subregion_en": wiki.get("subregion_en"), "subregion_kr": wiki.get("subregion_kr"),
    }
```

대부분의 유명 와이너리는 Wikipedia에 region/founded/varietals 정보가 있다. 이 단계만으로 region 정보가 채워지면 LLM 검색 1회 절약.

### Step 2: 부족한 필드만 WebSearch (LLM 사용)

이 시점에서 비어있는 필드만 검색:
- 빈티지별 평가 점수 (`ratings`) — 항상 빈티지 의존, 캐시 불가
- 정확한 블렌드 % (`varietals[].percent`) — 빈티지에 따라 달라짐
- 빈티지별 테이스팅 노트 raw (`tasting_notes_raw`)
- abv (Wikipedia 인포박스에 없는 경우 다수)

위 검색 쿼리 패턴 활용. 검색 결과 0건이면 변형(빈티지 제거, product_name 단순화) 1회 재시도.

### Step 3: 캐시 갱신

```python
from src.winery_cache import set_cached
set_cached(s, {
    "winery_kr": research.get("winery_kr"),
    "region": research.get("region"),
    "producer_story_raw": research.get("producer_story_raw"),
    "official_url": wiki.get("wikipedia_url"),
}, filled_for_wine=input["wine_code"])
```

이 와인 처리 후 캐시에 와이너리 레벨 정보를 저장. **다음 와인부터는 Step 0에서 끝남.**

### Step 4: 저장

`_workspace/{wine_code}_research.json` 작성. `unresolved`/`notes` 명시.

## Why this saves tokens

100건 = 21 와이너리 가정:

- producer_story 검색: 100회 → **21회** (캐시로 79회 절약)
- region 검색: 100회 → **0회** (Wikipedia + 캐시)
- WebSearch 입력 토큰: 와인당 ~6K → ~1.5K (Wikipedia로 대체된 분)
- 와인 1건당 평균 토큰: ~150K → ~40K (현재 대비 1/4)

## 안티패턴

- xlsx의 winery/product_name을 무시하고 자체 추측 → 다른 와인 정보로 채워짐
- 한 빈티지의 점수를 다른 빈티지에 차용 → 사실 오류
- Vivino 사용자 평균 별점을 critic score로 채택 → 신뢰도 낮음
- 와이너리는 같지만 product_name이 다른 와인의 정보 차용 (예: "Château Margaux Grand Vin" 정보로 "Pavillon Rouge"를 채움) → 큰 오류
