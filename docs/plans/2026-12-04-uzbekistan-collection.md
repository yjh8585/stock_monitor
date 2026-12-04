# 우즈베키스탄 수집 보강 — 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `/oem/uzbekistan` 의 생산(차종별)·판매(회사별)를 2026-10 까지 채우고, 월별 값이 평균으로 뭉개지지 않게 하며, 더 믿을 만한 공식 통계가 들어오면 자동으로 그 값으로 바꿔 끼운다.

**Architecture:** 기사 하나 = 「1~N월 누계 스냅샷」 하나로 보고 `period_type='ytd'` 행으로 DB 에 쌓는다(출처별로 따로). 월별·연간 행은 매 실행 때 **DB 에 쌓인 스냅샷 전부**에서 다시 계산하는데, 같은 (연도, N월, 회사·차종) 값이 여러 출처에 있으면 **신뢰 순위가 높은 출처**를 고른다. 계산 결과에 없는 옛 파생 행(다른 출처로 적힌 월 행)은 지운다 — 그래서 상위 출처가 나중에 들어오면 다음 실행에서 저절로 바뀐다.

**Tech Stack:** Python 3(`requests`·`postgrest-py` via `scripts/lib/db.py`·Playwright) · Supabase · Next.js 16 `lib/oem-companies/uzbekistan/source.ts` · vitest · pytest.

**Spec:** 지시 원문·결정 = `docs/plans/2026-12-04-uzbekistan-collection_최초지시.md`

## 조사 결과 (2026-12-04 실측 — 재조사 금지)

| 무엇                            | 사실                                                                                                                                                                                                                                                                                                                                       |
| ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| DB 최신                         | 생산 월 2026-08(stat-uz) · 판매 월 2026-06(uzavtosanoat)                                                                                                                                                                                                                                                                                   |
| 판매가 6월에서 멈춘 이유        | uzavtosanoat 가 2026-07-27(1~6월분, `ozbekistonning_avtomobilsozlik_sanoati1785129336`) 뒤 실적 기사를 안 냈다. 목록 최신 소식은 10-05. 수집기 고장 아님                                                                                                                                                                                   |
| 생산이 8월에서 멈춘 이유        | stat.uz 영문 1~9월 기사 `70996-…-356-ming-…-4` 는 **영문 목록에 있다**. 문형이 `between January and September 2026` 로 바뀌어 `parse_period` 가 못 읽었다. (HANDOFF·메모리의 「영문 목록이 기사를 빼먹는다」는 틀린 진단 — 정정 대상)                                                                                                      |
| 월별이 뭉개진 이유              | 수집기가 목록 창(`--max-start 400`)에 보이는 기사만으로 그해 월별을 다시 계산해 덮어쓴다. 2026-11-28 실행은 1~8월 기사 1건만 보여 2026 1~8월이 전부 33,826 으로 덮였다. 2025 도 6~9월·10~11월이 같은 값. 화면엔 생산 **월별 차트가 없다** — 피해는 「1~N월 누계」의 **전년 동기 비교**(전년 N월까지 합이 고르게 나눈 값이 된다)에 나타난다 |
| 같은 표의 다른 행(지우면 안 됨) | `production·year·uzavtosanoat` **브랜드별** 16행(2016~2025, company='' · Chevrolet 시계열·KPI 가 씀 · `source.ts:685-688`) · `production·month/year·uzavtosanoat` **회사별** 36행(2024) · `stat-uz` 연간 38행(2021~2025, 2021~2023 은 월 행 없음)                                                                                          |
| 1~10월 생산                     | stat.uz 목록(두 언어 앞 420건)에 아직 없음. UzDaily 11-28 `uzbekistan-produces-399341-passenger-cars-in-ten-months` 가 통계위 발표를 차종별 중계(399,341)                                                                                                                                                                                  |
| 1~10월 판매                     | UzDaily 12-02 `uzbekistans-passenger-car-production-rises-97-in-2026` — 경제재정부 인용. 판매 4개사 누계: UzAuto 158,752 · ADM Jizzakh 25,368 · BYD 19,848 · Asaka 175(합 204,143). 같은 기사 생산 410,861 은 결정 3 으로 안 쓴다                                                                                                          |
| UzDaily 찾는 법                 | `https://www.uzdaily.uz/sitemap-en-articles-1.xml` = 최신 영문 기사 5,000건(최신순 · 1번에 11~12월 자동차 기사 6건). 검색 URL 은 필터가 안 먹는다. 기사 HTML 은 `requests` 로 200                                                                                                                                                          |
| 차종 표기                       | stat.uz 1~9월에 `Chevrolet Damas Move - 2,137` 신규(지금 `_map_one` 이 버림) · UzDaily 는 `Chevrolet Cobalt`·`Kia`·`Specialised vehicles` 표기                                                                                                                                                                                             |

## 확정된 결정 (사용자 선택 2026-12-04)

| #   | 결정                                                                                                                                                                         |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | 판매: UzDaily(경제재정부) 4개사 1~10월 누계를 월별에 이어 붙인다 — 1~6월 누계와의 차를 7~10월에 고르게 나눔. 나머지 회사는 7월~ 빈칸 · 차트에 「7월~ 4개사·경제재정부」 주석 |
| 2   | 생산 월별: 기사별 누계를 `ytd` 로 쌓고 월별은 쌓인 누계 전부로 계산 + 2025·2026 누계 복원(요청 100~200회, 한 번)                                                             |
| 3   | 생산 보조 출처: UzDaily 중 National Statistics Committee 인용 차종별 기사만. stat.uz 원문이 있으면 원문 우선                                                                 |
| 4   | 더 믿을 만한 공식 통계가 들어오면 자동 치환(추가 지시 원문 = `_최초지시.md`)                                                                                                 |

**결정과 다르게 가는 것(승인 필요)**: 12-03 선택 「stat.uz 우즈베크어 목록·본문도 읽게」는 「영문 목록이 기사를 빼먹는다」는 오진 위에 선 것이다. 영문 목록에 기사가 있고 원인은 문형이었으므로 **우즈베크어 목록 순회는 넣지 않는다**. 대신 영문 본문 파서가 새 문형을 읽게 한다.

## 출처 신뢰 순위 (결정 4 의 구현)

숫자가 작을수록 믿는다. 같은 (kind, 연도, N월, 회사·브랜드·차종) 에 값이 둘 이상이면 작은 쪽, 같으면 `publish_date` 가 늦은 쪽.

| kind             | 1 (원문)       | 2 (중계)             |
| ---------------- | -------------- | -------------------- |
| production(차종) | `stat-uz`      | `statuz-via-uzdaily` |
| sales(회사)      | `uzavtosanoat` | `mef-via-uzdaily`    |

새 출처를 더하려면 이 표(`SOURCE_RANK`)에 한 줄 + `source_type` CHECK 마이그레이션 + `source.ts` 출처 집합. 순위 표는 `scripts/lib/uz_snapshots.py` 한 곳에만 둔다.

## Global Constraints

- DB 접근은 `scripts/lib/db.py` 의 `WriteSession` 만(쓰기 뒤 캐시 무효화 자동). `supabase` SDK 금지.
- 외부 요청: 401·403·429 면 즉시 멈춘다. 복원 1회 요청은 200회 이내. 요청 사이 0.5초.
- `uzbekistan_auto_stats` PK = `(kind, period_type, year_period, company, brand, vehicle_model, source_type)` — 그대로.
- 엔진(UzAuto Motors Powertrain)은 계속 제외.
- 연도는 박지 않는다(`currentYear()` / 데이터 파생).
- 파이썬 스크립트 첫머리 `sys.stdout.reconfigure(encoding="utf-8", errors="replace")`(lib 는 제외).

## 재계산 범위 (scope) — 읽기·파생·삭제를 같은 범위로

| scope     | 행 조건                                 | 출처                                                                 | 쓰는 수집기                  | 연 행 규칙       |
| --------- | --------------------------------------- | -------------------------------------------------------------------- | ---------------------------- | ---------------- |
| `model`   | kind=production · company='' · brand≠'' | `stat-uz`·`statuz-via-uzdaily`                                       | stat.uz · UzDaily            | `full_year_only` |
| `company` | company≠''                              | sales: `uzavtosanoat`·`mef-via-uzdaily` / production: `uzavtosanoat` | uzavtosanoat · UzDaily(판매) | `latest`         |

이 두 범위 밖(브랜드별 연간 `uzavtosanoat` 16행 등)은 읽지도 지우지도 않는다.

## 안전장치 (Codex 대조 반영 2026-12-04)

- **다시 계산하는 연도**: 그 범위의 ytd 스냅샷이 있는 연도 중, 스냅샷의 마지막 달이 **그 연도에 이미 있는 월 행의 마지막 달 이상**인 연도만. 아니면 「스냅샷 부족 — 기존 행 유지」 경고만 내고 건너뛴다(복원이 덜 된 해를 더 뭉개지 않게).
- **연 행 삭제**: 같은 (엔티티, 연도)에 다른 출처의 새 연 행이 생겼을 때만 옛 연 행을 지운다. 스냅샷이 없는 해의 연 행(2021~2023 stat-uz 등)은 그대로 둔다.
- **음수 월**: 인접 두 점의 차가 음수면 순위가 나쁜 점을 버린다(앞이든 뒤든). 같은 순위면 앞 점을 버린다(늦은 발표를 정정으로 본다). 버린 점은 경고 로그.
- **같은 출처·같은 달 재발표**: ytd 행은 `publish_date` 가 기존 이상일 때만 덮는다(늦게 긁힌 구판이 신판을 덮지 않게). 정정본에 빠진 엔티티는 옛 값이 남는다 — 경고 로그.
- **DB 읽기**: ytd·기존 월/연 행 모두 PK 순 `.order()` + `.range()` 로 끝까지. 한 쪽이라도 실패하면 **삭제 전에** 중단(exit 1).
- **이중 집계 감시**: 삭제 뒤 같은 범위에서 「출처를 뺀 키」(kind, period_type, year_period, company, brand, vehicle_model)가 둘 이상인 행을 다시 세어 0 이 아니면 exit 1 — 워크플로가 빨갛게 실패해 알 수 있다. 판매 수집기(20일)와 UzDaily 단계(28일)는 날짜가 달라 동시에 돌지 않는다.
- **요청 상한**: `fetch` 가 401·403·429 를 받으면 즉시 중단(지금은 `None` 으로 삼킨다). 목록·본문·이미지·비전 호출을 모두 세어 실행 끝에 출력.

## Review Focus

1. **하위 출처 값이 상위 출처 앞 시점보다 작다**(정의 차이: 경제재정부 1~10월 < uzavtosanoat 1~6월) 또는 반대(하위 8월 1,000 > 상위 10월 900) → 음수 월이 생기면 안 된다. 순위가 나쁜 점을 버리고 경고 로그. → Task 2 `test_negative_delta_drops_worse_rank_both_directions`
2. **상위 출처가 나중에 같은 달로 들어온다** → 월 행이 상위 출처로 바뀌고 하위 출처 월 행은 지워져 화면 합계가 두 번 세지지 않는다. → Task 2 `test_higher_rank_replaces_and_stale_rows_listed` + Task 7 검증 쿼리
3. **같은 입력으로 두 번 돌린다** → 두 번째 실행은 지울 행 0·값 변화 0. → Task 2 `test_idempotent_rerun_has_no_stale`
4. **판매 7~10월이 4개사뿐** → 회사별·합계 YoY 모두 「회사×월이 올해와 전년 양쪽에 있는 범위」만 비교한다(차트 `prev` 와 판매 KPI 둘 다). 합계 YoY 가 4개사 vs 6개사로 깎이지 않는다. → Task 6 vitest
5. **차종 표기 변형**(`Chevrolet Cobalt`·`Damas Move`·`Specialised`·`Kia`) → 같은 차종으로 묶이고 버려지지 않는다. → Task 3 `test_map_model_variants`
6. **브랜드별 연간 생산(uzavtosanoat 16행)이 재계산에 휩쓸린다** → 남아야 한다. → Task 2 `test_recompute_scope_excludes_other_rows`

범위 밖(이번에 안 고침, 기존 문제): 차종 하나만 만년 행을 가져도 그해 전체를 만년으로 보는 `source.ts` 생산 표 판정(Codex 지적 29) — 지금 데이터는 차종마다 같은 기사에서 와서 갈리지 않는다.

---

### Task 1: `source_type` 에 중계 출처 2개 허용

**Files:**

- Create: `supabase/migrations/20261204000001_uzbekistan_auto_stats_relay_sources.sql`
- Modify: `lib/oem-companies/uzbekistan/source.ts:21`(타입 union) · `Architecture.md` §7 의 `uzbekistan_auto_stats` 줄

**Interfaces:** Produces: `source_type` 허용값 `'uzavtosanoat' | 'stat-uz' | 'statuz-via-uzdaily' | 'mef-via-uzdaily'`.

- [ ] **Step 1:** 마이그레이션 — `uzbekistan_auto_stats_source_type_check` DROP 후 위 4값으로 ADD · `COMMENT ON COLUMN … source_type` 에 순위 표 위치(`scripts/lib/uz_snapshots.py`)와 `period_type='ytd'` = 기사별 1~N월 누계 스냅샷(year_period=`YYYY-MM`)을 적는다.
- [ ] **Step 2:** Supabase MCP `apply_migration` 으로 적용 → `select conname, pg_get_constraintdef(oid) from pg_constraint where conrelid='uzbekistan_auto_stats'::regclass` 에 4값이 보이면 통과.
- [ ] **Step 3:** `source.ts` 타입 union 갱신 · `npm run typecheck` 0.

### Task 2: 스냅샷·순위·파생 계산 공용 모듈

**Files:**

- Create: `scripts/lib/uz_snapshots.py` · `scripts/lib/test_uz_snapshots.py`

**Interfaces:**

- Produces:
  - `SOURCE_RANK: dict[str, int]` (위 표)
  - `Snapshot = TypedDict(kind: str, year: int, last_month: int, source_type: str, source_url: str, publish_date: str | None, values: dict[tuple[str, str, str], int])` — 키 `(company, brand, vehicle_model)`
  - `snapshot_to_rows(s: Snapshot) -> list[dict]` — `period_type='ytd'`, `year_period=f'{year}-{last_month:02d}'`
  - `rows_to_snapshots(rows: list[dict]) -> list[Snapshot]` — ytd 행 → 스냅샷(역변환)
  - `derive_rows(snaps: list[Snapshot], kind: str, year: int, year_row: Literal['full_year_only', 'latest']) -> list[dict]` — 월 행 + 연 행
  - `stale_rows(existing: list[dict], derived: list[dict]) -> list[dict]` — 같은 kind·연도의 기존 month/year 행 중 PK 가 derived 에 없는 것
  - `recompute(w: WriteSession, kind: str, scope: Literal['model', 'company'], managed_sources: set[str], year_row: Literal['full_year_only', 'latest'], dry_run: bool) -> dict` — 연도는 위 「안전장치」 규칙으로 스스로 고른다. DB 에서 그 kind·scope 의 ytd 행 중 **`source_type ∈ managed_sources` 만** 읽기 → `derive_rows` → upsert → `stale_rows` 삭제(삭제도 **같은 kind · 그 연도 · `source_type ∈ managed_sources`** 범위 · 그 scope 의 행 조건만). 반환 `{'upserted': n, 'deleted': n, 'skipped_years': [...]}`. **upsert 먼저, 삭제는 나중**(중간 실패 때 빈 화면 방지). 🔴 범위를 출처·scope 로 가르지 않으면 판매 수집기의 회사별 생산·브랜드별 연간(`uzavtosanoat`)과 stat.uz 차종별 생산이 서로를 지운다 → `test_recompute_scope_excludes_other_rows`

**알고리즘(시그니처가 정하지 않는 부분):** 엔티티(키)마다 `last_month → (units, source_type, source_url)` 를 순위로 고른 뒤, 기존 `diff_to_monthly` 와 같이 인접 점 차를 구간 월수로 고르게 나누고 나머지는 마지막 달. 월 행의 `source_type`·`source_url` = 그 구간 **끝 점**의 출처. 점이 앞 점보다 작은데(음수 차) 그 점의 순위가 앞 점보다 나쁘면 그 점을 버리고 `logger.warning`; 같은 순위면 정정으로 보고 둔다(기존 동작). `year_row='full_year_only'`(생산) = 12월 점이 있을 때만 연 행 · `'latest'`(판매) = 엔티티별 마지막 점.

- [ ] **Step 1: 실패하는 시험 작성** — `test_uniform_split_with_remainder_on_last_month`(1~3월 300·1~6월 901 → 4·5·6월 200·200·201, 합 보존) · `test_higher_rank_replaces_and_stale_rows_listed`(같은 2026-10 에 `statuz-via-uzdaily` 와 `stat-uz` → 월 행 source=`stat-uz`, 기존 `statuz-via-uzdaily` 월 행이 `stale_rows` 에 나옴) · `test_negative_delta_drops_worse_rank_both_directions`(uzavtosanoat 1~6월 175 · mef 1~10월 150 → mef 점 버림 / mef 1~8월 1,000 · uzavtosanoat 1~10월 900 → mef 점 버림 / 같은 출처 하향 정정 → 앞 점 버림) · `test_entities_missing_in_later_snapshot_stop`(6개사 1~6월 + 4개사 1~10월 → 나머지 2개사 7~10월 행 없음, 4개사는 7~10월 source=`mef-via-uzdaily`) · `test_idempotent_rerun_has_no_stale` · `test_full_year_only_vs_latest_year_row` · `test_rows_roundtrip`(snapshot_to_rows → rows_to_snapshots 동일) · `test_recompute_scope_excludes_other_rows`(브랜드별 연간 uzavtosanoat 행·회사별 생산 행이 `model` 범위 재계산의 삭제 후보에 안 나옴) · `test_year_skipped_when_snapshots_end_before_existing_months`(기존 월 행 1~8월, 스냅샷 1~3월만 → 그 해 건너뜀) · `test_year_row_kept_without_snapshot`(스냅샷 없는 2022 연 행은 삭제 후보 아님) · `test_older_publish_date_does_not_overwrite`
- [ ] **Step 2:** `scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_uz_snapshots.py -q` → 모듈 없음으로 FAIL
- [ ] **Step 3:** 구현
- [ ] **Step 4:** 같은 명령 → 전부 PASS
- [ ] **Step 5:** 커밋

### Task 3: stat.uz 생산 수집기 — 새 문형·차종 표기·스냅샷 저장

**Files:**

- Create: `scripts/lib/uz_text.py` · `scripts/lib/test_uz_text.py`
- Modify: `scripts/collect_uzbekistan_production_models.py`(`parse_period`·`_map_one`·`_accumulate`·`parse_models` 를 `uz_text` 로 옮겨 import · `diff_to_monthly` 삭제 · `main` 적재부)

**Interfaces:**

- Produces (`uz_text`): `parse_period_en(text: str) -> tuple[int, int] | None` · `map_model(name: str) -> tuple[str, str] | None` · `accumulate_models(pairs: list[tuple[str, int]]) -> dict[tuple[str, str], int]` · `parse_models_en(text: str) -> dict[tuple[str, str], int]`(`Name - N units` 와 `Name: N` 둘 다)
- Consumes: Task 2 `snapshot_to_rows`·`recompute`

- [ ] **Step 1: 실패하는 시험** — `test_parse_period_variants`: `'produced in Uzbekistan between January and September 2026'`→(2026,9) · `'in January-March 2026'`→(2026,3) · `'in January–October 2026'`→(2026,10) · `'in January 2026'`→(2026,1) · `'produced in Uzbekistan in 2025.'`→(2025,12) · `'compared to the corresponding period of 2025'` 만 있으면 None. `test_map_model_variants`: `Chevrolet Cobalt`→('Chevrolet','Cobalt') · `Chevrolet Damas Move`·`Damas`·`special passenger cars`·`Specialised vehicles`→Damas/Labo 묶음 · `Kia`·`KIA`→('KIA','') · `TANK 500`→('Tank','500') · `Uzbekistan`→None. `test_parse_models_70996`: 위 조사의 1~9월 영문 본문(계획서 표의 숫자) → Cobalt 120,672 · Damas/Labo = 63,401+2,137+43,098 · 10개 키.
- [ ] **Step 2:** pytest → FAIL
- [ ] **Step 3:** `uz_text` 구현 — 기간은 `between <Month> and <Month> YYYY` · `<Month>[-–—]<Month> YYYY` · `in <Month> YYYY` · `in Uzbekistan in YYYY` 순. 차종은 앞의 `chevrolet ` 를 떼고 매핑, `damas move` 와 `special(ised)?/specialized … ` 는 Damas/Labo.
- [ ] **Step 4:** 수집기 `main`: 파싱한 기사마다 `Snapshot(kind='production', source_type='stat-uz', publish_date=None, values={('', brand, model): units})` → `snapshot_to_rows` upsert → `recompute(w, 'production', 'model', {'stat-uz', 'statuz-via-uzdaily'}, 'full_year_only', dry_run)`. `fetch` 는 401·403·429 면 예외로 중단. `--dry-run` 은 upsert·delete 없이 건수만.
- [ ] **Step 5:** pytest PASS · `--dry-run --max-start 100` 실행 → 로그에 `2026 1-9월` 이 보이면 통과(요청 ~10회).
- [ ] **Step 6:** 커밋

### Task 4: UzDaily 보조 수집기

**Files:**

- Create: `scripts/collect_uzbekistan_uzdaily.py` · `scripts/lib/test_uz_text.py` 에 UzDaily 시험 추가
- Modify: `scripts/lib/uz_text.py`(UzDaily 파서) · `.github/workflows/collect-uzbekistan-production.yml`(두 번째 실행 단계)

**Interfaces:**

- Produces (`uz_text`): `classify_uzdaily(text: str) -> Literal['stat', 'mef'] | None`(`National Statistics Committee` / `Ministry of Economy and Finance`) · `parse_mef_sales(text: str) -> tuple[int, int, dict[str, int]] | None`(연도, N월, 회사→판매 누계 — `Sales of passenger cars by the … manufacturers` 문단만) · 생산은 `parse_period_en` + `parse_models_en` 재사용.
- Consumes: Task 2·3.

- [ ] **Step 1: 실패하는 시험** — 두 기사 HTML 을 한 번 받아 `scripts/lib/testdata/uzdaily_*.html` 로 저장(요청 2회)하고: `test_uzdaily_stat_10m` → `classify='stat'`, (2026,10), Cobalt 134,917 · Damas/Labo = 72,443+2,728+48,549 · `test_uzdaily_mef_sales` → `classify='mef'`, (2026,10), `{'UzAuto Motors':158752,'ADM Jizzakh':25368,'BYD Uzbekistan Factory':19848,'Asaka Motors':175}` · 생산 410,861 은 결과에 없음. ⚠️ `Specialised vehicles 48,549` 가 승용 안의 특수승용인지 본문으로 한 번 확인하고 시험에 근거 문장을 주석으로 단다(트럭 4,904 는 제외).
- [ ] **Step 2:** pytest FAIL → **Step 3:** 구현 → **Step 4:** PASS
- [ ] **Step 5:** 수집기 — `--sitemaps 1`(기본, 최신 5,000건) · slug 필터 `passenger-car|car-production|produces-\d+-passenger|auto-production` · 기사마다 `classify` → stat 이면 production 스냅샷(`statuz-via-uzdaily`), mef 면 sales 스냅샷(`mef-via-uzdaily`). `publish_date` = 기사 날짜. 끝에 `recompute(w, 'production', 'model', {'stat-uz','statuz-via-uzdaily'}, 'full_year_only', dry_run)` 와 `recompute(w, 'sales', 'company', {'uzavtosanoat','mef-via-uzdaily'}, 'latest', dry_run)` 둘 다. 401·403·429 면 멈춤.
- [ ] **Step 6:** 워크플로에 `python scripts/collect_uzbekistan_uzdaily.py` 단계 추가(stat.uz 다음).
- [ ] **Step 7:** `--dry-run` → 스냅샷 production (2026,10) · sales (2026,10) 각 1건 이상 · 커밋

### Task 5: uzavtosanoat 판매 수집기 — 스냅샷 저장으로 전환

**Files:** Modify `scripts/collect_uzbekistan_sales.py`(`diff_to_monthly` 삭제 · `main` 적재부)

- [ ] **Step 1:** `parse_press_release` 결과마다 `Snapshot(kind=parsed['kind'], source_type='uzavtosanoat', values={(company,'',''): v})` → upsert → `recompute(w, kind, 'company', {'uzavtosanoat','mef-via-uzdaily'}, 'latest', dry_run)`(kind=production 이면 managed `{'uzavtosanoat'}` — 회사별 생산은 중계 출처 없음).
- [ ] **Step 2:** `--dry-run`(일반 모드 — 캐시는 있으면 쓰고 없으면 받는다) → 지금 DB 판매 월·연 행과 값이 같다(2024-01~2026-06, 차 0 · 2024 연 행 = 1~11월). 다르면 멈추고 보고. 회사별 생산 범위는 `scope='company'`, kind=production 의 managed `{'uzavtosanoat'}`.
- [ ] **Step 3:** 커밋

### Task 6: 화면 — 출처 집합 · 주석 · 회사별 동기 비교

**Files:**

- Modify: `lib/oem-companies/uzbekistan/source.ts`(185·208·232·237·287·362·365·476·479·601·604·**710** 의 출처 비교 · 판매 KPI 의 전년비 780~816 근처) · `app/oem/uzbekistan/page.tsx`(주석 렌더)
- Create: `lib/oem-companies/uzbekistan/source.test.ts`

**Interfaces:**

- Produces: `SALES_SOURCES = new Set(['uzavtosanoat','mef-via-uzdaily'])` · `PRODUCTION_MODEL_SOURCES = new Set(['stat-uz','statuz-via-uzdaily'])` · `UzbekistanPageData.sourceNotes: { sales: string | null; production: string | null }` · 시험용 `export` `aggregateAnnualByCompany`·`buildSourceNotes`
- 685줄(브랜드 연간 생산 `uzavtosanoat`)은 그대로.

- [ ] **Step 1: 실패하는 시험** — `buildSourceNotes`: 판매 월 행에 `mef-via-uzdaily` 가 2026-07~10 에 있으면 `'26.07~26.10: 경제재정부 발표(UzDaily 중계) — UzAuto Motors·ADM Jizzakh·BYD Uzbekistan Factory·Asaka Motors 4개사만'` · 생산 월 행에 `statuz-via-uzdaily` 가 있으면 `'26.09~26.10: 통계위 발표 UzDaily 중계 — stat.uz 원문이 나오면 자동 교체'` · 없으면 null. `aggregateAnnualByCompany`: Khorezm 이 2026 1~6월만, 2025 1~12월 있으면 `prev['Khorezm Auto']` = 2025 1~6월 합.
- [ ] **Step 2:** `npx vitest run lib/oem-companies/uzbekistan/source.test.ts` → FAIL
- [ ] **Step 3:** 구현 — 전년 동기 합은 「회사×월이 올해·전년 양쪽에 행이 있는 칸」만 더한다(행 없음 ≠ 0). 차트 `prev` 와 판매 KPI 전년비 둘 다 같은 규칙. 판매 점유율(710줄)도 판매 출처 집합으로.
- [ ] **Step 4:** vitest PASS(Khorezm 사례 + KPI 합계 YoY 가 공통 칸만 비교 + 점유율 합 = 판매 연간 합) · typecheck 0
- [ ] **Step 5:** `page.tsx` — 판매 노트는 「회사별 판매」·「판매 점유율」 차트 아래, 생산 노트는 「차종별 생산량」 표(`UzbekistanModelYearTable`) 아래에 `text-xs text-muted-foreground` 한 줄로(생산 월별 차트는 화면에 없다). 「판매 점유율 (uzavtosanoat …)」 제목의 출처 표기를 「uzavtosanoat·경제재정부」로. 커밋

### Task 7: 과거 복원 실행 · 검증

- [ ] **Step 0: 이관 미리보기** — 실DB 에 쓰기 전 세 수집기를 `--dry-run` 으로 돌려 「연도·범위별 바뀔 월/연 행 수 · 지울 행 수 · 건너뛴 연도」 표를 출력하고 사용자에게 보인다. 예상과 다르면(특히 2021~2025 연 행 삭제 > 0) 멈춘다.
- [ ] **Step 1:** 요청 수 추정 출력 후 실행 — stat.uz `--max-start 1600`(목록 81 + 기사 ~25 + 이미지·비전) · UzDaily `--sitemaps 1-6`(사이트맵 6 + 기사 ~30). 합 200 이내가 아니면 멈추고 묻는다.
- [ ] **Step 2:** 검증 쿼리 — ① 2026 생산 월이 다달 같은 값이 아니다(발표가 없던 구간만 같음 — 로그의 스냅샷 월 목록과 대조) ② 엔티티(회사·차종)마다 월 합 = 그 엔티티의 **마지막으로 채택된** 누계 ③ 「출처를 뺀 키」 중복 0 (월·연 행 모두) ④ 판매 2026-07~10 은 4개사만 ⑤ 브랜드별 연간 uzavtosanoat 16행 그대로 ⑥ 2024 판매 회사별 연 행 값·마지막 달(11월)이 이관 전과 같다.
- [ ] **Step 3:** dev(`npx next dev --webpack -p 3001`) → 헤드리스로 `/oem/uzbekistan` 찍어 판매 월별이 26.10 까지, 생산 표·차트가 「2026 (1~10월)」, 노트 두 줄이 보이는지 사진으로 확인.
- [ ] **Step 4:** `npm run check-all` · `python -m pytest scripts/lib -q` · `verify_revalidate_tags.py`

### Task 8: 문서

- [ ] `docs/oem-collection.md` 우즈벡 절 — 스냅샷·순위·자동 치환, UzDaily 수집기, 판매 원천 중단 사실
- [ ] `docs/gotchas-data-collection.md` — 「목록 창에 보이는 누계만으로 월별을 다시 계산하면 과거 달이 평균으로 덮인다」·「stat.uz 문형 `between … and …`」
- [ ] `Architecture.md` 부록 C `scripts/lib` 모듈 2개(`uz_snapshots`·`uz_text`) · §10 워크플로 단계
- [ ] HANDOFF·메모리의 「영문 목록이 기사를 빼먹는다」 정정
