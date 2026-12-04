# OEM 회사별 차종 판매 수집 상세

이 파일은 `/oem/*` 회사별 탭의 **수집 로직·데이터 모델·gotcha**를 다룬다. 라우트 목적 요약은 [`AGENTS.md`](../AGENTS.md) 라우트 표, DB 스키마는 [`Architecture.md §7`](../Architecture.md), 워크플로 전체 목록·주기는 [`Architecture.md §10`](../Architecture.md) 참고.

공통 패턴: `lib/oem-companies/<slug>/`(`source.ts` `'use cache'`+`cacheTag` / `aggregate.ts` pure 함수 + `aggregate.test.ts`), 컴포넌트는 `components/oem-companies/common/` + `<slug>/`. 판매 데이터는 모두 `vehicle_powertrain_map` LEFT JOIN으로 PT(파워트레인) mix 도출.

`/oem` "전체" 탭은 글로벌 MarkLines 대시보드(5개 `oem_sales_group_*` 테이블) + OEM 모델 outlook. 탭 네비는 `app/oem/layout.tsx`에서 통합 관리(8탭: 전체/경쟁 분석/Stellantis USA/KG모빌리티/현대차/기아/우즈베키스탄/중국).

> **MarkLines Excel 파이프라인은 판매·생산 2개다**(+ 중국 전용 1개 — 아래 `/oem/china`, 다른 테이블). 이 문서의 MarkLines 언급은 모두 **판매**(`vehicle_sales` → `oem_sales_*`, `sync_oem_excel.py`)다. **생산**(`vehicle_production` → `oem_production_model_country_month`, `sync_oem_production_excel.py`)은 `/oem/*`이 아니라 `/management/stellantis`가 쓰며, 같은 쿠키를 쓰지만 **페이지·레이아웃·country의 의미가 모두 다르다**(생산의 `country`는 **공장 국가**, 판매는 **판매 시장**). 상세 → [`Architecture.md §7`](../Architecture.md).
> 🔴 **단 판매의 「판매 시장」은 중국 브랜드에 대해선 사실이 아니다** — `country = 'China'` 는 내수 + 수출을 합한 글로벌 출하다(2026-09-11 실측) → [`gotchas-data-collection.md`](./gotchas-data-collection.md).

---

## `/oem/stellantis-na` — Stellantis NA (FCA US LLC → Stellantis)

- **지표 (중요)**: **미국 총 판매 = 소매 + 플릿**(최종고객 인도 기준). **도매 출하(shipments)가 아니다.**
  FCA US 공식 집계방법론이 _"Reported vehicle unit sales **do not correspond to** FCA US's reported revenues"_ 라고 명시한다(매출 인식 = 도매 출하 시점). 도매 출하는 Stellantis IR의 consolidated shipments이며 **지역(북미) 단위로만** 공시 — 이 테이블에 없다.
  검증: DB 2023년 합계 `1,527,090` = FCA US 공시 FY2023 미국 판매 `1,527,090` 완전 일치.
  ⚠️ 2026-07-15 이전 UI가 이를 "도매 출하(shipments)"로 **정반대 라벨링**했다가 정정됨. 재발 금지.
- **범위**: brand·차종별 분기 판매 (2021Q1~)
- **출처**: prnewswire 분기당 1개 보도자료 HTML `<table>`. `collect_stellantis_na_sales.py` — **requests + BeautifulSoup (Playwright 불필요)**
- **테이블** `stellantis_na_sales`: PK = period_type/year_period/brand/vehicle_model/region
  - brand 6종 = Jeep/Ram/Chrysler/Dodge/Fiat/Alfa Romeo (Maserati는 별도 PR이라 미수집)
  - `brand='Total'`/`vehicle_model='Total'`은 합계 row, region은 단일 `'US'`
- **gotcha**:
  - 분기 PR이 CYTD 컬럼 동봉 → Q4의 경우 `period_type='year'`(연 누계) 한 세트 **추가 적재**. Q1~Q3 연 누계는 분기 SUM으로 자연 도출.
  - cross-check: brand_total vs 모델 SUM (Q **±25**, YTD **±100**, source-side 미세 누락 허용) + 회사 합계 **±5** (실패 시 abort)
  - **발행 주체 이관 (2026Q2~)**: FCA US LLC → **Stellantis**. 회사 합계 행 라벨도 `'FCA US LLC'` → `'Stellantis'`로 바뀌어 `COMPANY_TOTAL_LABELS`에 둘 다 등록. 미인식 시 이 행이 model로 오분류돼 **직전 brand(Jeep)에 회사 합계가 통째로 얹히고** cross-check 실패 → exit 2. **`--no-abort`로 강행 금지**(오염 적재).
  - **publisher 인덱스 2개가 서로 겹치지 않는다**: 과거 분기는 `/news/fca-us-llc`에만, 신규는 `/news/stellantis`에만. auto-discover는 **둘 다 순회**해야 한다.
  - **분기 확정은 제목이 아니라 본문 표 캡션** `Sales Summary Q<n> <YYYY>`. 옛 제목 정규식은 2025Q3/Q4도 이미 놓치고 있었다(제목의 `%`가 매칭을 끊음).
  - **동일 차종 병합**(`MODEL_ALIASES`): `Voyager` → `Pacifica`(하위 트림, 보도자료도 2026Q2부터 통합 표기). 합산 후 **YoY는 재계산**(원본 % 평균은 틀림). `vehicle_model`이 PK라 규칙 추가 시 **재처리 + 옛 행 DELETE 필요**(upsert-only라 잔존).
  - 미해결: `Wagoneer`+`Grand Wagoneer` → `Wagoneer/G. Wagoneer`(2026Q2~) 병합 미적용 → 해당 모델 시계열은 Q1/Q2 경계에서 단절.
- **차트**: KPI 4종 + 분기 brand stacked(분기/연 토글, 합계 라벨) + 브랜드 mix(100% stacked) + PT mix(100% stacked) + 차종 TOP10(brand 1단계 드롭다운, region 단일 'US')
- **URL 매핑**: `scripts/lib/stellantis_pr_urls.json` (영구 캐시) + `--auto-discover`. HTML sha256 캐시 `data/_stellantis_pr_cache/`
- **cron**: `collect-stellantis-na-sales.yml` — 분기 첫 달(1·4·7·10) 3일 03:00 UTC. **스케줄 실행은 항상 `--auto-discover`**(과거엔 inputs가 비어 발견이 안 돌아 URL을 매 분기 손으로 채워야 했다 — 2026Q2 누락의 원인). `workflow_dispatch` 입력: `year_from`/`year_to`/`quarter`/`reprocess_all`/`auto_discover`

## `/oem/kg-mobility` — KG모빌리티

- **범위**: 차종별 판매 (월별, 2021~)
- **출처**: kg-mobility.com IR 엑셀. `collect_kg_mobility_sales.py` — Playwright `expect_download()`
- **테이블** `kg_mobility_sales`: region = 내수/수출
- **차트**: KPI 4종 + 월별 시계열(YoY) + PT mix(100% stacked) + 차종 TOP10 + 내수/수출 분리
- **cron**: `collect-kg-mobility-sales.yml` — 매월 15일 03:00 UTC

## `/oem/hyundai` — 현대차

- **범위**: 차종별 판매 + 해외 공장별 + 지역별 수출 (월별, 2021~) + 미국/유럽 현지(retail)
- **출처**: hyundai.com IR 엑셀 3종(`button.btn-download` Playwright) + IR 사이트 hover API(연도별 9개 region 도매 합계) + 미국/유럽 현지 엑셀 2종(`collect_hyundai_retail.py`)
  - 도매 수집: `--kind {model,factory,export,all}` 옵션. 같은 workflow step에서 `collect_hyundai_ir_summary.py`(API POST, Playwright 불필요)가 IR 9개 region 연 도매 합계도 갱신(source=ir-summary)
- **테이블**:
  - `hyundai_sales`: PK = region/factory/vehicle_model (`factory=""` = 국내)
  - `hyundai_export_regions`: 한국 출하 세부 region 월별 + IR 도매 region 연 합계 (`source` 컬럼으로 구분)
  - `hyundai_retail_sales`: US/EU retail. **US는 industry_total/market_share 동봉** (마이그레이션 `20260526000005`)
- **차트**: KPI + 판매 추이(월/연 토글) + PT mix + 해외 공장별 stacked + TOP10(region 토글) + 지역별 수출/도매 region 분포
- **cron**: 도매 `collect-hyundai-sales.yml` 매월 15일 / retail `collect-hyundai-retail.yml` 매월 16일 03:00 UTC. retail dispatch 입력: `year_from`/`year_to`/`region`

### 현대차 분기 IR 보고서 (매출/영업이익/판매량)

- **출처**: `/quarterly-earnings` 페이지의 "실적 발표 자료" PDF(분기당 1개, `q{1-4}-{YYYY}-...-ko.pdf`). `collect_hyundai_quarterly_earnings.py` — Playwright `expect_download` → PDF sha256 캐시(`hyundai_quarterly_earnings.pdf_sha256`) → 변경분만 Anthropic API(`claude-opus-4-7`) + `tool_use(submit_earnings)`
- **테이블** `hyundai_quarterly_earnings`: PK = (fiscal_year, fiscal_quarter) → 재진술 자연 우선. 매출/부문매출/영업이익/판매량/친환경 비중 일괄 추출
- **cron**: `collect-hyundai-quarterly.yml` — 매월 25일 03:00 UTC. dispatch 입력: `year_from`/`year_to`/`quarter`/`reprocess_all`. 마이그레이션 `20260526000006`

## `/oem/kia` — 기아

- **범위**: 차종별 판매 + 해외 공장 5종 + 지역별 수출 10종 + 현지판매(retail) (월별, 2021~)
- **출처**: worldwide.kia.com JSON API(`/api/investors/business-sales-results`) → 엑셀 4종(차종별·해외공장·지역별 수출·현지판매) Playwright APIRequestContext 다운로드. `collect_kia_sales.py`
- **테이블**:
  - `kia_sales`: region IN ('', '내수', '수출', 'CKD') + factory 5종. **`Aggregate` 모델은 CKD section 합계 행이라 TOP10에서 제외**
  - `kia_export_regions`: 10 region × vehicle_type 8종을 6 카테고리로 normalize
  - `kia_retail_sales`: plant × vehicle_model × region(12종 CHECK enum) 현지 retail 판매. period_type month/annual
- **retail 연도별 양식 차이 (gotcha)**: 2024+는 제목 `현지판매실적`·`Korea`(내수) 컬럼 포함. **2021~2023은 제목 `해외현지판매`**('실적' 글자 없음)·시트명 연도접미사(`Jan21`/`Ma21`=March)·`Korea` 컬럼 없음(해외 전용)·중국 합작법인 별도 컬럼(2021 `DYK(China)` / 2022 `KCN(China)`)을 `China`로 합산. 파서가 양식 자동 흡수(`_KIND_PATTERNS` retail 정규식 / `_RETAIL_MONTH_MAP` 숫자제거+`ma` / region alias / `model_col=total_col-2`). **plant SUM row는 total=0이어도 footer로 처리** — 신규 가동 plant(2025 `HMGICs Plant` 1~5월 등)가 가동 초기 0일 때 header로 오인하면 하위 `CKD` 섹션을 흡수하는 버그가 있었음(수정 완료). **2024 export·retail은 소스 엑셀이 10월까지만 채워진 발표본**(11~12월 빈칸 — 기아 미갱신, 파싱 정상).
- **차트**: KPI 4종 + 판매 추이(월/연 토글) + PT mix(EV 8종 매핑) + 해외 공장 5종 stacked + 지역별 수출 10종 stacked + 수출 차종 type mix(승용/RV/상용/특장/CKD 일반/CKD 특장) + 차종 TOP10(전체/국내/내수/수출). _retail은 적재만, 차트 미연결._
- **cron**: `collect-kia-sales.yml` — 매월 16일 03:00 UTC(현대 15일과 1일 분산). 마이그레이션 `20260527000001`, `20260527000002`, `20260527000005`(kia_retail_sales)

## `/oem/uzbekistan` — 우즈베키스탄 자동차 시장

- **범위**: 회사별 **판매**(uzavtosanoat) + 차종(모델)별 **생산**(stat.uz) + 브랜드별 연간 생산(uzavtosanoat 통계 페이지).
- **테이블** `uzbekistan_auto_stats` (단일 통합): kind=sales\|production, period_type=month\|quarter\|year\|**ytd**, source_type=uzavtosanoat\|stat-uz\|**statuz-via-uzdaily**\|**mef-via-uzdaily**(UzDaily 중계 2종, `20261204000001`).
- 🔴 **누계 스냅샷 → 재계산** (2026-12-04, 계획서 [`plans/2026-12-04-uzbekistan-collection.md`](./plans/2026-12-04-uzbekistan-collection.md)): 기사 하나 = 1~N월 누계 → `period_type='ytd'` 로 출처별로 **쌓고**, month·year 행은 매 실행 `scripts/lib/uz_snapshots.py` 의 `recompute` 가 **쌓인 누계 전부**에서 다시 계산한다. 출처 순위 `SOURCE_RANK`(원문 stat-uz·uzavtosanoat > 중계) — 원문이 같은 달에 들어오면 다음 실행에서 자동 치환되고 중계 행은 지워진다(사용자 지시 「공식 통계가 입수되면 자동 치환」). 재계산 범위는 `model`(company='' · 차종) / `company`(company≠'') — 브랜드별 연간 uzavtosanoat 행은 안 건드린다.
  - 안전장치: 스냅샷 마지막 달 < 기존 월 행 마지막 달이거나, **기존 월·연 행 출처의 스냅샷이 그 해에 없으면** 그 해는 건너뛴다(원문 누계가 쌓이기 전 중계만으로 원문을 덮지 않게 — 원문 수집기를 먼저 돌릴 것) · 음수 월은 순위 나쁜 점을 버림 · 삭제 뒤 「출처를 뺀 키」 중복이면 exit 1 · stat.uz 수집기는 파싱 0건이면 exit 1(형식 변경을 조용히 넘기지 않게 — 판매는 발표 중단으로 0건이 정상이라 성공).
  - **company enum 8개**(CHECK): UzAuto Motors / Khorezm Auto / ADM Jizzakh / BYD Uzbekistan Factory / SamAuto / Asaka Motors / **Jizzakh Auto** / **Alyans Auto** (`20260601000001`로 확장). UzAuto Motors만 companies 테이블 등록(UZMT, uzauto-pdf), 나머지는 company 컬럼만.

### 판매 — `collect_uzbekistan_sales.py` (uzavtosanoat.uz 보도자료, RU)

- 본문 **용어로 kind 분류**(생산/판매 절대 혼합 금지): `реализовано`·`продано`=sales / `выпущено`·`произведено`·`собрано`=production. 연말 보고가 생산 용어인 경우 있어 연도가 아닌 동사로 판정.
- 회사 라인 정규식: 구분자 `: – — -` + 각주 `*` + 러시아어 표기(`Завод BYD в Узбекистане`) 허용. 본문 하단 "관련뉴스" 푸터 잘라내 다른 기사 숫자 오염 방지.
- 적재: 보도자료마다 회사별 누계 스냅샷(`publish_date` 없음) → `recompute(kind, 'company', …, 'latest')` — 인접 누계 차를 구간 월수로 균등 분배, 첫 발표 N월이면 1~N월 균등, 연 행 = 마지막 누계.
- 🔴 **uzavtosanoat 는 2026-06 누계 뒤로 회사별 판매 발표를 멈췄다**(2026-12-04 목록 확인). 7월~ 은 아래 UzDaily 의 경제재정부 4개사 누계로 잇고 나머지 회사는 빈칸 — 화면에 안내 한 줄.
- 401·403·429 즉시 중단 · 본문 요청 사이 0.5초. 로컬 캐시 `data/_uzbekistan_news_cache`(GHA 는 캐시가 없어 정기 실행은 목록 3쪽만 — 누계가 DB 에 쌓여 깊은 창이 필요 없다 · 사용자 선택 2026-12-04, 전엔 30쪽·약 440회) · 파싱 0건은 성공(발표 중단 뒤엔 정상).
- cron `collect-uzbekistan-sales.yml` 매월 20일.

### 생산(차종별) — `collect_uzbekistan_production_models.py` (stat.uz 통계위 뉴스 `news-of-committee`)

- 모델별 생산량을 영문 평문 `{Model} - {N} units;`로 발표(만년 + 월별 1~N월 누계). 파서 = `scripts/lib/uz_text.py`(화이트리스트만 — 수입 국가별 섹션 China/Japan 등 제외). 기간: `in YYYY`=만년 / `January-March YYYY` / **`between January and September YYYY`**(2026 1~9월부터 — 못 읽어 생산이 8월에서 멈췄었다). 1월에서 시작하지 않는 기간(`March-October`·`in October`)은 누계가 아니라 건너뛴다.
- 🔴 **차종 합 = 첫 문장 승용 합계** 검산(`statuz_models`) — 다르면 기사를 버리고 경고한다(차종을 하나도 못 읽은 기사는 버림이 아니라 그림 경로로 넘어간다). 2026 1~8월 기사의 `special-purpose passenger cars` 를 못 읽어 특수차 38,215대가 빠진 채 9월로 몰릴 뻔했다(2026-12-04). 경고가 뜨면 `map_model` 에 표기 변형을 더한다.
- **이미지(인포그래픽) 기사**: 2024 이하·2025 일부는 본문이 그림. 생산 slug(`PROD_SLUG_RE`, 수입/좌석/타이어/등록 제외)인데 텍스트 없으면 article-body 이미지를 **Anthropic 비전**(`submit_production` tool_use, sha256 캐시)으로 추출 — 글 경로와 같은 합계 검산(`total_units` = 차종 합, 음수 거부 · `checked_models`). `ANTHROPIC_API_KEY` 필요(CI). 키 없으면 이미지 skip(`--no-vision`).
- 적재: 기사마다 차종별 누계 스냅샷 → `recompute('production', 'model', …, 'full_year_only')`(연 행은 12월 누계가 있을 때만). 모델 매핑: Cobalt/Tracker/Onix/Lacetti-Gentra→Chevrolet(`Chevrolet ` 접두어 떼고), Damas+**Damas Move**+Special/Specialised(특수승용)+Labo→Chevrolet 'Damas/Labo', KIA/BYD/Chery/Haval→브랜드, Tank 500→Tank, LADA→LADA.
- cron `collect-uzbekistan-production.yml` 매월 28일(구 산업 PDF 파서 `collect_uzbekistan_production.py`는 모델 데이터에서 대체됨 — 미참조, `_archive` 이동 대상).
- **엔진(UzAuto Motors Powertrain) 제외**: 완성차 아니므로 집계·차트·DB에서 완전 제외(2026-06-01, 사용자 지시).

### UzDaily 중계 — `collect_uzbekistan_uzdaily.py` (생산 워크플로 2단계, 2026-12-04)

- `sitemap-en-articles-<n>.xml`(1 = 최신 영문 5,000건) → slug 필터 → 기사. `classify_uzdaily`: 「Statistics Committee」=생산(차종, `statuz-via-uzdaily`) · 「Ministry of Economy and Finance」=판매(회사, `mef-via-uzdaily`). 같은 기사의 경제재정부 **생산** 합계는 안 쓴다(결정 3 — 통계위 인용만).
- 판매: `<회사> sold N` 정규식 + 회사 합 = `totalled N` 검산. 생산: 문장이 자유로워(`rising from 15,010 to 31,541`·`stood at two units`) **최신 하이쿠 tool_use** 로 뽑고 **차종 합 = 첫 문장 승용 합계**일 때만 받는다(본문 sha256 캐시 `data/_uzbekistan_uzdaily_cache`). 키가 없으면 생산 기사는 캐시만.
- 같은 달 기사가 2건이면 발표일 늦은 쪽 하나(한 배치에 같은 PK 둘이면 upsert 거부).

### 차트 (`source.ts`)

- 출처는 집합으로 읽는다 — `SALES_SOURCES`(uzavtosanoat·mef-via-uzdaily) · `PRODUCTION_MODEL_SOURCES`(stat-uz·statuz-via-uzdaily). 브랜드 연간(uzavtosanoat)만 단일 출처. 조회는 `ytd` 행을 뺀다. 중계 구간은 `buildSourceNotes` 가 차트 아래 한 줄로 안내.
- 판매: KPI(만년 vs 만년 + 당해 YTD는 전년 동기 YoY) + 회사별 판매 월/연 stacked + 회사 점유율. 🔴 전년 동기는 **회사×월이 양쪽에 있는 칸만**(7~10월 4개사만 있는 구간을 전년 전 회사 합과 맞대면 감소로 보인다).
- 생산: 차종별 연도별 표(`UzbekistanModelYearTable` — 만년 + 최신 YTD + 동기 YoY) + 차종별 연간 grouped + 차종별 월별 추이 stacked + 브랜드별 연간(엔진 제외) + Chevrolet 시계열.

---

## `/oem/china` — 중국 승용 생산·수출 (2026-10-29 신설)

MarkLines `vehicle_production/member` 페이지의 **China 카드 엑셀 3종**(트럭·버스 링크는 제외 — 사용자 지시 2026-10-29)을 새 테이블 3개(`oem_china_*`, 스키마 → [`Architecture.md §7-E`](../Architecture.md))에 싣는다. 기존 전 세계 생산(`oem_production_model_country_month` 의 `country='China'`)과는 받은 시점 차이로 약 2% 달라 **이 탭은 새 테이블만 쓴다.** 계획·결정 = [`docs/plans/2026-10-29-oem-china-tab.md`](./plans/2026-10-29-oem-china-tab.md).

| 엑셀             | 받는 법                                                            | 테이블                       |
| ---------------- | ------------------------------------------------------------------ | ---------------------------- |
| Displacement/NEV | `statistics/product/china_monthly_prod` 페이지의 `.xls` 링크       | `oem_china_production_month` |
| Passenger Cars   | `vehicle_production/preset/excel/month?nationCode=CHN&fromYear=Y…` | `oem_china_segment_month`    |
| Export Volume    | `statistics/product/china_export` 페이지의 `.xlsx` 링크            | `oem_china_export_month`     |

- **수집** — `sync_oem_china_excel.py`(다운로드 · 변경 감지) → `import_oem_china.py`(적재). 파서는 순수 함수 `scripts/lib/china_excel.py`(+ `test_china_excel.py`). 쿠키 세션만 생산량 sync 의 `build_session` 을 빌리고 나머지 코드는 공유하지 않는다(페이지·레이아웃이 다 다르다). GHA `sync-oem-china-excel.yml` 월 10:20 KST — 생산량 sync 10분 뒤(같은 쿠키 동시 세션 회피).
- 🔴 **승용차 엑셀은 303 리다이렉트를 거친다** — `requests` 자동 리다이렉트가 `Cookie` 헤더를 떼어 **로그인 화면 HTML(200)** 이 온다. `download()` 가 리다이렉트를 손으로 따라간다(2026-10-30 실측 · 처음엔 Referer 탓으로 잘못 짚었다).
- 승용차 엑셀은 **올해·작년 두 해만** 받는다(작년 수치가 연초에 고쳐진다). 첫 적재·복구는 `--backfill`(2018~).
- 「바뀐 파일만」은 로컬 `참고/oem 중국/` 의 지난 파일과 md5 비교다. 🔴 **승용차 엑셀만은 읽은 행으로 견준다** — 받을 때마다 zip 안 파일 시각이 바뀌어 바이트가 늘 달라서 md5 로는 매주 「바뀜」이다(2026-10-30 실측). GHA 러너는 매번 빈 디스크라 `actions/cache` 로 지난 파일을 이어받는다(캐시가 비면 전체 적재로 돌아갈 뿐 결과는 같다). 파일 교체는 적재 성공 **뒤**다.
- ⚠️ **파서 규칙(`GROUP_ALIASES` 등)만 고치면 파일이 같아 다시 적재되지 않는다** — 로컬에서 `import_oem_china.py` 를 돌리거나 Actions 캐시를 지우고 수동 실행한다.
- **적재 규칙** — **파일에 든 연도 범위 안에서 파일에 없는 키는 지운다**(`WriteSession` 이 캐시 무효화). 지울 키는 **upsert 앞에서** 판정하고, 기존 행의 5% 를 넘으면 아무것도 쓰지 않고 멈춘다(`STALE_ABORT_RATIO` — 시트가 통째로 빠진 파일로 한 해를 지우지 않게). 연도 시트가 없거나 최신 연도 시트가 작년보다 오래된 파일도 구조 오류(종료 코드 4)로 멈춘다. NEV·승용차 두 파일은 같은 생산을 달리 쪼갠 것이라 **전 차종 월합이 같아야 한다** — 어긋나면 경고(승용만 보면 2024-01·08·09 에 87~268대 차이가 있다. 한 모델의 승용/상용 분류가 두 파일에서 달라서이며 전 차종 합은 같다).
- **그룹** — `cn_group` 은 **중국 모회사**(FAW-VW·FAW-Toyota → FAW)이고 해마다 바뀐 표기는 `GROUP_ALIASES` 한 곳에서 맞춘다. 모회사가 `n.a.` 이면 브랜드명(테슬라·위에다기아·MINI). 화면의 모회사/브랜드 토글이 이 두 칸이다.
- **브랜드** — 시트에 따라 「MG (2006-)」처럼 설립 연도 꼬리가 붙어 한 브랜드가 두 줄로 갈렸다. 파서(`canonical_brand`)가 꼬리를 떼고 적재한다(생산 `maker_brand` · 수출 `brand` 둘 다 · 2026-10-30 재적재로 DB 의 꼬리 0건).
- **차종** — 승용 4종(Sedan/Hatchback·SUV·MPV·Mini Van)만 싣고 트럭·버스·트레일러·`n.a.` 는 뺀다. 🔴 **그 밖의 처음 보는 차종 표기는 조용히 버리지 않고 파싱 오류로 멈춘다**(`is_passenger`) — 새 승용 표기가 생기면 통째로 빠지기 때문.
- **수출 `ev_tag`** 는 모델 단위 표기(`EV/PHV/ICE` 등)라 물량이 파워트레인별로 쪼개진 게 아니다. 화면은 동력원 하나면 그 칸, 둘 이상이면 `Multi`, 빈 표기·모르는 토큰은 `Unknown` 으로 옮긴다. 2021 이전은 열이 없어(`null`) 비중에서 뺀다.
- 'Adjusted value'(연 단위 보정) 열은 월에 나눌 수 없어 버린다.
- **화면** — 차트를 새로 만들지 않고 「전체」 탭·회사 탭 차트를 재사용한다(짝짓기 표 = 계획서 「화면」). 「내수」는 **생산 − 수출 추정치**(재고 증감·수입차 미반영)라 화면 각주가 그렇게 밝힌다. 🔴 **연도는 데이터 앵커(생산·수출 최신월 중 이른 쪽)로 정해 차트에 `year` 로 넘긴다** — 적재가 한 달 넘게 늦어 `currentYear()` 를 쓰면 1~2월에 빈 화면이 된다.

---

## UzAuto Motors IFRS PDF 재무 (참고: PDF-only 회사 패턴)

우즈벡 탭과 별개로, UzAuto Motors는 재무도 PDF에서 수집한다. `collect_uzauto_financials.py`: `/investors` HTML 파싱(우즈벡어/영문 정규식) → PDF sha256 캐시(`uzauto_pdf_cache`, 마이그레이션 `20260526000001`) → 변경분만 Anthropic API(`claude-sonnet-5` — 2026-08-06 Opus 4.7 에서 비용 전환, env `UZAUTO_FINANCIALS_MODEL` 로 환원 가능) PDF document + `tool_use(submit_financials)` → financials upsert. **연도 오름차순 처리**로 재진술 정책 자연 보장. 플래그: `--reprocess-all`/`--dry-run`. cron `collect-uzauto-financials.yml` 매주 월요일 03:00 UTC.

---

## MarkLines Excel sync — 판매량과 생산량은 다른 페이지·다른 레이아웃

> ⛔ **2026-11-16 부터 자동 수집(`sync_oem_*_excel.py` · GHA)을 쓰지 않는다** — MarkLines 약관 7조 9항(자동 다운로드 금지) 확약. 받는 법은 바로 아래 「수동 적재」. 아래 설명은 적재 쪽(`import_oem_*`)이 그대로라 남긴다.

### MarkLines 엑셀 수동 적재 (매주 월요일 · 텔레그램 알림)

🔴 **브라우저에서 손으로만 받는다**(스크립트·AI·확장 프로그램 금지). 로그인 → 아래 링크를 차례로 열어 파일을 받는다 → 받은 파일은 「다운로드」 폴더에 그대로 둔다(이름을 바꾸지 않아도 된다).

| #   | 파일             | 여는 곳                                                                                                                                          | 누를 것                                                                                                  |
| --- | ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------- |
| 1   | 판매량           | `https://www.marklines.com/en/vehicle_sales/member`                                                                                              | 「Jan 2024 - Latest Month of 20YY」 링크 (`MarkLines_sales_data_en.xlsx`)                                |
| 2   | 생산량           | `https://www.marklines.com/en/vehicle_production/member`                                                                                         | 「Jan 2024 - Latest Month of 20YY」 링크 (`MarkLines_product_data_en.xlsx` — 판매 링크와 헷갈리지 말 것) |
| 3   | 중국 배기량·NEV  | `https://www.marklines.com/en/statistics/product/china_monthly_prod`                                                                             | 엑셀 링크 (`china_monthly_prod_en_<날짜>.xls`)                                                           |
| 4   | 중국 수출        | `https://www.marklines.com/en/statistics/product/china_export`                                                                                   | 엑셀 링크 (`china_exp_en_<날짜>.xlsx`)                                                                   |
| 5   | 중국 승용차 올해 | 주소창에 `https://www.marklines.com/en/vehicle_production/preset/excel/month?nationCode=CHN&fromYear=<올해>&toYear=<올해>&excelDownloadMethod=1` | 열면 바로 받아진다                                                                                       |
| 6   | 중국 승용차 작년 | 5번 주소에서 연도 두 곳만 작년으로                                                                                                               | 작년 수치가 연초까지 고쳐져서 같이 받는다                                                                |

받은 뒤 레포 폴더에서: `scripts/venv/Scripts/python.exe -X utf8 scripts/import_marklines_manual.py`

- 내용으로 종류를 가려 `참고/oem 판매량`·`oem 생산량`·`oem 중국` 의 정해진 이름으로 두고 적재한다. 같은 내용이면 「변경 없음」으로 건너뛴다. 끝에 결과 표가 나온다.
- 일부만 받아도 된다(못 찾은 파일은 경고만). 미리 보기 = `--dry-run` · 다른 폴더 = `--dir <폴더>`.
- 판매·생산은 최신 롤링 파일만 올린다(옛 연도 파일은 바뀌지 않는다). 판매 적재가 `refresh_oem_agg_views()` 까지 부른다.
- 알림 = agents 오케스트레이터 잡 `remind:marklines-excel`(매주 월 09:00 · 그 시각에 PC 가 꺼져 있었으면 7일 안에 봇이 켜질 때 한 번 따라 보낸다).

`/oem` 대시보드의 원천 2종은 회사별 탭과 달리 **MarkLines 사이트에서 Excel 을 받아 적재**한다(2026-11-16 부터 받기는 위 수동 절차 · 쿠키 삭제). 두 파일은 **페이지도 레이아웃도 다르므로 한쪽 코드를 그대로 복제하지 말 것.**

- **판매량** — `sync_oem_excel.py`(다운로드) + `import_oem_sales.py`(적재).
- **생산량** — `sync_oem_production_excel.py` + `import_oem_production.py`. 판매량과 **같은 쿠키·다른 페이지(`vehicle_production`)·다른 레이아웃**(메타 6열, PowerTrain 없음). ⚠️ **파일명이 `product_data`(≠`production_data`)** 라서 링크 탐지가 `EXPECTED_FILE_TOKEN` 으로 판매 링크를 배제한다 — 이름이 헷갈려 판매 파일을 생산으로 집는 사고를 막는 장치이니 지우지 말 것. 이력 파일은 `참고/oem 생산량/*_20NN_en.xlsx`, 최신은 롤링 `MarkLines_product_data_en.xlsx`(2024.01~)로 판매와 동일 구조다.
- **세그먼트 매핑** — `import_oem_model_segment.py` 가 같은 판매 엑셀들(`참고/oem 판매량/MarkLines_sales_data*.xlsx` 전부)의 메타 7열(Country·Group·Maker/Brand·Type·Segment·Model·PowerTrain)을 `oem_model_segment`(PK `model`+`country`, 파서는 순수 함수 `scripts/lib/model_segment.py`)에 적재한다. 92만 행짜리 `oem_sales_model_country_month` 를 UPDATE 하지 않으려고 **별도 테이블로 분리**했다(전 행 UPDATE 는 WAL 을 폭증시킨다 — 2026-08-03 Supabase 용량 사고 이력). 멱등이라 재실행 안전. ⚠️ 이 엑셀은 `read_only=True` 로 열면 **조용히 0행**이 나온다 → [`gotchas-data-collection.md`](./gotchas-data-collection.md).

적재 후 **구체화 뷰 갱신(`refresh_oem_agg_views()` RPC)이 필수**다(자동 갱신되지 않는다 — 빼먹으면 `/oem` 과 `/oem/competition` 판매 추이가 옛 값을 조용히 보여준다. 이 RPC 가 갱신하는 구체화 뷰는 3종). 수동 적재는 판매 적재(`import_oem_sales.main`)가 이 RPC 를 부르므로 따로 할 일이 없다.

---

## 핵심 차종 경쟁 분석 — `collect_oem_model_outlook.py` (월 1회)

`/oem` 의 "AI 차종 평가"가 부실하다는 지적에서 출발해 2026-08-13 에 전면 재작성한 파이프라인이다. 옛 버전은 입력이 **모회사 주식 뉴스 헤드라인 8개**뿐이라 모델이 사전지식으로만 썼고, 그래서 매주 돌려도 내용이 안 바뀌었다. v2 는 판매 실적·경쟁군·웹검색·리콜을 근거로 넣는다. 적재처는 `oem_model_outlook`(v2 컬럼 = `competitive_view`·`sales_trend`·`market_breakdown`·`metrics`·`sources`, 마이그레이션 `20260813000003`), 화면은 `/oem/competition`.

> **2026-08-13 화면 재구성**: 카드 나열에서 **스코어보드 + 차종별 차트 7종**으로 바꿨다. 이때 `metrics` 가 화면의 1차 데이터원이 됐다(그전에는 감사용으로만 저장하고 화면이 쓰지 않았다). 차트가 필요로 하는 월별 시계열은 **구체화 뷰** `oem_competition_monthly_view`(`20260813000007` 생성 → `20260813000009` 구체화)가 공급한다 — 경쟁군 정의를 따라 96.9만 행을 3,010행으로 미리 걸러 둔 것으로, **갱신은 아래 `refresh_oem_agg_views()` 에 얹혀 있다**(일반 뷰로 뒀더니 4.9초가 걸려 anon statement timeout 에 걸렸고 차트가 조용히 비었다 → [`Architecture.md §7`](../Architecture.md)).

### 경쟁군 정의의 SSOT 는 `oem_competitor_set` 테이블

- 수집기에 하드코딩돼 있던 경쟁군 목록은 **삭제됐다.** 수집기는 DB 에서 읽는다 — `collect_oem_model_outlook.py` 의 `MODEL_META` 에는 표시명·OEM 그룹·Cox 브랜드·`region` 만 남았다.
- **경쟁차종·시장을 바꾸려면 새 마이그레이션을 쓴다**(기존 시드 파일 수정 금지). 시드 = `supabase/migrations/20260813000002_oem_competitor_set.sql`, 컬럼 = `model_key`·`market`·`market_label`·`display_order`·`countries text[]`·`target_models text[]`·`competitor_models text[]`·`segment_note`.
- MarkLines `Segment` 를 자동 분류로 쓰지 않고 이 표를 **수동 정본**으로 두는 이유는 시드 주석에 있다(Grand Cherokee 는 SUV-E, Explorer·Atlas 는 SUV-D 로 갈리지만 실제로는 같은 시장에서 경쟁한다).
- 🔴 **모델명은 `oem_sales_model_country_month.model` 의 실제 표기와 정확히 일치해야 한다** — 한 글자만 달라도 에러 없이 0행이 되어 경쟁군에서 조용히 빠진다. 대조 검증은 `scripts/lib/test_competitor_set.py`(DB 실측).
- ⚠️ **교정 마이그레이션에서 배열을 통째로 갈아끼우지 말 것.** `..._04_fix_models.sql` 이 `competitor_models`/`target_models` 를 배열째 UPDATE 하면서 멀쩡한 `Captur`·`Elantra Yuedong` 을 함께 지웠고, 복원 마이그레이션 2개(`...05`·`...06`)를 더 써야 했다. **검증 쿼리의 기간도 넓게 잡을 것** — `year_month >= 202501` 만 본 탓에 2023 년까지만 존재하는 표기를 "없음"으로 오판한 것이 원인이었다.

### 10개 차종 × 시장별 처리

한 차종이 여러 시장을 가지면 **시장마다 지표를 따로 계산**한다(경쟁군도 시장별로 다르다). 시장 선정 근거(2025.01~2026.07 실측 판매 비중)는 시드 주석 참조.

| model_key                                                 | 시장 (`market`)              |
| --------------------------------------------------------- | ---------------------------- |
| grand_cherokee · ram_truck · pacifica · rivian_r1 · atlas | USA (북미 5종, 미국 89~93%)  |
| porsche_911                                               | GLOBAL (지배 시장 없음)      |
| seltos                                                    | India · USA · Korea          |
| avante_ex_china                                           | USA · Korea                  |
| avante_china                                              | China                        |
| niro                                                      | USA · Europe (서유럽 14개국) |

- 아반떼는 **중국/중국 외로 카드 자체가 갈린다**(`avante_china` · `avante_ex_china`) — 중국은 전기·PHEV 전환이 최대 변수라 같은 잣대로 볼 수 없다.
- `MODEL_META` 의 `region` 은 `'North America' | 'Global'` 두 값만 쓴다(기존 행과 체계를 맞춘 것). **여기에 시장 코드(USA/India/…)를 넣지 말 것** — 같은 컬럼에 두 체계가 섞인다. 시장별 세부는 `market_breakdown` 이 담당한다.
- 지표 계산은 `scripts/lib/competition_metrics.py`(순수 함수, DB 접근 없음) 한 곳에서만 하고 결과를 `metrics` JSONB 에 저장한다 → TypeScript 는 표시만 하므로 계산이 두 언어로 갈리지 않는다. 🔴 **대상 차종과 경쟁군의 기준월 동기화**가 이 모듈의 핵심 함정이다 → [`gotchas-data-collection.md`](./gotchas-data-collection.md).

### 근거 데이터 4종 (+ 북미 한정 1종)

| 근거               | 출처 / 모듈                                  |
| ------------------ | -------------------------------------------- |
| 판매 실적 · 점유율 | `oem_sales_model_country_month` (MarkLines)  |
| 웹 검색            | Perplexity Search API `perplexity_client.py` |
| 리콜 · 소비자 불만 | NHTSA 공개 API `nhtsa_client.py`             |
| 딜러 재고일수      | `cox_brand_inventory` (미국 딜러 · 브랜드별) |

- **경쟁 차종까지 확장(2026-08-13)** — 재고일수·리콜·불만을 **대상 차종만이 아니라 시장별 판매 상위 3 경쟁 차종**(`TOP_RIVALS`)에 대해서도 모은다. 화면이 "경쟁 대비 어떤가"를 차트로 보이기 위한 것이고, 결과는 `metrics.competitor_inventory` · `metrics.competitor_safety` 에 시장별로 담긴다. 경쟁 차종 → Cox 브랜드 매핑은 **`oem_model_brand` 테이블**(마이그레이션 `20260813000008`)이 정본이다.
- **판매 실적** — 시장별 최근 12개월 판매·YoY·경쟁군 내 점유율(현재/전년) + 경쟁 차종별 판매·YoY 표.
- **웹 검색** — 차종당 고정 검색어 3종(신형/소비자 반응/경쟁 비교, `build_model_queries`)을 각 4건. Claude 내장 웹검색 대신 쓰는 이유는 **검색어를 우리가 고정할 수 있어 매달 같은 관점의 결과가 보장**되기 때문이다(모델 자율 검색은 실행마다 검색어가 달라져 편차가 크다). 가격도 절반($5/1,000 vs $10/1,000).
- **NHTSA** — 미국 등록 차량 한정이라 미국 미판매(`avante_china`)는 제외. 모델연도 폴백 `[2026, 2025, 2024]`. 🔴 **모델명은 접두 매칭으로 푼다** — 정확 일치는 파생형(`niro hev`·`ram 1500 crew cab`)을 놓치고 **0건을 "안전한 차"로 보이게** 만든다. 매핑 오류를 0건과 구분하려면 `_resolve` 의 경고 로그를 확인할 것 → [`gotchas-data-collection.md`](./gotchas-data-collection.md).
- **Cox 딜러 재고일수** — `MODEL_META` 에 Cox 브랜드가 매핑된 차종만 조회한다(10종 중 8종. `rivian_r1` 은 Cox 로스터에 Rivian 이 없고 `avante_china` 는 미국 미판매라 둘 다 `None`). **차종이 아니라 브랜드 단위**이고 **미국 딜러 기준**이라, 북미 4종(Jeep·Ram·Chrysler·Volkswagen) 밖에서는 미국 시장 신호로만 읽어야 한다. 🔴 **최신 1행이 아니라 최신 non-null 을 쓴다** — Cox 가 이상치 달을 비워 두기 때문(실측: Ram 202606=NULL, 202605=144일). Cox 자체 함정은 [`gotchas-data-collection.md`](./gotchas-data-collection.md).
- **소비자 평가 5축 점수(2026-08-13 추가)** — AI 가 시장마다 대상 + 상위 3 경쟁을 `상품성·디자인`/`가격 경쟁력`/`품질·신뢰도`/`연비·전동화`/`브랜드·잔존가치` 5축 1~5점으로 채점해 `metrics.consumer_scores` 에 담는다(화면 레이더 차트 입력). **3점이 그 시장 동급 평균**이라는 상대 평가 규칙을 시스템 프롬프트에 명시했다. 축 키는 수집기 `CONSUMER_AXIS_KEYS` 와 화면 `lib/oem-competition/types.ts` 의 `CONSUMER_AXES` 가 **일치해야** 한다. 값 범위는 스키마가 아니라 `_normalize_consumer_scores()` 가 1~5로 자른다.
- **생산-판매 갭은 1차 범위에서 뺐다** — 생산과 판매의 `country` 의미가 정반대라 국가별 차감이 무의미하기 때문 → [`gotchas-data-collection.md`](./gotchas-data-collection.md).

### 실행 · 비용

- **월 1회**: `.github/workflows/collect-oem-model-outlook.yml` cron `'30 21 20 * *'` = **KST 매월 21일 06:30**. 주 1회가 아닌 이유는 판매(MarkLines)·재고(Cox)가 월 1회 갱신이라 주간 실행이 *같은 숫자에 문장만 바뀌는 노이즈*가 되기 때문이고, 21일인 이유는 전월 판매 데이터와 Cox 수집(20일)이 끝난 뒤이기 때문이다.
- 모델 **Claude Sonnet 5**(env `OEM_MODEL_OUTLOOK_MODEL` 로 환원 가능), `output_config` 의 `json_schema` 로 응답 형식을 강제. **회당 약 $0.73**(Sonnet 5 $0.58 + Perplexity $0.15) → 연 $8.8.
- ⚠️ 이 수집기는 다른 LLM 수집기와 달리 `thinking` 을 **adaptive 로 켠다**(추출이 아니라 분석이라 사고가 품질에 기여한다). 비용 절감 목적으로 `disabled` 로 바꾸지 말 것 — Sonnet 5 의 thinking 기본값 함정과는 별개의 의도된 설정이다.
- 🔴 **`PERPLEXITY_API_KEY` 가 없으면 웹 검색만 조용히 건너뛰고 실행은 성공한다.** 실패가 아니라 **분석 품질 저하로만** 나타나므로 Secret 등록 누락을 놓치기 쉽다. 적재 행의 `sources_used`(`perplexity×N nhtsa=… cox=…`)와 `sources` 배열이 비었는지로 확인한다.
- **일부 차종만 재수집**: `--only ram_truck`(공백으로 여러 개 지정 가능). 한 종이 실패해도 전체를 다시 돌릴 필요가 없다. 🔴 **성공 판정은 워크플로의 exit code 가 아니라 `note_date` 가 당일인 행이 10종인지**로 한다 — 한 종만 잘려 빠져도 실행은 `success` 로 끝난다(경위·처방 → [`gotchas-data-collection.md`](./gotchas-data-collection.md)).

---

## `marklines-adhoc-fetch.yml` — 쿠키를 꺼낼 수 없을 때의 우회 통로

> ⛔ **2026-11-16 꺼짐 · 쿠키 삭제** — 아래는 기록으로만 남긴다(다시 켜면 확약 위반).

(AGENTS.md에서 이관, 2026-08-12 · `workflow_dispatch` 전용 · DB 미접근)

🔴 **2026-09-15 정정 — 「로컬엔 유효한 쿠키가 없다」는 더 이상 사실이 아니다.** `scripts/.env` 의
`MARKLINES_COOKIE` 에 **세션 쿠키 9종(`PLATFORM_SESSION`·`XSRF-TOKEN` 등)이 살아 있고**, 이것으로
분석 보고서 본문(`/en/report/<코드>`)까지 그대로 받힌다(실측: 62만 자·표 24개). 아래 우회 통로는
그 쿠키가 만료됐을 때의 대비책이다. 자세한 것은 바로 아래 「쿠키가 «두 곳»에 있다」.

(과거 사정) GitHub Secrets 는 write-only 라 값을 조회할 수 없고, 브라우저에서 다시 뽑는 길도 막혀 있다:

- Edge — 쿠키 없음
- **Chrome 127+ ABE**(App-Bound Encryption) — 복호화 불가
- **Chrome 150** — 기본 프로필에 대한 CDP 접속 거부

그래서 **쿠키를 빼오는 대신 Actions 안에서 페이지를 받아 artifact 로 회수**한다.

```
gh workflow run marklines-adhoc-fetch.yml
gh run download <id> -n marklines-raw
```

- 스케줄이 없어 저절로 돌지 않으므로 **남겨 둬도 부작용이 없다.**
- ⚠ **로그인 판정을 HTTP 200 으로 하지 말 것** — 로그인 안 된 상태도 **200 에 144KB 짜리 껍데기**를
  돌려준다. `<table>` 존재·천단위 수치 유무로 판정해야 한다.

---

## 🔴 MarkLines 쿠키가 «두 곳»에 있고, 껍데기 쪽이 이기면 조용히 유료 벽을 받는다 (2026-09-15 실측)

> ⛔ **2026-11-16 두 곳 모두에서 쿠키를 지웠다**(+ GitHub 비밀값 · Vercel 운영 환경변수 `MARKLINES_COOKIE`·`MARKLINES_EMAIL`·`MARKLINES_PASSWORD`) — 아래는 기록으로만 남긴다.

같은 이름 `MARKLINES_COOKIE` 가 **두 파일에 다른 값으로** 들어 있다.

| 파일           | 들어 있는 쿠키                                           | 결과        |
| -------------- | -------------------------------------------------------- | ----------- |
| `scripts/.env` | **9종** (`PLATFORM_SESSION`·`XSRF-TOKEN`·`PLAY_LANG` 등) | 본문 전체   |
| `.env.local`   | **2종** (`_ga`·`_gid` — 구글 애널리틱스뿐)               | **유료 벽** |

**`.env.local` 쪽은 세션 쿠키가 아니라 껍데기다.** 그런데도 이름이 같아서, 로드 순서가 뒤집히면
아무 에러 없이 그 값이 쓰인다.

### 왜 조용한가 — 실패가 «성공처럼» 생겼다

껍데기 쿠키로 보고서를 받으면 이렇게 온다.

```
HTTP 200 · 342,360자 · <table> 0개
```

**200 이고 34만 자다.** 「받아졌다」로 읽으면 표가 통째로 없는 줄 모르고 그대로 쓴다. 본문 자리에는
`<div class="register-paid-box">This report is for paid members only.</div>` 가 들어 있고, 서문 몇
단락만 남는다 — 요약을 만들면 **그럴듯한 글이 나오므로 더 안 걸린다.**

### 판별법 — 1초

```python
wall = 'class="register-paid-box"' in html      # 유료 벽인가
print(html.count("<table"))                     # 정상이면 십 단위, 벽이면 0
```

🔴 **`<table>` 0개는 「표가 없는 보고서」가 아니라 거의 언제나 「로그인이 안 된 것」이다.**
MarkLines 분석 보고서는 표가 본체다(실측: 일본편 24개 · 유럽미주편 18개).

### 레포 스크립트는 안전하다 — 새 스크립트만 조심하면 된다

`scripts/lib/bootstrap.py` 의 `init_script()` 는 **`scripts/.env` 를 먼저** 읽고 `.env.local` 을
나중에 읽는데, `load_dotenv` 는 기본이 `override=False` 라 **먼저 읽은 쪽이 이긴다.** 그래서
`init_script()` 를 쓰는 한 항상 진짜 세션 쿠키가 잡힌다.

⚠️ **사고는 `init_script()` 를 안 쓰고 `load_dotenv` 를 직접 부를 때 난다.** 습관대로
`.env.local` 을 먼저 적으면 껍데기가 이긴다(이 문서를 쓰게 만든 실사고가 그것이다).
**임시 스크립트라도 `init_script(__file__)` 를 쓸 것** — 이것이 유일한 예방책이다.

### 곁가지 — 옵시디언 클리핑은 HTML 속성에 실린 데이터를 잃는다

같은 보고서를 웹 클리퍼로 받아 두면 셀의 글자는 살아도 `bgcolor` 같은 **속성에 실린 값이 사라져**
빈칸이 된다(2026-09-15 파워스티어링편 실사고 — 「조사 중」을 「공급 없음」으로 읽을 뻔했다).
범례 행도 함께 날아간다. **표가 중요한 보고서는 클리핑 말고 쿠키로 원문을 받을 것.**

---

## 🔴 MarkLines 에 스크립트로 대량 요청하지 말 것 — 계정 정지 (2026-11-13 · 협력사 폐기 2026-11-16)

- 협력사 탭(`/oem/suppliers`, 미배포)을 만들며 서플라이어 DB 를 스크립트로 **1초 간격 약 2,300회**(검색 198×2 · 상세 1,895) 요청했다. 상세 #480 부터 401 이 왔는데도 **나머지 1,416회를 계속 보냈다.** 그 뒤 계정이 정지됐고 MarkLines 가 목적·경위·도구 해명을 요구했다.
- 사용자 결정(2026-11-16): 협력사 작업 **전부 폐기** — 코드 삭제 · 사외비 표 `sourcing_*` 5개 삭제(`20261116000001`). 설계·계획·지시는 `docs/plans/2026-11-13-suppliers-page*.md` 와 git 기록에만 남는다.
- 🔴 **MarkLines 에 수백 회 이상 요청하는 실행은 사용자 확인 없이 만들지도 돌리지도 말 것.** 「1초 간격」은 서버 예절일 뿐 계정 보호 기준이 아니다. MarkLines 가 2차로 약관 7조 9항(자동 다운로드 금지)을 들어 확약서를 요구해, 위 엑셀 sync 워크플로 4개도 **2026-11-16 껐다**(다시 켜지 말 것 · 쿠키 삭제).
- 401·403 을 받으면 **그 자리에서 멈춘다** — 거절 뒤에도 계속 보내는 것이 가장 나쁜 신호다.
