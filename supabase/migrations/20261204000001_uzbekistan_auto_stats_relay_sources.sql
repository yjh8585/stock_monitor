-- 우즈벡 자동차 통계 — 중계 출처 2개 허용 (2026-12-04)
-- 경위 = docs/plans/2026-12-04-uzbekistan-collection.md
--   uzavtosanoat 가 2026 1~6월분 뒤 실적 발표를 멈췄고, stat.uz 1~10월 차종별 생산은 UzDaily 가 먼저 중계했다.
--   중계값은 원문보다 순위가 낮고, 원문이 들어오면 수집기가 자동으로 원문 값으로 바꿔 끼운다
--   (순위 표 = scripts/lib/uz_snapshots.py 의 SOURCE_RANK).

ALTER TABLE uzbekistan_auto_stats
  DROP CONSTRAINT uzbekistan_auto_stats_source_type_check;

ALTER TABLE uzbekistan_auto_stats
  ADD CONSTRAINT uzbekistan_auto_stats_source_type_check
  CHECK (source_type IN ('uzavtosanoat', 'stat-uz', 'statuz-via-uzdaily', 'mef-via-uzdaily'));

COMMENT ON COLUMN uzbekistan_auto_stats.source_type IS
  'uzavtosanoat=회사별 판매·생산 원문 / stat-uz=통계위 차종별 생산 원문 / statuz-via-uzdaily=통계위 발표의 UzDaily 중계 / mef-via-uzdaily=경제재정부 회사별 판매의 UzDaily 중계. 순위(원문 우선)·자동 치환 = scripts/lib/uz_snapshots.py SOURCE_RANK.';

COMMENT ON COLUMN uzbekistan_auto_stats.period_type IS
  'month=월별(누계 스냅샷 차분) / year=연 누계 / ytd=기사 하나의 1~N월 누계 스냅샷(year_period=YYYY-MM, 출처별). month·year 는 ytd 에서 다시 계산된다.';
