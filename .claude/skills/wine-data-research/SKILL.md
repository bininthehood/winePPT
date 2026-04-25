---
name: wine-data-research
description: 와인 한 종에 대한 팩트성 정보(지역·품종·도수·평가·생산자)를 웹에서 수집할 때 반드시 사용. wine-researcher 에이전트의 핵심 절차. 와인 이름·코드·빈티지가 언급되거나, 와인 정보 JSON을 채워야 할 때 트리거된다. "와인 정보 조사", "와인 데이터 수집", "와인 팩트 채우기" 같은 표현에서도 트리거.
---

# wine-data-research

와인 한 종의 팩트를 웹에서 수집해 표준 JSON으로 만드는 절차.

## Why

수백 개의 와인 PPT가 균일하려면 **데이터 수집 단계의 일관성**이 가장 중요하다. 출처 신뢰도가 낮거나, 빈티지가 섞이거나, 환각으로 채운 값이 들어가면 후속 QA가 그것을 잡아내지 못한다. 환각보다 빈칸이 낫다.

## 출처 신뢰도 (높음 → 낮음)

1. **생산자 공식 페이지** (예: clarendelle.com, antinori.it) — 품종 비율, 양조법, 공식 테이스팅 노트
2. **Wine-Searcher** (wine-searcher.com) — 가격 / 지역 / 빈티지별 평가
3. **Vivino** (vivino.com) — 사용자 평점, 일반 정보
4. **전문 매체**: James Suckling, Wine Spectator, Decanter, Wine Advocate — 평가 점수 출처
5. **수입사 페이지** (한국): 신동와인, 나라셀라, 와인앤모어 — 한국어 표기 참고용
6. **블로그/리테일러** — 교차검증 보조용. 단독 출처로 채택 금지.

**규칙**: 동일 필드를 2개 이상의 출처에서 교차 확인. 충돌 시 더 높은 신뢰도 채택, 충돌 사실은 `notes` 필드에 병기.

## 검색 쿼리 패턴

| 목적 | 쿼리 예시 |
|------|----------|
| 기본 정보 | `"{wine_name}" {vintage} producer region varietal` |
| 품종 비율 | `"{wine_name}" {vintage} blend composition merlot cabernet` |
| 평가 점수 | `"{wine_name}" {vintage} James Suckling OR "Wine Spectator" OR Decanter score` |
| 양조 정보 | `"{wine_name}" winemaking aging oak barrel` |
| 한국어 표기 | `"{wine_name}" 시음 노트 site:shindongwine.com OR site:naracellar.com` |

검색 0건이면 변형:
- 빈티지 제거: `"Clarendelle Rouge"` (전체 빈티지 통합 페이지 발견 가능성)
- 생산자명 추가: `"Clarence Dillon" Clarendelle Rouge`
- 영문/원어 변환: 이탈리아 와인은 이탈리아어, 프랑스 와인은 프랑스어 검색

## Sweetness / Acidity / Body 매핑 (1~5)

영문 표현 → 정수:

| 영문 | sweetness | acidity | body |
|------|-----------|---------|------|
| bone dry / very low | 1 | — | — |
| dry / low | 2 | 2 | 2 |
| off-dry / medium-low | 3 | 3 | 3 |
| medium-sweet / medium | 3 | 3 | 3 |
| sweet / medium-high | 4 | 4 | 4 |
| very sweet / high | 5 | 5 | 5 |
| crisp / bright (acidity) | — | 4 | — |
| flabby / low (acidity) | — | 1 | — |
| light-bodied | — | — | 1~2 |
| medium-bodied | — | — | 3 |
| full-bodied / robust | — | — | 4~5 |

레드 와인 기본값(정보 부족 시): sweetness=1, acidity=3, body=3
화이트 드라이 기본값: sweetness=1, acidity=4, body=2
스파클링 기본값: sweetness=2, acidity=4, body=2

이 기본값을 적용했을 때는 `notes` 필드에 "default values applied due to insufficient data"를 기록.

## 한국어 표기 규칙

- 음차 우선, 의역 회피. "Cabernet Sauvignon" → "카베르네 소비뇽" (O), "프랑스 검은 포도" (X).
- 외래어 표기법 준수: "Bordeaux" → "보르도" (O), "보르도우" (X).
- 생산자명에 칭호 포함되면 유지: "Château Margaux" → "샤또 마고" (관용 표기).

## 출력 스키마

```json
{
  "wine_code": "FRCD001",
  "name_kr": "클라랑델 루즈",
  "name_en": "Clarendelle Rouge 2018",
  "vintage": 2018,
  "region": {
    "country_kr": "프랑스",
    "country_en": "France",
    "subregion_kr": "보르도",
    "subregion_en": "Bordeaux",
    "appellation_kr": null,
    "appellation_en": null
  },
  "varietals": [
    {"name_kr": "메를로", "name_en": "Merlot", "percent": 83}
  ],
  "abv": 14.0,
  "sweetness": 1,
  "acidity": 3,
  "body": 4,
  "ratings": [
    {"critic": "James Suckling", "year": 2017, "score": 91}
  ],
  "producer_story": "원어 또는 영문 원본",
  "tasting_notes_raw": "원어 또는 영문 원본",
  "winemaking_raw": "원어 또는 영문 원본",
  "sources": ["url1", "url2"],
  "unresolved": [],
  "notes": []
}
```

`producer_story`/`tasting_notes_raw`/`winemaking_raw`는 한국어 번역본이 아니라 **원어 그대로** 저장한다. content-writer가 한국어 카피로 변환한다.

## 절차

1. 입력 받은 `wine_name`을 그대로 1차 검색.
2. 출처 2개 이상 확인되는 필드부터 채운다.
3. 채우지 못한 필드는 `null` + `unresolved` 배열에 기록.
4. 모든 출처 URL을 `sources`에 기록 (감사 추적).
5. `_workspace/{wine_code}_research.json`에 저장.

## 안티패턴

- 1개 출처만으로 평가 점수 채택 → 빈티지 혼동 위험.
- 와인명에 들어간 단어가 지역인 줄 알고 region 추측 → 환각.
- "Reserve" / "Riserva" 같은 등급 표시를 빈티지로 오해 → 검색 정확도 저하.
- 사용자 리뷰(Vivino 평균 별점)를 critic score로 채택 → 신뢰도 낮음.
