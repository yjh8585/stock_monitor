# 보고서 작성 가이드 (report.md)

`/reports` 게시판에 글을 **작성·게시**할 때 지켜야 할 규칙. 본문은 마크다운이며 한국어 렌더링에 함정이 많아, 신규 글 작성·기존 글 수정 전 이 문서를 정독한다.

- **저장 구조(스키마)는 [`Architecture.md §7-G`](./Architecture.md) `posts` 테이블** 참고. 본 문서는 *작성 방법·렌더 규칙·게시 절차*만 다룬다.
- 렌더러: `components/reports/markdown-view.tsx` (react-markdown + remark-gfm + remark-cjk-friendly), 다이어그램은 `components/reports/mermaid-block.tsx`.
- 관련 라우트/서비스: `app/reports/*`, `app/api/posts/route.ts`, `lib/reports/*`(`services/*`, `repositories/post.repository.ts`).

---

## 1. 글의 종류·필드

`posts` 한 행 = 글 한 개. 핵심 필드(상세는 Architecture.md):

- `source_type`: `'report'`(보고서·웹·PDF) | `'youtube'`(영상 요약)
- `status`: `'processing'` | `'completed'` | `'failed'` — **직접 작성 시 `completed`**
- `title`, `source_name`(발행기관/저자), `source_url`(원문), `content`(**마크다운 본문**)
- `source_published_at`(원문 작성일, 모르면 null — **UTC 자정 `YYYY-MM-DDT00:00:00Z`** 로. `+09:00` 이면 하루 앞당겨 보인다 → [`docs/report-from-pdf.md`](./docs/report-from-pdf.md) §3-F), `category`, `thumbnail_url`
- PDF 첨부형: `file_path`/`file_name`(Storage `reports` 버킷). 상세 페이지가 다운로드 링크 자동 생성.
  🔴 **단 첨부는 최후 수단이다 — 발행처 인터넷 링크를 먼저 찾아 `source_url` 로 대체한다**(사용자 지시
  2026-09-15 · 절차는 [`docs/report-from-pdf.md`](./docs/report-from-pdf.md) §2-A).
- `is_confidential`(기본 false): 사외비 여부. true 면 anon 키로는 조회되지 않고 열람 역할이 제한된다 — **↓ §2-C**.
- 쓰기는 **service_role만**. RLS `posts_select_public` 은 anon·authenticated 에게 **`is_confidential = false` 행만** 허용(INSERT/UPDATE/DELETE 정책 없음).

**카테고리**(필터 드롭다운): `로봇 · 기술 · 부품사 · 전기차 · 자율주행 · 시장 · OEM`. 해당 없으면 짧은 새 키워드 1개.

**목록 정렬**: `source_published_at` desc(NULL은 항상 마지막) → `created_at` desc. 날짜 없는 글은 하단으로 가라앉으니 가능하면 원문 작성일을 채운다.

---

## 2. 게시 방법

### 2-A. 자동 (일반 경로) — `/reports/new` 폼

URL/PDF/유튜브를 입력하면 `POST /api/posts`가 메타만 즉시 INSERT(`processing`) 후 백그라운드에서 분석한다(`lib/reports/services/*`). **본문 생성에 Anthropic/Gemini API 사용**.

- `report-web`: 웹페이지 → Readability + turndown으로 본문 보존 → Claude 한국어 요약(`report-web.service.ts`)
- `report-file`: PDF → 추출 → Claude 요약(`report-pdf.service.ts`)
- `youtube`: **텍스트 먼저 + 이미지 베스트에포트 보강** 2단계. (1) 항상 Gemini로 본문을 만들어 글을 `completed`로 **먼저 확정**(`youtube.service.ts`) — 봇차단·GHA 실패와 무관하게 글은 안정적으로 완성. (2) 그 위에 이미지 보강: **기본 활성**(끄려면 Vercel env `YT_AUTO_REPORT=0`) 시 `post.service.ts`가 `collect-yt-report.yml`을 `workflow_dispatch` → `scripts/collect_yt_report.py --enrich`가 자막→LLM 본문+**주요 장면·차트 스크린샷**→**이미지를 실제로 만들었을 때만** 해당 post를 이미지 버전으로 덮어씀. Vercel 서버리스는 yt-dlp/ffmpeg를 못 돌려 캡처를 GHA로 넘긴다. ⚠️ **GHA 러너 IP는 유튜브 봇 차단이 잦아**(2026-07-19 실측: 자막조차 실패), **이미지는 GitHub Secret `YOUTUBE_COOKIES`(로그인 브라우저 cookies.txt) 없이는 대개 안 붙는다** — 그 경우 위 텍스트 글이 그대로 유지된다(`--enrich`라 failed로 downgrade 안 함). **필요 GHA Secrets는 onboard용으로 이미 존재**(`ANTHROPIC_API_KEY`·`SUPABASE_URL`·`SUPABASE_SERVICE_ROLE_KEY`·`NEXT_REVALIDATE_URL`·`NEXT_REVALIDATE_SECRET`), 신규는 선택 `YOUTUBE_COOKIES`뿐. 자동 경로는 비용 절감 모델(Haiku)이라 **고품질·이미지 다수는 수동 §7 툴킷**(로컬 IP라 봇차단 없음) 권장.

캐시 무효화는 라우트가 `revalidateTag('posts')`/`post:<id>`로 자동 처리(GHA 경로는 스크립트가 게시 완료 후 자체 무효화).

### 2-B. 직접 작성 (LLM API 미사용)

본문을 사람이/에이전트가 직접 써서 DB에 넣는 경로. **`/api/posts`(자동 요약)를 거치지 않는다.**

1. 아래 §3~§6 규칙대로 마크다운 본문 작성.
2. service_role 클라이언트로 INSERT: `source_type='report'`, `status='completed'`, `title/source_name/source_url/source_published_at/category/content` 채움. **같은 `source_url` 중복 INSERT 방지** 가드를 둔다.
3. **캐시 무효화 필수**(수동 변경은 `revalidateTag`를 코드에서 못 부름):
   - 프로덕션: `POST {NEXT_REVALIDATE_PROD_URL}` 헤더 `x-revalidate-secret: {NEXT_REVALIDATE_SECRET}`, body `{"tags":["posts","post:<id>"]}`
   - 로컬: dev 재시작 또는 `localhost:<port>/api/revalidate`
   - 무효화 안 해도 `cacheLife('hours')` TTL로 ~1시간 내 자동 반영.
   - ⚠️ 무효화는 `revalidateTag(t, 'max')`(낡은 값을 먼저 주고 뒤에서 새로 고침)라, **이미 게시한 글을 UPDATE 한 뒤 첫 요청은 옛 본문**이 나오고 두 번째부터 새 본문이다(2026-10-29 실측). 화면 확인은 두 번 연다.
   - 게시 뒤 본문을 고칠 땐 INSERT 스크립트를 다시 돌리지 말고 **`id`와 `title`이 함께 맞는 행만 UPDATE**(1건이 아니면 멈춤) → 같은 무효화.
   - 단, **컴포넌트 코드(렌더러) 변경은 배포(빌드)** 가 있어야 반영된다. 무효화는 데이터 변경용.

> 게시 뒤 운영 화면 확인 = `python scripts/yt_report/verify.py --ids <id들> --mark <그림 Storage 폴더>`(회차 파일 없이 돈다 · raw `**`·그림 깨짐·콘솔 에러). 자체 조사·ChatGPT 질의 기반 글도 **회차 끝에 작업방식 회고**를 남긴다(사용자 선택 2026-12-03 · wrap-up 3단계).
> **마크다운 한 편을 그대로 올리는 공용 스크립트 = `scripts/publish_markdown.py`**(2026-12-07 · 위 2·3의 중복 가드와 무효화를 한다 · `--confidential`·`--update-id`·`--dry-run` · 결과는 stdout 마지막 줄 JSON). agents 키움 웹의 「머스크 경영 조언」 게시 버튼이 이것을 부른다. 그림·첨부가 붙는 회차는 아래처럼 임시 스크립트로.
> 직접 작성·적재 스크립트는 `scripts/_*` 임시로 만들고 작업 후 정리(폴더 `.gitignore`가 새 산출물 무시). DB 접근 env는 `.env.local`(`NEXT_PUBLIC_SUPABASE_URL`/`SUPABASE_SERVICE_ROLE_KEY`).
> ⚠️ git 에서 빠지는 `scripts/_*.ts`·`.mts` 도 **eslint 는 검사한다** — 임시 스크립트의 lint 오류로 `check-all` 이 실패한다(2026-10-29 `react/no-children-prop`). 작업이 끝나면 지우거나 lint 를 통과시킬 것.
> ⚠️ 변환 산출 마크다운은 `.prettierignore`의 `scripts/_*.md`로 제외돼 있다 — **prettier 를 태우면 표에 패딩이 들어가 DB 적재본과 달라진다.**

### 2-C. 사외비 보고서 (`is_confidential = true`)

사내 전략 문서처럼 **외부 공유가 금지된 글**은 이 플래그를 켜서 넣는다. `/reports` 는 원래 로그인한 전 역할에게 열려 있고 `posts` 는 anon 키로도 읽히던 테이블이라, 플래그 없이 올리면 **비로그인 API 덤프로 본문이 빠져나간다**(2026-08-06 이전 정책 `posts_select_all` = `USING(true)`).

- **차단은 2중**: (1) DB RLS 가 anon·authenticated 에게서 행 자체를 숨기고 (2) 앱이 `canAccessConfidentialReports(role)`(admin·holdings·mobility — 조직도와 동일)로 service_role 조회를 게이트한다. 권한 없는 역할이 URL 을 직접 쳐도 본문이 오지 않아 404 화면이 된다.
- 적재는 §2-B 와 같되 `is_confidential: True` 를 넣는다. 목록·상세에 **사외비 배지**가 자동 표시된다(`post-confidential-badge.tsx`).
- **원문 파일(HTML·엑셀 등)을 `reports` 버킷에 올리지 말 것** — 이 버킷은 `public` 이라 주소만 알면 로그인 없이 열린다. 첨부가 꼭 필요하면 비공개 버킷 + 인증 프록시(`org-charts` 방식)를 따로 만든다.
- 검증은 SQL 로 정책만 읽지 말고 **anon 키로 REST 를 직접 때려** 0행을 확인한다(클라이언트 번들에 나가는 바로 그 키).
- 열람 역할을 바꾸려면 `canAccessConfidentialReports` 한 곳만 고친다(화이트리스트라 새 역할은 기본 차단).

---

## 3. 본문 형식 (권장 구성)

자동 요약(`report-web.service.ts`의 시스템 프롬프트)과 동일한 큐레이션 형식을 직접 작성에도 따른다.

1. 첫머리에 **한 줄 핵심 요약을 인용 블록(`>`)** 으로.
2. `## 들어가며` — 전체를 한 단락으로 압축.
3. 배경/목적 → 주요 분석·주장(여러 섹션) → 시사점·제언 순으로 **6~10개 섹션**.
4. 중요한 수치/주장은 **굵게**, 통계는 **단위·기준연도** 함께.
5. 마지막 `## 핵심 정리` — **5~8개 불릿**(각 1~2문장).
6. 원본 보고서를 옮길 때는 **원본의 표·이미지를 그대로 보존**(다시 그리거나 mermaid로 재구성 금지). 비교가 필요하면 새 GFM 표 작성 가능.
   - 🔴 **유료 사이트 원문은 「받아졌다」를 HTTP 200 으로 판정하지 말 것.** MarkLines 는 로그인이 안 돼도 **200 에 34만 자**를 돌려주는데 본문이 유료 벽이라 **`<table>` 이 0개**다. 표가 본체인 보고서에서 이걸 놓치면 표 없는 요약이 그럴듯하게 나와 더 안 걸린다. 판별은 `'class="register-paid-box"' in html` 과 `<table>` 개수 — 쿠키가 두 곳에 있고 껍데기가 이기는 사고까지 → [`docs/oem-collection.md`](./docs/oem-collection.md) 「MarkLines 쿠키가 «두 곳»에 있고」
   - ⚠️ **웹 클리퍼(옵시디언 등) 저장본은 HTML 속성에 실린 데이터를 잃는다** — `bgcolor` 로 칠해 둔 값이 빈칸이 되어 의미가 뒤집힐 수 있다(「조사 중」 → 「공급 없음」). 표가 중요하면 클리핑 말고 원문을 받는다.
   - **초광폭 행렬(20열 초과)은 그대로 옮기면 못 읽는다.** 축을 뒤집어 다시 짜거나(정보 손실 없음) 정말 시각적인 것만 PNG 로 올린다 — 긴 표를 이미지로 만들면 검색·복사·모바일 줄바꿈이 죽는다.
7. **분량은 소스(영상·자막·원문)의 양에 비례** — §3-A 참조. 짧게 끝내지 말 것.
8. 🔴 **근거 꼬리표·중복 괄호를 게시본에 남기지 말 것**(사용자 지시 2026-12-03 리포트 180, 같은 날 두 번). 「(필자 지식)」「(필자 해석)」 같은 꼬리표는 독자에게 뜻이 없고, 「공식 자료로 확인하지 못했다(미확인)」처럼 문장이 이미 말한 것을 괄호로 되풀이하는 것도 중언부언이다. 머리말에 표기 규칙을 안내하는 문단도 넣지 않는다. 근거 등급 구분은 작업 원고에서만 하고, 게시본에서는 「보도됐으나 확인은 없다」처럼 문장으로 녹인다.

### 3-A. 분량 가이드 (영상·자막 양 기준) ⚠️

보고서를 너무 짧게 쓰지 않는다. **소스의 텍스트 양(유튜브는 자막 글자 수)을 기준으로 최소 분량을 잡고**, 긴 영상은 독자가 제대로 이해할 수 있게 충분히 길게 쓴다.

| 소스 분량(자막 글자 수) | 추정 영상 길이 | 본문 최소 분량 | 본문 섹션 수 |
| ----------------------- | -------------- | -------------- | ------------ |
| < 800자                 | 1~3분          | 1,200자+       | 4~6          |
| 800~3,000자             | 4~10분         | 2,500자+       | 6~8          |
| 3,000~8,000자           | 10~25분        | 5,000자+       | 8~12         |
| 8,000자 이상            | 25분 이상      | 8,000자+       | 10~15        |

- **재생목록·다중 영상 종합**: 묶인 영상들의 **자막 총량에 비례**해 늘린다. 영상 한 편당 **최소 한 단락(가능하면 한 섹션)** 을 배정해 핵심을 빠뜨리지 않는다. 편수가 많아 한 글이 과하게 길어지면 **주제별로 묶어 여러 보고서로 분할**한다.
- 짧은 영상을 억지로 늘리거나, 긴 영상을 과도하게 압축하지 말 것. **"이상으로", "이 정도면 충분" 같은 자기검열·축약 표현 금지.**
- 분량을 채우려는 의미 없는 반복은 금지 — 같은 주제의 다른 측면을 충분히 다룬다. 영상에 없는 배경지식은 "참고로 ~"로 구분해 적극 보강한다.
- 자동 요약 경로의 기준(`lib/reports/services/youtube.service.ts`의 `pickArticleTarget()`)과 동일하게 맞춘다. 직접 작성도 이 표를 따른다.

### 3-B. 외화 수치는 원화 환산을 괄호로 병기한다 🔴 (사용자 지시 2026-09-15)

> **사용자 지시 원문** — "마크라인 출처인 보고서를 보고 있어. 마크라인 뿐만 아니라 모든 보고서에서
> 원화 아닌 통화로 수치가 나오면 괄호하고 원화로 환산해서 써줘. 환율을 그 당시 환율 기준으로."
>
> **같은 날 추가 지시** — "환율을 어렵게 생각하지 말고 보고서 작성시점의 환율 그냥 집어넣어.
> 복잡하게 만들지 마 어차피 환산값인데. 과거 계열은 소급하지 말고 앞으로 적용해"

**적용 범위는 보고서 전부다.** 출처가 마크라인이든 유튜브든 PDF든, 자동 요약이든 직접 작성이든
가리지 않는다. 달러·유로·엔·위안·파운드로 적힌 **금액**이 나오면 그 자리에 원화를 병기한다.
**기존 글은 소급하지 않는다** — 앞으로 쓰는 글에만 적용한다.

🔴 **환율은 「보고서 작성 시점」 하나만 쓴다.** 수치마다 회계연도를 따져 다른 환율을 찾지 말 것 —
**어차피 환산값**이고, 그렇게 만들면 쓰는 사람도 읽는 사람도 피곤해진다(추가 지시 2026-09-15).

- **환율 출처는 DB `exchange_rates_live`**(현재값 · USD/EUR/GBP/JPY/HKD/CNY).
  헬퍼는 `scripts/lib/fx.py`의 `krw_rate_on(base)` — 애드혹 SQL 을 다시 짜지 말 것.
- **적용 환율은 글 안에 한 번만 각주로** 남긴다(각 수치마다 적지 않는다). 그래야 다음 사람이
  검산할 수 있고, 환율이 하나라 각주도 한 줄이면 끝난다.
- **범위값**(「수억 유로」·「수천만 달러」)은 환산할 값이 없다. **단위 하나만 기준으로 병기**한다 —
  `**수억 유로**(1억 유로 ≈ 1,614억원)`.

**표기 형식**

```markdown
전사 매출 **328.37억 유로**(약 51.0조원, 2025년 9월 결산)
모빌리티 솔루션 매출은 **558억 유로**(약 89.5조원)로 전사의 약 **62%**
멕시코 몬테레이에 **2억 달러**(약 2,734억원) 규모 첨단 기술 센터

_원화는 작성 시점(2026-09-15) 환율 적용 — 1유로 1,602원 · 1달러 1,420원._
```

- 자릿수는 **10조 이상 소수 첫째 자리 · 1~10조 소수 둘째 자리 · 1억~1조 억원 정수 · 1억 미만 만원 정수**.
  (실제로 쓰는 값이 무엇인지 읽는 사람이 바로 잡히게 — 유효숫자를 과하게 남기지 않는다.)
  1억 미만 줄은 2026-10-27 추가 — 「1조 미만 억원 정수」만 있어 5만 달러가 「약 1억원」(실제 6,620만원)이 될 뻔했다.
  `verify_report_krw.py` 가 괄호 속 원화를 각주 환율로 다시 계산해 ±15% 넘게 어긋나면 막는다.
- 원 수치 뒤 괄호에 이미 기준일이 있으면 **한 괄호 안에 쉼표로 합친다** — 괄호를 두 번 열지 않는다.
- 🔴 **표는 「원화 환산」 열을 더하거나, 표가 넓으면 바로 아래에 별도 환산표를 둔다.**
  통화가 섞인 비교표는 환산 없이는 애초에 비교가 안 된다(유로 기업과 달러 기업을 나란히 놓은 표).

**검사** — `python scripts/verify_report_krw.py --run <원고>` 또는 `--post <id>`. EXIT=0 이 정상.

---

## 4. 마크다운 렌더 규칙 (한국어 — 깨짐 방지) ⚠️

렌더러는 `react-markdown` + `remark-gfm({ singleTilde: false })` + `remark-cjk-friendly` + **단독 줄 `<br>` 제거 전처리**로 설정돼 있다(`markdown-view.tsx`). 그래도 **작성 단계에서 아래를 지키면** raw 노출을 원천 차단한다(이 규칙들은 실제로 raw `**` 198건이 발생했던 원인이다).

- **CJK 인접 강조**: `**'피지컬 AI'**가`처럼 닫는 `**` 앞이 부호(`'`·`%`·`)`)이고 뒤가 한글 조사면 CommonMark 규칙상 강조가 안 닫힌다. `remark-cjk-friendly`가 보정하지만, **가능하면 부호를 강조 밖으로**: `'**피지컬 AI**'` (권장) > `**'피지컬 AI'**`.
  - 단 **원본 HTML을 기계 변환해 옮길 때는 `<b>` 경계를 그대로 두는 편이 낫다.** 실제 렌더 경로(react-markdown + remark-gfm + remark-cjk-friendly)로 측정한 결과 `**…(PRS)**는`·`**…“그림자”**를`·`**…(±5μm)**,` 등 **원본형 8종이 전부 정상으로 닫혔다**(raw `**` 노출 0건, 2026-08-06). 부호를 기계적으로 밖으로 빼면 오히려 `**…(30배 단축 필요**)` 처럼 **괄호·따옴표 짝이 깨져** 원문이 훼손된다.
- **물결표 `~`**: 숫자 범위(`50~60`, `33~40%`)는 안전(`singleTilde:false`로 단일 `~`는 리터럴). 취소선은 **반드시 `~~취소선~~`**(쌍)으로만.
- **백틱 금지**: 연도/숫자 앞에 백틱 쓰지 말 것(`` `24년 ``·`` `26~`30 `` → 인라인 코드로 오인돼 인접 마크다운을 삼킴). **작은따옴표**(`'24년`)나 그냥 `2024년`.
- **단독 줄 `<br>` 지양**: 빈 줄로 문단을 나눈다. 단독 `<br>` 뒤에 빈 줄이 없으면 다음 문단이 HTML 블록으로 흡수돼 마크다운 전체가 무력화된다(전처리가 제거하지만 애초에 쓰지 않는 게 깔끔). **표 셀 안 줄바꿈**용 `<br>`는 사용 가능하다 — 🔴 단 이것은 **2026-09-11 에 렌더러를 고친 뒤부터**다. 그전에는 `rehype-raw` 가 없어 `<br>` 가 화면에 **글자 그대로** 찍혔다(리포트 115). 경위·처방 = [`docs/report-from-pdf.md`](./docs/report-from-pdf.md) §3-A.
- **GFM 표**: 파이프 표(`| a | b |`) 위·아래에 빈 줄. 헤더 구분선 `| --- |` 필수.
- 헤딩 `##`/`###`, 리스트 `-`/`1.`, 링크 `[txt](url)` 표준 GFM 사용.

> 직접 작성 후 검증: 본문을 렌더해 **출력에 raw 별표 노출이 0**인지 확인하고, 로컬 dev(3000은 다른 앱이 점유할 수 있으니 **다른 포트**)에서 눈으로 확인한다.

---

## 5. 이미지

- Supabase Storage **`reports` 버킷(public)** 에 업로드. 경로 예: `valley-humanoid/<name>.png`.
- 공개 URL: `${NEXT_PUBLIC_SUPABASE_URL}/storage/v1/object/public/reports/<path>`.
- 본문 삽입: `![alt](공개URL)` + **바로 다음 줄에 이탤릭 캡션**(`*출처/설명*`).
- 업로드: admin 클라이언트 `storage.from('reports').upload(path, buf, { contentType, cacheControl: '31536000', upsert: true })`.
- **버킷 허용 MIME = `image/png`·`application/pdf`뿐** — jpg/webp는 `mime type ... is not supported`로 거부된다. 영상 프레임 등 **jpg는 png로 변환 후 업로드**(`ffmpeg -i x.jpg x.png`). 확인: `select allowed_mime_types from storage.buckets where name='reports'`.
- **영상에서 직접 프레임을 캡처**해 본문 이미지로 쓰는 방법(yt-dlp 구간 다운 + ffmpeg)은 **§7 워크플로** 참조.
- **로컬 저장본(`*_files/...`) 경로를 그대로 본문에 넣지 말 것** — 공개 URL이 아니라 깨진다. 반드시 Storage에 올린 뒤 그 URL을 쓴다.
- PDF 첨부는 이미지가 아니라 `file_path`/`file_name`(같은 버킷)로 — 상세 페이지가 다운로드 링크를 만든다.
  🔴 **먼저 발행처 원문 URL 을 찾아 `source_url` 로 대체하고, 못 찾았을 때만 올린다** → [`docs/report-from-pdf.md`](./docs/report-from-pdf.md) §2-A.

---

### 5-A. 동영상 첨부 (사내 영상)

유튜브에 올릴 수 없는 사내 촬영 영상은 **비공개 버킷 `reports-video` + `posts.video_path`** 로 붙인다. 상세 페이지가 마크다운 본문 **위에** `<video controls>` 플레이어를 자동으로 띄운다(`components/reports/report-video.tsx`). 본문에 태그를 쓸 필요가 없다.

1. **`faststart` 를 반드시 넣는다.** 원본을 그대로 쓸 때도 remux 한 번은 필요하다(화질 손실 없음, 수십 초).

   ```
   ffmpeg -i 원본.mp4 -c copy -movflags +faststart 게시용.mp4
   ```

   - 🔴 **`+faststart` 를 빠뜨리면** moov atom 이 파일 끝에 남아 **파일을 다 받기 전까지 재생이 시작되지 않는다**(오류 없이 그냥 멈춰 있어 원인을 찾기 어렵다). 확인은 `head -c 48 파일.mp4 | od -c` — 앞머리에 `moov` 가 보이면 정상이다.
   - 용량을 줄여야 하면 `-c:v libx264 -preset fast -crf 28 -c:a aac -b:a 128k` 를 더한다. 다만 **움직임이 많은 실사 영상은 crf 24 로도 절반밖에 안 줄어든다**(실측: 328MB → crf24 약 190MB / crf28 129MB). 줄이는 값에 비해 화질을 잃으므로, 용량 제약이 실제로 없으면 원본을 그대로 쓰는 편이 낫다.
   - 🔴 **파일당 상한은 버킷 설정이 아니라 프로젝트 전역 `fileSizeLimit` 이 결정한다.** 버킷에 512MB 를 걸어 놔도 전역이 50MB 면 **413 EntityTooLarge** 로 거부된다(2026-08-28 실측으로 걸렸다). 현재 전역값은 512MB. 확인·변경은 Management API `GET/PATCH /v1/projects/<ref>/config/storage`.

2. **업로드**: `reports-video` 버킷에 객체 키를 올린다(비공개라 공개 URL 이 없다). Storage REST 는 `apikey` 헤더 필수.
3. **INSERT/UPDATE**: `posts.video_path` 에 객체 키를 넣는다. 사내 영상은 대개 **`is_confidential: true`**(§2-C).
4. **캐시 무효화**: `posts`·`post:<id>`(§2-B).

- 재생은 인증 프록시 `/api/reports/[id]/video` 만 거친다 — 로그인·역할을 확인한 뒤 **단기 서명 URL 로 307** 한다(구간 탐색을 Storage 가 직접 처리하게 하려고. 바이트를 함수로 중계하면 탐색이 아예 안 된다).
- 썸네일(`thumbnail_url`)은 **사외비 영상이면 비워 둔다** — 그 컬럼은 public 버킷 URL 이라 프레임 한 장이 그대로 새어 나간다.

## 6. Mermaid 다이어그램

- ` ```mermaid ` 코드펜스로 작성하면 `MermaidBlock`이 SVG로 렌더.
- **한글 노드 박스 잘림은 컴포넌트에서 해결됨**(`htmlLabels:true` + 한글 글꼴 스택 + `useMaxWidth`). 노드 라벨에 한글·`<br>` 줄바꿈을 자유롭게 써도 박스가 내용에 맞춰 확장된다.
- 🔴 **노드가 6개를 넘는 연표·단계 흐름은 `flowchart TB`(세로)로** 그린다. `LR`(가로)은 `useMaxWidth`가 본문 폭에 맞춰 통째로 줄여 글자를 읽을 수 없다(2026-10-29 실측: 노드 9개 LR → 880×50px). 렌더 뒤 SVG 높이가 100px 미만이면 의심할 것.
- **다크모드**(2026-11-20): 색을 안 정한 도표는 mermaid `dark` 테마로 다시 그린다. `%%{init ...}%%` 로 색을 직접 정한 도표는 다크모드에서 **흰 카드 위에** 그대로 그린다 — 짙은 글자·선 색을 정했으면 init 을 쓰고, 아니면 init 없이 쓴다. 렌더는 `securityLevel: 'strict'`(`click` 링크 안 됨 · `<br>`·`classDef` 는 된다).
- 자동 웹 요약(`report-web`)은 **원본 표/이미지 보존이 원칙이라 mermaid 재구성 금지**. 유튜브 요약·직접 작성 글에서는 흐름도/타임라인/파이 등 자유롭게 사용.

---

### 6-A. 유튜브 임베드 블록 (` ```youtube `)

본문에서 **페이지를 떠나지 않고** 영상을 재생하고, 주요 장면 시각을 누르면 **그 자리에서 그 지점으로 점프**시키는 블록. Mermaid 와 같은 방식(코드펜스 + 커스텀 컴포넌트)이다 — `markdown-view.tsx` → `youtube-block.tsx`.

    ```youtube
    {
     "id": "xLVm-QKEZSI",
     "no": "①",
     "title": "BMW 스파르탄버그 공장 Figure 02",
     "meta": "BMW Group (공식) · 2:03 · 2024-08-06 · 조회 19만",
     "silent": true,
     "note": "영상 해설. **굵게** 만 서식으로 쓴다.",
     "scenes": [{ "t": 104, "label": "1:44", "desc": "지그 근접 촬영", "star": true }]
    }
    ```

- `id`(영상 ID)·`title` 필수, 나머지 선택. JSON 이 깨지면 조용히 사라지지 않고 원본이 그대로 표시된다.
- `scenes[].t` = 재생 시작 **초**, `label` = 화면 표시(`1:44`), `star` = 원문 ★ 중요 장면(행이 앰버로 강조).
- 처음엔 썸네일만 그리고 클릭 시 iframe 을 만든다 — 영상 30편짜리 글에서 iframe 을 전부 미리 만들면 페이지가 무거워진다. 썸네일은 유튜브 CDN(`i.ytimg.com`) 직접 참조라 Storage 업로드가 불필요하다.
- `note`·`desc` 는 **마크다운 파서 밖**이라 `**굵게**` 만 처리된다. 목록·표·링크가 필요하면 블록 밖 본문에 쓸 것.

---

## 7. 유튜브(영상·재생목록) → 보고서 직접 작성 워크플로

유튜브 영상/재생목록을 §2-B(직접 작성)로 보고서화할 때의 검증된 절차. 자동 경로(§2-A)는 단일 영상 1편→1글만 다루므로, **재생목록 종합·고품질·이미지 다수**가 필요하면 이 워크플로(직접 작성)를 쓴다.

1. **영상 목록 수집**: 재생목록 페이지(`youtube.com/playlist?list=<ID>`) HTML에서 `"videoId":"<11자>"`를 추출(중복 제거)하고, 영상 수는 `stats`의 "동영상 N개"로 검증(grep으로 추천영상 1건이 섞일 수 있음). 제목·채널은 oEmbed(`youtube.com/oembed?url=<watch>&format=json`).
2. **자막 추출**: `youtube-transcript`(node, 프로젝트 설치됨). `ko → en → auto` 폴백. 타임코드(offset)를 함께 저장하면 프레임 캡처 시점 산정에 쓸 수 있다. **자동 생성 자막은 오타가 많으니** 내용 파악용으로만 쓰고, 본문 인용은 다듬는다. 로컬 IP는 봇 차단이 거의 없으나 CI/클라우드 IP는 막힐 수 있다(그때만 yt-dlp 자막/Gemini 폴백). **멤버십 전용 영상**은 자막 트랙이 없어 `youtube-transcript`가 'no transcript'(yt-dlp는 'members-only content')로 실패 → 제목·썸네일만 쓰거나 제외.
3. **본문 작성**: 자막을 정독해 **에이전트가 직접** §3 형식 + **§3-A 분량**으로 작성(자동 요약 API보다 품질·일관성↑). 영상에 없는 배경지식은 `WebSearch`로 보충하되 **"영상에서는 ~", "참고로 ~"로 영상 내용과 구분**.
4. **이미지 — 영상 프레임 캡처(필수)**: §5 규칙 + 아래.
   - **⚠️ 필수 규칙(사용자 지시 2026-07-18): 영상에 차트·그래프·표·도해(데이터 시각화)가 나오면 하나도 빠짐없이 캡처해 본문에 넣는다. 차트 누락 금지.** 인터뷰·다큐라도 **주요 장면**(도해·현장·제품·핵심 화면·상징 컷)을 반드시 활용한다. "텍스트만" 보고서로 끝내지 말 것.
   - 도구: `yt-dlp`(venv `pip install yt-dlp`) + `ffmpeg`(시스템; winget `Gyan.FFmpeg`). 둘 다 일회성 설치.
   - **영상을 한 번만 받아 두고 프레임을 뽑는다**: `yt-dlp -f "bv*[protocol=https]/bv*/b" -S "res:1080,vbr" -o <id>.mp4 <url>`(짧은 변 1080·같은 해상도면 비트레이트 최대 — 형식 규칙·실측 = `scripts/yt_report/capture.py` 머리말 · 2026-12-10) → `ffmpeg -ss <초> -i <id>.mp4 -vframes 1 -q:v 2 out.jpg`. 🔴 **구간 다운로드(`--download-sections`)는 2026-08-25부터 쓰지 말 것** — 유튜브가 통합 포맷 18을 내려 android_vr 클라이언트 URL만 남았고 ffmpeg가 거기서 403을 받아 **캡처가 한 장도 안 나온다**(오류 없이 멈춰 알아채기 어렵다). 영상 전체를 받아도 지점이 여러 개면 오히려 빠르다. 커밋된 `scripts/yt_report/capture.py`가 이미 이 방식이다.
   - **화질**: 수동 경로는 1080p(2026-11-23 · 480p 는 웹 본문 1120px 에서 늘어나 글자가 뭉갰다) · 자동 경로(`collect_yt_report.py`)는 720p(2026-12-10 사용자 선택 · 용량 절충). 받은 영상 파일은 작업이 끝나면 RUN_DIR째로 지운다(1080p 는 52분 한 편 약 240MB).
   - **차트 전수 확보(2단계)**: (1) 자막을 훑어 화자가 숫자·비교·추이·점유율·순위를 말하는 **모든 지점을 후보로** 캡처(넓은 창 ±10초, 5~6프레임), (2) **`Read`(vision)로 실제 차트/도해가 보이는 프레임만 채택**(손이 가린 컷·전환 중 컷·토킹헤드 배제). 첫 캡처가 토킹헤드에 걸리면 **타임코드를 옮겨 재캡처**해서라도 차트를 확보한다. 여러 컷을 몽타주(§7-A)로 합쳐 한 번에 판독하면 빠르다.
   - **라이브 방송 채팅·플레이어 오버레이(진행자 캠·컨트롤)는 `ffmpeg -vf "crop=in_w*72/100:in_h:0:0"`로 잘라** 도해만 남긴다.
   - 업로드 전 **jpg→png 변환**(버킷 MIME 제약, §5). Storage 경로 예: `auto-engineer/<topic>/<name>.png`.
   - **캡션-이미지 정합**: 캡션이 도해/차트를 약속하는데 실제 프레임이 토킹헤드뿐이면, 그 프레임은 **버리고 차트 프레임을 다시 찾는다**(썸네일로 때우지 말 것). 정말 화면에 차트가 없는 순수 잡담 구간만 예외.
   - 🔴 **더 흔한 실패는 「토킹헤드」가 아니라 「차오르는 중」이다** — 표는 분명히 보이는데 비교 대상 칸이 비어 있는 프레임(리포트 117·122). 규칙·검사기 = [`docs/report-from-youtube.md`](./docs/report-from-youtube.md) §2-A. **게시 전 `settle.py --check` 필수.**
   - **정말 시각자료가 하나도 없는 영상(순수 잡담·오디오만)**에 한해 캡처 대신 **썸네일**(`img.youtube.com/vi/<id>/maxresdefault.jpg`, 없으면 `hqdefault`) — 이는 마지막 수단이며, 차트가 조금이라도 있으면 해당 안 됨.
   - **직접 그린 AI 이미지는 쓰지 않는다.** 구조 설명은 영상 프레임·썸네일·웹검색 이미지 또는 **Mermaid 도식**(텍스트 기반이라 허용, §6)으로.
5. **게시**: §2-B(service_role INSERT + 캐시 무효화). 재생목록 종합 보고서는 단일 원문일이 없으므로 `source_published_at`은 **발행일**, `source_url`은 재생목록 URL, `source_name`은 채널명. **같은 재생목록을 여러 보고서로 분할**하면 중복 가드를 `source_url`+`title`로 본다(§2-B의 중복 방지). `thumbnail_url`은 대표 프레임/썸네일.
6. **검증**: `/reports`는 보호 라우트(로그인 필수, `proxy.ts`의 `PUBLIC_PATH_PREFIXES`에 없음) → Playwright로 로그인(`input[name="id"]`/`password`, 자격증명은 `.env.local` env 로드로 비노출) 후 상세 페이지에서 **raw 별표 노출 0 · 이미지 깨짐 0 · console 에러 0 · Mermaid SVG 렌더**를 점검하고 전체 스크린샷을 눈으로 확인.

> 위 절차의 일회성 스크립트(자막 추출·프레임 캡처·업로드·게시·검증)는 `scripts/_yt_report/`(`.gitignore`로 무시)에 두고 작업 후 정리한다. secret 하드코딩 금지(env는 `.env.local`).

### 7-A. 대량 배치(영상 N편 일괄) 팁 (2026-07-18 유튜브 6편 실측)

- **작성·프레임선별을 서브에이전트 워크플로로 병렬화**하면 빠르고 품질이 고르다. ① 영상당 1 에이전트가 자막 정독 → 본문 작성 + 본문에 `[[FRAME:슬러그]]` 토큰과 프레임 타임코드 제안, ② slug별 후보 프레임 5장(4·12·20·28·36초)을 `ffmpeg hstack` **몽타주 1장**으로 합쳐 vision 에이전트가 오프셋 선택/드롭 → slug당 Read 1회로 판독. `[[FRAME:...]]` 토큰은 게시 직전 이미지 마크다운으로 치환, 드롭·orphan 토큰은 제거.
- **ffmpeg `drawtext`는 Windows 기본 빌드에서 fontconfig 부재로 크래시**(exit 0xC0000005) → 몽타주에 라벨 얹지 말고 순수 `hstack`(좌→우 = 오프셋 순서로 구분).
- **캡션이 도해·차트를 약속하는데 실제 프레임이 말하는 사람만(토킹헤드)이면 드롭**(오해 유발). 차플레이처럼 자막·그래픽이 상시 깔리는 채널은 유지 가능. 언더스탠딩·KBS 등 인터뷰는 그래픽 구간만 선별.
- **언더스탠딩 등 외부영상 재생 구간**은 우측에 플레이어 오버레이(진행자 캠·볼륨/컨트롤)가 겹침 → `ffmpeg -vf "crop=in_w*72/100:in_h:0:0"`로 좌측만 남긴다(§7-4 라이브 채팅 크롭과 동일 원리).
- **썸네일은 별도 업로드 불필요** — `youtube.service.ts`가 이미 `img.youtube.com/vi/<id>/hqdefault.jpg`를 thumbnail_url로 쓰므로 유튜브 URL 그대로 쓰거나(외부 URL 렌더 OK), 대표 프레임 png 공개 URL을 써도 된다.
- **개별 영상 N편은 영상당 1편(source_url=watch URL)**, 재생목록만 주제별 묶음. 중복 가드는 개별영상=`source_url` 단독으로 충분.
- **차트 전수 재점검(2차 패스) — 필수**: 1차 선별에서 드롭됐거나 애초에 안 잡은 차트가 남을 수 있다(차트가 화자 발화보다 몇 초 어긋나 뜨거나, 창 안에서 토킹헤드 프레임에 걸림). 게시 전/후 **영상별 에이전트가 자막을 다시 훑어 미포함 차트 지점을 발굴** → **넓은 창(±10초, 6프레임)으로 재캡처** → **vision으로 실제 차트인 것만 채택** → 본문에 추가하고 게시글을 UPDATE한다. 이미 게시된 글도 `source_url`로 매칭해 `content`·`thumbnail_url`을 UPDATE + revalidate.

### 7-B. 재사용 툴킷 `scripts/yt_report/` (커밋됨 — 매번 새로 짜지 말 것)

(AGENTS.md에서 이관, 2026-08-12)

§7 절차의 스크립트는 **일회성이 아니라 커밋된 툴킷**으로 정리돼 있다. 새로 작성하지 말고 이것을 쓴다.

- 구성: `fetch_subs` · `capture` · `montage` · `crop` · `finalize` · `upload.ts` · `publish.ts` · `verify.py` + 공용 `_common.py`
- **절차·데이터 계약의 정본은 `scripts/yt_report/README.md`** 이고, 본문 내용 규칙은 이 문서 §7(주요 장면·차트 필수).
- 일회성 **산출물**(자막·프레임·png·중간 json)만 `scripts/_yt_report/`(`.gitignore`, 환경변수 `RUN_DIR`)에 떨어진다.
  🔴 툴킷(`yt_report/`)과 산출물(`_yt_report/`)은 **다른 폴더**다 — 밑줄 하나 차이라 헷갈리기 쉽다.
- **본문 작성·프레임 선별·차트 발굴은 에이전트/서브에이전트 단계**로 남겨 둔 수동 고품질 경로다.
  🔴 **이 수동 경로(유튜브·PDF 모두)는 최신 Opus 로 쓴다 — 현재 `claude-opus-5`**(사용자 지시 2026-09-11).
  서브에이전트에 위임할 때도 그 모델로 띄운다.
- 🔴 **자동 경로는 손대지 않는다**(같은 지시): `collect_yt_report.py`(Haiku) · `youtube.service.ts`(Gemini 2.5 Flash) ·
  `latestHaikuModel()`(최신 Haiku)은 그대로다. "오퍼스를 쓰라"는 것은 **사람이 Claude Code 에서 직접 쓸 때**의 이야기다.
  완전 자동 버전은 §2-A 를 볼 것.

---

## 8. 체크리스트 (게시 전)

- [ ] §3 형식(요약 인용 → 들어가며 → 섹션 → 핵심 정리) 준수
- [ ] §3-A 분량 — 소스(자막) 양에 비례, 짧게 끝내지 않음
- [ ] **§3-B 외화 수치에 원화 환산 병기 — `python scripts/verify_report_krw.py --run <원고>` EXIT=0**. 환율은 작성 시점 하나로 통일하고 각주에 한 번만 적는다
- [ ] §4 렌더 규칙 준수 — 렌더 후 raw `**`=0, 백틱/단독`<br>`/단일`~` 점검
- [ ] **번역투 검사 `python scripts/verify_translationese.py --run <원고>` EXIT=0** — 영어 원문을 옮긴 글은 필수. 한 단어씩 치환한 문장(`cover`→「덮다」)은 렌더·표 검사에 안 걸린다(2026-09-15 리포트 136 실사고 5곳)
- [ ] §3-8 근거 꼬리표·중복 괄호 0 — `grep -c "필자\|(미확인)" <원고>` 가 0
- [ ] **요약 인용·핵심 정리만 따로 냉독**(그 파일 하나만 읽는 검토자) — 회의에서 먼저 인용될 숫자의 대상·범위·전제가 문장 안에 있나(2026-12-03 리포트 182: 「61.8만 대 / 10.7%」의 범위 불일치·손익 예시 전제 누락을 본문 검토는 못 잡고 냉독이 잡았다)
- [ ] 이미지는 Storage 업로드 후 공개 URL 사용(§5), jpg는 png 변환, 출처 캡션
- [ ] **(유튜브) 영상 내 차트·그래프·표·도해 전부 캡처·삽입(누락 0) + 주요 장면 포함 — 필수(§7-4)**. 차트 전수 재점검(§7-A) 완료
- [ ] (유튜브) 프레임 캡처는 필요 구간만 다운로드, 라이브 채팅·플레이어 오버레이는 크롭(§7)
- [ ] `status='completed'`, `category`·`source_published_at` 채움, `source_url` 중복 없음
- [ ] **사외비 문서면 `is_confidential=true`**(§2-C) + **anon 키로 REST 직접 호출해 0행 확인**, 원문 파일은 public 버킷에 올리지 않음
- [ ] 직접 작성/수동 변경이면 캐시 무효화(§2-B)
- [ ] 로컬 dev(별도 포트)에서 시각 확인(이미지·표·Mermaid·강조)
