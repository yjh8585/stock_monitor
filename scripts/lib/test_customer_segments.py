"""lib/customer_segments.py 시험 — 부문·지역별 매출·이익 행의 모양·합계 행 거르기·쪽 고르기·글자층 대조.
네트워크·DB 없음. 가짜 회사 이름만 쓴다(공개 레포).

실행:
  PYTHONIOENCODING=utf-8 scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_customer_segments.py -q
"""
import pathlib
import sys
import unittest

_SCRIPTS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_SCRIPTS))

import fitz  # noqa: E402

from customer_parsers.base import Content  # noqa: E402
from lib import customer_segments as cs  # noqa: E402

P1 = ('Acme Motors segment results ($ millions) Q3 2026 Q3 2025 '
      'North America net sales 12,345 11,800 EBIT-adjusted 1,234 1,100 '
      'International net sales 2,100 2,050 EBIT-adjusted (150) 40')
P2 = 'Forward-looking statements and safe harbor. Our mission is to build great vehicles.'
P3 = '부문별 실적 (단위: 억원) 차량부문 매출액 350,000 영업이익 25,000 금융부문 매출액 40,000 영업이익 △1,200'
# EDGAR 표 글자 — 빈 칸이 '-' 로 나온다(실측 2026-12-02 · 「- 795」 는 빈 칸 다음 795) · 붙은 '-795' 는 진짜 음수
P4 = ('Acme Financial segment results ($ millions) Operating income (loss) 2,938 660 - 3,598 281 - 795 - 1,076 '
      'Other income (loss) 281 -795')
P5 = 'Segment results ($ millions) North America EBIT-adjusted margin (5.0)% 3.1% net sales 12,345'


def _pdf(*pages: str) -> bytes:
  doc = fitz.open()
  for t in pages:
    # 한글은 기본 글꼴(Helvetica)에 글리프가 없어 글자층이 빈다 — CJK 내장 글꼴로
    doc.new_page().insert_text((40, 60), t, fontsize=6, fontname='korea' if not t.isascii() else 'helv')
  raw = doc.tobytes()
  doc.close()
  return raw


def _src(*pages: str) -> cs.SourcePages:
  return cs.SourcePages(Content(raw=_pdf(*pages), text='', tables=[]))


def _row(**kw) -> cs.SegRow:
  base = dict(kind='segment', metric='revenue', measure='Net sales', measure_ko='매출', label_raw='North America',
              label_ko='북미', period_grain='quarter', period='2026-Q3', value=12345e6, unit='USD',
              quote='North America net sales 12,345 11,800', page=1, extractor='llm')
  base.update(kw)
  return cs.SegRow(**base)


class ShapeTest(unittest.TestCase):
  def test_ok(self):
    self.assertIsNone(cs.shape_problem(_row()))

  def test_negative_profit_allowed(self):
    self.assertIsNone(cs.shape_problem(_row(metric='profit', measure='EBIT-adjusted', value=-150e6)))

  def test_negative_revenue_rejected(self):
    self.assertEqual(cs.shape_problem(_row(value=-5e6)), 'negative_revenue')

  def test_enums(self):
    self.assertEqual(cs.shape_problem(_row(kind='model')), 'kind:model')
    self.assertEqual(cs.shape_problem(_row(metric='deliveries')), 'metric:deliveries')
    self.assertEqual(cs.shape_problem(_row(unit='units')), 'unit:units')
    self.assertEqual(cs.shape_problem(_row(period_grain='month', period='2026-09')), 'grain:month')
    self.assertEqual(cs.shape_problem(_row(period='2026Q3')), 'period:2026Q3')
    self.assertEqual(cs.shape_problem(_row(measure=' ')), 'empty:measure')

  def test_too_small_amount(self):
    # 증감률·비율을 금액으로 잘못 읽은 꼴('EBIT -5%' → -5) — 부문 금액은 원 단위로 1만을 안 넘을 수 없다
    self.assertEqual(cs.shape_problem(_row(metric='profit', value=-5)), 'too_small')
    self.assertIsNone(cs.shape_problem(_row(metric='profit', value=0)))

  def test_total_labels(self):
    # 걸려야 하는 표본(합계 행 — 쌓으면 두 번 센다)
    for s in ('Total', 'Total automotive', 'Consolidated', '합계', '연결 합계', '총계', 'Group total', 'Eliminations',
              '내부거래 제거', 'Intersegment eliminations', '연결조정', '기타 및 조정', 'Other adjustments'):
      self.assertTrue(cs.is_total_label(s), s)
    # 걸리면 안 되는 표본(진짜 부문·지역 이름)
    for s in ('North America', 'Volkswagen Group China', 'Automotive', 'Financial Services', '차량부문', '금융',
              'Totalenergies JV', 'Rest of World'):
      self.assertFalse(cs.is_total_label(s), s)


class PickPagesTest(unittest.TestCase):
  def test_segment_pages_first(self):
    src = _src(P2, P1, P2, P3)
    self.assertEqual(sorted(cs.pick_pages(src)), [2, 4])

  def test_nothing_scores(self):
    self.assertEqual(cs.pick_pages(_src(P2, P2)), [])

  def test_cap(self):
    src = _src(*([P1] * 9))
    self.assertEqual(len(cs.pick_pages(src)), cs.MAX_PAGES)

  def test_score_samples(self):
    # 걸려야 하는 표본 — 실제 공시 꼴
    for s in ('Segment results EBIT-adjusted GMNA 3,592 2,506 GMI 445 120 Cruise (300) (400)',
              'Adjusted operating income by segment North America 1,234 1,100 Enlarged Europe 567 (20) Middle East & Africa 89 70',
              'Operating result Volkswagen Passenger Cars 1,234 Škoda 456 SEAT/CUPRA 78 Audi 900',
              '부문별 매출액 및 영업이익 차량 350,000 25,000 금융 40,000 3,000 기타 5,000 200',
              '지역별 매출 국내 120,000 북미 230,000 유럽 90,000 아시아 40,000',
              'Net sales by market North America 120 Europe 100 Asia 80 Africa 40'):
      self.assertGreater(cs.page_score(s), 0, s)
    # 걸리면 안 되는 표본 — 숫자가 없거나 실적 낱말이 없는 쪽
    for s in (P2, 'Deliveries by region North America 357 Europe 588 China 95',
              'Segment overview: we operate two segments, Automotive and Financial Services.'):
      self.assertEqual(cs.page_score(s), 0, s)


class VerifyTest(unittest.TestCase):
  def setUp(self):
    self.src = _src(P1, P3)

  def test_ok(self):
    self.assertEqual(cs.verify(_row(), self.src), (True, 'ok'))

  def test_negative_profit_in_parens(self):
    r = _row(metric='profit', measure='EBIT-adjusted', label_raw='International', label_ko='해외', value=-150e6,
             quote='International net sales 2,100 2,050 EBIT-adjusted (150) 40')
    self.assertEqual(cs.verify(r, self.src), (True, 'ok'))

  def test_sign_flipped_rejected(self):
    r = _row(metric='profit', measure='EBIT-adjusted', label_raw='International', label_ko='해외', value=150e6,
             quote='International net sales 2,100 2,050 EBIT-adjusted (150) 40')
    self.assertFalse(cs.verify(r, self.src)[0])

  def test_korean_triangle_negative(self):
    r = _row(metric='profit', measure='영업이익', measure_ko='영업이익', label_raw='금융부문', label_ko='금융',
             value=-1200e8, unit='KRW', page=2, quote='금융부문 매출액 40,000 영업이익 △1,200')
    self.assertEqual(cs.verify(r, self.src), (True, 'ok'))

  def test_total_rejected(self):
    r = _row(label_raw='Total', label_ko='합계')
    self.assertEqual(cs.verify(r, self.src), (False, 'total_label'))

  def test_page_scoped(self):
    self.assertEqual(cs.verify(_row(page=2), self.src)[0], False)

  def test_no_page_on_pdf(self):
    self.assertEqual(cs.verify(_row(page=None), self.src), (False, 'no_page'))

  def test_image_only_for_llm(self):
    r = _row(quote='North America net sales 12,345 11,800', value=13000e6)
    ok, note = cs.verify(r, self.src)
    self.assertFalse(ok)
    self.assertTrue(note.startswith('image_only:'), note)


class VerifyCellTest(unittest.TestCase):
  """최종 검토(2026-12-02) — 빈 칸 '-' 오탐 · % 칸을 금액으로 읽은 행."""

  def test_edgar_empty_cell_dash_not_sign(self):
    src = _src(P4)
    r = _row(metric='profit', measure='Operating income (loss)', label_raw='Acme Financial', label_ko='금융',
             period='2025-Q3', value=795e6, quote='Operating income (loss) 2,938 660 - 3,598 281 - 795 - 1,076')
    self.assertEqual(cs.verify(r, src), (True, 'ok'))

  def test_attached_minus_still_sign(self):
    src = _src(P4)
    r = _row(metric='profit', measure='Other income (loss)', label_raw='Acme Financial', label_ko='금융',
             value=795e6, quote='Other income (loss) 281 -795')
    self.assertFalse(cs.verify(r, src)[0])

  def test_percent_cell_rejected(self):
    src = _src(P5)
    for v in (-5e6, 3.1e6):
      r = _row(metric='profit', measure='EBIT-adjusted margin', value=v,
               quote='North America EBIT-adjusted margin (5.0)% 3.1%')
      self.assertEqual(cs.verify(r, src), (False, 'pct_cell'), v)


class CrossCheckTest(unittest.TestCase):
  """인용 대조는 「숫자가 인용에 있나」만 본다 — 같은 문서 안에서 기간·지표가 엇갈린 꼴을 싸게 거른다(최종 검토)."""

  def test_same_value_two_periods(self):
    a, b = _row(period='2026-Q3'), _row(period='2025-Q3')
    c = _row(label_raw='Europe', label_ko='유럽', value=2100e6, quote='Europe 2,100', metric='profit', measure='EBIT')
    out = cs.cross_check([(a, True, 'ok'), (b, True, 'ok'), (c, True, 'ok')])
    self.assertEqual([(ok, n) for _, ok, n in out],
                     [(False, 'dup_across_periods'), (False, 'dup_across_periods'), (True, 'ok')])

  def test_partial_revenue_group_dropped(self):
    """같은 문서·기간 매출 묶음에서 하나라도 떨어지면 남은 것도 뺀다 — 일부 부문만으로 쌓인 막대가 전체 매출처럼 보인다
    (2026-12-02 실데이터: 포르쉐 2024 금융서비스만 · 모비스 2026 분기). 합계 줄은 원래 빠지니 예외 · 이익 표는 줄별이라 둔다."""
    na = _row()
    eu = _row(label_raw='Europe', label_ko='유럽', value=2100e6)
    other_q = _row(label_raw='Europe', label_ko='유럽', period='2026-Q2', value=1900e6)
    prof = _row(label_raw='Europe', label_ko='유럽', metric='profit', measure='EBIT', value=150e6)
    out = cs.cross_check([(na, False, 'image_only:x'), (eu, True, 'ok'), (other_q, True, 'ok'), (prof, True, 'ok')])
    self.assertEqual([(ok, n) for _, ok, n in out],
                     [(False, 'image_only:x'), (False, 'partial_group'), (True, 'ok'), (True, 'ok')])
    total = _row(label_raw='Total', label_ko='합계', value=14445e6)
    out = cs.cross_check([(total, False, 'total_label'), (eu, True, 'ok')])
    self.assertEqual(out[1][1:], (True, 'ok'))

  def test_profit_equals_revenue(self):
    rev = _row()
    prof = _row(metric='profit', measure='EBIT-adjusted')
    out = cs.cross_check([(rev, True, 'ok'), (prof, True, 'ok')])
    self.assertEqual([(ok, n) for _, ok, n in out], [(True, 'ok'), (False, 'profit_eq_revenue')])

  def test_distinct_values_untouched(self):
    rows = [(_row(period='2026-Q3'), True, 'ok'), (_row(period='2025-Q3', value=11800e6), True, 'ok')]
    self.assertEqual(cs.cross_check(rows), rows)


class RowsFileTest(unittest.TestCase):
  """직접 읽기(--from-json) — 세션 에이전트가 쓴 rows.json 읽기(사용자 지시 2026-12-02 「API 그만쓰고 너가 직접 해」)."""

  def test_missing_file_is_none(self):
    import tempfile
    import collect_customer_segments as cli
    with tempfile.TemporaryDirectory() as td:
      self.assertIsNone(cli._rows_file(td, 'ACME', 7))   # 없으면 표식 없이 건너뛴다

  def test_bad_rows_dropped_and_counted(self):
    import json, tempfile
    from dataclasses import asdict
    import collect_customer_segments as cli
    good = {k: v for k, v in asdict(_row()).items() if k != 'extractor'}
    with tempfile.TemporaryDirectory() as td:
      d = pathlib.Path(td) / 'ACME' / '7'
      d.mkdir(parents=True)
      (d / 'rows.json').write_text(json.dumps({'rows': [good, {'kind': 'segment'}]}), encoding='utf-8')
      rows, bad = cli._rows_file(td, 'ACME', 7)
      self.assertEqual((len(rows), bad, rows[0].extractor), (1, 1, 'llm'))
      (d / 'rows.json').write_text(json.dumps([good]), encoding='utf-8')   # 배열만 써도 받는다
      self.assertEqual(len(cli._rows_file(td, 'ACME', 7)[0]), 1)


class LargePdfTest(unittest.TestCase):
  def test_path_only_content(self):
    # 50MB 넘는 PDF 는 raw 없이 임시 파일 경로만 온다(summarize_customer_docs.LargePdf)
    import tempfile, os
    with tempfile.TemporaryDirectory() as td:
      path = os.path.join(td, 'doc.pdf')
      pathlib.Path(path).write_bytes(_pdf(P2, P1))
      big = type('LargePdf', (), {'path': path, 'raw': None, 'text': '', 'tables': []})()
      src = cs.source_pages(big)
      self.assertTrue(src.is_pdf)
      self.assertEqual(cs.pick_pages(src), [2])


class PayloadTest(unittest.TestCase):
  def test_dedupe_keeps_verified(self):
    doc = {'id': 7, 'company_id': 'c', 'published_at': '2026-10-28'}
    a, b = _row(), _row()
    out, conflicts = cs.payloads(doc, [(a, False, 'x'), (b, True, 'ok')])
    self.assertEqual((len(out), conflicts, out[0]['verified']), (1, 0, True))
    self.assertEqual(out[0]['document_id'], 7)
    self.assertNotIn('second_value', out[0])

  def test_currencies_kept_apart(self):
    # 같은 문서가 같은 칸을 두 통화로 공시(현지 통화 + 달러 환산) — 한쪽이 지워지면 안 된다
    doc = {'id': 7, 'company_id': 'c', 'published_at': '2026-10-28'}
    a, b = _row(unit='VND', value=5e12), _row(unit='USD', value=2e8)
    out, conflicts = cs.payloads(doc, [(a, True, 'ok'), (b, True, 'ok')])
    self.assertEqual((len(out), conflicts), (2, 0))

  def test_unstorable_shape_dropped(self):
    # DB CHECK(종류·지표·통화·꼴)에 걸리거나 숫자가 아닌 행은 넣지 않는다 — 한 행 때문에 문서 전체 insert 가 깨지지 않게
    doc = {'id': 7, 'company_id': 'c', 'published_at': '2026-10-28'}
    bad = [(_row(kind='model'), False, 'shape:kind:model'), (_row(value='n/a'), False, 'shape:value'),
           (_row(quote=None), False, 'shape:empty:quote')]
    keep = (_row(value=-5e6), False, 'shape:negative_revenue')
    out, _ = cs.payloads(doc, [*bad, keep])
    self.assertEqual([o['verify_note'] for o in out], ['shape:negative_revenue'])

  def test_measures_kept_apart(self):
    doc = {'id': 7, 'company_id': 'c', 'published_at': '2026-10-28'}
    a = _row(metric='profit', measure='Operating income', value=1e6)
    b = _row(metric='profit', measure='Adjusted operating income', value=2e6)
    out, _ = cs.payloads(doc, [(a, True, 'ok'), (b, True, 'ok')])
    self.assertEqual(len(out), 2)


if __name__ == '__main__':
  unittest.main()
