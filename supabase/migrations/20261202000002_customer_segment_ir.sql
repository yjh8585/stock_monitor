-- 고객사 IR 문서에서 뽑은 부문별·지역별 매출·이익 (사외비) + 문서의 처리 완료 표식.
-- 계획 = docs/plans/2026-12-02-customers-segment-financials.md(결정 S1~S9).
-- customer_breakdown_ir(대수·점유율)와 표를 나눈 이유: 그 표의 적재는 문서 행을 «전부» 지우고 다시 넣고(대수 행 유실)
-- 음수를 거부한다(적자 부문 이익). 처리 표식도 요약이 없는 과거 문서에 찍혀야 해서 customer_documents 에 둔다.
-- 이익은 회사가 공시한 지표를 이름 그대로(measure · 결정 S2) — 한 부문에 지표가 둘이면 둘 다(결정 S9).
-- 화면은 verified=true 만(quote_check 를 그 쪽 글자층에 · 그림 속 숫자는 image_only 로 남는다).
-- RLS enable + 정책 없음(default deny): 서버는 confidentialDb(service_role)로만 접근.

create table public.customer_segment_ir (
  id bigserial primary key,
  company_id uuid not null references public.companies (id) on delete cascade,
  document_id bigint not null references public.customer_documents (id) on delete cascade,
  page int,                              -- PDF 쪽(1부터) · 비PDF 는 null
  kind text not null check (kind in ('segment', 'region')),
  metric text not null check (metric in ('revenue', 'profit')),
  measure text not null,                 -- 회사 지표 원문 이름(EBIT-adjusted · Adjusted operating income · 영업이익 · Net revenues)
  measure_ko text not null,              -- 한국어 이름(화면 제목)
  label_raw text not null,               -- 원문 구분 이름 그대로
  label_ko text not null,                -- 한국어 이름
  period_grain text not null check (period_grain in ('quarter', 'half', 'ytd', 'year')),
  period text not null,                  -- 2026-Q3 · 2026-H1 · 2026-9M · 2026
  value numeric not null,                -- 이익은 음수 가능(매출 음수는 적재기가 거른다)
  unit text not null check (unit in ('KRW', 'USD', 'EUR', 'VND')),
  definition text,                       -- 지표·구분 정의(뜻 상자)
  quote text not null,
  extractor text not null check (extractor in ('code', 'llm', 'manual')),
  verified boolean not null default false,
  verify_note text,
  published_at date not null,
  -- unit 포함 — 현지 통화와 달러 환산을 나란히 싣는 공시가 있다(Codex 계획 대조 #25)
  unique (document_id, kind, metric, measure, label_raw, period_grain, period, unit)
);
create index customer_segment_ir_company_idx on public.customer_segment_ir (company_id, kind, period);

comment on table public.customer_segment_ir is
  '사외비 — confidentialDb 전용. 고객사 IR 문서의 부문별·지역별 매출·이익(회사 공시 지표 그대로 · 화면은 verified 만).';

alter table public.customer_segment_ir enable row level security;
-- 정책 없음 = default deny. service_role 전용.

-- 순수 데이터 표(updated_at 없음) — 같은 값 upsert 가 WAL·dead tuple 을 불리지 않게.
create trigger trg_skip_identical_update before update on public.customer_segment_ir
  for each row execute function public.skip_identical_update();

-- 처리 완료 표식 — 읽었으나 값이 0행인 문서도 다시 사지 않게. 요약 없는 과거 문서에도 찍혀야 해서 문서 표에 둔다.
alter table public.customer_documents add column segment_at timestamptz;
