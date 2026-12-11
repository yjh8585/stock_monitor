# 스텔란티스 IR 자료실 수집 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 고객사 페이지 스텔란티스에 IR 자료실(분기 실적 발표자료·팩트시트·콜 녹취록 · Investor Day 2026 세션 자료)을 문서로 들이고, 폭스바겐처럼 요약·쪽 캡처를 붙이며, 「지역·차종·점유율」 표의 출처를 EDGAR 보도자료에서 «출하=팩트시트 · 점유율=발표자료»로 바꾼다.

**Architecture:** stellantis.com 은 requests·curl 이 Akamai 403 이라 목록·PDF 모두 Playwright 로 연다(목록 = `page.goto` · PDF = `page.goto` + `expect_download`). 목록은 `lib/ir_lists.py` 의 회사 어댑터(`IR_LISTS['STLA']`), 원문 받기는 회사 파서 모듈 훅(`customer_parsers/stellantis.py fetch` — GM 과 같은 자리), 요약·캡처는 기존 `summarize_customer_docs.py` 를 그대로 탄다. 분해 표는 `customer_parsers/breakdown.py` 의 스텔란티스 코드 파서를 팩트시트·발표자료용으로 바꾼다.

**Tech Stack:** Python 3 (`scripts/venv`) · Playwright(chromium, 시스템 캐시) · pymupdf · postgrest-py(`lib/db.py`) · GHA `collect-customer-docs.yml`

**Spec:** 지시 원문·결정 = `docs/plans/2026-12-11-customers-stellantis-ir_최초지시.md` · 상위 계획 = `docs/plans/2026-11-09-customers-page.md` 3단계 D8 · 사이트 조사 = `참고/고객사/research/foreign_filers.md`(2026-11-09) · 수집 규칙 정본 = `docs/customers-collection.md`

## 확정된 결정 (2026-12-11 사용자 선택)

| ID  | 결정                                                                                        |
| --- | ------------------------------------------------------------------------------------------- |
| S1  | 요약·쪽 캡처 = 발표자료·팩트시트·Investor Day 발표 · 콜 녹취록은 목록에만                   |
| S2  | 소급 = 분기 실적 자료실 전부(2024 Q1~) · 행사 페이지 2020~2023 은 뺀다                      |
| S3  | 소급 요약 = 세션이 직접(`--from-json` · API 0) · 새 분기는 정기 GHA 가 API 로               |
| S4  | Investor Day 2026 = 세션별 발표 9개(전체본 Full-Presentation·Full 녹취록은 중복이라 뺀다)   |
| S5  | 분해 표 출처 = 출하(연결·합산) ← 팩트시트 · 점유율 ← 발표자료 「Key Commercial Metrics」 표 |
| S6  | EDGAR 보도자료의 스텔란티스 분해 수집은 멈춘다(표식만 찍고 행 0)                            |
| S7  | 기존 EDGAR 분해 행(약 98행) = 새 행이 같은 기간을 덮는지 기계 대조한 뒤 지운다              |

## Global Constraints

- 외부 사이트 수집: 정기 실행 요청 수 = 목록 3쪽(자료실·투자자 첫 쪽·Investor Day 쪽) + 새 PDF 만. **403·429 가 나오면 멈춘다(우회 금지)** — 전역 규칙.
- 소급 받기 총량 ≈ 목록 3 + PDF 32(요약 대상만 받는다) = 35회 안팎(수백 회 아님 · 로그인 없음).
- 「AI 비중을 줄이게 코드로 수집할 수 있는 건 최대한」 — 표는 코드 파서, LLM 은 코드 몫이 아닐 때만(`docs/customers-collection.md`).
- 기존 파일 스타일: 들여쓰기 2칸(파이썬도), 주석·로그 한국어.
- 레포는 PUBLIC — 손익 고객명을 코드·커밋·로그에 「고객」으로 엮지 않는다(`project-customers-page` 메모리).
- 커밋 메시지 끝 서명 = 세션 지시대로.
- 따르는 앞 결정(`2026-11-10-customers-ir-expansion.md` 「확정된 결정」·Global Constraints — 2026-12-11 대조): **D4 새 `doc_type` 만들지 않는다**(위 표의 종류는 전부 기존 값) · **D2 50MB 상한**(넘으면 `TooLarge` 경고 — 요약기의 큰 PDF 우회는 requests 라 이 사이트에선 403 경고로 끝난다) · 대상 아닌 문서는 `pending`(2단계-m) · 403 = `blocked` 경고(2단계-z) · **새 `scripts/lib/*.py` 모듈 금지**(Playwright 도우미는 `ir_lists.py` 안) · **픽스처 추가 커밋만 `SKIP_AGENTS_CHECK=1` 한 번**(사유를 보고) · 파서에서 `collect_customer_numbers` 를 위에서 import 하지 않는다(`fetch_content` 는 함수 안 늦은 import) · 기존 `stellantis_*` 표·수집기는 고치지 않는다 · 🔴 **푸시는 사용자 요청 시에만**.

## Review Focus

1. **GHA 러너에서 PDF 받기** — HTML 은 러너에서 열린다(출하 수집기 10-28 성공)지만 `expect_download` 는 미확인. 기대: 막히면 문서 하나가 「받기 경고(403)」로 남고 다른 문서·회사는 계속 돈다. → Task 2 시험 `test_fetch_ir_403_is_http_error`.
2. **옛 서식 팩트시트**(2024 판 `STLA-Historic-Financial-Fact-Sheet-H12024.pdf` 등) — 권역 이름이 `China and India & Asia Pacific`, 칸 머리가 다를 수 있다. 기대: 처음 보는 권역은 행을 만들지 않고 이름만 알린다(기존 규칙) · 합계 검산이 안 맞는 줄은 버린다. → Task 3 시험 `test_factsheet_unknown_region_reported`·`test_factsheet_bad_sum_dropped`.
3. **마세라티 0.0 칸** — 2025 년부터 마세라티가 부문에서 빠져 팩트시트에 `0.0` 이 나온다. 기대: 0 은 행으로 만들지 않는다(화면 「구분 수가 많은 문서」 판정이 0 행으로 부풀지 않게). → Task 3 시험 `test_factsheet_zero_maserati_skipped`.
4. **날짜 없는 자료실 행** — 분기 자료(예: `Q3 2026 Results Presentation`)엔 날짜가 없다. 기대: 파일명에 `YYYYMMDD` 가 있으면 그 날, 없으면 분기 → EDGAR 실적 접수일(`_wait='edgar'`), 그것도 없으면 보류(다음 실행). → Task 1 시험 `test_stla_quarter_rows_wait_edgar`.
5. **숫자 수집기가 새 팩트시트를 읽어 실적을 덮는 일** — `stellantis.wants` 가 IR `fact_sheet` 전부를 받으면 분기 팩트시트 10편이 `customer_reported_results` 를 «나중 공시 우선»으로 덮는다. 기대: 지금처럼 2025 소급 팩트시트(`FACTSHEET_URL`) 한 편만. → Task 2 시험 `test_wants_only_expanded_factsheet`.

---

### Task 1: 목록 어댑터 `IR_LISTS['STLA']`

**Files:**

- Modify: `scripts/lib/ir_lists.py` (스텔란티스 절 신설 · `IR_LISTS` 에 등록 · 1698줄 근처)
- Create: `scripts/lib/fixtures/ir_lists/stla_materials.html` · `stla_investors.html` · `stla_investor_day_2026.html` (실물 응답을 잘라 둔 것 — 기존 픽스처 관례, `test_ir_lists.py:3`)
- Test: `scripts/lib/test_ir_lists.py`

**Interfaces:**

- Produces: `STLA_MATERIALS = 'https://www.stellantis.com/en/investors/reporting/quarterly-results-materials'` · `STLA_INVESTORS = 'https://www.stellantis.com/en/investors'`
- Produces: `playwright_pages(urls: list[str]) -> list[str]` — 브라우저 하나로 여러 쪽 HTML(응답 403·429 면 `requests.HTTPError` 를 올린다 — 수집기 기존 분류가 알아듣는 예외). UA = 기존 `BROWSER_UA`.
- Produces: `parse_stla_materials(html: str) -> list[dict]` · `stla_investor_day_links(investors_html: str) -> list[str]` · `parse_stla_investor_day(html: str, url: str) -> list[dict]` · `fetch_stla(session, since) -> list[dict]`
- 행 = 기존 `_row(doc_type, title, url, published_at, form, quarter=..., wait='edgar')`

분류(제목 = 링크 글):

| 제목 꼴                                                                                                   | doc_type       | form                                           |
| --------------------------------------------------------------------------------------------------------- | -------------- | ---------------------------------------------- |
| `… Results Presentation` · `… Shipments and Revenues Presentation` · `Preliminary Results … Presentation` | `presentation` | `results-presentation`                         |
| `Financial Fact Sheet …`                                                                                  | `fact_sheet`   | `fact-sheet`                                   |
| `… Transcript`(콜·프리클로즈)                                                                             | `ir_event`     | `call-transcript`                              |
| Investor Day 쪽 `…/presentation/…pdf`(파일명 `Full-Presentation` 제외 · 세션 9개)                         | `investor_day` | `investor-day-2026` 처럼 `investor-day-<연도>` |
| Investor Day 쪽 `…/transcript/…pdf`(파일명 `Transcript-Full` 제외 · 12개)                                 | `ir_event`     | `investor-day-transcript`                      |

- Investor Day 링크 글은 `Download Presentation`·`Presentation` 뿐이라 제목은 파일명에서 만든다: `Investor Day 2026 — Strategic Plan`(하이픈 → 공백). 같은 URL 이 쪽에 두 번 나오므로 URL 로 하나만.
- 날짜: 파일명 `-(20\d{6})\.pdf` → 그 날 · 아니면 제목의 기간(`Q1/Q3 YYYY` → 그 분기 · `H1` → Q2 · `FY`·`H2` → Q4)을 `quarter='YYYY-Qn'`, `wait='edgar'` · Investor Day 는 그 쪽 본문의 행사 날짜(픽스처에서 정한다 · 2026-05-21 이어야 한다).

- [ ] **Step 1: 픽스처 저장** — 위 3쪽을 Playwright 로 한 번 받아 `<main>` 근처만 잘라 저장(링크·앵커·날짜가 남게).
- [ ] **Step 2: 실패 시험 작성** — MUST_HIT:

```python
def test_stla_materials_must_hit(self):
  rows = L.parse_stla_materials(_text('stla_materials.html'))
  by_url = {r['url'].rsplit('/', 1)[-1]: r for r in rows}
  self.assertEqual(by_url['Stellantis-Q3-2026-Financial-Results-Presentation.pdf']['doc_type'], 'presentation')
  self.assertEqual(by_url['Stellantis-Financial-Fact-Sheet-Q3-2026.pdf']['doc_type'], 'fact_sheet')
  self.assertEqual(by_url['Stellantis-Q3-2026-Financial-Results-Call-Transcript.pdf']['doc_type'], 'ir_event')
  self.assertEqual(by_url['Stellantis-Preliminary-Financial-Results-H22025-Presentation-20260206.pdf']['published_at'], '2026-02-06')
  self.assertEqual(len(rows), 37)

def test_stla_quarter_rows_wait_edgar(self):
  rows = L.parse_stla_materials(_text('stla_materials.html'))
  r = next(r for r in rows if r['url'].endswith('Stellantis-H12025-Results-Presentation.pdf'))
  self.assertEqual((r['_quarter'], r['_wait'], r['published_at']), ('2025-Q2', 'edgar', None))

def test_stla_investor_day(self):
  links = L.stla_investor_day_links(_text('stla_investors.html'))
  self.assertIn('https://www.stellantis.com/en/investors/events/stellantis-investor-day-2026', links)
  rows = L.parse_stla_investor_day(_text('stla_investor_day_2026.html'), links[0])
  pres = [r for r in rows if r['doc_type'] == 'investor_day']
  self.assertEqual(len(pres), 9)
  self.assertEqual(len(rows), 21)   # 발표 9 + 녹취록 12
  self.assertFalse(any('Full' in r['url'].rsplit('/', 1)[-1] for r in rows))
  self.assertTrue(all(r['published_at'] == '2026-05-21' for r in rows))
  self.assertIn('Investor Day 2026 — Strategic Plan', {r['title'] for r in pres})
```

- [ ] **Step 3: 실패 확인** — `cd scripts; PYTHONIOENCODING=utf-8 venv/Scripts/python.exe -m pytest lib/test_ir_lists.py -k stla -q` → FAIL(`AttributeError`).
- [ ] **Step 4: 구현** — 위 Interfaces 대로. `fetch_stla` 는 `playwright_pages([STLA_MATERIALS, STLA_INVESTORS])` → Investor Day 링크 → 그 쪽들을 한 번 더 `playwright_pages` 로 → 행 합치기(URL 중복 제거). `IR_LISTS['STLA'] = fetch_stla`.
- [ ] **Step 5: 통과 확인** — 같은 명령 → PASS · 기존 `test_ir_lists.py` 전체도 PASS.
- [ ] **Step 6: 실물 dry-run** — `PYTHONIOENCODING=utf-8 scripts/venv/Scripts/python.exe scripts/collect_customer_docs.py --company STLA --since 2024-01-01 --dry-run`(있으면 · 없으면 목록 함수만 직접 불러 건수) → 새 IR 행 57(자료실 37 + Investor Day 발표 9·녹취록 12 − 기존 1)과 「날짜 보류」 건수를 기록.
- [ ] **Step 7: 커밋** — `feat(고객사): 스텔란티스 IR 자료실 목록 어댑터(Playwright)`

### Task 2: 원문 받기(Playwright 다운로드) · 숫자 수집기 범위 고정

**Files:**

- Modify: `scripts/lib/ir_lists.py` (`playwright_download` 추가)
- Modify: `scripts/customer_parsers/stellantis.py:91-94`(`wants`) · 새 `fetch`
- Test: `scripts/lib/test_customer_parsers.py`(스텔란티스 절)

**Interfaces:**

- Produces: `ir_lists.playwright_download(url: str) -> bytes` — 자료실 쪽을 먼저 연 뒤(쿠키) `page.goto(pdf)` + `expect_download`. 응답이 403·429 면 `requests.HTTPError`(본문 받지 않음) · `MAX_IR_BYTES` 초과면 `TooLarge`.
- Produces: `stellantis.fetch(session, doc: Doc) -> Content` — `doc.source != 'ir'` 이면 `fetch_content(session, doc)[0]`(gm.fetch 와 같은 꼴) · IR 이면 `playwright_download` → PDF 면 `Content(pdf_text(b), [], b)`.
- `wants`: IR 은 `doc.doc_type == 'fact_sheet' and doc.url == FACTSHEET_URL` 만(지금 동작 그대로 고정).

- [ ] **Step 1: 실패 시험** — `test_wants_only_expanded_factsheet`(새 분기 팩트시트 URL → False · `FACTSHEET_URL` → True) · `test_fetch_edgar_uses_common`(monkeypatch 로 `fetch_content` 호출 확인) · `test_fetch_ir_uses_playwright`(monkeypatch `playwright_download` → `b'%PDF-…'` 를 돌려주고 `Content.raw` 가 그 바이트) · `test_fetch_ir_403_is_http_error`(monkeypatch 가 `HTTPError(403)` → `summarize_customer_docs.fetch_failure_is_warning(e)` 가 True).
- [ ] **Step 2: 실패 확인** — `pytest lib/test_customer_parsers.py -k stellantis -q` → FAIL.
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인** + `PYTHONIOENCODING=utf-8 scripts/venv/Scripts/python.exe scripts/verify_call_contracts.py` exit 0.
- [ ] **Step 5: 실물 1건** — Q3 2026 발표자료 문서 하나로 `summarize_customer_docs.py --doc-id <id> --dry-run` 이 「API 키 없음」 앞까지(받기·쪽 표식 글) 가는지 — 또는 받기 함수만 직접 불러 15,601,557 바이트.
- [ ] **Step 6: 커밋** — `feat(고객사): 스텔란티스 IR PDF 받기(Playwright) · 숫자 수집기 팩트시트 범위 고정`

### Task 3: 분해 파서 교체 — 출하=팩트시트 · 점유율=발표자료 · EDGAR 는 표식만

**Files:**

- Modify: `scripts/customer_parsers/breakdown.py`(머리 설명 · 스텔란티스 절 · `parse_stellantis`)
- Modify: `scripts/collect_customer_breakdown.py:239-265`(새 표식 갈래)
- Test: `scripts/lib/test_breakdown_parsers.py`(스텔란티스 절 — EDGAR 표본 시험은 새 동작으로 바꾼다)

**Interfaces:**

- Produces: `breakdown.STAMP_ONLY` — 「코드 몫이지만 이 문서에선 읽을 것이 없다」 표식(행 0 · 경고 없이 `breakdown_at` 만 찍는다). 수집기: `if parsed is breakdown.STAMP_ONLY: _store(ws, doc, ticker, content, summ, [], totals, now, ' · 대상 아님')`.
- Produces: `parse_stla_factsheet(text: str) -> tuple[list[Row], list[str]]` — `Combined Shipments - incl. JVs` · `Consolidated Shipments - excl. JVs` 두 블록의 권역 줄(Title case → `.upper()` 로 `STLA_REGIONS` 조회). 머리 칸 `FY '22 | H1 '23 | … | Q3 '26` → `period_grain`/`period`(`FY '24` = year `2024` · `H1 '25` = half `2025-H1` · `Q3 '26` = quarter `2026-Q3`). `as reported`/`as adjusted` 두 칸이 있는 해(FY '24)는 **as adjusted** 만. 단위 `units`, 값 = 천 대 × 1000. metric = `combined_shipments` / `shipments`(기존 이름 그대로 — 화면 키가 이 이름이다).
- Produces: `parse_stla_commercial(text: str) -> tuple[list[Row], list[str]]` — `KEY COMMERCIAL METRICS` 쪽의 `STLA Market Share` 칸(리프모터 제외 값)만 → `Row('share', 'market_share', <원문 권역>, STLA_SHARE_KO[...], 'quarter' 또는 'ytd', …, unit='share_pct')`. `SEPT YTD 2026` 머리면 `ytd` `2026-9M`.
- `parse_stellantis(doc, content)`: `fact_sheet` → `parse_stla_factsheet` · `presentation` → `parse_stla_commercial`(표 없으면 `STAMP_ONLY` — 2025 판은 점유율이 문장뿐) · 그 밖(EDGAR 전부 · `investor_day`) → `STAMP_ONLY`.
- 검산(팩트시트): 권역 합 ≈ 그룹 합계 줄(반올림 ±권역 수) — 안 맞는 기간 칸은 버리고 이름만 알린다. 0.0 은 행 없음.
- 🔴 EDGAR 표·문장 파싱 코드(`_stla_heads`·`_stla_period`·`_STLA_SHARE`·`_SHIP`·`_EUR_HEAD` 등)는 이 변경으로 고아가 된다 → **레포 전체 grep 으로 소비처 0 확인 뒤** 지운다(2026-12-11 확인 시 `breakdown.py` 밖 소비처 없음 · 시험 제외).

- [ ] **Step 1: 시험 표본 저장** — 받은 실물에서 글자층을 뽑아 시험 안 문자열로(기존 `STLA_Q3` 꼴): 팩트시트 Q3 2026 2쪽 앞부분 · 발표자료 Q3 2026 23쪽 · (옛 서식 1편) 2024 H1 팩트시트 2쪽.
- [ ] **Step 2: 실패 시험** — MUST_HIT:

```python
def test_factsheet_shipments(self):
  rows, unknown = bd.parse_stla_factsheet(STLA_FS_Q3_2026)
  got = {(r.metric, r.label_raw, r.period): r.value for r in rows}
  self.assertEqual(got[('shipments', 'North America', '2026-Q3')], 357_000)
  self.assertEqual(got[('combined_shipments', 'Enlarged Europe', '2025-Q2')], 723_000)
  self.assertEqual(got[('shipments', 'North America', '2024')], 1_436_000)   # FY '24 as adjusted
  self.assertEqual(unknown, [])

def test_factsheet_zero_maserati_skipped(self): ...      # 2025 이후 MASERATI 행 없음
def test_factsheet_unknown_region_reported(self): ...    # 'LATAM NEW' → unknown 에 이름 · 행 없음
def test_factsheet_bad_sum_dropped(self): ...            # 한 권역 값을 바꾸면 그 기간 칸만 빠짐

def test_commercial_share(self):
  rows, _ = bd.parse_stla_commercial(STLA_PRES_Q3_2026_P23)
  got = {(r.label_raw, r.period): r.value for r in rows}
  self.assertEqual(got[('North America', '2026-Q3')], 7.5)
  self.assertEqual(got[('Enlarged Europe', '2026-Q3')], 14.0)
  self.assertEqual(got[('Middle East & Africa', '2026-Q3')], 10.1)

def test_edgar_stamp_only(self):
  self.assertIs(bd.parse('STLA', _doc(), _edgar(STLA_Q3)), bd.STAMP_ONLY)
```

- [ ] **Step 3: 실패 확인** — `pytest lib/test_breakdown_parsers.py -q` → 새 시험 FAIL.
- [ ] **Step 4: 구현** + 고아 정리(grep 근거를 커밋 메시지에).
- [ ] **Step 5: 통과 확인** — `pytest lib/test_breakdown_parsers.py lib/test_customer_breakdown.py -q` PASS · 각 행이 `verify` 를 통과(기존 `_all_verified` 꼴로 시험 하나).
- [ ] **Step 6: 커밋** — `feat(고객사): 스텔란티스 분해 출처 교체 — 출하=팩트시트·점유율=발표자료`

### Task 4: GHA — 스텔란티스 행에 브라우저 설치

**Files:**

- Modify: `.github/workflows/collect-customer-docs.yml`(「문서 목록」 step 앞)

- [ ] **Step 1:** step 추가 — `if: ${{ !cancelled() && steps.deps.outcome == 'success' && matrix.ticker == 'STLA' }}` · `run: python -m playwright install --with-deps chromium`(작업 폴더는 기존 step 과 같게).
- [ ] **Step 2:** `npm run check-all`(yml 포맷 포함) exit 0.
- [ ] **Step 3: 커밋** — `ci(고객사): 스텔란티스 행에 Playwright 브라우저 설치`

### Task 5: 소급(로컬) — 문서 적재 · 세션 요약 · 분해

**Files:** 코드 변경 없음(필요하면 `summarize_customer_docs.py` 에 `--dump DIR` 한 갈래: 문서마다 쪽 표식 글을 `<doc_id>.txt` 로 · API 0 — 세션 요약 재료. 있으면 그대로 쓴다)

- [ ] **Step 1:** `collect_customer_docs.py --company STLA --since 2024-01-01` → 새 문서 수 기록(예상 57 · 보류 0 이어야 한다 — 보류가 남으면 그 행의 분기를 기록하고 멈춰 보고).
- [ ] **Step 2:** 요약 대상 32편(발표 12 · 팩트시트 11(기존 1편 포함) · Investor Day 9)을 서브에이전트 5명씩(최신 모델 · `model` 비움)이 `customer_summary_prompt.DOC_SYSTEM` 규칙으로 JSON 을 쓰고 → `summarize_customer_docs.py --from-json FILE --doc-id ID` 로 저장(검사기 통과분만). 실패는 사유와 함께 목록.
- [ ] **Step 3:** `--retry-pages --company STLA` 로 캡처 실패 쪽 보충 → `customer_doc_summaries` 에서 STLA `pages` 가 비지 않은 행 수 기록.
- [ ] **Step 4:** `collect_customer_breakdown.py --company STLA --since-days 1100`(API 없이) → 팩트시트·발표자료 행 수 · EDGAR·Investor Day 문서 「대상 아님」 표식 수 기록.

### Task 6: 대조 뒤 옛 EDGAR 분해 행 삭제(S7)

- [ ] **Step 1: 대조(스크립트 · scratchpad)** — EDGAR 문서에서 나온 STLA 행의 (metric, 권역 한국어 라벨, period) 마다 새 행(팩트시트·발표자료 문서)이 있는지 · 값 차이(천 대 반올림 ±1,000 · 점유율 ±0.05). 결과 = 「덮음 n / 못 덮음 m / 값 다름 k」.
- [ ] **Step 2: 판정** — `m == 0 and k == 0` 이면 Step 3. 아니면 **멈추고** 못 덮은·다른 항목 목록을 사용자에게 보고(지우지 않는다).
- [ ] **Step 3: 삭제** — `customer_breakdown_ir` 에서 `document_id` 가 STLA EDGAR 문서인 행만(`delete … where document_id in (<목록>)`, 건수 = Step 1 의 EDGAR 행 수와 같아야 한다) · `WriteSession`/revalidate 로 캐시 무효화.

### Task 7: 문서·검증·배포·운영 확인

**Files:**

- Modify: `docs/customers-collection.md`(56줄 스텔란티스 줄 · 145줄 D8 항목 · 분해 출처) · `docs/plans/2026-11-09-customers-page.md:229`(D8 줄에 이 계획서 경로 한 줄)

- [ ] **Step 1:** 문서 갱신.
- [ ] **Step 2:** `npm run check-all` · `cd scripts; pytest lib -q` · `verify_call_contracts.py` · `verify_revalidate_tags.py` — 전부 exit 0.
- [ ] **Step 3:** 커밋 → 푸시(사용자 확인 뒤) → `gh workflow run collect-customer-docs.yml`(STLA 행)로 러너의 목록·PDF 받기 확인 — 403 이면 Review Focus 1 의 갈래(상태 표 경고)가 맞게 뜨는지 보고 멈춰 보고.
- [ ] **Step 4:** 운영 `/customers` 스텔란티스 — 자료실 목록 · 요약 줄 · 쪽 캡처 · 지역 표(출하 2022~ · 점유율 5권역)를 헤드리스로 찍어 확인(창 높이 8000 + 절 `scrollIntoView` + 영역 clip — 메모리 `project-customer-segments`).
