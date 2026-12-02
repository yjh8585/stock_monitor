"""lib/llm_segments.py 시험 — 부문·지역별 매출·이익 API 읽기. 실호출 0 — 가짜 클라이언트만. 가짜 회사 이름만 쓴다.

실행:
  PYTHONIOENCODING=utf-8 scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_llm_segments.py -q
"""
import json
import pathlib
import sys
import unittest
from types import SimpleNamespace as N

_SCRIPTS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_SCRIPTS))

import fitz  # noqa: E402

from customer_parsers.base import Content  # noqa: E402
from lib import customer_segments as cs  # noqa: E402
from lib import llm_segments as ls  # noqa: E402
from lib.llm_guidance import Incomplete  # noqa: E402

P1 = ('Acme Motors segment results ($ millions) Q3 2026 Q3 2025 North America net sales 12,345 11,800 '
      'EBIT-adjusted 1,234 1,100 International net sales 2,100 2,050 EBIT-adjusted (150) 40')
DOC = {'id': 7, 'company_id': 'c-1', 'doc_type': 'presentation', 'title': 'Acme Q3 2026', 'published_at': '2026-10-28'}


def _pdf(*pages: str) -> bytes:
  doc = fitz.open()
  for t in pages:
    doc.new_page().insert_text((40, 60), t, fontsize=6)
  raw = doc.tobytes()
  doc.close()
  return raw


class FakeLLM:
  def __init__(self, payload, stop='end_turn', usage=(1200, 300)):
    self.calls = []
    body = json.dumps(payload) if not isinstance(payload, str) else payload

    def create(**kw):
      self.calls.append(kw)
      return N(stop_reason=stop, usage=N(input_tokens=usage[0], output_tokens=usage[1]),
               content=[N(type='thinking', text=''), N(type='text', text=body)])
    self.messages = N(create=create)


def _row(**kw):
  base = {'kind': 'segment', 'metric': 'profit', 'measure': 'EBIT-adjusted', 'measure_ko': '조정 EBIT',
          'label_raw': 'International', 'label_ko': '해외', 'period_grain': 'quarter', 'period': '2026-Q3',
          'value': -150e6, 'unit': 'USD', 'quote': 'International net sales 2,100 2,050 EBIT-adjusted (150) 40',
          'page': 2, 'definition': None}
  base.update(kw)
  return base


class MessageTest(unittest.TestCase):
  def test_only_picked_pages(self):
    raw = _pdf('cover page', P1, 'appendix', 'safe harbor')
    content = Content(text='', tables=[], raw=raw)
    src = cs.source_pages(content)
    blocks = ls.build_content(DOC, 'ACME', src, [2], raw)
    self.assertEqual(sum(1 for b in blocks if b['type'] == 'image'), 1)
    text = '\n'.join(b['text'] for b in blocks if b['type'] == 'text')
    self.assertIn('p.2 글자층', text)
    self.assertNotIn('appendix', text)

  def test_non_pdf_body(self):
    content = Content(text='Segment results ' + 'x' * 200_000, tables=[], raw=b'<html>')
    blocks = ls.build_content(DOC, 'ACME', cs.source_pages(content), [], content.raw)
    self.assertEqual([b['type'] for b in blocks], ['text', 'text'])
    self.assertLessEqual(len(blocks[1]['text']), ls.MAX_CHARS + 50)

  def test_schema_matches_checker(self):
    # 지시문 스키마의 열거값이 검사기 목록과 같아야 한다 — 한쪽만 바꾸면 스키마가 낸 행이 검사에서 전부 떨어진다
    props = ls.SCHEMA['properties']['rows']['items']['properties']
    self.assertEqual(tuple(props['kind']['enum']), cs.KINDS)
    self.assertEqual(tuple(props['metric']['enum']), cs.METRICS)
    self.assertEqual(tuple(props['unit']['enum']), cs.UNITS)
    self.assertEqual(tuple(props['period_grain']['enum']), cs.GRAINS)


class ReadTest(unittest.TestCase):
  def setUp(self):
    raw = _pdf('cover', P1)
    self.raw = raw
    self.src = cs.source_pages(Content(text='', tables=[], raw=raw))

  def test_rows_verified_with_negative_profit(self):
    llm = FakeLLM({'rows': [_row(), _row(label_raw='Total', label_ko='합계', value=1084e6)]})
    rows, tok = ls.read_document(llm, DOC, 'ACME', self.src, [2], self.raw)
    self.assertEqual(tok, (1200, 300))
    self.assertTrue(all(r.extractor == 'llm' for r in rows))
    verdicts = [cs.verify(r, self.src) for r in rows]
    self.assertEqual(verdicts[0], (True, 'ok'))
    self.assertEqual(verdicts[1], (False, 'total_label'))
    self.assertIn('rows', llm.calls[0]['output_config']['format']['schema']['properties'])

  def test_bad_row_dropped(self):
    bad = _row()
    del bad['measure']
    rows, _ = ls.read_document(FakeLLM({'rows': [bad, _row()]}), DOC, 'ACME', self.src, [2], self.raw)
    self.assertEqual(len(rows), 1)

  def test_incomplete_raises(self):
    with self.assertRaises(Incomplete):
      ls.read_document(FakeLLM({'rows': []}, stop='max_tokens'), DOC, 'ACME', self.src, [2], self.raw)


if __name__ == '__main__':
  unittest.main()
