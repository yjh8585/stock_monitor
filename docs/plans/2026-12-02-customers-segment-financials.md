# 고객사 「부문·지역별 실적」 + 차트 합계 레이블 (2026-12-02)

지시 원문 = [`2026-11-11-customers-page-revisions_최초지시.md`](./2026-11-11-customers-page-revisions_최초지시.md) 「추가 지시 (2026-12-02)」 · 앞 계획 = [`2026-11-11-customers-page-revisions.md`](./2026-11-11-customers-page-revisions.md)(C 절 결정 C1~C10) · 이행 = [`_결정이행.md`](./2026-12-02-customers-segment-financials_결정이행.md)

**목표**: (1) 지역·차종·점유율 차트에서 범례로 계열을 꺼도 합계 레이블이 남게 한다. (2) 고객사마다 부문별·지역별 매출과 이익을 회사 공시 그대로 모아 새 절에 보인다 — 과거 2년은 API 로 소급, 앞으로는 정기 수집에 포함.

## 전역 제약 (앞 계획 그대로)

- 🔴 레포는 공개 — 손익 고객명·매출 비중·「○○는 우리 고객」 문장을 코드·주석·시험·커밋·GHA 로그에 쓰지 않는다(시험은 `Acme Motors`). OEM 이름은 써도 된다. 수집 대상은 «고객 명단»이 아니라 기존 matrix(`parser_tickers() | IR_LISTS`)에서 파생.
- 사외비 표는 `confidentialDb` 로만 · `'use cache'` 엔 `cacheLife('days')` · 새 캐시 태그는 세 곳(`verify_revalidate_tags.py`) · 새 사외비 표 5-step(Architecture §7-G).
- 출력엔 건수·검사 사유만(금액 출력 금지 — 수집기 기존 규칙).

## 확정된 결정

| #   | 결정                                                                                                       | 근거                    |
| --- | ---------------------------------------------------------------------------------------------------------- | ----------------------- |
| S1  | 화면 = 새 절 「부문·지역별 실적」 · 「실적」 절 바로 아래(지역·차종·점유율 절보다 위)                      | 사용자 선택 2026-12-02  |
| S2  | 이익 = 회사가 부문·지역별로 공시한 이익 지표를 이름 그대로 · 뜻 상자에 정의 · 이익률 = 같은 칸 매출로 계산 | 사용자 선택 2026-12-02  |
| S3  | 과거 소급 = 최근 2년 · API 로 읽기(실제 과금)                                                              | 사용자 선택 2026-12-02  |
| S4  | 정기 = `collect-customer-docs.yml` 「분해」 뒤 「부문·지역 실적」 step(`--api`) 추가                       | 사용자 승인 2026-12-02  |
| S5  | 합계 레이블 = 투명 앵커 막대 + 보이는 계열 합(`sumVisibleStack` · 다 켜져 있으면 회사 발표 합계 그대로)    | 기존 패턴(경영관리 7곳) |
| S6  | 계획서 = 새 파일(이 문서)                                                                                  | 사용자 선택 2026-12-02  |
| S7  | 기존 지역·차종 탭의 금액 매출 = 새 절에 그 회사 매출 값이 있으면 숨김(없으면 그대로) — C9 자리 이동        | 사용자 선택 2026-12-02  |
| S8  | 소급 범위 = 회사당 문서 종류 하나(API 0 쪽 점수 실측으로 고름 · 약 90건 · 약 15~20 USD 추정)               | 사용자 선택 2026-12-02  |
| S9  | 한 회사가 부문 이익 지표를 둘 이상 내면 지표별 표를 따로(고르지 않는다)                                    | grill-me 2026-12-02     |

#### 앞 결정과의 관계

- C5(소급 = API 0)·C2(최근 1년)·C7(수준 값만 — 이익 없음)은 «지역·차종·점유율» 표의 결정이다. 이번 실적 표는 S2·S3 를 따른다 — 기존 표의 규칙은 그대로.
- C1(국내 3사 = OEM 탭 부품)은 대수 지역·차종에 대한 것 — OEM 탭에 부문 실적이 없으니(실측: `components/oem-companies` 에 부문 실적 없음) 국내 3사·모비스도 이번 표에 넣는다.
- C9(모비스 지역별 매출 = 지역 탭) → S7 로 새 절에 값이 있으면 그쪽으로 옮겨 보인다.
- C2 포드 제외(E1) 유지.

## 실측 (2026-12-02)

- `customer_breakdown_ir` 금액 매출 = GM·리비안·폭스바겐·폴라리스·모비스만(차종·지역 탭 안) · 이익 0행. 원인 = 요약기 C 재료(`customer_summary_prompt.py` 66줄)·분해 지시문(`llm_breakdown.py` SYSTEM)이 판매·출하·점유율만 대상.
- 같은 표에 넣을 수 없는 이유: `save_document` 가 문서 행을 «전부» 지우고 다시 넣는다(대수 행 유실) · `shape_problem` 이 음수를 거부(적자 부문) · `keep_for_company` 가 국내 3사 점유율만 남김.
- 2년 안 실적 문서(실적 보도자료·발표·정기보고서·주주서한·팩트시트) 약 235건 중 요약이 있는 것은 최근 1년분 위주(예: GM 32건 중 11) → 요약 «C 재료 쪽»에 기댈 수 없다 → 쪽은 코드로 고른다.
- 읽기 모델 = 요약기와 같은 `claude-opus-5-5`(입력 4 · 출력 20 USD/백만 토큰 · `summarize_customer_docs.py`).

## 설계

### 데이터 — 새 사외비 표 `customer_segment_ir`

- 칸 = `customer_breakdown_ir` 와 같은 꼴(`company_id`·`document_id`·`page`·`label_raw`·`label_ko`·`period_grain`·`period`·`value`·`unit`(통화 4종만)·`definition`·`quote`·`extractor`·`verified`·`verify_note`·`published_at`) + 다른 점:
  - `kind CHECK IN ('segment','region')` — 사업 부문 / 지역.
  - `metric CHECK IN ('revenue','profit')`.
  - `measure text not null` — 회사 지표 원문 이름(`EBIT-adjusted`·`Adjusted operating income`·`Operating result`·`영업이익`·`Net revenues`) · `measure_ko text not null`(한국어 이름 · 화면 제목).
  - `value` 음수 허용(이익만 — 매출 음수는 검사기가 거른다: 내부거래 제거 행).
  - `UNIQUE(document_id, kind, metric, measure, label_raw, period_grain, period, unit)`(S9 — 같은 부문에 지표가 둘 · unit = Codex #25).
- 처리 표식 = `customer_documents.segment_at timestamptz null`(요약 없는 과거 문서에도 찍힌다).
- RLS enable · 정책 없음 · `trg_skip_identical_update` · `CONFIDENTIAL_TABLES` · 캐시 태그(세 곳 + `scripts/lib/revalidate.py`).

### 읽기 — `scripts/collect_customer_segments.py` + `scripts/lib/customer_segments.py` + `scripts/lib/llm_segments.py`

- 대상 = matrix 회사(포드 제외) · 문서 종류 = 회사별 설정 `SEGMENT_DOC_TYPES`(Task 2 실측으로 정한다 · S8) · `segment_at is null` · 게시일 `--since-days`(정기 400 · 소급 760).
- 쪽 고르기(코드 · API 0): PDF 쪽 글자층에 부문·지역 실적 낱말 점수(`segment`·`EBIT`·`operating income|profit|result`·`AOI`·`부문`·`영업이익`·`지역별 매출` 등 + 숫자 밀도) → 상위 `MAX_PAGES=6` 쪽. 비PDF 는 본문(상한 120,000자 · 점수도 그 앞부분으로 잰다 — 뒤쪽에만 낱말이 있으면 표식 없이 경고). 점수 0 이면 API 를 부르지 않고 표식만.
  - 낱말 표본 MUST_HIT/MUST_MISS 를 시험에 박는다(한국어 부분일치 함정).
- API = `llm_breakdown` 과 같은 호출 꼴(`summarize_customer_docs._call` · 구조화 출력 · 같은 모델·단가) · 새 SYSTEM(부문/지역 · 매출/이익 · 내부거래 제거·조정 행은 매출로 내지 않음 · 하위 구분은 상위만) · `PROMPT_VERSION`.
- 검사 = `quote_check.check_row` + `looks_like_growth` + `scale_unmarked` 재사용(`lib.customer_breakdown` 에서 import) · 모양 검사는 새 칸 규칙. 그림 속 숫자 = `image_only`(화면 제외 · C8 과 같음).
- 적재 = `WriteSession` · 문서 단위 지우고 넣기 → `segment_at`(기존 `save_document` 의 「표식 먼저 지우기」 순서 그대로).

### 화면

- `lib/customers/segments.ts`(순수 · vitest): 행 → 탭 2개(부문·지역 · 빈 탭 숨김) · 매출 = 누적 막대(`breakdown.ts` 의 `chartOf` 재사용 — export) · 이익 = 지표(measure)별 표(행 = 부문 · 열 = 최근 기간 + 연간 · 칸 = 이익 + 이익률 · 호버 = 전년 동기 대비 증감률). 반기만 내는 회사(예: 부문 이익을 반기·연간만)는 그 꼴로 표를 만든다(`pickGrain`).
- 컴포넌트: 매출 = `HyundaiQuarterlyRegionsChart`(그대로) · 이익 = `CustomerBreakdownTable` 에 선택 인자(금액 + 이익률 · YoY 를 % 증감률로) — 기존 호출부(점유율 표)는 인자 없이 지금과 같다 · 뜻 상자·출처 = `CustomerBreakdown` 의 `TermsBox`·`SourceLink` 를 export 해 재사용.
- S7: `buildBreakdown` 호출 전에 새 절에 매출 값이 있는 회사면 금액 단위 매출 행을 뺀다(판정 함수 하나 · vitest).

### Codex 계획 대조 반영 (2026-12-02 · 33항목 · 메인 검산)

채택 — 설계를 이렇게 고친다:

- **#25 통화** — 현지 통화와 달러 환산을 나란히 싣는 공시가 있다 → UNIQUE·적재 키에 `unit` 추가(마이그레이션·`_key` · 시험 `test_currencies_kept_apart`).
- **#22 큰 PDF** — 50MB 넘는 PDF 는 `LargePdf`(raw 없음·경로만)로 온다. `SourcePages` 는 raw 만 봐서 빈 글이 된다 → `customer_segments.source_pages()` 가 경로로 연다(시험 `LargePdfTest`). 다운로드 실패와 「점수 0」 은 CLI 에서 따로 센다(실패는 표식 안 찍음).
- **#17 검증 경로** — 기존 `verify` 를 부르면 kind·음수에서 막힌다 → 새 `verify` 를 따로 썼다(쪽 검사 → 인용 대조 → 배수 표지).
- **#18 증감률 거르기(일부)** — `looks_like_growth` 는 부호째 견줘서 음수 값은 늘 통과한다 → `|값| < 1만` 이면 `too_small` 로 버리는 모양 검사를 더했다(이익률·증감률을 금액으로 읽은 꼴). 「+ 붙은 양수 금액」 거짓 양성은 재무표에 드물어 시범(Task 4) 실측으로 본다.
- **#1·#2 차트 타입·제목** — `chartOf` 의 `BreakdownRow.kind` 가 region|model|share 라 segment 를 못 받는다 → `segments.ts` 에서 kind 를 바꿔 넘기지 않고 `chartOf` 가 실제로 읽는 칸만 받는 타입으로 좁힌다(Task 6). 묶음 = kind·metric·measure·unit · 제목 = `measure_ko`.
- **#3·#4 차트 합계** — 차트는 검증된 매출만. 막대 합계 = «보이는 부문의 합»이지 회사 연결 합계가 아니다(합계·제거 행은 적재 때 버린다 · `is_total_label`). 계획서의 「회사 발표 합계」 문구는 틀렸으니 이렇게 고친다.
- **#12 기간 꼴** — `pickGrain` 은 연간이 하나라도 있으면 연간을 고른다 → 차트는 그대로 쓰되, 이익 표는 분기·반기·연간 열을 명시적으로 고른다(반기+연간만 있는 회사 vitest).
- **#11 이익 표** — 칸별 이익률(같은 구분·기간·통화의 매출로 계산)·증감률은 `segments.ts` 가 계산해 넘긴다. 매출이 없거나 0 이면 이익률 칸 비움 · 전년 이익이 0 이하이면 증감률 비움.
- **#10 뜻 상자** — 지표별 항목(measure·measure_ko + 정의)을 따로 만든다.
- **#14 S7** — 판정 = 「새 절에 실제로 그려질 검증 매출이 있는가」 · 숨기는 대상 = 기존 탭의 통화 단위 `sales`·`revenue` 둘 다(vitest).
- **#27 겹침** — 로컬 소급은 워크플로가 돌지 않는 시간에(정기 = 평일 KST 08:00 시작 · `cron: '0 23 * * 0-4'` · Task 5 실행 전 `gh run list` 로 진행 중 실행이 없는지 확인).
- **#30 `--scan`** — API 도 표식도 건드리지 않는 별도 경로.
- **#31** — Task 7 에서 워크플로 머리 주석(실행 순서·종료 코드)도 갱신.

기각·보류:

- **#21 image_only 사유** — 이미 `image_only:<quote_not_in_source|value_not_in_quote…>` 로 사유가 붙는다. 더 가를 필요 없음.
- **#5 상·하위 구분** — 지시문에 「하위 구분은 상위만」을 두고, 화면은 `dropSubLabels` 를 그대로 거친다. 분기 합으로 연간 만들기는 매출 차트에만(이익은 합산 안 함).
- **#8·#20·#23·#29·#32·#33 확인 실패** — 넘긴 파일 밖이라 못 본 것. #20 은 시험으로 메웠다(괄호·△ 음수가 verified 까지 감).

### Task 2 실측 (2026-12-02 · `--scan` 회사×종류 최신 2건 · API 0 · 받기 경고 0 · 스캔본 0)

| 회사     | 고른 종류(S8)      | 근거                                                                                |
| -------- | ------------------ | ----------------------------------------------------------------------------------- |
| GM       | earnings_release   | 시범에서 바꿈 — 발표 PDF 의 부문 값은 그림뿐(「Automotive」만 4행) · 보도자료 35/36 |
| RIVN     | shareholder_letter | PDF 2/2 적중                                                                        |
| PII      | presentation       | PDF 2/2 적중                                                                        |
| VFS      | shareholder_letter | PDF 2/2 적중 · 발표는 비PDF 점수 0                                                  |
| STLA     | earnings_release   | PDF 후보 없음(보도자료·분기보고서 둘 다 비PDF)                                      |
| VOW3.DE  | earnings_release   | periodic·presentation 이 비PDF 안내 페이지(점수 0) · 82쪽 PDF 는 1/2 적중           |
| P911.DE  | periodic           | PDF 2/2 적중 · 발표는 6쪽짜리 0점이 섞임                                            |
| 국내 4사 | presentation       | PDF 2/2 적중 · 잠정실적 공시는 비PDF                                                |

- 🔴 비PDF 는 쪽을 못 고르니 「점수 > 0 이면 본문 전체를 보낸다」뿐이다 — 안내 페이지는 0점으로 걸러지지만(위 VFS·VW), 낱말만 있고 표가 없는 본문은 실측으로 못 가른다. STLA·VW 는 시범(Task 4)의 행 수로 판정한다. (최종 검토 정정: 처음엔 「늘 있음」이라 적었으나 위 표와 어긋났다 · 점수는 보내는 앞부분 120,000자로만 잰다.)
- 규모 추정 = 2년 안 해당 종류 약 99건 × 건당 약 0.12~0.2 USD ≈ 13 USD(승인 범위 약 90건 · 15~20 USD 안).

### Task 4 시범 (2026-12-02 · 실제 API 3건 · 합계 약 0.77 USD)

| 문서                    | 쪽  | 행 · verified | 비용     | 판정                                                                               |
| ----------------------- | --- | ------------- | -------- | ---------------------------------------------------------------------------------- |
| GM 발표 PDF(Q3)         | 6   | 9 · 4         | 0.17 USD | 부문 값이 그림뿐 — 「Automotive 전체」만 남음 → **보도자료로 바꿈** · 시범 행 삭제 |
| GM 보도자료(EDGAR · Q3) | —   | 36 · 35       | 0.33 USD | GMNA·GMI·GMF·Cruise 매출·조정 EBIT·GMF 조정 EBT                                    |
| 스텔란티스 보도자료(Q3) | —   | 40 · 40       | 0.27 USD | 5개 지역 부문 순매출·조정 영업이익(2025 은 부문 개편 뒤 「As adjusted」)           |

- **Codex 원문 대조**(`--stage` · 76행): 틀림 0 · 확인 실패 0 · 기간(전년↔당년) 바뀜 0. 「빠진 것」(지분법·순이익·외부/부문 간 매출·개편 전 수치)은 범위 밖이라 반영 안 함.
- 검사기 탈락 5건은 전부 보수적 — 원문 괄호를 양수로 읽은 것 4(GM 발표) · EDGAR 빈 칸 표시 `-` 가 숫자 앞에 붙어 부호 어긋남으로 본 오탐 1(GMF 25Q3 영업이익 795 — Codex 로 값은 맞음 확인). 이름표가 `growth_rate` 로 찍히는 것은 부호 어긋남도 그 함수가 잡기 때문.
- 화면(헤드리스 · dev 3001): 두 회사 모두 새 절이 실적 아래 뜬다 · 범례로 첫 계열을 꺼도 합계 레이블 2개 유지(값 = 보이는 계열 합).
- 소급 다시 추정 = 미처리 97건(비PDF 28 × 약 0.3 + PDF 69 × 약 0.15) ≈ **19 USD**.

### 사용자 지시 원문 — 소급 도중 (2026-12-02)

- 「포르쉐 끝나고 다음부터는 api 그만쓰고 너가 직접 해.」
- 「에이전트를 하나씩만 쓸 필요는 없지 않나?」
- 「api로 포르쉐 하고 있으니까 나머지는 여기서 서브에이전트 띄워도 되는거 아냐?」
- 「혹시 모르니까 3개 까지만 띄워」

→ 처리: API 소급은 P911.DE 까지(감시 스크립트가 다음 회사 `--api` 실행을 호출 전에 끈다). 남은 7곳(RIVN·VFS·PII·국내 4사)은
`--dump`(고른 쪽 글자층 꺼내기 · API 0) → 세션 서브에이전트(동시 3개까지 · 지시문 = `llm_segments.SYSTEM`)가 `rows.json` →
`--from-json`(같은 검사기·적재). 정기 워크플로의 `--api` step 은 이 지시의 범위가 아니라 그대로 둔다(소급 도중의 지시).

### 소급 결과 (2026-12-02 · 게시일 2024-11-02 이후 · 11개사 대상 문서 99건 전부 표식)

- **API**: STLA·GM·VW·P911 · 합계 약 7.5 USD(시범 포함 · STLA 264 1건은 저장 실패 뒤 직접 읽기). **직접 읽기(API 0)**: RIVN·PII·현대차·모비스·VFS·기아·KG.
- **적재 1,839행 · 화면에 나가는 verified 1,786행**. 0행 회사 = VFS·기아·KG모빌리티(공시에 부문·지역 금액 표 없음 · 스캔본 포함).
- **미검증 사유**: image_only 35(그림 속 숫자·모비스 「조·억」 혼합 표기·손실 낱말) · partial_group 13 ·
  VW growth_rate 3(전년 값을 괄호로 적는 표기 `40,083 (40,530)` 오탐 — 값은 맞음 · 공용 `looks_like_growth` 를 건드려야
  해서 둠) · 현대차 dup_across_periods 2.
- **화면 점검**: dev 서버가 이 PC 의 디스크 99%·커밋 여유 3.3GB 로 Turbopack 하위 프로세스를 못 띄워(`0xc0000142`)
  헤드리스 촬영 불가 → 실제 DB 행을 `buildSegments` 에 넣어 표·줄·계열 구조를 확인(금액 출력 없음).
  - 이름 맞추기(`unifyNames`): 같은 원문 이름이 문서마다 다른 한국어로 갈린 곳(VW `CARIAD`·`TRATON`)이 한 계열로 합쳐짐.
  - 부문 재편 전후는 차트에서 섞이지 않는다 — 기간마다 문서 하나(`pickPerPeriod`).
- **일부 구분만 쌓인 막대 정리**(차트가 그 기간 매출 전체처럼 보인다):
  - 규칙화 — `cross_check` 의 `partial_group`: 같은 문서·기간 매출 묶음에서 하나라도 떨어지면 남은 것도 뺀다(P911 2024 · VW 2023 · 현대차 2묶음).
  - 행 삭제(오늘 적재분 · 문서 표식은 둠) — 모비스 2026 2Q·3Q 실적 대본(원문 5쪽 전체에 국내 지역 없음) 지역 매출 8행 ·
    PII 옛 체계 1890·1889(부문 매출 표 없이 조정 내역 표의 온로드만) 부문 매출 6행 · VW 2041 합계·겹침 줄
    (`automotive business` · `Sport Luxury brand group (including Porsche Financial Services)`) 3행.
- **운영 화면 확인(푸시 8a2c2528 배포 뒤 · 헤드리스)**: 스텔란티스·현대차·PII·모비스 — 차트·합계 레이블·이익 표 정상.
  PII 2026 분기 매출이 비어 있던 것(2026 문서에서 부록 쪽만 골라 부문 슬라이드를 놓침)은 부문 요약 슬라이드(7~10쪽) 막대 숫자로
  9행 보충 — 슬라이드엔 단위 표기가 없어 `extractor='manual'`(세션 대조 · 인용 대조는 거침 · 세 문서 값이 서로 일치).
  2026 막대엔 본사·기타가 없다(슬라이드에 없음 · 회사 분기 매출과 약 1% 차).
- **남은 차이(정상)**: STLA 2025~ 마세라티 미분리 · GM 크루즈 편입 · VW 문서별 MAN 에너지 솔루션 유무 — 회사가 실제로 바꾼 구분.

## 짝짓기 표

| 새 항목             | 재사용 부품                                                                 | 판정                     |
| ------------------- | --------------------------------------------------------------------------- | ------------------------ |
| 부문·지역 매출 막대 | `HyundaiQuarterlyRegionsChart` + `breakdown.ts chartOf`                     | 그대로 재사용(export 만) |
| 이익·이익률 표      | `CustomerBreakdownTable`                                                    | 선택 인자 추가           |
| 뜻 상자·출처        | `CustomerBreakdown` 의 `TermsBox`·`SourceLink`                              | export 해 재사용         |
| 탭                  | `components/ui/tabs`                                                        | 그대로                   |
| API 호출·검사       | `llm_breakdown`·`customer_breakdown`·`quote_check`                          | 호출 꼴·검사 함수 재사용 |
| 적재기 CLI 꼴       | `collect_customer_breakdown.py`(`--company`·`--api`·`--dry-run`·`--doc-id`) | 같은 꼴                  |

## 작업

- [x] Task 0: 합계 레이블(S5) — `HyundaiQuarterlyRegionsChartInner.tsx` 앵커 막대 · typecheck exit 0.
- [ ] Task 1: 마이그레이션(가장 큰 번호 다음) · 적용 · 타입 재생성 · 사외비 5-step · 캐시 태그 세 곳 · `verify_revalidate_tags.py` exit 0.
- [ ] Task 2: 쪽 고르기 + 실측(API 0) — 후보 문서 전부 `--scan`(받아서 점수만) → 회사×문서종류별 「점수 쪽 있음」 건수 표 → `SEGMENT_DOC_TYPES` 확정 · 비용 추정 갱신.
- [ ] Task 3: `llm_segments.py`(지시문·스키마) + `customer_segments.py`(모양·검사·payload) + CLI · Python 시험(가짜 회사 · 음수 이익 · 매출 음수 거부 · 증감률 거부 · 낱말 표본) · 모의 응답 시험.
- [ ] Task 4: 시범 API — 회사 2곳(PDF 발표 1 · EDGAR 보도자료 1) 각 1문서 → 행 수·verified 비율·실제 비용 → 원문 대조(Codex) → 소급 진행.
- [ ] Task 5: 소급(S3·S8) — `--since-days 760 --api` 회사별 순차 · 회사마다 행 수·verified 수·비용.
- [ ] Task 6: 화면 — `segments.ts` + vitest · 컴포넌트 · `source.ts` 조회(`cacheLife('days')`) · page.tsx 새 절 · S7 · `npm run check-all` · headless 촬영 Read.
- [ ] Task 7: 정기(S4) — 워크플로 step · Architecture §7·§10 · `docs/customers-collection.md` · Codex 최종 diff 검토 · HANDOFF · 메모리.

**완료 정의**: Task 0~7 커밋 · Python 시험·vitest·`npm run check-all`·`verify_revalidate_tags.py` 통과 · 소급 적재·화면 촬영 확인 · 푸시는 사용자 요청 시.
