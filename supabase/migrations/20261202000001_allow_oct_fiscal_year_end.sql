-- financials_period_semantic_check 에 10월 결산 허용.
-- 배경:
--   2026-12-02 감사보고서 수집기(collect_dart_audit)가 보고서명 「(YYYY.MM)」의 실제 결산일을 period_end_date 로
--   쓰도록 고쳤다(82bf4a1a · 그 전엔 DART 행이 늘 12-31). 10월 결산인 케이디에스(비상장 · DART)의 연간 행이
--   허용 월 {2,3,5,6,8,9,12} 에 없어 CHECK 위반(23514)으로 거부됐다.
--   upsert_rows 는 배치 하나가 실패하면 예외를 올리므로, 그대로 두면 2027-01-14 정기 재무 수집이 그 배치에서 멈춘다
--   (2026-10-14 야스카와 2월 결산과 같은 사고 — 20261102000001).
-- 사전 확인: stock_monitor dart·활성 263곳의 결산월 = 12월 241 · 3월 10 · 9월 7 · 6월 4 · 10월 1(케이디에스).
--   10월 말고는 모두 기존 허용 월 안이다(국내기업DB 감사보고서명·기업개황 + DART 기업개황 5곳 조회).
-- 사전 검증: 허용 월을 넓히기만 하므로 기존 행은 전부 통과한다.

ALTER TABLE financials DROP CONSTRAINT financials_period_semantic_check;

ALTER TABLE financials
  ADD CONSTRAINT financials_period_semantic_check
  CHECK (
    (period_type = 'annual'
     AND fiscal_quarter IS NULL
     AND EXTRACT(MONTH FROM period_end_date) IN (2, 3, 5, 6, 8, 9, 10, 12))
    OR
    (period_type = 'quarterly'
     AND fiscal_quarter BETWEEN 1 AND 4)
  );

COMMENT ON CONSTRAINT financials_period_semantic_check ON financials IS
  'annual: fiscal_quarter NULL + period_end_date 월 IN (2,3,5,6,8,9,10,12). quarterly: fiscal_quarter 1~4.';
