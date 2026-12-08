-- 원/달러 기관별 연간 전망 (환율 페이지 카드) — 계획서 docs/plans/2026-12-08-fx-forecast_최초지시.md
--
-- 원천: 네이버 증권 리서치 「경제분석」 PDF → 하이쿠 추출 → 근거 문장 대조 통과분만 적재
--   (수집기 scripts/collect_fx_forecast.py). 공개 리포트 숫자라 사외비가 아니다.
--
-- fx_forecasts      : 리포트 × 대상 연도당 한 행. 화면이 기관별 최신 1줄을 고른다.
-- fx_forecast_scans : 이미 읽은 리포트 기록(같은 리포트를 하이쿠로 다시 읽지 않게).
--                     error 는 다음 실행에서 다시 읽는다(attempts < 3).

CREATE TABLE IF NOT EXISTS fx_forecasts (
  id                bigserial PRIMARY KEY,
  pair              text NOT NULL DEFAULT 'USDKRW' CHECK (pair = 'USDKRW'),
  broker            text NOT NULL,
  target_year       int  NOT NULL,
  annual_avg        numeric,
  range_low         numeric,
  range_high        numeric,
  -- stated = 기관이 연간 범위를 직접 밝힘 · quarterly = 분기 평균 전망의 최저~최고로 채움(화면에 별표)
  range_kind        text CHECK (range_kind IN ('stated', 'quarterly')),
  q1                numeric,
  q2                numeric,
  q3                numeric,
  q4                numeric,
  evidence          text NOT NULL,
  naver_research_id int  NOT NULL,
  report_title      text NOT NULL,
  published_at      date NOT NULL,
  pdf_url           text,
  model             text NOT NULL,
  created_at        timestamptz NOT NULL DEFAULT now(),
  UNIQUE (naver_research_id, pair, target_year)
);

CREATE INDEX IF NOT EXISTS fx_forecasts_pair_year_pub_idx
  ON fx_forecasts (pair, target_year, published_at DESC);

ALTER TABLE fx_forecasts ENABLE ROW LEVEL SECURITY;
CREATE POLICY "anon_read_fx_forecasts"
  ON fx_forecasts FOR SELECT TO anon, authenticated USING (true);

CREATE TABLE IF NOT EXISTS fx_forecast_scans (
  naver_research_id int PRIMARY KEY,
  title             text,
  broker            text,
  published_at      date,
  result            text NOT NULL CHECK (result IN ('found', 'none', 'rejected', 'error')),
  note              text,
  attempts          int  NOT NULL DEFAULT 1,
  scanned_at        timestamptz NOT NULL DEFAULT now()
);

-- 정책 없음 = service_role 전용(수집기만 읽고 쓴다)
ALTER TABLE fx_forecast_scans ENABLE ROW LEVEL SECURITY;
