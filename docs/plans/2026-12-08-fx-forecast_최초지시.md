# 달러 환율 전망 카드 — 사용자 지시 원문 · 확정 결정

## 사용자 지시 원문

### 2026-12-08 최초

> 환율 페이지 달러환율 옆에 달러환율 전망을 보여주면 좋겠는데, 그래프가 안될테니 아마도 카드 형태?, 자료수집이 가능한가?

### 2026-12-08 추가 1 (후보 원천 3종 — 네이버 리서치 경제분석 · KB kbthink 월간 비교 · 퍼플렉시티 — 을 보여 준 뒤)

> 기관별 연평균과 범위가 있으면 좋겠어. 퍼플렉시티 쓰지말고 일단 위 소스로 작업해봐. 그리고 내년 전망도 필요해.

- 「위 소스」 = 네이버 증권 리서치 「경제분석」 PDF · KB국민은행 kbthink 환율 전망
- 금지: 퍼플렉시티

### 2026-12-08 추가 2 (선택지 응답)

추출 방식 「가. 자동 수집기 + 하이쿠(근거 문장 대조)」에 대해:

> 가로 할건데, 최신 데이터를 쓰는 거지? 바로 gha 등록하는 것보다 여기서 한번 작업해보고 지시서나 코드, 검사기 등 업데이트 한 다음에 적용하는 건 어때?

- 범위 칸 = 「가. 분기 최저~최고+별표 (추천)」
- 계획 파일 = 「만든다 (추천)」

### 2026-12-08 추가 3 (grill-me 심문 응답)

- 최신 범위 = 「가. 넓게 읽기 (추천)」
- 낡은 값 = 「가. 흐리게+요약 제외 (추천)」
- 확정 = 「가. 이대로 확정 (추천)」 — KB 제외(링크도 안 둠)

### 2026-12-08 추가 4 (로컬 시험 도중)

- 「최신 꺼부터 수집해서 일단 화면 구성해서 보여줘. 푸시해서 프로덕션 서버에」
- 「동시에 수집은 계속하고 서브 에이전트 쓰면 되잖아. 왤케 느리게 작업해?」
- 「개발서버 띄우지 말고 배포하고 프로덕션 에서 확인해」
- GHA 질문(`collect-fx-forecast.yml` 신설) = 「만든다 (추천)」

### 2026-12-08 추가 5 (마무리 보고 뒤)

- 「이번 작업과 무관한 실패랑 미룬 사소한 것 8건도 확인해서 작업해」 — 무관한 실패 = `verify_docs.py`(gotchas-data-collection.md 상한 초과) · `verify_memory_index.py`(12-03 갈고리 184자)

## 조사로 확인한 사실 (2026-12-08)

- 네이버 모바일 API `m.stock.naver.com/api/research/economy?page=N&pageSize=100` 이 200 으로 응답한다. 기존 수집기는 industry·company 만 쓴다. `debenture`(채권)·`invest`(투자정보)도 200 이고 `market_info` 는 404 다.
- 상세는 `…/economy/{researchId}` 이며, `researchContent.attachUrl` 이 PDF 주소다(stock.pstatic.net).
- 경제분석 최근 400건(2026-08-21~12-08) 가운데 2027년 환율·경제 전망 리포트를 낸 곳: 하나·신한·교보·한화·유안타·iM·메리츠·IBK 등.
- 하나증권 「[2027년 환율 전망]」(researchId 14062) PDF 는 글자로 뽑힌다. 4쪽 요약에 「2027년 달러-원은 연평균 1,358원 전망 … 분기평균기준 1분기 1,330원에서 3분기 1,375원까지 상승한 뒤 4분기 1,365원」이 있다. 연간 레인지는 따로 주지 않는다.
- KB국민은행 kbthink 의 「21개 기관 비교」는 **그림 한 장**이다(해외 평균·국내 평균·전체 평균·KB 네 줄의 분기 선그래프). 기관별 숫자가 없고, 본문 글에는 「21개 중 15 하락·7 상승·1 보합」 문장만 있다. robots.txt 는 전체 허용이다.

## 확정된 결정

| #   | 결정                                                                                                                                   | 근거                                 |
| --- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------ |
| D1  | 원천 = 네이버 리서치 경제분석(economy)만. 퍼플렉시티 금지                                                                              | 추가 1                               |
| D2  | KB국민은행 제외 — 숫자도 링크도 안 둔다                                                                                                | 기관별 숫자가 그림에만 있다 · 추가 3 |
| D3  | 추출 = 하이쿠(`latest_haiku()`)가 PDF 앞부분 → JSON(대상 연도·연평균·범위·분기·근거 문장). **근거 문장에 숫자가 없으면 코드가 버린다** | 추가 2                               |
| D4  | 후보 = 제목에 환율·외환·FX·달러·원화·전망 중 하나. 읽은 리포트는 기록해 다시 읽지 않는다                                               | 추가 3 「넓게」                      |
| D5  | 기관 × 대상 연도당 한 줄 — 가장 늦게 발표된 값이 이긴다                                                                                | 추가 2 「최신」                      |
| D6  | 범위: 기관이 연간 범위를 주면 그대로. 안 주면 분기 평균 최저~최고 + 별표                                                               | 추가 2                               |
| D7  | 발표일 6개월 초과 줄은 흐리게 + 중앙값·최저~최고 요약에서 제외(기준은 로컬 시험 뒤 조정 가능)                                          | 추가 3                               |
| D8  | (내 판단) 올해 이후 데이터가 있는 연도만 카드 안 탭으로. 기본 탭 = 내년(없으면 올해). 연도는 `currentYear()` 에서 파생                 | 「내년 전망도 필요」                 |
| D9  | 순서 = ① 로컬 시험(하이쿠 결과 ↔ 내가 직접 읽은 정답표 대조 → 지시문·코드·검사기 수정) ② 카드 화면 ③ 마지막에 GHA 주 1회 등록          | 추가 2                               |
| D10 | 카드 위치(내 판단) = USD/KRW 차트 오른쪽 칸. 나머지 차트는 한 칸씩 밀린다                                                              | 최초 「달러환율 옆」                 |

## 설계 (요약)

- **DB**(공개 테이블, 사외비 아님)
  - `fx_forecasts` — 기관 · 통화쌍(USDKRW) · 대상 연도 · 연평균 · 범위 하단·상단 · 범위 종류(stated|quarterly) · 분기 평균 4칸 · 근거 문장 · researchId · 리포트 제목 · 발표일 · PDF 주소 · 추출 모델. 유일키 (researchId, 통화쌍, 대상 연도)
  - `fx_forecast_scans` — 읽은 researchId · 읽은 시각 · 결과(found|none|rejected|error) · 사유. 같은 리포트를 다시 읽지 않게 한다
- **수집기** `scripts/collect_fx_forecast.py` — 목록 → 제목 필터 → 안 읽은 것만 상세·PDF → 앞쪽 텍스트 → 하이쿠 → 근거 대조 → `WriteSession` upsert. `--dry-run` · `--since` 지원
- **추출 지시문·대조 로직** `scripts/lib/fx_forecast_extract.py`(순수 함수 + 시험)
- **검사기** `scripts/verify_fx_forecast.py` — 근거 문장에 숫자 존재 · 하단 ≤ 연평균 ≤ 상단 · 값 범위 상식선 · 대상 연도 ≥ 발표 연도 · 걸려야 할/걸리면 안 될 표본
- **화면** `lib/fx-forecast/source.ts`(`'use cache'` + `cacheLife('days')` + 새 태그) · 카드 컴포넌트 · `app/etc/fx/page.tsx` 에 배치. 캐시 태그는 `cacheTag`·`ALL_TAGS`·`COLUMN_TO_TAGS` 세 곳
- **자동 실행** GHA 주 1회(③ 단계에서만)

## 남겨 둔 것

- KB국민은행 그림 속 평균값 — 숫자로 옮기지 않는다(지어내기 금지)
- 6개월 기준·제목 핵심어는 로컬 시험 결과로 다시 본다

---

# 구현 계획 (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 네이버 리서치 경제분석 리포트에서 기관별 원/달러 연간 전망(연평균·범위)을 뽑아 환율 페이지 USD/KRW 옆 카드로 보여 준다.

**Architecture:** 파이썬 수집기가 economy 목록 → 제목 필터 → PDF 텍스트 → 하이쿠 JSON → 근거 문장 대조 → `fx_forecasts` upsert. 화면은 `'use cache'` 조회 + 순수 선택 함수(기관별 최신·요약) + 카드 컴포넌트. 자동 실행은 로컬 시험이 끝난 뒤 GHA 주 1회.

**Tech Stack:** Python 3(venv) · postgrest-py(`lib/db.py`) · pymupdf(fitz) · anthropic SDK · Next.js 16(`'use cache'`) · vitest · pytest

**Spec:** 이 문서 윗부분(「확정된 결정」 D1~D10)

## Global Constraints

- 퍼플렉시티 금지(D1) · KB국민은행 제외, 링크도 안 둔다(D2)
- 모델 ID 를 박지 않는다 — `scripts/lib/anthropic_models.py` 의 `latest_haiku()`
- DB 쓰기는 `WriteSession`(캐시 무효화 자동) · 4xx 는 즉시 멈춘다(401·403·429 면 수집 중단, 우회 금지)
- 연도를 코드에 박지 않는다 — TS 는 `currentYear()`(모듈 최상단 상수 금지), 파이썬은 발표일에서 파생
- 새 캐시 태그 `fx_forecasts` 는 `cacheTag` · `app/api/revalidate/route.ts` 의 `ALL_TAGS` · `scripts/lib/revalidate.py` 의 `COLUMN_TO_TAGS` 세 곳 동시
- 낡은 값 기준 `STALE_MONTHS = 6`(D7) — TS 한 곳에만 둔다
- 주석·커밋 메시지는 한국어 · npm(pnpm 금지) · 파이썬은 `scripts/venv`
- `scripts/lib/naver_research.py` 의 `KINDS` 튜플은 **건드리지 않는다**(`collect_naver_research.py:288` 이 이것으로 돌아 economy 가 섞이면 휴머노이드 리서치 수집이 바뀐다)

## Review Focus

1. 같은 기관이 같은 날 두 편(본편 + PPT 판, 예: 신한 13999·13948)을 내면 → researchId 가 큰 쪽이 이긴다(Task 6 `latestPerBroker` 시험)
2. 한 리포트에 올해·내년 전망이 함께 있으면 → 대상 연도별 두 줄로 적재(Task 2 `validate_forecast` · Task 3 upsert 키 시험)
3. 1월 연도 전환 — 2027-01 에 2028 데이터가 없으면 기본 탭은 2027(Task 6 `pickDefaultYear` 시험)
4. 표 전체가 비었을 때 → 카드가 「수집된 전망 없음」을 보이고 페이지는 멀쩡(Task 6 시험)
5. PDF 텍스트는 띄어쓰기가 사라진다(「연평균1,358원」) → 근거 대조는 쉼표·공백을 지우고 비교(Task 2 시험)

---

### Task 1: DB 테이블 2개

**Files:**

- Create: `supabase/migrations/20261208000001_fx_forecasts.sql`
- Modify: `lib/database.types.ts`(MCP `generate_typescript_types` 결과로 교체) · `Architecture.md §7`(테이블 2개 행 추가)

**Interfaces:**

- Produces: `fx_forecasts`(id bigserial PK · pair text not null default 'USDKRW' check (pair = 'USDKRW') · broker text not null · target_year int not null · annual_avg numeric · range_low numeric · range_high numeric · range_kind text check in ('stated','quarterly') · q1 q2 q3 q4 numeric · evidence text not null · naver_research_id int not null · report_title text not null · published_at date not null · pdf_url text · model text not null · created_at timestamptz default now() · unique (naver_research_id, pair, target_year) · index (pair, target_year, published_at desc))
- Produces: `fx_forecast_scans`(naver_research_id int PK · title text · broker text · published_at date · result text check in ('found','none','rejected','error') · note text · attempts int not null default 1 · scanned_at timestamptz default now())
- RLS: 둘 다 enable. `fx_forecasts` 만 anon·authenticated SELECT 정책(공개 데이터). `fx_forecast_scans` 는 정책 없음(service_role 전용)

- [x] **Step 1:** 마이그레이션 작성 → Supabase MCP `apply_migration` 으로 적용
- [x] **Step 2:** 확인 — `execute_sql`: `select count(*) from fx_forecasts` → 0 · 시험 행 1개를 scans 에 넣고 anon 키로 REST `GET /rest/v1/fx_forecast_scans` → 상태 코드와 함께 기록, **행이 하나도 안 보이면 통과**(빈 배열이든 권한 오류든) → 시험 행 삭제
- [x] **Step 3:** 타입 재생성 · Architecture §7 갱신 · 커밋

### Task 2: 추출 순수 함수 `scripts/lib/fx_forecast_extract.py`

**Files:**

- Create: `scripts/lib/fx_forecast_extract.py` · `scripts/lib/test_fx_forecast_extract.py`
- Modify: `scripts/lib/naver_research.py` — `KIND_ECONOMY = "economy"` 추가, `list_url`·`read_url` 의 검사만 `KINDS + (KIND_ECONOMY,)` 로 넓힌다

**Interfaces:**

- Produces:
  - `is_candidate_title(title: str) -> bool` — `환율|외환|FX|달러|원화|전망|Outlook`(대소문자 무시). `Outlook` 은 D4 목록에 없던 것을 더한 것(메리츠 「2027 Outlook #3」 — 「넓게」 취지) → 결정이행에 기록
  - `front_text(pdf_bytes: bytes, front_pages: int = 8, front_chars: int = 15000, extra_chars: int = 15000) -> str` — 앞 `front_pages` 쪽을 `front_chars` 까지 + 그 뒤 쪽 중 `연평균|분기\s*평균|전망치|Forecast` 가 있는 쪽을 `extra_chars` 까지(앞쪽이 한도를 다 먹어 뒤 전망표가 잘리지 않게 한도를 나눈다). 실패 시 ""
  - `build_prompt(text: str, title: str, published_at: date) -> str`
  - `parse_response(raw: str) -> list[dict] | None` — 코드펜스 제거 후 `{"forecasts":[...]}` 파싱. **정상 빈 결과는 `[]`, 깨진 JSON·모양 불일치는 `None`**(둘을 섞으면 깨진 응답의 리포트가 「none」으로 영영 건너뛰어진다)
  - `validate_forecast(f: dict, published_at: date, source_text: str) -> tuple[bool, str]` — **`fill_range` 전에** 하이쿠 원값으로 검사한다
  - `fill_range(f: dict) -> dict`
  - `build_rows(forecasts: list[dict], meta: dict) -> list[dict]` — 통과한 항목 + 리포트 메타(broker·published_at·naver_research_id·report_title·pdf_url·model) → `fx_forecasts` 행(pair='USDKRW'). 대상 연도마다 한 행
  - 항목 dict 키: `target_year, annual_avg, range_low, range_high, range_kind, q1, q2, q3, q4, evidence`

근거 대조 규칙(`validate_forecast`) — 정수부 부분일치는 쓰지 않는다(`1,358.9` 로 `1358.1` 이 통과하고, 다른 항목의 같은 숫자도 통과한다):

1. `evidence` 가 `source_text` 안에 실제로 있다(양쪽 공백·쉼표 제거 후 부분일치) — 하이쿠가 문장을 지어내면 여기서 걸린다
2. 채워진 숫자 칸(`annual_avg`·명시 `range_low/high`·`q1~q4`)마다, 근거에서 뽑은 숫자 토큰(쉼표 제거, 소수 포함 **완전한 수**) 중 그 값과 같은 것이 있다
3. 값은 800~2500 · 대상 연도는 발표 연도 ~ +2
4. `range_kind="stated"` 이면 하단 ≤ 연평균 ≤ 상단 · 범위만 있으면 하단 ≤ 상단 · 분기에서 채울 범위(`fill_range`)는 연평균과 순서를 따지지 않는다(일부 분기만 적힌 경우 정상 연평균이 탈락한다)
5. 연평균·명시 범위·분기 2개 이상 중 하나도 없으면 탈락(카드에 쓸 숫자 없음)

프롬프트가 정해야 할 것(문구는 구현자가 쓴다): 원/달러(USD/KRW)만 · 리포트에 숫자로 적힌 것만(추정·계산 금지) · `evidence` 는 원문을 그대로 옮긴 문장(여러 문장이면 이어 붙임) · 분기 값은 분기 **평균** 전망일 때만(분기말이면 비움) · 연간 레인지를 명시했을 때만 `range_kind="stated"` · 전망이 없으면 `{"forecasts": []}`.

- [x] **Step 1: 실패하는 시험 작성** — `test_fx_forecast_extract.py`
  - `is_candidate_title`: 걸려야 함 `["[2027년 환율 전망] 흑자는 쌓여도, 원화를 움직이는 건 자금의 방향", "신한 FX Check-up", "2027 Outlook #3 (해설판) Asymmetry", "[2027년 외환시장 전망] 금리차에서 AI 자금 흐름으로"]` · 걸리면 안 됨 `["[신흥국 전략] 인도, 기준금리 50bp 인상 배경", "2027년 국고채 발행: 장기물 비중 축소가 절실"]`
  - 공통 원문 `SRC = "2027년달러-원은연평균1,358원전망. 분기평균기준1분기1,330원에서3분기1,375원까지상승한뒤4분기1,365원으로소폭하락전망"`, 근거 = SRC 그대로
  - `validate_forecast`: `annual_avg=1358, q1=1330, q3=1375, q4=1365, target_year=2027`, 발표일 2026-11-25 → `(True, "")`
  - 같은 근거에 `annual_avg=1385` → False(근거에 없는 숫자) · `annual_avg=1358.9` → False(완전한 수 불일치)
  - 근거가 SRC 에 없는 지어낸 문장 `"연평균1,358원"+"전망치상향"` → False(원문에 없는 근거)
  - `annual_avg=1358, q3=1375, q4=1365`(일부 분기만) → True(분기 최저 1365 > 연평균이어도 탈락하지 않는다)
  - stated `range_low=1400, annual_avg=1358, range_high=1450`(근거에 세 수 모두 있는 원문으로) → False(하단 > 연평균)
  - `annual_avg=135.8` → False(800~2500 밖)
  - 발표일 2026-11-25 에 `target_year=2025` → False · `2029` → False
  - 숫자 칸 전부 None → False
  - `fill_range`: stated 없음 + 분기 3개 → `range_low=1330, range_high=1375, range_kind="quarterly"` · stated 있으면 그대로 · 분기 1개뿐이면 범위 None
  - `parse_response`: 코드펜스로 감싼 JSON → 목록 · `{"forecasts": []}` → `[]` · 깨진 문자열 → `None`
  - `build_rows`: 한 리포트에서 2026·2027 두 항목 → 행 2개, 각 행 `target_year` 가 다르고 `pair == "USDKRW"`
- [x] **Step 2:** `scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_fx_forecast_extract.py -q` → FAIL(모듈 없음)
- [x] **Step 3:** 구현. 근거 대조는 숫자·근거 양쪽에서 쉼표·공백을 지운 뒤 정수부 문자열(`"1358"`)이 근거에 있는지 본다
- [x] **Step 4:** 같은 명령 → PASS · `pytest scripts/lib -q` 전체도 PASS
- [x] **Step 5:** 커밋

### Task 3: 수집기 `scripts/collect_fx_forecast.py`

**Files:**

- Create: `scripts/collect_fx_forecast.py`

**Interfaces:**

- Consumes: Task 2 함수 전부 · `naver_research.list_url/read_url/parse_list_payload/parse_detail_payload/API_HEADERS/KIND_ECONOMY` · `lib.db.WriteSession` · `lib.retry.with_retry` · `lib.anthropic_models.latest_haiku` · `lib.bootstrap.init_script`
- Produces: CLI `--since YYYY-MM-DD`(기본 = `fx_forecast_scans` 최대 published_at − 14일, 표가 비면 오늘 − 120일) · `--ids 14062,14003`(목록을 건너뛰고 그 리포트만 — 시험·재처리용, scans 기록 무시) · `--dry-run`(DB 쓰기 없음) · `--limit N`(하이쿠 호출 상한) · `--dump DIR`(리포트별 `{id}.txt` 텍스트·`{id}.json` 하이쿠 응답, 그리고 `titles.tsv` = 목록 전체 제목과 후보 여부 — 로컬 시험용)
- 마이그레이션 보강(Task 1 에 포함): `fx_forecast_scans.attempts int not null default 1`
- 종료 코드: 0 정상(신규 0건 포함) · 2 DB 쓰기 실패 · 3 목록 구조 변경 · 4 네이버/pstatic HTTP 401·403·429(즉시 중단)

흐름:

1. 목록 쪽을 넘기며 `writeDate < since` 가 나오면 멈춤(최대 10쪽). 응답 원문이 **JSON 배열이 아니면** 쪽 번호와 무관하게 exit 3(정상 빈 배열 `[]` 만 목록 끝). 10쪽을 다 읽어도 `since` 에 못 닿으면 요약에 `truncated: true`
2. `is_candidate_title` → `fx_forecast_scans` 에 `found|none|rejected` 로 있는 id 제외. **`error` 로 남은 id 는 목록 범위와 무관하게 상세부터 다시 읽는다**(attempts < 3 만 · 날짜 하한이 앞으로 가도 버려지지 않게)
3. 네이버·pstatic 요청은 작은 전용 함수로: 401·403·429 면 `with_retry` 를 타지 않고 곧바로 exit 4. 그 외 5xx·네트워크만 `with_retry`. (하이쿠 429 는 우리 API 한도라 이 규칙 밖 — SDK 기본 재시도 유지)
4. 상세 → PDF 주소. PDF 가 없으면 `detail_body_text()` 본문을 원문으로 쓴다(둘 다 비면 `none`, note=`no_text`). 기관명·발표일이 비면 `rejected`, note=`no_meta`
5. `front_text` → 하이쿠 → `parse_response`: `None` 이면 `error`(note=`bad_json`) · `[]` 면 `none`
6. 항목마다 `validate_forecast`(원값) → 통과분 `fill_range` → `build_rows`. 탈락 사유는 scans note 에
7. 쓰기 순서: **`fx_forecasts` 먼저** — 같은 researchId 의 기존 행 중 이번 결과에 없는 대상 연도 행은 지운다(재추출 때 낡은 오독이 남지 않게), 그다음 upsert(on_conflict `naver_research_id,pair,target_year`) → 성공한 뒤에만 `fx_forecast_scans` upsert(found/none/rejected/error · attempts+1). 쓰기 실패는 그 리포트를 건너뛰고 끝에 exit 2
8. stdout 마지막 줄 = 요약 JSON(`candidates, read, found_rows, none, rejected, errors, truncated`)

- [x] **Step 1:** 구현
- [x] **Step 2:** `PYTHONIOENCODING=utf-8 scripts/venv/Scripts/python.exe scripts/collect_fx_forecast.py --ids 14062 --dry-run --dump <스크래치>/fx` → exit 0, `14062.json` 에 `annual_avg` 1358·`target_year` 2027
- [x] **Step 3:** 커밋

### Task 4: 검사기 `scripts/verify_fx_forecast.py`

**Files:**

- Create: `scripts/verify_fx_forecast.py` · `scripts/lib/fixtures/fx_forecast_golden.json`(Task 5 에서 채운다, 처음엔 `{}`)

**Interfaces:**

- Consumes: `validate_forecast`
- Produces: 기본 실행 = DB 의 `fx_forecasts` 전 행(`.order('id').range()` 로 1,000행씩 끝까지)을 검사 → 위반 0 이면 exit 0, 있으면 행 id·사유를 출력하고 exit 1. 원문 텍스트는 DB 에 없으므로 여기서는 「근거 안 숫자 일치·값 범위·순서·대상 연도」만 다시 본다(`validate_forecast` 를 `source_text=evidence` 로 호출). **본 검사 전에** 「걸려야 할/걸리면 안 될 표본」(Task 2 시험의 하나증권 쌍)으로 자기 검사를 하고, 어긋나면 exit 2. `--golden` = 정답표에 **적힌 researchId 들만** DB 와 대상 연도별로 맞대어 연평균·범위·분기 차이를 표로 출력(차이 0 이면 exit 0 · 정답표에 있는데 DB 에 없음 = 「놓침」 · 그 researchId 의 DB 행 중 정답표에 없는 연도 = 「오독 후보」)

- [x] **Step 1:** 구현 · 빈 DB 에서 `verify_fx_forecast.py` → exit 0
- [x] **Step 2:** AGENTS.md 「검증 명령」에 한 줄(통과 = exit 0) · 커밋

### Task 5: 로컬 시험 — 하이쿠 ↔ 정답표 대조 (D9 ①)

**Files:**

- Modify: `scripts/lib/fixtures/fx_forecast_golden.json` · (어긋남에 따라) `fx_forecast_extract.py` 지시문·필터·쪽 선택 · 이 계획서 「로컬 시험 결과」 절(새로 붙인다)

- [x] **Step 1:** `collect_fx_forecast.py --since 2026-08-01 --dry-run --dump <스크래치>/fx` — 후보 수·하이쿠 호출 수·found 수 기록
- [x] **Step 2:** 정답표 작성 — **PDF 원본 전체**(덤프 텍스트가 아니라 — 덤프는 이미 쪽 선택을 거쳤다)에서 **내가 직접** 기관·대상 연도·연평균·범위·분기·근거 쪽을 읽어 golden JSON 에 적는다. 대상 = found 전부 + none 중 제목에 「전망」·연도가 든 것 + `titles.tsv` 에서 **후보에서 빠진** 제목을 훑어 전망 리포트로 보이는 것(필터 누락 점검)
- [x] **Step 3:** 실제 적재(`--dry-run` 없이) → `verify_fx_forecast.py` exit 0 · `verify_fx_forecast.py --golden` 으로 놓침·오독·값 차이 표
- [x] **Step 4:** 차이마다 원인 분류(지시문 / 쪽 선택 / 제목 필터 / 근거 대조) → 고치고 `--ids <해당 id들>` 로 재처리(낡은 연도 행은 수집기 7번 규칙이 지운다). **차이 0 또는 남은 차이마다 이유가 적힐 때까지** 반복
- [x] **Step 5:** 결과(편수·차이·고친 것)를 이 문서 「로컬 시험 결과」에 적고 사용자에게 보고 · 커밋

### Task 6: 카드 화면

**Files:**

- Create: `lib/fx-forecast/types.ts` · `lib/fx-forecast/select.ts` · `lib/fx-forecast/select.test.ts` · `lib/fx-forecast/source.ts` · `components/fx/FxForecastCard.tsx`
- Modify: `app/etc/fx/page.tsx`(USD/KRW 차트 바로 다음 칸) · `app/api/revalidate/route.ts`(`ALL_TAGS` 에 `'fx_forecasts'`) · `scripts/lib/revalidate.py`(`'fx_forecasts': ['fx_forecasts']`)

**Interfaces:**

- Produces:
  - `types.ts`: `FxForecastRow { broker: string; targetYear: number; annualAvg: number | null; rangeLow: number | null; rangeHigh: number | null; rangeKind: 'stated' | 'quarterly' | null; publishedAt: string; researchId: number; pdfUrl: string | null; reportTitle: string }`
  - `select.ts`: `STALE_MONTHS = 6` · `latestPerBroker(rows: FxForecastRow[], year: number): FxForecastRow[]`(기관당 최신 1줄, 같은 날이면 researchId 큰 쪽, 연평균 오름차순 정렬) · `isStale(row: FxForecastRow, today: Date): boolean` · `summarize(rows: FxForecastRow[], today: Date): { median: number | null; low: number | null; high: number | null; used: number; stale: number }`(낡은 줄 제외 · low/high 는 범위가 없으면 연평균으로) · `availableYears(rows, current: number): number[]`(current 이상) · `pickDefaultYear(years: number[], current: number): number | null`(current+1 이 있으면 그것, 없으면 current, 둘 다 없으면 years[0] ?? null)
  - `source.ts`: `getUsdKrwForecasts(): Promise<FxForecastRow[]>` — `'use cache'` · `cacheLife('days')` · `cacheTag('fx_forecasts')` · anon 클라이언트 · `.order('published_at',{ascending:false}).order('id')` · 실패 시 logger.error 후 []
  - `FxForecastCard({ rows }: { rows: FxForecastRow[] })` — 클라이언트 컴포넌트(연도 탭 상태). 외곽은 `SeriesChart` 와 같은 `rounded-xl bg-card p-3 ring-1 ring-foreground/10`. 탭은 `components/ui/tabs`. 표 열 = 기관(PDF 링크) · 연평균 · 범위(quarterly 면 `*`) · 발표일(MM-DD). 낡은 줄은 `text-muted-foreground opacity-60`. 아래 = 「중앙값 X · 최저~최고 A~B (6개월 이내 n곳)」 · 「\* 분기 평균 전망의 최저~최고」 · 「출처: 네이버 증권 리서치(경제분석) · 하이쿠 추출」. 행이 없으면 「수집된 전망 없음」
- 숫자는 `toLocaleString('ko-KR', {maximumFractionDigits: 0})`, `tabular-nums`. 글자 크기는 `docs/chart-guide.md §5` 토큰

- [x] **Step 1: 실패하는 시험** — `select.test.ts`: (a) 신한 같은 날 2편 → researchId 큰 쪽 1줄 (b) 오늘 2026-12-08(서울) 기준 2026-06-08 발표 = stale 아님 · 2026-06-07 = stale · stale 줄은 summarize 의 used 에서 빠지고 stale 에 센다 (c) `pickDefaultYear([2027], 2027) === 2027` · `pickDefaultYear([2026, 2027], 2026) === 2027` · `pickDefaultYear([2029], 2027) === 2029` · `pickDefaultYear([], 2026) === null` (d) 연평균 [1320, 1358, 1300] → median 1320 (e) 빈 배열 → `{median:null, low:null, high:null, used:0, stale:0}` (f) `FxForecastCard` 를 `react-dom/server` 의 `renderToStaticMarkup` 으로 `rows=[]` 렌더 → 「수집된 전망 없음」 포함 · 2줄(하나는 quarterly) 렌더 → `*` 1개
- [x] **Step 2:** `npx vitest run lib/fx-forecast` → FAIL
- [x] **Step 3:** 구현 + 태그 세 곳 + 페이지 배치
- [x] **Step 4:** `npx vitest run lib/fx-forecast` PASS · `scripts/venv/Scripts/python.exe scripts/verify_revalidate_tags.py` exit 0 · `npm run check-all` 통과 · 검사기는 태그 «값»만 보므로 `revalidate.py` 에서 `'fx_forecasts'` 가 **키 `fx_forecasts` 아래**에 있는지 눈으로 한 번 더(Codex 지적 26)
- [x] **Step 5:** `npm run dev` 후 `~/.claude/scripts/headless_check.py` 로 `/etc/fx` 를 찍어 카드·탭·별표·흐린 줄을 Read 로 확인(1440px·모바일 폭) · 커밋

### Task 7: GHA 주 1회 + 문서 (D9 ③ — Task 5 보고 뒤에만)

**Files:**

- Create: `.github/workflows/collect-fx-forecast.yml`(`collect-macro-outlook.yml` 의 틀 그대로 · cron `'0 23 * * 0'` = 월 08:00 KST · `workflow_dispatch` · secrets 5개 동일)
- Modify: `Architecture.md §10`(워크플로) · 부록 C(`scripts/lib/fx_forecast_extract.py` · `lib/fx-forecast/`) · `docs/commands.md`(수집·검사 명령 한 줄씩)

- [x] **Step 0:** 인프라 파일 게이트 — 만들기 전에 AskUserQuestion 질문 본문에 `collect-fx-forecast.yml` 파일명을 적어 승인받는다(훅이 강제). AGENTS 「리포트 수집·요약을 GHA 로 옮기지 말 것」은 요금 기준이고, 이 수집기는 API 요금을 알고 고른 것(추가 2 「가」)임을 질문에 적는다
- [x] **Step 1:** 워크플로 작성 → 문서와 함께 **커밋 → 푸시** → `gh workflow run collect-fx-forecast.yml` → 성공 · 로그 마지막 줄 JSON 확인(신규 0건이어도 정상)
- [x] **Step 2:** 운영 `/etc/fx` 에서 카드 확인

## 로컬 시험 결과 (2026-12-08 · Task 5)

**범위**: 네이버 경제분석 2026-08-01 ~ 12-04 · 목록 485편 · 제목 후보 78편 · 하이쿠 78회. 정답표 = PDF **전문**을 직접 읽어 20줄(전망 있음 12편 · 전망 없음 7편 — `scripts/lib/fixtures/fx_forecast_golden.json`).

| 회차         | found 행 | 정답표 차이     | 고친 것(층)                                                                                                    |
| ------------ | -------- | --------------- | -------------------------------------------------------------------------------------------------------------- |
| 1 dry-run    | 15       | 오독 1 · 놓침 3 | —                                                                                                              |
| 2 실제 적재  | 13       | 놓침 4          | 지시문(연말까지 등락 범위 ≠ 연간 범위 — 유안타 14057) · 쪽 고르기(원/달러 표기+전망어 쪽 우선 — iM 13879 80쪽) |
| 3 재처리 4편 | 21       | 0               | 근거 대조(공백을 지워 표 칸이 한 수로 붙음 · PDF 글머리 기호) · 지시문(표 행은 통째로)                         |
| 4 재처리 4편 | 21       | 0               | 올해 분기표의 지난 분기(실적)를 전망 칸에서 뺌 + 검사기 규칙(기존 4행 적발 → 0)                                |

- 정답표도 한 번 틀렸다 — 신한 13999·13948 연간표와 iM 13879 2026 연간 칸을 처음에 빠뜨렸고, 서브에이전트 지적을 전문으로 검산해 보정했다. 「놓침」 이 정답표 쪽 오류일 수도 있다.
- 올바른 거절 확인: 「1,200원대」(iM 14095) · 연말 전망(IBK 13871) · 2035 장기 균형(신한 13856) · 분기말 시나리오만(유안타 13855) · 상·하반기 국면도 범위(신한 13948 PPT 원문) · 숫자 없는 방향 전망(IBK 14013).
- 남겨 둔 것: 14001(신한 자산배분 「원/달러1,300~1,380원」)은 기간이 모호해 정답표에서 뺐다(같은 날 14003 이 카드에 올라 화면 영향 없음).
- 사용자 지시(2026-12-08 「최신 꺼부터 수집해서 화면 구성해서 보여줘 · 푸시해서 프로덕션」 · 「개발서버 띄우지 말고 프로덕션에서 확인」)로 Task 5 보고 전에 Task 6·7 을 당겨 배포했다. 프로덕션 첫 빌드는 `cacheComponents` 사전 렌더가 `new Date()` 에서 멈춰 실패 → 카드 칸만 `Suspense` + `connection()` 으로 갈라 해결.

## 최종 검토 반영 (2026-12-08 · 커밋 ee0b3b29)

오퍼스 검토자(Important 8 · Minor 6)와 Codex diff(중요 11 · 사소 3)를 따로 돌려 합쳤다(겹침 4). 중요 지적은 시험으로 먼저 재현하고 고쳤다 — 장부(`.superpowers/`, git 무시)의 `Final:` 줄이 원본이다.

- **고침**: 같은 날 여러 편이면 연평균·기관이 밝힌 범위가 있는 편 먼저(신한 11-09 4편 — 프로덕션 신한 줄이 「1,300~1,370\*」→「1,300~1,420」) · 내년 기관 3곳 미만이면 올해 탭 기본 · 근거 대조(숫자뿐 조각 · 다른 통화 · 근거 앞쪽 달러 표지 · 다른 연도 · 연도=값 · 원문 소수 절삭 · 단기 범위) · 지시문(자기 기관만 · 예시 연도 = 발표 연도+1) · 지난 분기 비운 뒤 숫자 없는 줄·같은 연도 2개 제외 · 깨진 응답·HTML PDF = error · 적재 먼저 삭제 나중 · exit 5 · 검사기 분기 범위 대조. 정상 21행을 하이쿠에 보낸 원문과 다시 대조해 탈락 0.
- **판단(그대로 둠)**: 조회 실패 `[]` 가 하루 캐시됨(Task 6 명세·레포 관례) · 리포트 하나의 404 는 그 리포트만 error(즉시 중단은 401·403·429) · 하이쿠가 원문에 없는 수를 붙여 만드는 경우·음수 · 요약 최저~최고가 명시 밴드와 분기 범위를 섞음(D6 그대로 · 사용자 판단 몫) · 12월 발표의 올해 4분기 · 검사기는 원문이 없어 근거 앞쪽 달러 표지를 건너뜀(`source_is_evidence`).
- **미룬 사소한 것**: 「6개월 이내 n곳」 이 연평균 없는 줄까지 셈 · 분기 최저~최고를 stated 로 낸 응답 · 검사기가 주간 GHA 에 없음 · 목록 밖 error 재읽기 실패가 scans 메타를 None 으로 덮음 · 영구 403 PDF 하나가 매주 수집을 멈출 수 있음 · `FX_FORECAST_MODEL` 이 하이쿠 외 값도 받음 · 상세 `writeDate` 시간대 · `found_rows` 가 쓰기 전에 셈.
  - **2026-12-08 처리 끝(사용자 지시 추가 5)** — 시험 먼저(RED 확인) 뒤 고침: ① `summarize` 에 `withAvg`(중앙값 표본) · 카드에 「중앙값은 연평균 있는 n곳 기준」 ② `fill_range` 가 분기 최저~최고와 같은 stated 를 quarterly 로 · 검사기도 같은 규칙(현 DB stated 4행은 해당 없음) ③ `collect-fx-forecast.yml` 에 검사기 단계(`!cancelled()`) ④ 재읽기 실패 시 앞선 scans 메타 유지 ⑤ 차단 시 그 리포트에 error·시도 +1 을 남긴 뒤 exit 4(우회 없음 · 없는 pstatic 파일은 404 실측) ⑥ `resolve_model` — 하이쿠가 아니면 경고 후 최신 하이쿠 ⑦ writeDate 는 시간대 없는 `YYYY-MM-DD` 실측 → 변경 없음(시험으로 고정) ⑧ `found_rows` 는 쓰기 성공 뒤에 셈. 무관한 실패 2건도 정리 — `gotchas-data-collection.md` 경위 이관(104,841→100,782B · 무손실 검사 통과) · 메모리 갈고리 단축.
- 「남겨 둔 것」의 6개월 기준·제목 핵심어는 그대로 둔다 — 로컬 시험의 놓침은 제목이 아니라 쪽 고르기·지시문 탓이었다.

## Codex 계획서↔코드 대조 반영 (2026-12-08)

32건 중 반영: 2(anon 확인 방식) · 6(정수부 부분일치 → 완전한 수 + 근거가 원문에 있는지) · 7(분기 범위는 연평균과 순서 안 따짐) · 8(`Outlook` 결정 정합 · 쪽 선택 한도 분할) · 10(네이버 401·403·429 는 `with_retry` 밖에서 즉시 exit 4) · 12(쓰기 순서) · 13(배열 아님 = exit 3 · `truncated`) · 14(PDF 없음 → 본문 · 메타 없음) · 15(`parse_response` None/[] 구분) · 16(error id 는 날짜와 무관하게 재시도) · 17(`--ids` 고정 입력 · 두 연도 시험) · 19(검사기 페이지 나눔 · golden 은 적힌 id 만) · 20(필터 밖 제목도 정답표 대상) · 21(재추출 때 낡은 연도 행 삭제) · 26(키 위치 눈 확인) · 27(6개월 경계·이후 연도·빈 카드 렌더 시험) · 32(커밋→푸시→실행 순서).
확인 실패 29(워크플로 틀)는 내가 직접 열어 확인(작업 폴더 `scripts` · `pip install -r requirements.txt` · 비밀값 5개). 나머지는 「확인됨」이거나 실행 때 확인할 항목(1·5·18·28).

## 짝짓기 (재사용 / 신규)

| 필요한 것                                      | 판정                    | 무엇을                                                                                                              |
| ---------------------------------------------- | ----------------------- | ------------------------------------------------------------------------------------------------------------------- |
| 네이버 리서치 목록·상세 호출·파싱              | 선택 인자만 더해 재사용 | `naver_research.py`(economy 를 검사 목록에만 추가)                                                                  |
| PDF 텍스트                                     | 신규(작게)              | `summarize_naver_research.py` 의 `pdf_text` 는 스크립트 안에 있어 import 시 무거운 의존이 딸려 온다 → fitz 로 몇 줄 |
| 하이쿠 모델 ID · 재시도 · DB 쓰기 · 부트스트랩 | 그대로 재사용           | `latest_haiku` · `with_retry` · `WriteSession` · `init_script`                                                      |
| 카드 외곽 스타일                               | 그대로 재사용           | `SeriesChart` 의 외곽 클래스                                                                                        |
| 탭·표                                          | 그대로 재사용           | `components/ui/tabs` · 일반 `<table>`                                                                               |
| GHA 틀                                         | 그대로 재사용           | `collect-macro-outlook.yml`                                                                                         |
