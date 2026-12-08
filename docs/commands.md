# 명령·검사 스크립트 목록

> **왜 이 문서가 있나** (2026-09-10 `AGENTS.md` 에서 이관)
> `AGENTS.md` 는 매 세션 자동 로드된다. 명령 목록·실행 절차는 **외울 것이 아니라 찾을 것**이라
> 자동 로드에 둘 이유가 없다. 같은 이유로 agents 레포도 2026-08-25 에 `docs/commands.md` 로 갈랐다.
> `AGENTS.md` 에는 **어기면 조용히 깨지는 약속만** 남겼다 — 「무슨 명령이었지」는 여기부터.

## TS/JS 검사 (npm)

```powershell
npm run check-all       # lint + format:check + typecheck + test 일괄
# 개별
npm run lint            # eslint .
npm run format:check    # prettier --check .
npm run typecheck       # tsc --noEmit
npm test                # vitest run (lib/**/*.test.ts)
npm run lint:fix        # 자동 수정
npm run format          # 자동 포맷
```

🔴 `npm run check-all` 은 **TS/JS 전용**(Python 미포함). Python 변경은
`scripts/venv/Scripts/python.exe -m py_compile <files>` + 순수 로직은 venv 로 직접 단위 실행해 검증한다.

테스트는 `lib/` 하위 순수 함수 대상(Vitest, node 환경). `vitest.config.ts` 의 `@/*` alias 는 tsconfig 와 동일.

## Python 상시 검사 (토큰 0 · 문서·수집 계약 회귀 감시)

```powershell
scripts/venv/Scripts/python.exe scripts/verify_docs.py            # 표 구조·상대 링크·자동 로드 분량
scripts/venv/Scripts/python.exe scripts/verify_no_secrets.py     # .env.local 값이 추적 파일에 평문으로 샜는가
scripts/venv/Scripts/python.exe scripts/verify_fnguide.py        # fnguide 수집 계약 (주 1회 GHA도 실행)
scripts/venv/Scripts/python.exe scripts/verify_revalidate_tags.py # cacheTag ↔ ALL_TAGS ↔ COLUMN_TO_TAGS 정합성
scripts/venv/Scripts/python.exe scripts/verify_report_sort_wiring.py # PostList 화면이 정렬 searchParams 를 배선했는가
scripts/venv/Scripts/python.exe scripts/verify_financials_sanity.py # 재무 이상치(영업이익>매출·단위 오인·미확인 급변·source 누락)
scripts/venv/Scripts/python.exe scripts/verify_call_contracts.py # 수집기 호출 계약(시그니처 불일치·튜플 반환을 스칼라로 받음)
scripts/venv/Scripts/python.exe scripts/verify_news_relevance.py # 뉴스가 «그 회사 기사» 인가(보통명사 사명 오염)
scripts/venv/Scripts/python.exe scripts/verify_translationese.py # 보고서 번역투(cover→「덮다」 등). --run <원고> 로 게시 전 1편
scripts/venv/Scripts/python.exe scripts/verify_report_krw.py --run <원고.md> # 외화 금액 원화 환산 병기(게시 전). --post <id> · --all-posts(참고용 전수)
scripts/venv/Scripts/python.exe scripts/verify_research_company_link.py # 휴머노이드 회사 추가 후 리포트 연결 끊김. --fix 로 채운다
scripts/venv/Scripts/python.exe scripts/verify_summary_source.py # 회사 설명이 fnguide 기업개요 원문인가(LLM 덮어쓰기). --list 로 전체
PYTHONIOENCODING=utf-8 scripts/venv/Scripts/python.exe scripts/collect_fx_forecast.py --dry-run --dump <폴더>  # 원/달러 전망 수집 시험(GHA collect-fx-forecast 주 1회) · --ids 로 재처리 · exit 4 = 네이버 차단
scripts/venv/Scripts/python.exe scripts/verify_fx_forecast.py    # 환율 전망 카드(fx_forecasts) 숫자가 근거 문장과 맞는가 — exit 0 이 정상. --golden 은 정답표 대조
scripts/venv/Scripts/python.exe -m pytest scripts/lib -q         # 순수 함수 회귀
python -X utf8 scripts/verify-hookify-rules.py                   # .claude/ 훅 규칙 (venv 아닌 시스템 python)
```

Python 스크립트는 `scripts/venv` 활성화 후 실행한다. 환경변수는 `scripts/.env`.

### 필요할 때만 (상시 아님)

```powershell
scripts/venv/Scripts/python.exe scripts/_prune_katech_pdfs.py            # 대조만 — 아무것도 안 지운다
scripts/venv/Scripts/python.exe scripts/_prune_katech_pdfs.py --delete   # 대조 통과분만 삭제
```

`posts` 에 첨부된 한국자동차연구원 PDF 가 **발행처 사이트에 그대로 있는지** 파일명·바이트수로 대조하고,
일치하는 건만 Storage 에서 지운 뒤 `file_path`·`file_name` 을 비운다.
🔴 **하나라도 어긋나면 그 건은 건드리지 않는다**(원문이 바뀌었거나 내려갔다는 뜻이다).

2026-09-15 에 18건을 이걸로 지웠고(18/18 완전 일치), 지금은 대상이 0건이라 **KATECH PDF 가 다시
올라왔을 때만 쓸 일이 있다.** 새 규칙(→ [`report-from-pdf.md`](./report-from-pdf.md) §2-A)대로라면
애초에 안 올라오는 것이 정상이다.

⚠️ **이 파일은 `.gitignore:110` 의 `scripts/_*.py` 에 걸려 버전 관리 밖에 있다**(이 레포가 `_` 접두를
일회성·진단용으로 정해 둔 결과다). 새로 클론하면 없다 — 필요하면 **다시 만든다.** 되살리는 데 필요한
것은 전부 `report-from-pdf.md` §2-A 에 적어 뒀다(상세 링크 형식 · `/download/` 위치 · 파일명·바이트수
대조로 「같은 파일이 인터넷에 있다」를 확증하는 방법).

## E2E (dev 기동 후 · exit 0 정상 · `--self-test`)

- `e2e_smoke.py` = 역할 5종 × 라우트 13개 **65칸**(열려야 48 · 막혀야 17)
- `e2e_interact.py` = 화면 9개를 **눌러서** 64건

🔴 admin 만으론 「막히는가」를, smoke 만으론 「눌러서 되는가」를 못 잰다.
🔴 화면마다 조작이 달라 **사양 복사 금지** → [`gotchas-playwright-ui.md`](./gotchas-playwright-ui.md).

UI 변경은 `npm run dev` 띄워 브라우저에서 골든 패스 + 엣지 케이스를 확인한다(콘솔·네트워크 에러 모니터링).

## 고객사 수집 종료 코드 (GHA `collect-customer-docs.yml` · `summarize-customer-news.yml`)

| 스크립트                        | 0                                           | 1                                                                | 2                            |
| ------------------------------- | ------------------------------------------- | ---------------------------------------------------------------- | ---------------------------- |
| `collect_customer_docs.py`      | 정상 · 차단(blocked) 포함                   | 출처 error 1건 이상                                              | 인자 오류                    |
| `collect_customer_numbers.py`   | 정상 · LLM 재시도 대기 포함                 | 파싱 실패 · LLM 3회 상한 failed · 내용 받기 실패(일시 오류 포함) | 자가 시험 실패 · 인자 오류   |
| `summarize_customer_docs.py`    | 정상 · 검사 실패 · 받기 경고                | API·DB 오류 · 그 밖 받기 실패 · 키 없음                          | 자가 시험 · 인자 · 회사 없음 |
| `summarize_customer_news.py`    | 정상 · 검사 실패 · empty                    | API·DB 오류 · 키 없음                                            | 자가 시험 · 인자 · 회사 없음 |
| `collect_customer_breakdown.py` | 정상 · 코드 꼴 바뀜 0행·상위 합계 의심 경고 | 받기·API 읽기·DB 오류 · 키 없음                                  | 인자·파일 형식 · 회사 없음   |
| `collect_customer_segments.py`  | 정상 · 받기·스캔본 경고                     | 받기·API·DB 오류 · 키 없음                                       | 인자 · 회사 없음             |

- 차단(두 스크립트 모두)·`ANTHROPIC_API_KEY` 누락·서식 미인식(숫자 수집)은 exit 0 이지만 GHA 에선 `::warning::` 으로 실행 요약에 노랗게 뜬다.
- 숫자 수집: **50MB 상한 초과(`too_large`)는 exit 0** — 문서를 `not_target`(「크기 초과 — 링크만」)으로 닫고 상태 사유에 「크기 초과 n건」. **`--close DOC_ID --note` 의 인자 오류(`--note` 없음 · `--reparse`·`--add-file` 동반 · `--close` 없이 `--note`)와 문서 없음 · parsed 문서(숫자가 실려 있다 — `--reparse` 로)는 exit 2.** LLM 3회 상한이 «LLM 행 대조 실패»로 끝나면 그 LLM 행을 미검증으로 싣고 옛 LLM 행을 지운다(다시 처리한 문서의 옛 verified 행이 화면에 남지 않게). 값 행이 전부 LLM 행이고 그 전부가 «지표 불일치»인 문서는 재시도 없이 failed(exit 1 · 「LLM 3회 상한」과 같은 끝) — 검증된 코드 값 행이 하나라도 있으면 parsed(exit 0)이고 불일치 LLM 행만 `verified=False` 로 남는다.
- 목록 수집: 실적 일정 받기의 401·403 은 차단(exit 0 · `::warning::`) · GM IR 에서 러너에 Chrome 이 없으면 error(사유 「Chrome 없음」 · exit 1).
- 숫자 수집 exit 1 은 «이번 실행에서 새로 생긴» 실패만이다. 이미 닫힌 failed 문서는 상태 표 `parse_failed`(사유 「닫힌 실패 문서 N건」)로만 남는다.
- 정기 실행은 `--since` 를 주지 않는다(짧으면 EDGAR 0건이 error). 정본 = 두 스크립트 docstring.
- 문서 요약: 원문 받기의 HTTP 401·403(차단)·404(없음)·크기 초과는 **경고**(exit 0 · GHA 에선 `::warning::`) — 그 문서는 행이 안 생겨 다음 실행이 다시 집는다. 5xx·연결·형식 오류 같은 그 밖 받기 실패와 API·DB 오류(요약·저장 실패)는 exit 1. 검사 실패(`check_failed`)는 행에 남고 exit 0. 정본 = 두 요약기 docstring.
- 부문 실적(`collect_customer_segments.py`): 받기 401·403·429 면 **그 회사의 남은 문서를 받지 않고 멈춘다**(차단 방지 · exit 0 · `::warning::`) · 404·크기 초과·글자층 없는 PDF(스캔본 — vision 으로 안 읽고 0행 표식)·API 응답 중단(0행 표식)도 경고. 검사 규칙을 바꿨으면 `--reverify`(적재된 행을 다시 판정 · API 0)로 소급분에 적용한다.

## 워크플로·배포 확인

```powershell
gh workflow run <name>.yml --ref master
gh run watch <id> --exit-status
gh run view <id> --log
```

- 🔴 **실패가 인프라 탓인지 먼저 가른다**(동시다발 실패는 거의 항상 GitHub 장애).
  🔴 **수집 로그는 tail 로 읽지 말 것**(pykrx stdout 이 뒤섞여 무해한 메시지가 끝에 몰린다)
  → [`gotchas-ci-deploy.md`](./gotchas-ci-deploy.md) §1.
- 프로덕션 = `stock-monitor-orcin.vercel.app`. **scripts·워크플로 변경은 재배포 불필요**(GHA 가 master 체크아웃)지만
  **`app/`·`components/` UI 변경은 Vercel 재배포**(push → 빌드 READY) 후 E2E 검증.
  🔴 `list_deployments` 시간필터는 오도하고 빈 커밋 재트리거는 무의미 → 확인법은
  [`gotchas-ci-deploy.md`](./gotchas-ci-deploy.md) §2.
- **Supabase 접근은 플러그인 MCP**(`mcp__plugin_supabase_supabase__*`) — `.mcp.json` 등록은 제거(2026-08-24 ·
  🔴 「매번 죽는다」의 원인은 토큰이 아니라 **cwd** 였다). 플러그인도 죽으면 `scripts/.env` 의
  **`SUPABASE_Pesonal_Access_Token`**(오타가 실제 키 이름) + Management API 우회 →
  [`gotchas-ci-deploy.md`](./gotchas-ci-deploy.md) §3.
- 🔴 **`lib/database.types.ts` 재생성 전에** — 이 파일은 순수 생성물이 아니다. 끝에 손으로 붙인
  `TableRow`·`ViewRow` 가 있어 통째로 덮으면 3개 파일이 `TS2305` 로 죽고, 생성물은 Prettier 미적용이라
  `format:check` 도 깨진다 → [`gotchas-ci-deploy.md`](./gotchas-ci-deploy.md) §7.
