"""lib/ir_lists.py 시험 — 회사별 IR 목록 «응답 → 행» 순수 함수 + 날짜 채우기 + GM 시험 판정 + 수집기 연결(네트워크·DB 없음).

픽스처 = 2026-11-09 실물 응답을 잘라 둔 것(fixtures/ir_lists/). 회사마다 MUST_HIT(반드시 나와야 할 행)와
MUST_MISS(홍보 글 등 — 버려져야 할 제목)를 둔다. 매칭이 죽어도 「0건」은 화면에서 정상처럼 보여 양방향으로 박는다.

실행:
  PYTHONIOENCODING=utf-8 scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_ir_lists.py -q
"""
import importlib.util
import json
import pathlib
import sys
import unicodedata
import unittest
from datetime import date
from unittest.mock import MagicMock, patch

import requests

_SCRIPTS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_SCRIPTS))

from lib import ir_lists as L  # noqa: E402

FIX = pathlib.Path(__file__).resolve().parent / 'fixtures' / 'ir_lists'
_ROW_KEYS = {'source', 'source_id', 'doc_type', 'form', 'items', 'title', 'url', 'published_at'}
_DOC_TYPES = {'earnings_release', 'presentation', 'shareholder_letter', 'periodic', 'current_report', 'prelim_results',
              'sales_release', 'guidance', 'ir_event', 'fact_sheet', 'investor_day', 'other'}  # DB CHECK 와 같음


def _text(name: str) -> str:
  return (FIX / name).read_text(encoding='utf-8')


def _json(name: str):
  return json.loads(_text(name))


def _rows(company: str) -> list[dict]:
  if company == 'vw':  # RSS 는 어댑터처럼 바이트로
    return L.parse_vw((FIX / 'vw_rss.xml').read_bytes(), _text('vw_results.html'), _text('vw_adhoc.html'),
                      _text('vw_deliveries.html'), _json('vw_gallery.json'))
  if company == 'porsche':
    return L.parse_porsche_all(_json('porsche_feed.json'), _text('porsche_reports.html'))
  if company == 'polaris':
    return L.parse_polaris(_json('polaris_reports.json')['GetFinancialReportListResult'],
                           _json('polaris_events.json')['GetEventListResult'])
  if company == 'hyundai':
    return L.parse_hyundai(_json('hyundai_2026.json'), 2026)
  if company == 'kia':
    return L.parse_kia(_json('kia_2026.json'))
  if company == 'mobis':
    return L.parse_mobis(_text('mobis_2026.html'))
  if company == 'hyundai_cid':  # CID 목록 + 연도별 과거 IR 이벤트(행사일) — 2026-11-11 실물
    fx = _json('hyundai_ceo_investor_day.json')
    return L.parse_hyundai_cid(fx['cid'], L.hyundai_cid_dates(list(fx['events'].values())))
  if company == 'kia_cid':  # IR 활동 2026·2025 쪽 전부
    return [r for pages in _json('kia_ir_activity.json').values() for p in pages for r in L.parse_kia_cid(p)]
  if company == 'mobis_script':
    return L.parse_mobis_script(_text('mobis_en_performance.html'))
  if company == 'kgm':
    return L.parse_kgm(_json('kgm_dataroom.json'))
  if company == 'vinfast':  # 회사 소개 자료 날짜 = PDF 만든 날(2026-11-10 실물 메타데이터)
    return L.parse_vinfast(_text('vinfast_reports.html'), _text('vinfast_mobility_day.html'), '2026-11-09')
  if company == 'rivian':
    nd = _json('rivian_next_data.json')
    return L.parse_rivian(nd['investors'], nd['events'])
  if company == 'gm':  # 분기 실적 묶음 + Q3 2026 판매 상세(판매 목록 날짜 2026-10-01) — 2026-11-11 실물
    return L.parse_gm(_text('gm_quarterly_results.html'), [(_text('gm_sales_detail.html'), '2026-10-01')])
  raise KeyError(company)


# (제목 일부, doc_type, published_at) — published_at None 이면 `_quarter` 로 나와야 한다(수집기가 DART 로 채운다)
MUST_HIT = {
  'vw': [
    # 요약서 예시는 2026-10-30 이었으나 RSS 실물 pubDate 는 「Thu, 29 Oct 2026」 — 실물을 따른다
    ('Volkswagen Group: Nine-month results underline urgent need for action', 'earnings_release', '2026-10-29'),
    ('Volkswagen Group delivers 6 million vehicles through September', 'sales_release', '2026-10-12'),
    ('Volkswagen AG updates its forecast for fiscal year 2026', 'guidance', '2026-09-18'),
    # 제목에 results 가 없지만 실적 행렬의 Q1 보도자료 — 행렬이 종류를 정한다
    ('First Quarter: Volkswagen Group makes progress', 'earnings_release', '2026-04-30'),
    ('Presentation 2026 Q3', 'presentation', '2026-10-29'),
    ('Interim Report / Annual Report 2026 Q3', 'periodic', '2026-10-29'),
    ('Presentation 2025 Q4', 'presentation', '2026-03-10'),  # AMC 열 = 전년 연간
    # 발표자료 갤러리(2026-11-10 실물) — 타일 날짜 그대로
    ('Volkswagen Group 9M Roadshow Presentation', 'presentation', '2026-11-05'),
    ('Volkswagen Group 9M 2026 Pre-Close Call', 'presentation', '2026-10-13'),
    ('China Investor Update 2026 - China Product Strategy', 'investor_day', '2026-04-23'),
    ('Bridge to 2030 Targets', 'investor_day', '2026-10-12'),
    ('Battery Strategy Europe', 'investor_day', '2026-10-12'),  # 제목엔 목표 낱말이 없다 — 같은 날 목표 발표로 묶는다
    ('Volkswagen Group Factbook 2026', 'fact_sheet', '2026-05-05'),
    # 1분기 인도 보도자료 — 제목에 deliver 가 없다. 인도 표 페이지의 같은 날 표가 근거
    ('Volkswagen Group maintains stable market share in declining global market in Q1', 'sales_release', '2026-04-13'),
  ],
  'porsche': [
    ('Porsche AG systematically implements its strategic realignment', 'earnings_release', '2026-10-27'),
    ('Porsche delivers 178,532 cars worldwide', 'sales_release', '2026-10-09'),
    ('Expected decline in sales due to limited product availability', 'sales_release', '2026-04-10'),  # 1분기 인도
    ('Porsche delivers 279,449 sports cars', 'sales_release', '2026-01-16'),  # EQS-Media
    ('Porsche completes sale of its stakes in Bugatti Rimac', 'guidance', '2026-09-09'),  # 전망 상향이 일반 뉴스로
    # 보고서 표(열 = 분기 · 날짜 없음) — 같은 분기 EQS 실적 보도일
    ('Fact Sheet Q4 & Full Year 2025', 'fact_sheet', '2026-03-11'),
    ('Presentation Q3 2026', 'presentation', '2026-10-27'),
    ('Pre-Close Call Presentation Q3 2026', 'presentation', '2026-10-27'),
    ('Presentation H1 2026', 'presentation', None),  # 피드 픽스처에 2분기 실적 보도가 없다 → 보류
    ('Capital Markets Day 2026', 'investor_day', '2026-10-07'),
  ],
  'polaris': [
    ('Third Quarter 2026 Presentation', 'presentation', '2026-10-27'),
    ('Fourth Quarter 2025 Presentation', 'presentation', '2026-01-27'),
    ('Polaris Presents at Raymond James Conference', 'investor_day', '2026-03-03'),
  ],
  'hyundai': [
    ('2026년 3분기 가이던스 자료', 'guidance', None),
    ('2026년 3분기 경영실적 발표자료', 'presentation', None),
  ],
  'kia': [('2026년 3분기 경영실적', 'presentation', '2026-10-30')],
  'mobis': [('2026년 3분기 경영실적', 'presentation', None)],
  # 날짜 = 같은 해 과거 IR 이벤트의 「CEO Investor Day」 행사일(CID 목록엔 행사일 칸이 없다 · createDate 는 올린 날)
  'hyundai_cid': [
    ('2026년 CEO Investor Day', 'investor_day', '2026-08-26'),
    ('2025년 CEO Investor Day', 'investor_day', '2025-09-18'),
    ('2024년 CEO Investor Day', 'investor_day', '2024-08-28'),
    ('2023년 CEO Investor Day', 'investor_day', '2023-06-20'),
    ('2022년 CEO Investor Day', 'investor_day', '2022-03-02'),
    ('2020년 CEO Investor Day', 'investor_day', '2020-12-10'),
  ],
  # 날짜 = 행사일(periodStart) — 공지 시각(publicatedAt 2024-03-29)이 아니다
  'kia_cid': [
    ('[KOR] 2026 Kia CEO Investor Day', 'investor_day', '2026-04-09'),
    ('2025년 기아 CEO Investor Day Presentation (KR)', 'investor_day', '2025-04-09'),
    ('2025년 기아 CEO Investor Day Transcript (KR)', 'investor_day', '2025-04-09'),
  ],
  'mobis_script': [
    ('2026 3Q Business Results Script', 'presentation', None),
    ('2026 2Q Business Results Script', 'presentation', None),
  ],
  'kgm': [
    ('2025년 3분기 경영실적 발표 - (2025.10.29)', 'presentation', '2025-10-29'),  # 제목 날짜 > 올린 날(2025-12-01)
    ('2025년 3분기 경영실적 보도자료', 'earnings_release', '2025-10-30'),  # 연도 없는 제목엔 묶음 연도를 붙인다
    # 제목 날짜 없음 + 2026 보도자료 없음 → 보류(올린 날 2026-04-24 를 쓰지 않는다)
    ('2026년 1분기 경영실적', 'presentation', None),
    ('2026년 2분기 경영실적', 'presentation', None),
  ],
  # 2026-11-10 실물. 분기 보고서는 날짜 칸이 없다 → EDGAR 실적 문서 접수일(wait='edgar')
  'vinfast': [
    ('VinFast Earnings Report Q2/2026', 'shareholder_letter', None),
    ('VinFast Earnings Report Q4/2025', 'shareholder_letter', None),
    ('VinFast Corporate Presentation (2026.11.-corporate-presentation)', 'presentation', '2026-11-09'),
    ('VinFast 2025 Mobility Day Presentation', 'investor_day', '2025-11-10'),  # 제목 연도 + 날짜 칸 11/10
  ],
  'rivian': [
    ('Rivian Q3 2026 Shareholder Presentation', 'shareholder_letter', None),
    ('Rivian Q4 2025 Shareholder Letter', 'shareholder_letter', None),  # 「Q4 & Full Year」 블록
    ('Inaugural Autonomy & AI Day (Presentation)', 'investor_day', '2025-12-11'),
    ('Rivian 2024 Investor Day (Presentation)', 'investor_day', '2024-06-27'),
    ('Rivian and Volkswagen Group Announce the Launch of their Joint Venture (Shareholder Letter)', 'investor_day',
     '2024-11-12'),  # VW 합작 덱 — 실물 라벨이 「Shareholder Letter」
  ],
  # 덱·서한은 날짜 칸이 TBD·오기(2023 Q3 「October 24 2024」)라 쓰지 않는다 → EDGAR 실적 문서 접수일(wait='edgar')
  'gm': [
    ('GM Q3 2026 Earnings Deck', 'presentation', None),
    ('GM Q3 2026 Shareholder Letter', 'shareholder_letter', None),
    ('GM Q4 2025 Earnings Deck', 'presentation', None),
    ('GM Q2 2022 Earnings Deck', 'presentation', None),  # 서한·덱이 같은 파일(사이트 오류) — 덱 한 행
    ('GM U.S. Deliveries Q3 2026', 'sales_release', '2026-10-01'),  # 날짜 = 판매 목록의 보도일
  ],
}

MUST_MISS = {
  # 홍보 글 · 갤러리의 실적 콜 발표자료(실적 행렬의 'Presentation 2026 Q3' 와 같은 문서 — 하나로)
  'vw': ['Automated vehicle logistics put to the test', '9M 2026 Investor, Analyst and Media Call'],
  'porsche': ['Porsche Mission S', 'Preliminary announcement of the publication',  # 홍보 · EQS-AFR
              'Porsche sells MHP', 'Possible changes in the Executive Board',  # 매각(인도 낱말만) · 인사 ad-hoc
              'Icons of Porsche'],  # 다른 탭(날짜 없는 행사 자료)
  'polaris': ['Annual Meeting', 'Press Release', 'Transcript'],
  'hyundai': ['4분기'],  # isUpcoming — 파일 없음
  'kia': ['AOD', '판매실적', '지역별수출실적'],
  'mobis': ['웹캐스트'],
  'hyundai_cid': ['Invetor'],  # contentsTitle 칸(오타 실물)은 제목에 쓰지 않는다
  # 영문판(INT)은 국문판과 같은 자료 · 컨퍼런스·NDR·실적·CID 후속 콜은 이번 범위 밖
  'kia_cid': ['(INT)', '경영실적', 'CLSA', 'NDR', '후속'],
  'mobis_script': ['1Q', 'Material'],  # 1Q26 이전 분기는 Script 가 없다 · 영문 실적 PDF(Material)는 받지 않는다
  'kgm': ['판매실적', '영업보고서'],
  'vinfast': ['Webcast', 'Newsletter', 'Takeaway', 'Earnings Report Q1/2024 (Restated)'],  # 증권사 리포트는 VinFastTest
  'rivian': ['Impact', 'Supplier', 'Proxy', 'Letter to Shareholders', 'Annual Meeting', 'Barclays', 'Webcast',
             'Investor Call'],  # 실물 Investor Call 의 「Shareholder letter」 는 URL 없는 내부 링크
  # Earnings Release = EDGAR 99.1 과 같은 문서 · 판매 보도·중국 판매는 서술형 · 2022 Q2 서한은 덱과 같은 파일
  'gm': ['Earnings Release', 'Sales Release', 'China', 'GM Q2 2022 Shareholder Letter'],
}


class MustHitMissTest(unittest.TestCase):
  def test_must_hit(self):
    for company, hits in MUST_HIT.items():
      rows = _rows(company)
      for title, doc_type, published in hits:
        with self.subTest(company=company, title=title):
          found = [r for r in rows if title in r['title']]
          self.assertTrue(found, f'{company}: {title} 없음')
          self.assertEqual(found[0]['doc_type'], doc_type)
          self.assertEqual(found[0]['published_at'], published)
          if published is None:
            self.assertRegex(found[0]['_quarter'], r'^\d{4}-Q[1-4]$')

  def test_must_miss(self):
    for company, misses in MUST_MISS.items():
      titles = [r['title'] for r in _rows(company)]
      for m in misses:
        with self.subTest(company=company, miss=m):
          self.assertFalse([t for t in titles if m in t], f'{company}: 버려야 할 {m} 이 나왔다')

  def test_row_shape(self):
    """customer_documents 칸만(+ 수집기가 지우는 _quarter·_wait) · 파싱 상태 칸 금지 · doc_type 은 DB CHECK 안."""
    for company in MUST_HIT:
      for r in _rows(company):
        with self.subTest(company=company, source_id=r['source_id']):
          self.assertEqual(set(r) - {'_quarter', '_wait'}, _ROW_KEYS)
          self.assertEqual(r['source'], 'ir')
          self.assertIn(r['doc_type'], _DOC_TYPES)
          self.assertTrue(r['url'].startswith('https://'))
          self.assertNotIn('?', r['source_id'])
          self.assertEqual(r['source_id'], L.ir_source_id(r['url']))  # 키는 한 함수에서만
          self.assertTrue(r['title'])
          self.assertEqual(r['title'], unicodedata.normalize('NFC', r['title']))  # 기아 2·3분기 제목이 NFD 실물
      ids = [r['source_id'] for r in _rows(company)]
      self.assertEqual(len(ids), len(set(ids)), f'{company}: source_id 중복')


class VwTest(unittest.TestCase):
  def test_rss_and_matrix_merge_into_one(self):
    """같은 보도자료가 RSS·행렬 둘 다에 있다 — source_id(URL 경로)로 하나."""
    rows = [r for r in _rows('vw') if r['source_id'].endswith('-20799')]
    self.assertEqual(len(rows), 1)
    self.assertEqual(rows[0]['form'], 'financial-results')

  def test_matrix_cell_without_rss_date_waits_for_quarter(self):
    """RSS(약 2년)에 없는 열은 날짜를 지어내지 않고 _quarter 로 낸다 — 수집기가 범위 밖으로 거른다."""
    row = next(r for r in _rows('vw') if r['title'] == 'Press Release 2025 Q1')
    self.assertIsNone(row['published_at'])
    self.assertEqual((row['_quarter'], row['_wait']), ('2025-Q1', 'rss'))

  # 2026-11-11 실물 꼴 — 2026·2025 머리는 h2, 2024~2019 는 h3(아코디언) · 연도 절 안 표 1개.
  # 두 번째 표(2025 절)는 가정 위반 표본으로 덧붙였다. 마지막 h2 는 연도 절이 아니다.
  _VW_SECTIONS = (
    '<h2 id="financial-results-2025">Financial results 2025</h2>'
    '<table><tr><td>Press Release</td><td><a href="/en/press-releases/a-1">Q1</a></td></tr></table>'
    '<table><tr><td>Presentation Media</td><td><a href="/en/presentations/b-2">H1</a></td></tr></table>'
    '<h3 id="financial-results-2024">Financial results 2024</h3>'
    '<table><tr><td>Press Release</td><td><a href="/en/press-releases/c-3">Q3</a></td></tr></table>'
    '<h2 id="contact">Contact</h2>'
    '<table><tr><td>Press Release</td><td><a href="/en/press-releases/d-4">Q1</a></td></tr></table>')

  def test_results_every_table_in_year_section(self):
    """MUST_HIT: 연도 절의 두 번째 표 · MUST_MISS: h3(2024) 표가 2025 로 붙지 않는다 · 연도 절 밖 표.
    h3 연도는 아직 읽지 않는다(parse_vw_results SHORTCUT — 갤러리 날짜를 밀어내 보류가 된다)."""
    got = {(y, q, url.rsplit('/', 1)[-1]) for y, q, _, _, url in L.parse_vw_results(self._VW_SECTIONS)}
    self.assertEqual(got, {(2025, 'Q1', 'a-1'), (2025, 'Q2', 'b-2')})

  def test_adhoc_results_title_is_earnings_release(self):
    """MUST_HIT: 제목에 results → earnings_release · MUST_MISS: 「as a result」(단수 · 2024-07-09 실물)는 guidance."""
    html = ('<a class="vertical-page-list-item" href="/en/ad-hoc/preliminary-results-fiscal-year-2022-15985">'
            '<time datetime="2023-02-07 21:01:00 +0100"></time>'
            '<div class="vertical-page-list-item--title"> Preliminary results fiscal year 2022 </div></a>'
            '<a class="vertical-page-list-item" href="/en/ad-hoc/support-brussels-18495">'
            '<time datetime="2024-07-09 19:15:00 +0200"></time>'
            '<div class="vertical-page-list-item--title"> Support for information and consultation process at Brussels '
            'site resolved, adjustment of annual forecast as a result and other unplanned expenses in the Group '
            '</div></a>')
    got = {r['title'].split()[0]: r['doc_type'] for r in L.parse_vw_adhoc(html)}
    self.assertEqual(got, {'Preliminary': 'earnings_release', 'Support': 'guidance'})
    self.assertEqual({r['doc_type'] for r in L.parse_vw_adhoc(_text('vw_adhoc.html'))}, {'guidance'})  # 픽스처 4건

  def test_events_only_results(self):
    paths = L.parse_vw_events(_text('vw_events.html'))
    self.assertTrue(paths)
    self.assertTrue(all(p.endswith('/ics') for p in paths))
    self.assertFalse([p for p in paths if 'ubs-european' in p or 'annual-general' in p])

  def test_ics(self):
    self.assertEqual(L.parse_vw_ics(_text('vw_q1_2027.ics')),
                     {'period': '2027-Q1', 'event_date': '2027-04-29',
                      'quote': 'DTSTART;VALUE=DATE:20270429\nSUMMARY:Interim Report January – March 2027'})
    self.assertEqual(L.parse_vw_ics(_text('vw_amc_2027.ics'))['period'], '2026-FY')  # 3월 연차 회견 = 전년 연간
    self.assertEqual(L.parse_vw_ics(_text('vw_h1_2027.ics'))['period'], '2027-Q2')
    self.assertIsNone(L.parse_vw_ics('BEGIN:VEVENT\nDTSTART;VALUE=DATE:20261111\nSUMMARY:UBS Conference\nEND:VEVENT'))

  def test_ics_without_charset_decoded_as_utf8(self):
    """실물 ICS 응답은 charset 이 없다 — .text(Latin-1)로 읽으면 en dash 가 깨져 Q1·Q3 일정이 조용히 빠졌다."""
    def resp(body: bytes, ctype: str) -> requests.Response:
      r = requests.Response()
      r.status_code, r._content, r.headers['Content-Type'] = 200, body, ctype
      r.encoding = requests.utils.get_encoding_from_headers(r.headers)  # 실제 어댑터처럼 — text/* 무 charset = Latin-1
      return r
    pages = {L.VW_EVENTS: resp(_text('vw_events.html').encode('utf-8'), 'text/html; charset=utf-8')}
    ics = (FIX / 'vw_q1_2027.ics').read_bytes()
    with patch.object(L, '_fetch', side_effect=lambda s, url, **kw: pages.get(url) or resp(ics, 'text/calendar')):
      got = L.fetch_vw_dates(MagicMock(), '2026-01-01')
    self.assertTrue(got)
    self.assertTrue(all(d['period'] == '2027-Q1' for d in got))


class VwGalleryTest(unittest.TestCase):
  """발표자료 갤러리 JSON(2026-11-10 실물 · 2026 갤러리 10쪽)."""
  PAGES = _json('vw_gallery.json')

  def _gallery(self) -> list[dict]:
    return [r for p in self.PAGES for r in L.parse_vw_gallery(p)]

  def test_first_page_roadshow(self):
    rows = L.parse_vw_gallery(self.PAGES[0])
    self.assertEqual(len(rows), 3)
    road = next(r for r in rows if 'Roadshow' in r['title'])
    self.assertEqual((road['doc_type'], road['form'], road['published_at']), ('presentation', 'roadshow', '2026-11-05'))
    self.assertTrue(road['url'].startswith('https://uploads.vw-mms.de/') and road['url'].endswith('.pdf?1793883086'))
    self.assertNotIn('?', road['source_id'])  # 쿼리(올린 시각)는 키에 안 쓴다

  def test_china_investor_update_six_are_investor_day(self):
    """Task 13 이 2026-04-23 China Investor Update 6건을 investor_day 로 기대한다."""
    rows = [r for r in self._gallery() if 'China Investor Update' in r['title']]
    self.assertEqual(len(rows), 6)
    self.assertEqual({(r['doc_type'], r['published_at']) for r in rows}, {('investor_day', '2026-04-23')})

  def test_target_event_grouped_by_date(self):
    """2026-10-12 목표 발표 5건 — 제목에 목표 낱말이 없는 3건도 같은 날 행사로 묶는다(merge 단계 · parse_vw)."""
    rows = [r for r in _rows('vw') if r['published_at'] == '2026-10-12' and 'uploads.vw-mms.de' in r['url']]
    self.assertEqual(len(rows), 5)  # 같은 날 RSS 인도 보도자료(sales_release)는 갤러리 밖이라 묶이지 않는다
    self.assertEqual({r['doc_type'] for r in rows}, {'investor_day'})

  def test_kinds(self):
    got = {r['title']: (r['doc_type'], r['form']) for r in self._gallery()}
    self.assertEqual(got['Volkswagen Group 9M 2026 Pre-Close Call'], ('presentation', 'pre-close-call'))
    self.assertEqual(got['Q1 2026 Investor, Analyst and Media Call'], ('presentation', 'earnings-call'))
    self.assertEqual(got['Full Year 2025 Investor & Analyst Call'], ('presentation', 'earnings-call'))
    self.assertEqual(got['Investor and Analyst Call - Future Plan 2030'][0], 'investor_day')  # 실적 콜 아님
    self.assertEqual(got['Volkswagen Group Factbook 2026'], ('fact_sheet', 'factbook'))
    esg = [v for t, v in got.items() if 'Circular Economy' in t]
    self.assertTrue(esg)
    self.assertEqual({v[0] for v in esg}, {'other'})  # ESG 회의 자료 = 나머지(D4)

  def test_earnings_call_merged_into_matrix_row(self):
    """갤러리의 실적 콜 = 실적 행렬의 발표자료와 같은 문서(같은 랜딩 페이지) — 행렬 행 하나만 남는다."""
    rows = _rows('vw')
    self.assertEqual(len([r for r in rows if r['title'] == 'Presentation 2026 Q3']), 1)
    self.assertFalse([r for r in rows if 'Investor, Analyst and Media Call' in r['title']])

  def test_gallery_ids_and_year_pages(self):
    html = _text('vw_presentations.html')
    self.assertEqual(L.vw_gallery_ids(html), ['2177435', '2180176'])
    # 올해 쪽(presentations-15715 · 연도 없는 경로)은 늘 받고, 지난 연도 쪽은 since 의 연도부터
    self.assertEqual(L.vw_presentation_pages(html, '2025-10-06'), ['/en/presentations-2025-20142'])
    self.assertEqual(L.vw_presentation_pages(html, '2026-01-01'), [])

  def test_deliveries_dates(self):
    dates = L.parse_vw_deliveries(_text('vw_deliveries.html'))
    self.assertIn('2026-04-13', dates)
    self.assertIn('2026-10-12', dates)  # 파일명 꼴이 다른 표(20261012_…)도 링크 글의 날짜로
    with self.assertRaises(L.EmptyListError) as cm:
      L.parse_vw_deliveries('<html></html>')
    self.assertEqual(str(cm.exception), 'VW 인도 표 0건')

  def _fake_fetch(self, galleries: dict[str, list[dict]], calls: list):
    """galleries = {갤러리 ID: 쪽들} — 올해 쪽 HTML 에 그 ID 들이 박힌다."""
    def resp(body, content=None):
      r = MagicMock()
      r.text, r.content = body, content if content is not None else body.encode('utf-8')
      return r
    its = {g: iter(pages) for g, pages in galleries.items()}
    main = ''.join(f'<div up-data="{{&quot;url&quot;:&quot;/en/item/galleries/{g}/documents&quot;}}"></div>'
                   for g in galleries)

    def fetch(session, url, **kw):
      calls.append((url, kw))
      if '/item/galleries/' in url:
        r = MagicMock()
        r.json.return_value = next(its[url.split('/item/galleries/')[1].split('/')[0]])
        return r
      return resp({L.VW_RSS: '', L.VW_RESULTS: _text('vw_results.html'), L.VW_ADHOC: _text('vw_adhoc.html'),
                   L.VW_DELIVERIES: _text('vw_deliveries.html'), L.VW_PRESENTATIONS: main}[url],
                  (FIX / 'vw_rss.xml').read_bytes() if url == L.VW_RSS else None)
    return fetch

  def test_fetch_pages_with_accept_json(self):
    calls = []
    pages = [{'html': self.PAGES[0]['html'], 'nextOffset': 3}, {'html': self.PAGES[1]['html'], 'nextOffset': None}]
    with patch.object(L, '_fetch', side_effect=self._fake_fetch({'7': pages}, calls)):
      rows = L.fetch_vw(MagicMock(), '2026-01-01')
    gallery = [(u, kw) for u, kw in calls if '/item/galleries/' in u]
    self.assertEqual([kw['params'] for _, kw in gallery], [{'offset': 0}, {'offset': 3}])
    self.assertTrue(all(kw['headers'] == {'Accept': 'application/json'} for _, kw in gallery))
    self.assertTrue([r for r in rows if r['form'] == 'roadshow'])

  EMPTY = [{'html': '', 'nextOffset': None}]

  def test_one_empty_gallery_passes(self):
    """새해에 올해 쪽 갤러리 하나가 비어도 IR 목록 전체(RSS·행렬·ad-hoc)가 멈추지 않는다 — 다른 갤러리 행은 그대로."""
    galleries = {'7': self.EMPTY, '8': [{'html': self.PAGES[0]['html'], 'nextOffset': None}]}
    with patch.object(L, '_fetch', side_effect=self._fake_fetch(galleries, [])):
      rows = L.fetch_vw(MagicMock(), '2026-01-01')
    self.assertTrue([r for r in rows if r['form'] == 'roadshow'])
    self.assertTrue([r for r in rows if r['form'] == 'ad-hoc'])

  def test_all_galleries_empty_is_error(self):
    with patch.object(L, '_fetch', side_effect=self._fake_fetch({'7': self.EMPTY, '8': self.EMPTY}, [])):
      with self.assertRaises(L.EmptyListError) as cm:
        L.fetch_vw(MagicMock(), '2026-01-01')
    self.assertEqual(str(cm.exception), 'VW 발표자료 갤러리 전체 0건')

  def test_delivery_day_rule_skips_day_with_titled_release(self):
    """그날 제목으로 이미 인도 보도자료(2026-10-12 「delivers 6 million」)가 있으면 같은 날 제목 미판정 글은 홍보 글."""
    extra = (b'<item><title>Volkswagen opens new design studio</title><description></description>'
             b'<pubDate>Mon, 12 Oct 2026 00:00:00 +0000</pubDate>'
             b'<link>https://www.volkswagen-group.com/en/press-releases/new-design-studio-1</link></item></channel>')
    rss = (FIX / 'vw_rss.xml').read_bytes().replace(b'</channel>', extra, 1)
    rows = L.parse_vw(rss, _text('vw_results.html'), _text('vw_adhoc.html'), _text('vw_deliveries.html'),
                      _json('vw_gallery.json'))
    self.assertFalse([r for r in rows if 'new design studio' in r['title']])
    self.assertEqual(next(r for r in rows if 'delivers 6 million' in r['title'])['doc_type'], 'sales_release')


class PorscheReportsTest(unittest.TestCase):
  """보고서·발표자료 표(2026-11-10 실물 · 2026·2025 분기 표 + 행사 탭 2026 표)."""

  def _by_url_end(self, tail: str) -> dict:
    return next(r for r in _rows('porsche') if r['url'].endswith(tail))

  def test_fact_sheet_row_for_task3(self):
    """Task 3 이 doc_type='fact_sheet' · form='fact-sheet-xlsx' 로 고른다."""
    r = self._by_url_end('FY-2025-fact-sheet-porsche-ag.xlsx')
    self.assertEqual((r['doc_type'], r['form'], r['published_at']), ('fact_sheet', 'fact-sheet-xlsx', '2026-03-11'))

  def test_german_folder_is_not_assumed_german(self):
    """FY25 발표자료는 독일어 폴더(results-and-presentations-de) 아래다 — 경로로 언어를 가르지 않는다."""
    r = self._by_url_end('FY25%20Presentation.pdf')
    self.assertIn('results-and-presentations-de', r['url'])
    self.assertEqual((r['doc_type'], r['published_at']), ('presentation', '2026-03-11'))

  def test_pdf_viewer_links_unwrapped(self):
    """뷰어 링크(/pdf-viewer.aspx?src=…)를 그대로 쓰면 ir_source_id 가 쿼리를 버려 전부 한 키로 뭉개진다."""
    rows = L.parse_porsche_reports(_text('porsche_reports.html'))
    self.assertFalse([r for r in rows if 'pdf-viewer' in r['url']])
    self.assertEqual(len({r['source_id'] for r in rows}), len(rows))
    self.assertTrue(all(L.urlsplit(r['url']).netloc == 'investorrelations.porsche.com' for r in rows))  # 뉴스룸 링크 제외

  def test_report_rows_wait_for_feed(self):
    """표 행은 날짜가 없다 — 분기만 실어 내보내고(parse_porsche_reports) 피드 실적 보도일로 채운다(parse_porsche_all)."""
    rows = L.parse_porsche_reports(_text('porsche_reports.html'))
    self.assertTrue(all(r['published_at'] is None and r['_wait'] == 'eqs' for r in rows))
    h1 = self._by_url_end('H1-2026-Presentation.pdf')
    self.assertEqual((h1['_quarter'], h1['_wait']), ('2026-Q2', 'eqs'))
    got, holds = L.resolve_dates([h1], {}, '2026-01-01')
    self.assertEqual((got, holds), ([], {'eqs': 1}))

  def test_forecast_adhoc_does_not_take_report_date(self):
    """최종 검토 — 전망 변경 ad-hoc(제목 Forecast · 본문 실적 세 낱말 없음)이 같은 분기 실적 보도보다 먼저 나와도
    표 행 날짜는 실적 보도일이다."""
    body = '<p>Sales revenue rose. Operating return on sales was 10%. Operating profit fell.</p>'
    payload = {'items': [
      {'_eqs': {'news_type': 'EQS-Ad-hoc'}, 'title': 'Porsche AG: Forecast adjusted', 'url': 'https://x/a',
       'date_published': '2026-07-10T18:00:00Z', 'content_html': '<p>The company adjusts its forecast.</p>'},
      {'_eqs': {'news_type': 'EQS-News'}, 'title': 'Porsche AG: first half', 'url': 'https://x/b',
       'date_published': '2026-07-29T05:00:00Z', 'content_html': body}]}
    rows = L.parse_porsche_all(payload, _text('porsche_reports.html'))
    h1 = next(r for r in rows if r['url'].endswith('H1-2026-Presentation.pdf'))
    self.assertEqual(h1['published_at'], '2026-07-29')
    self.assertEqual(next(r for r in rows if r['url'] == 'https://x/a')['doc_type'], 'earnings_release')  # 목록 분류는 그대로

  def test_cmd_fixed_path(self):
    r = next(r for r in _rows('porsche') if r['doc_type'] == 'investor_day')
    self.assertEqual(r['url'], 'https://investorrelations.porsche.com/~/media/Files/P/porsche-ir/cmd-2026/CapitalMarketsDay2026.pdf')

  def test_empty_table_is_error(self):
    with self.assertRaises(L.EmptyListError) as cm:
      L.parse_porsche_reports('<html></html>')
    self.assertEqual(str(cm.exception), '포르쉐 보고서 표 0건')


class PorscheDatesTest(unittest.TestCase):
  """실적 일정 = EQS-AFR(보고서 공표 예고) 「Report Type: … Date of disclosure: …」 고정 서식(2026-11-11 실물 8건)."""
  AFR = _json('porsche_afr.json')
  # (기간, 공표일, Report Type 원문) — 연간은 1월 공고 → 3월 공표 = 전년 연간
  MUST_HIT = [
    ('2026-Q3', '2026-10-27', 'Quarterly/ Interim statement within the 2nd half-year'),
    ('2026-Q2', '2026-07-29', 'Financial report of the group (half-year/Q2)'),
    ('2026-Q1', '2026-04-29', 'Quarterly/ Interim statement within the 1st half-year'),
    ('2025-FY', '2026-03-11', 'Annual financial report of the group'),  # 한 공고에 두 종류 — 뒤(연결)가 남는다
    ('2025-Q3', '2025-10-24', 'Quarterly/ Interim statement within the 2nd half-year'),
    ('2025-Q2', '2025-07-30', 'Financial report of the group (half-year/Q2)'),
    ('2025-Q1', '2025-04-29', 'Quarterly/ Interim statement within the 1st half-year'),
    ('2024-FY', '2025-03-12', 'Annual financial report of the group'),
  ]

  def test_must_hit(self):
    got = {d['period']: d for d in L.parse_porsche_dates(self.AFR)}
    self.assertEqual(sorted(got), sorted(p for p, _, _ in self.MUST_HIT))
    for period, day, kind in self.MUST_HIT:
      with self.subTest(period=period):
        d = got[period]
        self.assertEqual(d['event_date'], day)
        month, dd, yyyy = date_words(day)
        self.assertEqual(d['quote'], f'Report Type: {kind}\nDate of disclosure: {month} {dd}, {yyyy}')  # 원문 두 줄
        self.assertEqual(d['source'], 'ir')
        self.assertTrue(d['source_ref'])
        self.assertTrue(d['url'].startswith('https://ir-api.eqs.com/'))
        self.assertEqual(set(d), {'period', 'event_date', 'quote', 'source', 'source_ref', 'url'})

  def test_must_miss_non_afr_news(self):
    """AFR 이 아닌 뉴스(실적 보도·인도·ad-hoc)는 일정이 아니다 — 피드 픽스처(AFR 1건 + 뉴스 10건)에서 AFR 1건만."""
    got = L.parse_porsche_dates(_json('porsche_feed.json'))
    self.assertEqual([(d['period'], d['event_date']) for d in got], [('2026-Q3', '2026-10-27')])

  def test_unknown_report_type_stops(self):
    """AFR 인데 Report Type 꼴을 못 읽으면 조용히 빠지지 않고 멈춘다(VW ICS 와 같다)."""
    it = json.loads(json.dumps(self.AFR['items'][0]))
    it['content_html'] = it['content_html'].replace('Quarterly/ Interim statement within the 2nd half-year',
                                                    'Something new')
    with self.assertRaises(L.EmptyListError) as cm:
      L.parse_porsche_dates({'items': [it]})
    self.assertEqual(str(cm.exception), '포르쉐 EQS-AFR 해석 실패')

  def test_no_afr_in_feed_is_error(self):
    """받기 범위(since − 120일 ~ 오늘)엔 분기마다 AFR 이 있다 — 0건이면 피드 구조가 바뀐 것이다."""
    news = [it for it in _json('porsche_feed.json')['items'] if it['_eqs']['news_type'] != 'EQS-AFR']
    with self.assertRaises(L.EmptyListError) as cm:
      L.parse_porsche_dates({'items': news})
    self.assertEqual(str(cm.exception), '포르쉐 EQS-AFR 0건')

  def test_same_period_two_dates_in_one_notice_stops(self):
    """한 공고 안에서 같은 기간(연간 두 종류)인데 날짜가 다르면 고를 근거가 없다 — 조용히 뒤의 것을 쓰지 않고 멈춘다."""
    fy = json.loads(json.dumps(next(it for it in self.AFR['items'] if it['date_published'].startswith('2026-01'))))
    head, sep, tail = fy['content_html'].rpartition('March 11, 2026')  # 마지막(연결 보고서 영어판) 날짜만 바꾼다
    fy['content_html'] = head + 'March 12, 2026' + tail
    with self.assertRaises(L.EmptyListError) as cm:
      L.parse_porsche_dates({'items': [fy]})
    self.assertEqual(str(cm.exception), '포르쉐 EQS-AFR 한 공고에 같은 기간 날짜 둘')

  def test_missing_item_keys_explained(self):
    """게시일·news_id·url 이 빠진 AFR 은 KeyError 가 아니라 설명 문장으로 멈춘다(사유가 상태 표에 그대로 나간다)."""
    for key in ('date_published', 'news_id', 'url'):
      with self.subTest(key=key):
        it = json.loads(json.dumps(self.AFR['items'][0]))
        del it[key]
        with self.assertRaises(L.EmptyListError) as cm:
          L.parse_porsche_dates({'items': [it]})
        self.assertEqual(str(cm.exception), '포르쉐 EQS-AFR 항목에 게시일·news_id·url 이 없다')

  def test_later_notice_wins(self):
    """같은 기간 공고가 둘이면(일정 변경) 나중에 낸 공고의 날짜를 쓴다."""
    old = json.loads(json.dumps(self.AFR['items'][0]))
    new = json.loads(json.dumps(old))
    new['date_published'], new['news_id'] = '2026-10-20T08:00:00Z', 'later'
    new['content_html'] = new['content_html'].replace('October 27, 2026', 'October 28, 2026')
    for items in ([old, new], [new, old]):
      with self.subTest(order=[i['news_id'] for i in items]):
        got = L.parse_porsche_dates({'items': items})
        self.assertEqual([(d['period'], d['event_date'], d['source_ref']) for d in got],
                         [('2026-Q3', '2026-10-28', 'later')])

  def test_fetch_filters_since_without_error(self):
    """받은 AFR 이 있으면 since 로 거른 뒤 0건이어도 오류가 아니다(기간 필터 뒤 0건 ≠ 목록 깨짐)."""
    resp = MagicMock()
    resp.json.return_value = self.AFR
    with patch.object(L, '_fetch', return_value=resp):
      self.assertEqual(sorted(d['period'] for d in L.fetch_porsche_dates(MagicMock(), '2026-07-01')),
                       ['2026-Q2', '2026-Q3'])
      self.assertEqual(L.fetch_porsche_dates(MagicMock(), '2026-11-01'), [])

  def test_registered(self):
    self.assertIs(L.IR_EARNINGS_DATES['P911.DE'], L.fetch_porsche_dates)


def date_words(day: str) -> tuple[str, int, str]:
  """'2026-10-27' → ('October', 27, '2026') — AFR 원문 날짜 꼴."""
  from datetime import date as _d
  d = _d.fromisoformat(day)
  return d.strftime('%B'), d.day, str(d.year)


class NumbersCollectorWantsTest(unittest.TestCase):
  """목록 드라이런은 새 문서를 DB 에 싣지 않는다 — 새 행을 숫자 수집기의 Doc 꼴로 바꿔 wants 를 직접 본다.
  발표자료·행사·VW Factbook 은 대상 밖(pending) · 1분기 인도 보도자료와 포르쉐 팩트시트 XLSX(Task 3)는 대상."""

  def _doc(self, ticker: str, r: dict):
    from customer_parsers.base import Doc
    return Doc(id=0, company_id='x', ticker=ticker, source=r['source'], doc_type=r['doc_type'], form=r['form'],
               items='', title=r['title'], url=r['url'], published_at=r['published_at'] or '', source_id=r['source_id'])

  def test_new_rows(self):
    from customer_parsers import porsche, vw
    for ticker, mod, company in (('VOW3.DE', vw, 'vw'), ('P911.DE', porsche, 'porsche')):
      new = [r for r in _rows(company) if r['doc_type'] in ('presentation', 'investor_day', 'fact_sheet')]
      self.assertTrue(new)
      for r in new:
        with self.subTest(ticker=ticker, title=r['title']):
          want = company == 'porsche' and r['doc_type'] == 'fact_sheet'
          self.assertEqual(mod.wants(self._doc(ticker, r)), want)
    q1 = next(r for r in _rows('vw') if r['title'].startswith('Volkswagen Group maintains stable market share'))
    self.assertTrue(vw.wants(self._doc('VOW3.DE', q1)))

  def test_vinfast_rivian_links_only(self):
    """빈패스트·리비안 IR 문서는 전부 링크만 — 숫자 수집기가 받지 않는다(리비안 180MB·431MB PDF 포함)."""
    from customer_parsers import rivian, vinfast
    for ticker, mod, company in (('VFS', vinfast, 'vinfast'), ('RIVN', rivian, 'rivian')):
      rows = _rows(company)
      self.assertTrue(rows)
      for r in rows:
        with self.subTest(ticker=ticker, title=r['title']):
          self.assertFalse(mod.wants(self._doc(ticker, r)))


class FetchHeadersTest(unittest.TestCase):
  def test_default_headers_unchanged_and_merge(self):
    s = MagicMock()
    L._fetch(s, 'https://a.example/x')
    self.assertEqual(s.request.call_args.kwargs['headers'], {'User-Agent': L.BROWSER_UA})
    L._fetch(s, 'https://a.example/x', headers={'Accept': 'application/json'})
    self.assertEqual(s.request.call_args.kwargs['headers'], {'User-Agent': L.BROWSER_UA, 'Accept': 'application/json'})


class PolarisTest(unittest.TestCase):
  def test_earnings_dates(self):
    dates = {d['period']: d for d in L.parse_polaris_dates(_json('polaris_events.json')['GetEventListResult'])}
    self.assertEqual(dates['2026-Q3']['event_date'], '2026-10-27')
    self.assertEqual(dates['2025-FY']['event_date'], '2026-01-27')  # 「Q4 & FY 2025」 = 연간
    self.assertNotIn('2025-Q4', dates)
    self.assertIn('Q3 2026 Earnings Call', dates['2026-Q3']['quote'])
    self.assertTrue(all(d['source'] == 'ir' for d in dates.values()))

  def test_q4_report_stays_q4_in_documents(self):
    """문서 쪽 분기 키는 Q4 그대로(일정만 FY) — 4분기 발표자료가 4분기 콜 날짜를 받는다."""
    row = next(r for r in _rows('polaris') if 'Fourth Quarter 2025' in r['title'])
    self.assertEqual(row['published_at'], '2026-01-27')

  def test_every_matched_call_event_is_a_call(self):
    """한 분기에 실적 콜 이벤트가 둘이면(다시 듣기 등) 둘 다 콜 — investor_day 로 새지 않고 날짜는 이른 것."""
    events = _json('polaris_events.json')['GetEventListResult']
    replay = {'Title': 'Polaris Q3 2026 Earnings Call Replay', 'StartDate': '10/30/2026 08:00:00', 'EventId': 9999,
              'Attachments': [{'Title': 'Presentation', 'Url': 'https://ir.polaris.com/replay-deck.pdf'}]}
    reports = _json('polaris_reports.json')['GetFinancialReportListResult']
    rows = L.parse_polaris(reports, [replay] + events)  # 늦은 이벤트를 앞에 둬도
    self.assertFalse([r for r in rows if 'Replay' in r['title']])
    dates = {d['period']: d for d in L.parse_polaris_dates([replay] + events)}
    self.assertEqual(dates['2026-Q3']['event_date'], '2026-10-27')
    q3 = next(r for r in rows if 'Third Quarter 2026' in r['title'])
    self.assertEqual(q3['published_at'], '2026-10-27')

  def test_api_key_is_documented_public(self):
    """공개 키라는 주석이 상수 옆에 있어야 한다(비밀로 오해해 .env 로 옮기거나, 반대로 다른 키를 박지 않게)."""
    src = (pathlib.Path(L.__file__)).read_text(encoding='utf-8')
    self.assertIn('공개 키', src[:src.index('PII_Q4_API_KEY =')])


class DatesTest(unittest.TestCase):
  PRELIMS = [
    {'title': '연결재무제표기준영업(잠정)실적(공정공시)', 'published_at': '2026-10-29'},
    {'title': '영업(잠정)실적(공정공시)', 'published_at': '2026-11-02'},  # 월 판매 — 분기 실적 아님
    {'title': '[기재정정]연결재무제표기준영업(잠정)실적(공정공시)', 'published_at': '2026-10-30'},
    {'title': '연결재무제표기준영업(잠정)실적(공정공시)', 'published_at': '2026-01-29'},
  ]

  def test_quarter_dates_consolidated_only_and_earliest(self):
    self.assertEqual(L.quarter_dates(self.PRELIMS), {'2026-Q3': '2026-10-29', '2025-Q4': '2026-01-29'})

  def test_resolve_fills_holds_and_drops(self):
    rows = _rows('hyundai')  # 2026 Q1·Q2·Q3 발표자료 + Q3 가이던스 — 전부 _quarter
    got, held = L.resolve_dates(rows, L.quarter_dates(self.PRELIMS), '2026-01-01')
    self.assertEqual({r['title']: r['published_at'] for r in got},
                     {'2026년 3분기 경영실적 발표자료': '2026-10-29', '2026년 3분기 가이던스 자료': '2026-10-29'})
    self.assertEqual(held, {'dart': 2})  # Q1·Q2 = DART 날짜 없음 → 버리지 않고 보류로 센다
    self.assertTrue(all('_quarter' not in r and '_wait' not in r for r in got))
    self.assertTrue(all('_quarter' in r for r in rows))  # 입력은 바꾸지 않는다

  def test_resolve_old_quarter_is_out_of_range_not_held(self):
    rows = [L._row('presentation', 'x', 'https://a.example/x.pdf', None, 'f', quarter='2024-Q1')]
    self.assertEqual(L.resolve_dates(rows, {}, '2025-10-01'), ([], {}))

  def test_resolve_since_filter(self):
    rows = [L._row('presentation', 'x', 'https://a.example/x.pdf', '2025-01-01', 'f')]
    self.assertEqual(L.resolve_dates(rows, {}, '2025-06-01'), ([], {}))

  def test_resolve_only_dart_wait_reads_dart(self):
    """RSS·콜·EQS 를 기다리는 행은 DART 날짜로 채우지 않는다(근거가 다른 날짜를 섞지 않는다)."""
    rows = [L._row('presentation', 'x', 'https://a.example/x.pdf', None, 'f', quarter='2026-Q3', wait='rss')]
    self.assertEqual(L.resolve_dates(rows, {'2026-Q3': '2026-10-29'}, '2026-01-01'), ([], {'rss': 1}))

  def test_resolve_counts_rows_without_quarter_or_date(self):
    """분기도 날짜도 없는 행 = 안 풀리는 «날짜 없음» — 기다리는 보류와 따로 센다."""
    rows = [L._row('presentation', 'x', 'https://a.example/x.pdf', None, 'f')]
    self.assertEqual(L.resolve_dates(rows, {}, '2026-01-01'), ([], {L.NO_DATE: 1}))
    self.assertEqual(set(L.HOLD_REASONS), {'dart', 'rss', 'call', 'eqs', 'edgar'})

  def test_correction_does_not_make_quarter_key(self):
    """[기재정정] 은 원공시를 특정할 수 없어 키를 만들지 않는다 — 다음 분기에 낸 정정이 엉뚱한 분기(2026-Q4)를
    덮지 않고(MUST_MISS), 원공시 키는 그대로(MUST_HIT)."""
    prelims = [{'title': '연결재무제표기준영업(잠정)실적(공정공시)', 'published_at': '2026-10-29'},
               {'title': '[기재정정]연결재무제표기준영업(잠정)실적(공정공시)', 'published_at': '2027-01-10'}]
    self.assertEqual(L.quarter_dates(prelims), {'2026-Q3': '2026-10-29'})

  def test_dart_date_beats_provisional_list_date(self):
    """qdate 근거(DART·EDGAR)가 있으면 목록의 임시 날짜(KGM 보도자료 파일 시각)보다 우선 · 없으면 임시 날짜."""
    rows = [L._row('earnings_release', 'x', 'https://a.example/x.pdf', '2026-07-30', 'f', quarter='2026-Q2')]
    self.assertEqual(L.resolve_dates(rows, {'2026-Q2': '2026-07-28'}, '2026-01-01')[0][0]['published_at'], '2026-07-28')
    self.assertEqual(L.resolve_dates(rows, {}, '2026-01-01')[0][0]['published_at'], '2026-07-30')
    # RSS·콜 사유 행은 날짜가 있으면 분기를 싣지 않는다(목록 날짜가 정본)
    rss = L._row('earnings_release', 'x', 'https://a.example/x.pdf', '2026-07-30', 'f', quarter='2026-Q2', wait='rss')
    self.assertNotIn('_quarter', rss)


class EdgarDatesTest(unittest.TestCase):
  """EDGAR 회사(빈패스트·리비안)의 날짜 갈래 — 분기 = 실적 문서가 «보고한 기간»(숫자 수집기가 읽은 값), 날짜 = 그 문서 접수일.

  빈패스트 실물(2026-11-10 DB): 실적 6-K 가 분기 끝 뒤 2~4달에 나온다 — 2분기 실적이 2026-10-19(3분기 끝 뒤),
  4분기 실적이 2025-04-24. 「분기 끝 뒤 첫 실적 문서」로 고르면 3분기 행이 2분기 실적일을 받는다."""
  # (보고한 기간, 접수일) — 빈패스트 실물 꼴
  VFS = [('2025-Q4', '2026-03-16'), ('2026-Q1', '2026-06-08'), ('2026-Q2', '2026-10-19'), ('2024-Q4', '2025-04-24')]

  def test_period_from_reported_results(self):
    self.assertEqual(L.results_quarter_dates(self.VFS),
                     {'2025-Q4': '2026-03-16', '2026-Q1': '2026-06-08', '2026-Q2': '2026-10-19', '2024-Q4': '2025-04-24'})

  def test_earliest_after_quarter_end_only(self):
    """같은 기간을 두 문서가 보고하면 이른 접수일 · 분기 끝 전 접수일은 그 분기 실적일 수 없다 — 버린다."""
    got = L.results_quarter_dates([('2026-Q2', '2026-10-25'), ('2026-Q2', '2026-10-19'), ('2026-Q3', '2026-09-30')])
    self.assertEqual(got, {'2026-Q2': '2026-10-19'})

  def test_resolve_edgar_fills_or_holds(self):
    row = L._row('shareholder_letter', 'x', 'https://a.example/q3.pdf', None, 'f', quarter='2026-Q3', wait='edgar')
    qdates = L.results_quarter_dates(self.VFS)
    # 3분기 실적 문서가 아직 없다 — 3분기 끝 뒤에 나온 2분기 실적일(10-19)을 받지 않고 보류
    self.assertEqual(L.resolve_dates([row], qdates, '2026-01-01'), ([], {'edgar': 1}))
    got, holds = L.resolve_dates([row], {**qdates, '2026-Q3': '2026-12-02'}, '2026-01-01')
    self.assertEqual(([r['published_at'] for r in got], holds), (['2026-12-02'], {}))

  def test_rivian_prelim_range_8k_not_used(self):
    """리비안 2026-07-06 8-K 2.02(잠정 범위) 는 숫자 수집기가 실적 행을 안 남긴다 — 2분기 날짜는 07-30 실적 8-K."""
    self.assertEqual(L.results_quarter_dates([('2026-Q2', '2026-07-30')]), {'2026-Q2': '2026-07-30'})


class VinFastTest(unittest.TestCase):
  """빈패스트 IR(2026-11-10 실물 — Our Reports 표 · 회사 소개 자료 링크 · Mobility Day 상세)."""

  def test_earnings_reports_wait_for_edgar(self):
    rows = [r for r in _rows('vinfast') if r['doc_type'] == 'shareholder_letter']
    self.assertEqual(len(rows), 13)  # Q2/2023 ~ Q2/2026 (재작성 행은 보고서 칸이 비었다)
    self.assertTrue(all(r['published_at'] is None and r['_wait'] == 'edgar' for r in rows))
    q2 = next(r for r in rows if r['title'].endswith('Q2/2026'))
    self.assertEqual(q2['_quarter'], '2026-Q2')
    self.assertEqual(q2['url'], 'https://vingroup.widen.net/s/xhqtktdtjf/q2-2026-vinfast-auto-earnings-report')

  def test_no_analyst_reports(self):
    """D9 — 증권사 리포트 원문(IR 첫 쪽 표 · Mobility Day 애널리스트 노트)은 넣지 않는다."""
    from bs4 import BeautifulSoup
    analyst = {a['href'] for a in BeautifulSoup(_text('vinfast_reports.html'), 'html.parser').select('table a[href]')
               if 'Securities' in a.find_parent('table').get_text()}
    analyst |= {a['href'] for a in BeautifulSoup(_text('vinfast_mobility_day.html'), 'html.parser').select('li a[href]')}
    self.assertGreaterEqual(len(analyst), 13)
    self.assertFalse({r['url'] for r in _rows('vinfast')} & analyst)

  def test_presentation_key_is_edition_without_signature(self):
    """저장 URL = 뷰어 쪽(만료 없음) · 키 = 판 이름이 든 경로. 서명 URL(쿼리만 다름)은 행에 싣지 않는다."""
    pres = next(r for r in _rows('vinfast') if r['doc_type'] == 'presentation')
    self.assertEqual(pres['url'], 'https://vingroup.widen.net/s/5jbbztcrrr/2026.11.-corporate-presentation')
    self.assertEqual(pres['source_id'], 'vingroup.widen.net/s/5jbbztcrrr/2026.11.-corporate-presentation')
    signed = L.vinfast_pdf_url(_text('vinfast_presentation.html'))
    self.assertTrue(signed.startswith('https://previews.eu-west-1.widencdn.net/') and 'sig=' in signed)
    other = signed.replace('sig=FAKE-SIGNATURE', 'sig=OTHER-SIGNATURE')  # 픽스처 서명 값은 가짜(형식만 실물)
    self.assertNotEqual(signed, other)
    self.assertEqual(L.ir_source_id(signed), L.ir_source_id(other))

  def test_edition_date(self):
    """PDF 만든 날을 쓰되 판 이름의 연·월과 맞을 때만(옛 판 PDF 를 새 판 이름에 붙이지 않는다)."""
    url = 'https://vingroup.widen.net/s/5jbbztcrrr/2026.11.-corporate-presentation'
    self.assertEqual(L.vinfast_edition_date(url, "D:20261109134612+07'00'"), '2026-11-09')
    self.assertIsNone(L.vinfast_edition_date(url, "D:20261009134612+07'00'"))  # 달이 다르다
    self.assertIsNone(L.vinfast_edition_date(url, ''))
    self.assertIsNone(L.vinfast_edition_date('https://vingroup.widen.net/s/x/corporate-presentation', 'D:20261109'))

  def test_empty_reports_table_is_error(self):
    with self.assertRaises(L.EmptyListError) as cm:
      L.parse_vinfast_reports('<html></html>')
    self.assertEqual(str(cm.exception), '빈패스트 Our Reports 표 0건')

  def test_fetch_two_step_presentation(self):
    """뷰어 HTML → 서명 PDF → 만든 날. PDF 받기가 상한에 걸리면 날짜 없이(행은 «날짜 없음»으로 세어진다)."""
    import fitz
    doc = fitz.open()
    doc.new_page()
    doc.set_metadata({'creationDate': "D:20261109134612+07'00'"})
    pdf = doc.tobytes()
    pages = {L.VINFAST_IR: _text('vinfast_reports.html'), L.VINFAST_MOBILITY_DAY: _text('vinfast_mobility_day.html'),
             'https://vingroup.widen.net/s/5jbbztcrrr/2026.11.-corporate-presentation': _text('vinfast_presentation.html')}
    fetch = lambda s, url, **kw: MagicMock(text=pages[url])  # noqa: E731
    with patch.object(L, '_fetch', side_effect=fetch), patch.object(L, 'ir_get', return_value=MagicMock(content=pdf)) as g:
      rows = L.fetch_vinfast(MagicMock(), '2026-01-01')
    self.assertTrue(g.call_args.args[1].startswith('https://previews.eu-west-1.widencdn.net/'))
    self.assertEqual(next(r for r in rows if r['doc_type'] == 'presentation')['published_at'], '2026-11-09')
    with patch.object(L, '_fetch', side_effect=fetch), patch.object(L, 'ir_get', side_effect=L.TooLarge(None)), \
         patch('builtins.print'):
      rows = L.fetch_vinfast(MagicMock(), '2026-01-01')
    self.assertIsNone(next(r for r in rows if r['doc_type'] == 'presentation')['published_at'])

  def _fetch_with_pdf_failure(self, **ir_get_kw) -> tuple[list[dict], str]:
    pages = {L.VINFAST_IR: _text('vinfast_reports.html'), L.VINFAST_MOBILITY_DAY: _text('vinfast_mobility_day.html'),
             'https://vingroup.widen.net/s/5jbbztcrrr/2026.11.-corporate-presentation': _text('vinfast_presentation.html')}
    with patch.object(L, '_fetch', side_effect=lambda s, url, **kw: MagicMock(text=pages[url])), \
         patch.object(L, 'ir_get', **ir_get_kw), patch('builtins.print') as out:
      rows = L.fetch_vinfast(MagicMock(), '2026-01-01')
    return rows, '\n'.join(c.args[0] for c in out.call_args_list)

  def _assert_only_presentation_undated(self, rows: list[dict]):
    """PDF 한 건이 실패해도 목록 전체(분기 보고서 13 · 행사 1)는 그대로 — 회사 소개 자료만 날짜 없음."""
    self.assertEqual(len([r for r in rows if r['doc_type'] == 'shareholder_letter']), 13)
    self.assertEqual(next(r for r in rows if r['doc_type'] == 'investor_day')['published_at'], '2025-11-10')
    self.assertIsNone(next(r for r in rows if r['doc_type'] == 'presentation')['published_at'])

  def test_pdf_4xx_keeps_list(self):
    """서명 만료·CDN 403 — ir_get 은 4xx 를 즉시 raise. 목록이 blocked/error 로 죽지 않는다 · 경고에 URL 이 없다."""
    resp = requests.Response()
    resp.status_code, resp.url = 403, 'https://previews.eu-west-1.widencdn.net/x.pdf?sig=SECRET'
    rows, printed = self._fetch_with_pdf_failure(side_effect=requests.HTTPError('403 for url ...sig=SECRET', response=resp))
    self._assert_only_presentation_undated(rows)
    self.assertIn('HTTPError', printed)
    self.assertNotIn('sig', printed)

  def test_pdf_not_a_pdf_keeps_list(self):
    """PDF 대신 HTML(오류 쪽)이 오거나 빈 응답이어도 날짜만 비운다(pymupdf: HTML = 빈 메타 · 빈 바이트 = 예외)."""
    for body in (b'<html>Access denied</html>', b''):
      with self.subTest(body=body):
        rows, _ = self._fetch_with_pdf_failure(return_value=MagicMock(content=body))
        self._assert_only_presentation_undated(rows)

  def test_event_date_cell_not_numeric(self):
    """날짜 칸이 숫자가 아니면 날짜만 None — 목록은 맨 예외로 죽지 않는다."""
    html = _text('vinfast_mobility_day.html').replace('<span class="start-month">11</span>',
                                                       '<span class="start-month">Nov</span>')
    rows = L.parse_vinfast_event(html)
    self.assertEqual(len(rows), 1)
    self.assertIsNone(rows[0]['published_at'])


class RivianTest(unittest.TestCase):
  """리비안 __NEXT_DATA__(2026-11-10 실물 — /investors 분기 실적·행사 절 + /investors/events 행사 절)."""

  def test_quarter_blocks(self):
    rows = [r for r in _rows('rivian') if r['doc_type'] == 'shareholder_letter']
    self.assertEqual(len(rows), 11)  # 픽스처 = 2024 Q1 ~ 2026 Q3
    self.assertTrue(all(r['published_at'] is None and r['_wait'] == 'edgar' for r in rows))
    q3 = next(r for r in rows if r['title'] == 'Rivian Q3 2026 Shareholder Presentation')
    self.assertEqual(q3['_quarter'], '2026-Q3')
    self.assertTrue(q3['url'].startswith('https://downloads.rivian.com/'))

  def test_events_from_both_pages_once(self):
    """AI Day 는 두 쪽에 다 있다 — 하나로. 2026 행사(/investors 쪽에만)도 본다."""
    rows = [r for r in _rows('rivian') if r['doc_type'] == 'investor_day']
    self.assertEqual(len(rows), 3)
    nd = _json('rivian_next_data.json')
    # /investors 쪽 = AI Day · VW 합작(2024-11 까지만 싣는다) — Investor Day 2024 는 /investors/events 에만
    self.assertEqual(len(L.parse_rivian_events(nd['investors'])), 2)

  def test_next_data_missing_is_error(self):
    """JS 로만 그리는 쪽으로 바뀌면 조용히 0건이 아니라 멈춘다."""
    with self.assertRaises(L.EmptyListError):
      L._next_data('<html><body></body></html>')
    nd = L._next_data('<script id="__NEXT_DATA__" type="application/json">{"props": {}}</script>')
    self.assertEqual(nd, {'props': {}})


class SourceIdTest(unittest.TestCase):
  def test_host_and_path_without_query(self):
    self.assertEqual(L.ir_source_id('https://ir.polaris.com/a/b.pdf?v=3#p2'), 'ir.polaris.com/a/b.pdf')

  def test_mobis_keys_on_file_name(self):
    """모비스 다운로드는 경로가 전부 같고 fileId 가 요청마다 바뀐다 — fileNm 이 키, 없으면 멈춘다."""
    a = L.ir_source_id('https://www.mobis.com/cmm/fms/PdfFileDown.do?fileId=1&fileNm=A_2026.pdf')
    b = L.ir_source_id('https://www.mobis.com/cmm/fms/PdfFileDown.do?fileId=2&fileNm=A_2026.pdf')
    self.assertEqual(a, b)
    self.assertEqual(a, 'www.mobis.com/cmm/fms/A_2026.pdf')
    with self.assertRaises(ValueError):
      L.ir_source_id('https://www.mobis.com/cmm/fms/PdfFileDown.do?fileId=1')

  def test_mobis_rows_carry_file_name_in_url(self):
    rows = _rows('mobis')
    self.assertTrue(rows)
    self.assertTrue(all('fileNm=' in r['url'] for r in rows))
    self.assertEqual(len({r['source_id'] for r in rows}), len(rows))


class DomesticCidScriptTest(unittest.TestCase):
  """Task 5 — 현대·기아 CEO Investor Day(LLM 대상 investor_day) · 모비스 영문 Script(코드 대상 form='script').
  픽스처 = 2026-11-11 실물(hyundai_ceo_investor_day.json · kia_ir_activity.json · mobis_en_performance.html)."""

  def test_hyundai_cid_rows_2019_to_2026(self):
    rows = _rows('hyundai_cid')
    self.assertEqual(sorted(int(r['title'][:4]) for r in rows), [2019, 2020, 2022, 2023, 2024, 2025, 2026])
    self.assertTrue(all(r['doc_type'] == 'investor_day' and r['form'] == 'ceo-investor-day' for r in rows))
    new = next(r for r in rows if r['title'].startswith('2026'))
    # 경로의 공백은 URL 인코딩(「2026 ceo investor day_kor.pdf」) — 키에도 공백이 남지 않는다
    self.assertTrue(new['url'].endswith('/2026/0903/2026%20ceo%20investor%20day_kor.pdf'), new['url'])
    self.assertNotIn(' ', new['source_id'])

  def test_hyundai_cid_two_events_in_a_year_has_no_date(self):
    """2019 는 CID 가 두 번(2월·12월) — 목록의 PDF 하나가 어느 행사 것인지 원문에 없다 → 날짜 없음(지어내지 않는다)."""
    row = next(r for r in _rows('hyundai_cid') if r['title'].startswith('2019'))
    self.assertIsNone(row['published_at'])
    self.assertNotIn('_quarter', row)   # 분기도 없다 → 수집기가 «날짜 없음»으로 센다
    _, holds = L.resolve_dates([row], {}, '2019-01-01')
    self.assertEqual(holds, {L.NO_DATE: 1})

  def test_hyundai_cid_year_filter_and_empty(self):
    fx = _json('hyundai_ceo_investor_day.json')
    rows = L.parse_hyundai_cid(fx['cid'], {}, years=range(2025, 2027))
    self.assertEqual(sorted(r['title'][:4] for r in rows), ['2025', '2026'])
    with self.assertRaises(L.EmptyListError):
      L.parse_hyundai_cid({'data': {'list': []}, 'resultCode': '0000'}, {})
    with self.assertRaises(ValueError):
      L.parse_hyundai_cid({'resultCode': '9999'}, {})

  def test_hyundai_event_dates_need_one_page(self):
    """과거 IR 이벤트가 한 쪽(rowCount)에 다 안 오면 행사일이 조용히 빠진다 — 멈춘다."""
    with self.assertRaises(ValueError):
      L.hyundai_cid_dates([{'data': {'pageNo': 1, 'totalCount': 101, 'list': []}, 'resultCode': '0000'}])

  def test_fetch_hyundai_adds_cid_in_range(self):
    fx = _json('hyundai_ceo_investor_day.json')

    def fake(session, url, **kw):
      r = MagicMock()
      if url == L.HYUNDAI_URL:
        r.json.return_value = _json('hyundai_2026.json')
      elif url == L.HYUNDAI_CID_URL:
        r.json.return_value = fx['cid']
      else:
        self.assertEqual(url, L.HYUNDAI_EVENTS_URL)
        r.json.return_value = fx['events'][str(kw['data']['year'])]
      return r
    with patch.object(L, '_fetch', side_effect=fake), patch.object(L, '_years', return_value=range(2025, 2027)):
      rows = L.fetch_hyundai(MagicMock(), '2025-01-01')
    cid = [(r['title'], r['published_at']) for r in rows if r['doc_type'] == 'investor_day']
    self.assertEqual(sorted(cid), [('2025년 CEO Investor Day 발표자료', '2025-09-18'),
                                   ('2026년 CEO Investor Day 발표자료', '2026-08-26')])
    self.assertTrue(any(r['doc_type'] == 'presentation' for r in rows))   # 분기 실적 행은 그대로

  def test_kia_cid_korean_pdfs_only(self):
    rows = _rows('kia_cid')
    self.assertEqual(len(rows), 3)   # 2026 국문 1 + 2025 국문 발표·원고 2 (영문 INT 2 는 버린다)
    self.assertTrue(all(r['form'] == 'ir-activity' and r['url'].startswith(L.KIA_FILES) for r in rows))

  def test_kia_cid_bad_payload(self):
    self.assertEqual(L.parse_kia_cid({'status': 400, 'error': {'message': 'index list not found'}}), [])
    with self.assertRaises(ValueError):
      L.parse_kia_cid({'status': 500, 'error': {'message': 'internal'}})
    with self.assertRaises(ValueError):   # 건수는 있는데 목록이 비었다 — 칸 이름이 바뀐 것
      L.parse_kia_cid({'status': 200, 'data': {'list': [], 'pastPaging': {'totalCount': 27, 'entriesPerPage': 10}}})

  def test_fetch_kia_pages_through_activity(self):
    """IR 활동은 10건씩 쪽(page=0 부터)으로 온다 — 2026 CID 는 셋째 쪽(page=2)에 있다. 쪽 수 = totalCount 로 정한다."""
    pages = _json('kia_ir_activity.json')
    asked = []

    def fake(session, url, **kw):
      r = MagicMock()
      if url == L.KIA_URL:
        r.json.return_value = {'status': 400, 'error': {'message': 'index list not found'}}
      else:
        self.assertEqual(url, L.KIA_ACTIVITY_URL)
        p = kw['params']
        asked.append((p['year'], p['page']))
        r.json.return_value = pages[str(p['year'])][p['page']]
      return r
    with patch.object(L, '_fetch', side_effect=fake), patch.object(L, '_years', return_value=range(2025, 2027)):
      rows = L.fetch_kia(MagicMock(), '2025-01-01')
    self.assertEqual(asked, [(2025, 0), (2025, 1), (2025, 2), (2026, 0), (2026, 1), (2026, 2)])
    self.assertEqual(len(rows), 3)

  def test_fetch_kia_results_one_request_per_year(self):
    """주요실적 API 는 page 를 무시하고 한 해를 통째로 준다(2026-11-11 실측: 2025·2026 의 page 0~3 응답 id 동일 ·
    2025 = 1~4분기 4건 전부) → 해마다 한 번(page=1). MUST_HIT: 3분기 발표자료 · MUST_MISS: 같은 해 두 번째 요청."""
    asked = []

    def fake(session, url, **kw):
      r = MagicMock()
      if url == L.KIA_URL:
        asked.append((kw['params']['year'], kw['params']['page']))
        r.json.return_value = _json('kia_2026.json')
      else:
        r.json.return_value = {'status': 400, 'error': {'message': 'index list not found'}}
      return r
    with patch.object(L, '_fetch', side_effect=fake), patch.object(L, '_years', return_value=range(2026, 2027)):
      rows = L.fetch_kia(MagicMock(), '2026-01-01')
    self.assertEqual(asked, [(2026, 1)])
    self.assertTrue([r for r in rows if '2026년 3분기 경영실적' in r['title']])

  def test_mobis_script_rows(self):
    rows = _rows('mobis_script')
    self.assertEqual([(r['title'], r['_quarter'], r['_wait']) for r in rows],
                     [('2026 3Q Business Results Script', '2026-Q3', 'dart'),
                      ('2026 2Q Business Results Script', '2026-Q2', 'dart')])
    self.assertTrue(all(r['form'] == 'script' and r['doc_type'] == 'presentation' for r in rows))

  def test_mobis_script_key_ignores_file_id(self):
    """Script 링크엔 fileNm 속성이 없다(2026-11-11 실물) — 키는 분기로 만든 이름 · 요청마다 바뀌는 fileId 와 무관."""
    html = _text('mobis_en_performance.html')
    again = L.parse_mobis_script(html.replace('fileId=3Oj3', 'fileId=XXXX'))
    self.assertEqual([r['source_id'] for r in _rows('mobis_script')], [r['source_id'] for r in again])
    self.assertNotEqual(_rows('mobis_script')[0]['url'], again[0]['url'])

  def test_mobis_script_unreadable_quarter_stops(self):
    with self.assertRaises(ValueError):
      L.parse_mobis_script('<table><tbody><tr><td><p class="b">Business Results</p>'
                           '<a href="/cmm/fms/PdfFileDown.do?fileId=1&fileSn=0">Script</a></td></tr></tbody></table>')

  def test_fetch_mobis_adds_english_scripts(self):
    def fake(session, url, **kw):
      r = MagicMock()
      r.text = _text('mobis_en_performance.html') if url == L.MOBIS_EN_URL else _text('mobis_2026.html')
      return r
    with patch.object(L, '_fetch', side_effect=fake), patch.object(L, '_years', return_value=range(2026, 2027)):
      rows = L.fetch_mobis(MagicMock(), '2026-01-01')
    self.assertEqual(sum(r['form'] == 'script' for r in rows), 2)
    self.assertEqual(sum(r['form'] == 'performance' for r in rows), 3)

  def test_numbers_collector_wants(self):
    """목록 행 → 숫자 수집기 Doc 꼴 → CID 는 LLM 만(llm_only) · Script 는 코드(llm_only 아님) · 국문 실적 PDF 는 지금처럼 LLM."""
    from customer_parsers import kr_dart
    from customer_parsers.base import Doc

    def doc(ticker, r):
      return Doc(id=0, company_id='x', ticker=ticker, source=r['source'], doc_type=r['doc_type'], form=r['form'],
                 items='', title=r['title'], url=r['url'], published_at=r['published_at'] or '',
                 source_id=r['source_id'])
    for ticker, company in (('005380', 'hyundai_cid'), ('000270', 'kia_cid')):
      for r in _rows(company):
        with self.subTest(company=company, title=r['title']):
          self.assertTrue(kr_dart.wants(doc(ticker, r)))
          self.assertTrue(kr_dart.llm_only(doc(ticker, r)))
    for r in _rows('mobis_script'):
      with self.subTest(title=r['title']):
        self.assertTrue(kr_dart.wants(doc(kr_dart.MOBIS, r)))
        self.assertFalse(kr_dart.llm_only(doc(kr_dart.MOBIS, r)))
    kr = _rows('mobis')[0]
    self.assertTrue(kr_dart.llm_only(doc(kr_dart.MOBIS, kr)))


class EmptySubListTest(unittest.TestCase):
  """하위 목록 하나가 0건이면 그 목록 이름을 실은 EmptyListError — 상태 표 사유로 그대로 나간다."""

  def assertEmpty(self, label: str, fn, *args):
    with self.assertRaises(L.EmptyListError) as cm:
      fn(*args)
    self.assertEqual(str(cm.exception), f'{label} 0건')

  def test_vw(self):
    rss, res, adhoc = (FIX / 'vw_rss.xml').read_bytes(), _text('vw_results.html'), _text('vw_adhoc.html')
    deliv, gal = _text('vw_deliveries.html'), _json('vw_gallery.json')
    self.assertEmpty('VW 보도자료 RSS', L.parse_vw, b'<rss><channel></channel></rss>', res, adhoc, deliv, gal)
    self.assertEmpty('VW 실적 행렬', L.parse_vw, rss, '<html><h2 id="financial-results-2026"></h2></html>', adhoc,
                     deliv, gal)
    self.assertEmpty('VW ad-hoc', L.parse_vw, rss, res, '<html></html>', deliv, gal)
    self.assertEmpty('VW 인도 표', L.parse_vw, rss, res, adhoc, '<html></html>', gal)
    self.assertEmpty('VW 발표자료 갤러리', L.vw_gallery_ids, '<html></html>')
    self.assertEmpty('VW 일정 ICS', L.parse_vw_events, '<html><a href="/en/events/ubs">x</a></html>')

  def test_vw_events_without_results_is_not_error(self):
    """일정 화면에 행사가 있는데 실적 일정만 없는 기간(학회·주총뿐)은 정상이다 — 받은 원문이 비었을 때만 멈춘다."""
    self.assertEqual(L.parse_vw_events('<html><a href="/en/events/ubs/ics">x</a></html>'), [])

  def test_vw_results_ics_that_does_not_parse(self):
    """실적 일정 경로인데 기간을 못 읽으면(제목 꼴 변경) 조용히 빠지지 않고 멈춘다."""
    def resp(body: bytes) -> requests.Response:
      r = requests.Response()
      r.status_code, r._content = 200, body
      return r
    page = b'<a href="/en/events/interim-report-january-march-2028-9/ics">x</a>'
    ics = b'BEGIN:VEVENT\nDTSTART;VALUE=DATE:20280428\nSUMMARY:Q1 2028 statement\nEND:VEVENT'
    with patch.object(L, '_fetch', side_effect=lambda s, url, **kw: resp(page if url == L.VW_EVENTS else ics)):
      with self.assertRaises(L.EmptyListError) as cm:
        L.fetch_vw_dates(MagicMock(), '2026-01-01')
    self.assertEqual(str(cm.exception), 'VW 실적 일정 ICS 해석 실패')

  def test_polaris(self):
    reports = _json('polaris_reports.json')['GetFinancialReportListResult']
    events = _json('polaris_events.json')['GetEventListResult']
    self.assertEmpty('Polaris 재무 보고', L.parse_polaris, [], events)
    self.assertEmpty('Polaris 이벤트', L.parse_polaris, reports, [])
    self.assertEmpty('Polaris 실적 콜 이벤트', L.parse_polaris_dates, [e for e in events if 'Earnings' not in e['Title']])

  def test_kgm(self):
    full = _json('kgm_dataroom.json')
    for name, label in (('releaseList', 'KGM 발표자료(releaseList)'),
                        ('managementList', 'KGM 경영실적 보도자료(managementList)')):
      with self.subTest(name=name):
        payload = json.loads(json.dumps(full))
        payload['body'][name] = []
        self.assertEmpty(label, L.parse_kgm, payload)


class EmptyYearTest(unittest.TestCase):
  """자료가 없는 해(1월의 새해 등)는 정상 0건 — 2026-11-09 실측 2027 응답 그대로."""

  def test_hyundai(self):
    self.assertEqual(L.parse_hyundai({'data': [], 'resultCode': '0000'}, 2027), [])

  def test_kia(self):
    self.assertEqual(L.parse_kia({'status': 400, 'error': {'message': 'index list not found'}}), [])
    with self.assertRaises(ValueError):  # 다른 오류 본문은 조용히 0건으로 넘기지 않는다
      L.parse_kia({'status': 500, 'error': {'message': 'internal'}})

  def test_mobis(self):
    self.assertEqual(L.parse_mobis('<table><tbody></tbody></table>'), [])


class KgmDateTest(unittest.TestCase):
  def _with_press(self, title: str, stamp: str) -> dict:
    payload = _json('kgm_dataroom.json')
    payload['body']['managementList'].insert(0, {'date': '2026', 'fileList': [
      {'fileNm': title, 'fileUrl': f'https://web.kg-mobility.com/file/x/{stamp}000_abc.pdf'}]})
    return payload

  # 2026-11-11 DB 실측 — 숫자 수집기가 본문(kgm_kind)으로 분기 실적이라 가른 DART 영업(잠정)실적 공시의 접수일.
  # 2025 부터 KGM 분기 실적 제목은 월 판매와 같은 「영업(잠정)실적(공정공시)」 라 제목으로는 못 가른다.
  KGM_QDATES = {'2025-Q1': '2025-04-24', '2025-Q2': '2025-07-25', '2025-Q3': '2025-10-29',
                '2026-Q1': '2026-04-24', '2026-Q2': '2026-07-28', '2026-Q3': '2026-11-04'}

  def test_2026_q2_waits_for_dart(self):
    """2026 2분기 발표자료 = 제목 날짜 없음 · 같은 분기 보도자료 없음 → DART 날짜를 기다린다(올린 날 2026-09-11 을
    쓰지 않는다)."""
    row = next(r for r in _rows('kgm') if r['title'] == '2026년 2분기 경영실적')
    self.assertIsNone(row['published_at'])
    self.assertEqual((row['_quarter'], row['_wait']), ('2026-Q2', 'dart'))

  def test_2026_presentations_take_dart_dates(self):
    """MUST_HIT: 2026 1·2·3분기 발표자료 = 같은 분기 DART 실적 공시일 · MUST_MISS: 파일 시각(2026-09-11 등)이 아니다."""
    got, holds = L.resolve_dates(_rows('kgm'), self.KGM_QDATES, '2026-01-01')
    dated = {r['title']: r['published_at'] for r in got if r['doc_type'] == 'presentation'}
    self.assertEqual(dated, {'2026년 1분기 경영실적': '2026-04-24', '2026년 2분기 경영실적': '2026-07-28',
                             '2026년 3분기 경영실적': '2026-11-04'})
    self.assertEqual(holds, {L.NO_DATE: 2})  # Pressday·CEO IR설명회 — 분기가 없다(항목 6 보고)

  def test_2026_q2_takes_same_quarter_press_date(self):
    """DART 날짜가 아직 없으면 같은 분기 보도자료 날짜 · 생기면 DART 가 우선."""
    rows = L.parse_kgm(self._with_press('2분기 경영실적 보도자료', '20260723110000'))
    row = next(r for r in rows if r['title'] == '2026년 2분기 경영실적')
    self.assertEqual(row['published_at'], '2026-07-23')
    got, _ = L.resolve_dates([row], self.KGM_QDATES, '2026-01-01')
    self.assertEqual(got[0]['published_at'], '2026-07-28')

  def test_title_date_beats_press_and_dart(self):
    rows = L.parse_kgm(self._with_press('3분기 경영실적 보도자료', '20251031110000'))
    row = next(r for r in rows if r['title'].startswith('2025년 3분기 경영실적 발표'))
    self.assertEqual(row['published_at'], '2025-10-29')
    got, _ = L.resolve_dates([row], {'2025-Q3': '2025-10-30'}, '2025-01-01')  # 제목 날짜 = 발표일 정본
    self.assertEqual(got[0]['published_at'], '2025-10-29')

  def test_press_release_prefers_dart_date(self):
    """MUST_HIT: 보도자료(파일 시각 2025-04-30)도 같은 분기 DART 공시일(2025-04-24)이 있으면 그쪽."""
    got, _ = L.resolve_dates(_rows('kgm'), self.KGM_QDATES, '2025-01-01')
    press = {r['title']: r['published_at'] for r in got if r['doc_type'] == 'earnings_release'}
    self.assertEqual(press['2025년 1분기 경영실적 보도자료'], '2025-04-24')
    self.assertEqual(press['2025년 4분기 경영실적 보도자료'], '2026-01-28')  # DART 분기 실적 공시 없음 → 파일 시각

  def test_reuploaded_press_stamp_is_not_a_date(self):
    """2024-12-20 재업로드(2024 2분기 보도자료 · 분기 끝 + 120일 밖) 파일 시각은 날짜가 아니다 — MUST_MISS:
    --backfill(2024-10-12~)에 2024-12-20 으로 들어오지 않는다 · MUST_HIT: DART 날짜가 있으면 그 날."""
    row = next(r for r in _rows('kgm') if r['title'] == '2024년 2분기 경영실적 보도자료')
    self.assertIsNone(row['published_at'])
    self.assertEqual((row['_quarter'], row['_wait']), ('2024-Q2', 'dart'))
    # 2024-Q2 끝 + 120일 = 2024-10-28 ≥ 2024-10-12 → 보류(DB 의 DART 공시는 2024-10-28 부터) · 더 늦은 since 면 범위 밖
    self.assertEqual(L.resolve_dates([row], {}, '2024-10-12'), ([], {'dart': 1}))
    self.assertEqual(L.resolve_dates([row], {}, '2024-11-01'), ([], {}))
    got, _ = L.resolve_dates([row], {'2024-Q2': '2024-07-26'}, '2024-01-01')
    self.assertEqual(got[0]['published_at'], '2024-07-26')

  def test_half_and_annual_press_titles_have_quarters(self):
    """옛 보도자료 「상반기·반기」 = 2분기 · 「연간」 = 4분기(전부 2024-12 재업로드) — 분기가 있어야 재업로드 시각을 거른다."""
    for label, q in (('상반기 경영실적 보도자료', '2023-Q2'), ('반기 경영실적 보도자료', '2023-Q2'),
                     ('연간 경영실적 보도자료', '2023-Q4')):
      with self.subTest(label=label):
        payload = _json('kgm_dataroom.json')
        payload['body']['managementList'].insert(0, {'date': '2023', 'fileList': [
          {'fileNm': label, 'fileUrl': 'https://web.kg-mobility.com/file/x/20241220103210358_omFfYP.docx'}]})
        row = next(r for r in L.parse_kgm(payload) if r['title'] == f'2023년 {label}')
        self.assertIsNone(row['published_at'])
        self.assertEqual(row['_quarter'], q)

  def test_hold_and_no_date_counts(self):
    """DART 날짜가 없으면 2026 1·2·3분기 = DART 대기 · Pressday·CEO IR설명회 = 분기도 날짜도 없음(싣지 않고 센다)."""
    got, holds = L.resolve_dates(_rows('kgm'), {}, '2026-01-01')
    self.assertEqual(holds, {'dart': 3, L.NO_DATE: 2})
    self.assertFalse([r for r in got if r['title'].startswith('2026년')])


class GmProbeTest(unittest.TestCase):
  def test_status(self):
    self.assertEqual(L.gm_probe_status([403, 403]), ('blocked', L.GM_BLOCKED_REASON))
    self.assertEqual(L.gm_probe_status([403, 200]), ('ok', None))
    self.assertEqual(L.gm_probe_status([200]), ('ok', None))
    self.assertEqual(L.gm_probe_status([503, None]), ('error', 'GM IR 사이트 접근 실패(HTTP 503)'))
    self.assertEqual(L.gm_probe_status([None, None]), ('error', 'GM IR 사이트 접근 실패(연결 안 됨)'))
    # 최종 검토 P12 — 401 도 차단(BLOCKED_HTTP 한곳) · 사유의 상태 숫자는 실제 값
    self.assertEqual(L.gm_probe_status([401, None]),
                     ('blocked', L.GM_BLOCKED_REASON.replace('HTTP 403', 'HTTP 401')))

  def test_blocked_codes_single_source(self):
    """차단 코드는 lib.ir_lists.BLOCKED_HTTP 한곳 — 숫자 수집기도 같은 튜플을 쓴다(P12)."""
    self.assertEqual(L.BLOCKED_HTTP, (401, 403))
    ccn_spec = importlib.util.spec_from_file_location('ccn_p12', _SCRIPTS / 'collect_customer_numbers.py')
    ccn = importlib.util.module_from_spec(ccn_spec)
    ccn_spec.loader.exec_module(ccn)
    self.assertIs(ccn._BLOCKED_CODES, L.BLOCKED_HTTP)

  def test_reason_sentence(self):
    """화면(Task 14)에 그대로 나가는 문장 — 요약서 원문과 글자까지 같아야 한다."""
    self.assertEqual(L.GM_BLOCKED_REASON,
                     'GM IR 사이트가 자동 접근을 막아(HTTP 403) 실적 발표자료·미국 분기 소매 판매를 못 모읍니다')

  def test_gm_registered(self):
    """Task 8 — 실제 Chrome(CDP)으로 뚫려 목록·일정 어댑터가 등록됐다."""
    self.assertIs(L.IR_LISTS['GM'], L.fetch_gm)
    self.assertIs(L.IR_EARNINGS_DATES['GM'], L.fetch_gm_dates)

  def test_cdp_code_joins_list(self):
    """판정 함수는 그대로 — CDP 결과 코드가 목록 끝에 더해질 뿐(requests 403 · Playwright 연결 실패 · CDP 200)."""
    self.assertEqual(L.gm_probe_status([403, None, 200]), ('ok', None))

  def test_exit_code(self):
    """차단은 알려진 상태(0) · 그 밖의 실패는 워크플로에서 눈에 띄게(1)."""
    self.assertEqual([L.gm_probe_exit(s) for s in ('ok', 'blocked', 'error')], [0, 0, 1])


# ── GM(실제 Chrome · CDP) ───────────────────────────────────────────────────

# Q2 2026 실적 콜 상세 원문(2026-11-11 실물) — 앞 분기 판은 연도를 빼고 쓴다
_GM_Q2_SENTENCE = ('Third quarter earnings announcement is scheduled for Tuesday, October 20, 2026 and the fourth quarter '
                   'earnings announcement is scheduled for Wednesday, January 27, 2027.')
_GM_Q3_EVENT = 'https://investor.gm.com/events/event-details/general-motors-company-q3-2026-earnings-conference-call'
_GM_Q2_EVENT = 'https://investor.gm.com/events/event-details/general-motors-company-q2-2026-earnings-conference-call'
# 이벤트 목록(/news-events/events) 실물 링크 꼴 — 실적 콜과 컨퍼런스가 섞인다(2026-11-11)
_GM_EVENTS_HTML = (
  '<a href="/events/event-details/general-motors-participate-barclays-17th-annual-global-automotive-and-mobility">'
  'General Motors to participate in the Barclays 17th Annual Global Automotive and Mobility Technology Conference</a>'
  '<a href="/events/event-details/general-motors-company-q3-2026-earnings-conference-call">'
  'General Motors Company Q3 2026 Earnings Conference Call</a>'
  '<a href="/events/event-details/general-motors-participate-jp-morgan-us-all-stars-conference-0">'
  'General Motors to participate in the J.P. Morgan U.S. All Stars Conference</a>'
  '<a href="/events/event-details/general-motors-company-q2-2026-earnings-conference-call">'
  'General Motors Company Q2 2026 Earnings Conference Call</a>'
  '<a href="/events/event-details/general-motors-company-q1-2026-earnings-conference-call">'
  'General Motors Company Q1 2026 Earnings Conference Call</a>')


# 보도 없는 해의 판매 목록 실물 마크업(2026-11-11 · 연도 필터 2015) — 사이트의 «빈 목록» 표식
_GM_EMPTY_LIST = ('<div class="nir-widget--list "><article class="lfg-no-content nir-widget-article">'
                  'More news releases are coming soon.</article></div>')


def _gm_sales_emptied(html: str) -> str:
  """판매 목록 실물에서 기사만 빼고 빈 표식을 넣는다 — 연도 선택(올해)은 그대로 둔다."""
  from bs4 import BeautifulSoup
  soup = BeautifulSoup(html, 'html.parser')
  box = soup.select_one('div.nir-widget--list')
  box.clear()
  box.append(BeautifulSoup(_GM_EMPTY_LIST, 'html.parser').select_one('article'))
  return str(soup)


def _ok(*bodies):
  return [(200, b.encode('utf-8') if isinstance(b, str) else b) for b in bodies]


class GmListTest(unittest.TestCase):
  def test_quarterly_rows_wait_for_edgar(self):
    rows = [r for r in _rows('gm') if r['form'] == 'quarterly-results']
    self.assertTrue(rows)
    for r in rows:
      self.assertIsNone(r['published_at'])
      self.assertEqual(r['_wait'], 'edgar')
    deck = next(r for r in rows if r['title'] == 'GM Q3 2026 Earnings Deck')
    self.assertEqual(deck['_quarter'], '2026-Q3')
    self.assertEqual(deck['url'], 'https://investor.gm.com/static-files/65b797d0-a099-4994-8dfb-44f806b36263')
    letter = next(r for r in rows if r['title'] == 'GM Q3 2026 Shareholder Letter')
    self.assertEqual(letter['url'],
                     'https://investor.gm.com/news-releases/news-release-details/q3-2026-letter-shareholders')

  def test_same_file_in_two_quarters_is_dropped(self):
    """2023 Q1 서한 링크가 2021 Q3 서한과 같은 파일(사이트 오류) — 어느 분기인지 모르니 둘 다 싣지 않는다."""
    rows = _rows('gm')
    self.assertNotIn('investor.gm.com/static-files/78c6f699-0fc6-47df-a04f-9a06f22f5471', [r['source_id'] for r in rows])
    self.assertFalse([r for r in rows if r['title'] in ('GM Q1 2023 Shareholder Letter', 'GM Q3 2021 Shareholder Letter')])
    self.assertTrue([r for r in rows if r['title'] == 'GM Q3 2021 Earnings Deck'])

  def test_sales_list_us_only_with_dates(self):
    got = L.parse_gm_sales(_text('gm_sales_list.html'))
    self.assertEqual([d for _, _, d in got], ['2026-10-01', '2026-07-01', '2026-04-01', '2026-01-05'])
    self.assertFalse([t for t, _, _ in got if 'China' in t])
    self.assertEqual(got[0][1], 'https://investor.gm.com/news-releases/news-release-details/'
                                'gms-winning-portfolio-continues-getting-stronger')

  def test_sales_year_url_from_page(self):
    """연도 필터 이름(위젯 해시)은 박지 않고 페이지 select 에서 읽는다 · 기본 목록 = 선택된 해."""
    html = _text('gm_sales_list.html')
    self.assertEqual(L.gm_sales_shown_year(html), 2026)
    self.assertEqual(L.gm_sales_year_url(html, 2025),
                     'https://investor.gm.com/news-events/sales?5082aa6bce9d55a68e133bfb456edc7718989695ccbb6bf15b62c0e37e8f900b'
                     '_year%5Bvalue%5D=2025')
    with self.assertRaises(L.EmptyListError):
      L.gm_sales_year_url('<html></html>', 2025)

  def test_deliveries_quarter_from_release_date(self):
    """1월 보도 = 전년 4분기(파일 제목은 「Q4 deliveries final.pdf」처럼 들쭉날쭉해 쓰지 않는다)."""
    row = L.parse_gm_deliveries(_text('gm_sales_detail.html'), '2026-01-05')
    self.assertEqual((row['title'], row['form'], row['published_at'], row['doc_type']),
                     ('GM U.S. Deliveries Q4 2025', 'us-deliveries', '2026-01-05', 'sales_release'))
    self.assertEqual(row['url'], 'https://investor.gm.com/static-files/1294f515-0131-4d38-986e-f4d3160e7a68')
    self.assertIsNone(L.parse_gm_deliveries('<a href="/static-files/x">Sales Release</a>', '2026-10-01'))

  def test_no_deliveries_is_empty_list_error(self):
    with self.assertRaisesRegex(L.EmptyListError, 'Deliveries'):
      L.parse_gm(_text('gm_quarterly_results.html'), [('<p>첨부 없음</p>', '2026-10-01')])
    with self.assertRaisesRegex(L.EmptyListError, '상세'):
      L.parse_gm(_text('gm_quarterly_results.html'), [])
    with self.assertRaisesRegex(L.EmptyListError, '분기 실적'):
      L.parse_gm('<html></html>', [(_text('gm_sales_detail.html'), '2026-10-01')])

  def test_mixed_details_one_missing_stops(self):
    """수정 1회차(Codex) — 정상 상세 하나 + 첨부 없는 상세 하나면 누락 분기를 숨긴 채 성공하지 않고 그 보도일을 실어 멈춘다."""
    with self.assertRaisesRegex(L.EmptyListError, r'Deliveries 첨부 0건\(2026-07-01\)'):
      L.parse_gm(_text('gm_quarterly_results.html'),
                 [(_text('gm_sales_detail.html'), '2026-10-01'), ('<p>첨부 없음</p>', '2026-07-01')])

  def test_sales_list_empty_only_with_site_marker_for_shown_year(self):
    """목록 구조가 없으면 멈춘다 · 미국 보도 0건도 멈춘다 · 올해 목록이 사이트의 «빈 목록» 표식을 낼 때만 0건 허용."""
    with self.assertRaisesRegex(L.EmptyListError, '구조'):
      L.parse_gm_sales('<html></html>')
    self.assertEqual(L.parse_gm_sales(_GM_EMPTY_LIST, may_be_empty=True), [])
    with self.assertRaisesRegex(L.EmptyListError, '미국 판매 목록 0건'):
      L.parse_gm_sales(_GM_EMPTY_LIST)  # 지난 해 목록 — 표식이 있어도 멈춘다
    with self.assertRaisesRegex(L.EmptyListError, '미국 판매 목록 0건'):
      L.parse_gm_sales('<div class="nir-widget--list "></div>', may_be_empty=True)  # 표식 없는 빈 목록
    china_only = _text('gm_sales_list.html').replace('data-title="GM', 'data-title="GM China')
    with self.assertRaisesRegex(L.EmptyListError, '미국 판매 목록 0건'):
      L.parse_gm_sales(china_only, may_be_empty=True)

  def test_fetch_gm_past_year_empty_stops(self):
    """since 가 걸친 지난 해 목록이 비면(표식이 있어도) 멈춘다 — 그 해 분기가 조용히 빠지지 않게."""
    def fake(urls):
      if urls[0] == L.GM_IR_URL:
        return _ok(_text('gm_quarterly_results.html'), _text('gm_sales_list.html'))
      return _ok(_GM_EMPTY_LIST)
    with patch.object(L, '_chrome_fetch', side_effect=fake), patch.object(L, '_years', return_value=range(2025, 2027)):
      with self.assertRaisesRegex(L.EmptyListError, '미국 판매 목록 0건'):
        L.fetch_gm(MagicMock(), '2025-10-07')

  def test_may_be_empty_only_before_first_release(self):
    """(순수) 기본 목록의 빈 표식 허용 = 서울 기준 그해 1월 한 달(2월 1일 «전») · 경계 하루 전/당일 · 지난 해가 기본으로 보이면 허용 안 함."""
    self.assertEqual(L.GM_FIRST_SALES_BY, (2, 1))
    for today, want in ((date(2026, 1, 1), True), (date(2026, 1, 3), True), (date(2026, 1, 31), True),
                        (date(2026, 2, 1), False), (date(2026, 4, 2), False), (date(2026, 8, 1), False)):
      with self.subTest(today=today):
        self.assertEqual(L.gm_sales_may_be_empty(2026, today), want)
    self.assertFalse(L.gm_sales_may_be_empty(2025, date(2026, 1, 3)))

  def _fetch_with_empty_current(self, today):
    """기본(2026) 목록 = 빈 표식 · 2025 목록 = 정상 픽스처 · since 2025-06-27 — Codex 재현 조건."""
    sales = _text('gm_sales_list.html')
    calls = []

    def fake(urls):
      calls.append(list(urls))
      if urls[0] == L.GM_IR_URL:
        return _ok(_text('gm_quarterly_results.html'), _gm_sales_emptied(sales))
      if 'year' in urls[0]:
        return _ok(sales.replace('2026', '2025'))
      return _ok(*[_text('gm_sales_detail.html')] * len(urls))
    with patch.object(L, '_chrome_fetch', side_effect=fake), patch.object(L, '_years', return_value=range(2025, 2027)):
      L.fetch_gm(MagicMock(), '2025-06-27', today=today)
    return calls

  def test_current_year_empty_in_second_half_stops(self):
    """수정 2회차(Codex 재현) — 8월에 올해 목록이 빈 표식이면 2025 Deliveries 만 내고 넘어가지 않고 멈춘다."""
    with self.assertRaisesRegex(L.EmptyListError, '미국 판매 목록 0건'):
      self._fetch_with_empty_current(date(2026, 8, 1))

  def test_current_year_empty_threshold_boundary(self):
    """경계 — 1월 31일은 0건 정상(지난 해 보도의 상세만 받는다) · 2월 1일 당일은 멈춘다."""
    calls = self._fetch_with_empty_current(date(2026, 1, 31))
    self.assertEqual(len(calls[-1]), 2)  # 2025-07-01 · 2025-10-01 상세(since 2025-06-27)
    with self.assertRaisesRegex(L.EmptyListError, '미국 판매 목록 0건'):
      self._fetch_with_empty_current(date(2026, 2, 1))

  def test_current_year_empty_after_first_release_in_january_ok(self):
    """사용자 선택 2026-11-11 — 첫 보도(01-05) 다음 날 1월 6일의 빈 표식도 1월 안이라 멈추지 않는다(옛 수정 3회차 판정을 바꿈)."""
    calls = self._fetch_with_empty_current(date(2026, 1, 6))
    self.assertEqual(len(calls[-1]), 2)

  def test_fetch_gm_stages(self):
    """1회 = 결과 페이지 + 기본 판매 목록 · 2회 = since 가 걸친 다른 해 목록 · 3회 = since 이후 미국 판매 상세."""
    sales = _text('gm_sales_list.html')
    calls = []

    def fake(urls):
      calls.append(list(urls))
      if urls[0] == L.GM_IR_URL:
        return _ok(_text('gm_quarterly_results.html'), sales)
      if 'year' in urls[0]:
        return _ok(sales.replace('2026', '2025'))  # 2025 목록 — 보도가 전부 since 앞이라 상세를 받지 않는다
      return _ok(*[_text('gm_sales_detail.html')] * len(urls))
    with patch.object(L, '_chrome_fetch', side_effect=fake), patch.object(L, '_years', return_value=range(2025, 2027)):
      rows = L.fetch_gm(MagicMock(), '2026-06-01')
    self.assertEqual(calls[0], [L.GM_IR_URL, L.GM_SALES])
    self.assertEqual(len(calls[1]), 1)
    self.assertIn('2025', calls[1][0])
    self.assertEqual(len(calls[2]), 2)  # 2026-07-01 · 2026-10-01 만(since 2026-06-01)
    self.assertTrue([r for r in rows if r['form'] == 'us-deliveries'])

  def test_fetch_gm_blocked_and_no_chrome(self):
    """403 = blocked(수집기 분류 그대로) · 기동·연결 실패(None) = error · Chrome 없음 = error 「Chrome 없음」."""
    with patch.object(L, '_chrome_fetch', return_value=[(403, b''), (403, b'')]):
      with self.assertRaises(requests.HTTPError) as cm:
        L.fetch_gm(MagicMock(), '2026-06-01')
    self.assertEqual(ccd.failure_status('IR', cm.exception), ('blocked', 'IR 접근 차단(HTTP 403)'))
    with patch.object(L, '_chrome_fetch', return_value=[(None, b''), (None, b'')]):
      with self.assertRaises(requests.ConnectionError) as cm:
        L.fetch_gm(MagicMock(), '2026-06-01')
    self.assertEqual(ccd.failure_status('IR', cm.exception), ('error', 'ConnectionError'))
    with patch.object(L, 'chrome_path', return_value=None):
      with self.assertRaises(L.ChromeUnavailable) as cm:
        L.fetch_gm(MagicMock(), '2026-06-01')
    self.assertEqual(ccd.failure_status('IR', cm.exception), ('error', 'Chrome 없음'))


class GmDatesTest(unittest.TestCase):
  def test_must_hit_q3_event(self):
    got = L.parse_gm_dates(_text('gm_event_detail.html'), _GM_Q3_EVENT)
    self.assertEqual([(d['period'], d['event_date']) for d in got], [('2026-FY', '2027-01-27'), ('2027-Q1', '2027-04-21')])
    self.assertEqual(got[0]['quote'],
                     'Fourth quarter 2026 earnings announcement is scheduled for Wednesday, January 27, 2027')
    self.assertEqual({d['source'] for d in got}, {'ir'})
    self.assertEqual(got[0]['url'], _GM_Q3_EVENT)
    self.assertEqual(got[0]['source_ref'], '/events/event-details/general-motors-company-q3-2026-earnings-conference-call')

  def test_year_omitted_reads_announcement_year(self):
    """앞 분기 판은 연도가 없다 — 1~3분기 = 발표일의 해 · 4분기(연간) = 발표일의 전년."""
    got = L.parse_gm_dates(f'<p>{_GM_Q2_SENTENCE}</p>', _GM_Q2_EVENT)
    self.assertEqual([(d['period'], d['event_date']) for d in got], [('2026-Q3', '2026-10-20'), ('2026-FY', '2027-01-27')])

  def test_must_miss_this_call_date(self):
    """이 콜 자신의 발표 문장(「will release its third quarter 2026 financial results on …」)은 일정 문구가 아니다."""
    got = L.parse_gm_dates(_text('gm_event_detail.html'), _GM_Q3_EVENT)
    self.assertNotIn('2026-Q3', [d['period'] for d in got])

  def test_earnings_calls_newest_first(self):
    self.assertEqual(L.gm_earnings_calls(_GM_EVENTS_HTML)[:2], [_GM_Q3_EVENT, _GM_Q2_EVENT])
    with self.assertRaises(L.EmptyListError):
      L.gm_earnings_calls('<a href="/events/event-details/x">Annual Meeting</a>')

  def test_fetch_falls_back_to_previous_call(self):
    """최신 콜 상세에 일정 문구가 아직 없으면 바로 앞 콜의 문구를 쓴다 · 둘 다 없으면 멈춘다."""
    seq = [_ok(_GM_EVENTS_HTML), _ok('<p>곧 공지</p>'), _ok(f'<p>{_GM_Q2_SENTENCE}</p>')]
    with patch.object(L, '_chrome_fetch', side_effect=seq) as cf:
      got = L.fetch_gm_dates(MagicMock(), '2026-01-01')
    self.assertEqual([d['period'] for d in got], ['2026-Q3', '2026-FY'])
    self.assertEqual([c.args[0] for c in cf.call_args_list[1:]], [[_GM_Q3_EVENT], [_GM_Q2_EVENT]])
    seq = [_ok(_GM_EVENTS_HTML), _ok('<p>x</p>'), _ok('<p>y</p>')]
    with patch.object(L, '_chrome_fetch', side_effect=seq):
      with self.assertRaisesRegex(L.EmptyListError, '실적 일정'):
        L.fetch_gm_dates(MagicMock(), '2026-01-01')

  def test_latest_ok_previous_blocked_keeps_latest(self):
    """수정 1회차(Codex) — 최신 콜에 일정이 있으면 앞 콜 페이지는 받지 않는다(앞 콜이 403 이어도 최신 일정이 산다)."""
    def fake(urls):
      if urls == [L.GM_EVENTS]:
        return _ok(_GM_EVENTS_HTML)
      if urls == [_GM_Q3_EVENT]:
        return _ok(_text('gm_event_detail.html'))
      return [(403, b'')]
    with patch.object(L, '_chrome_fetch', side_effect=fake) as cf:
      got = L.fetch_gm_dates(MagicMock(), '2026-01-01')
    self.assertEqual([d['period'] for d in got], ['2026-FY', '2027-Q1'])
    self.assertNotIn([_GM_Q2_EVENT], [c.args[0] for c in cf.call_args_list])

  def test_fetch_filters_since(self):
    seq = [_ok(_GM_EVENTS_HTML), _ok(_text('gm_event_detail.html'))]
    with patch.object(L, '_chrome_fetch', side_effect=seq):
      got = L.fetch_gm_dates(MagicMock(), '2027-02-01')
    self.assertEqual([d['period'] for d in got], ['2027-Q1'])


class ChromeFetchTest(unittest.TestCase):
  def test_limit_is_an_argument(self):
    """크기 상한 MAX_IR_BYTES · 시간 상한 CHROME_URL_TIMEOUT_S 한곳 — JS 에 숫자를 박지 않고 인자로 넘긴다."""
    ms = L.CHROME_URL_TIMEOUT_S * 1000
    for n in (L.MAX_IR_BYTES, ms, L.CHROME_URL_TIMEOUT_S):
      self.assertNotIn(str(n), L._CHROME_FETCH_JS)
    self.assertIn('async ([url, max, ms])', L._CHROME_FETCH_JS)
    self.assertIn('reader.cancel()', L._CHROME_FETCH_JS)
    self.assertIn('setTimeout(() => ctl.abort(), ms)', L._CHROME_FETCH_JS)
    self.assertIn('signal: ctl.signal', L._CHROME_FETCH_JS)
    self.assertEqual(L.chrome_fetch_args('https://a.example/x'), ['https://a.example/x', L.MAX_IR_BYTES, ms])

  def test_result_decoding(self):
    import base64
    self.assertEqual(L.chrome_result({'status': 200, 'b64': base64.b64encode(b'%PDF-1').decode()}), (200, b'%PDF-1'))
    self.assertEqual(L.chrome_result({'status': 200, 'big': True}), (L.CHROME_TOO_LARGE, b''))
    self.assertEqual(L.chrome_result({'timeout': True}), (L.CHROME_TIMEOUT, b''))
    self.assertEqual(L.chrome_result(None), (None, b''))

  def test_body_raises_known_classes(self):
    self.assertEqual(L.chrome_body(200, b'x'), b'x')
    with self.assertRaises(L.TooLarge):
      L.chrome_body(L.CHROME_TOO_LARGE, b'')
    with self.assertRaises(requests.ConnectionError):
      L.chrome_body(None, b'')
    with self.assertRaises(requests.Timeout):
      L.chrome_body(L.CHROME_TIMEOUT, b'')
    with self.assertRaises(L.ChromeUnavailable):
      L.chrome_body(L.CHROME_MISSING, b'')
    with self.assertRaises(requests.HTTPError) as cm:
      L.chrome_body(403, b'')
    self.assertEqual(cm.exception.response.status_code, 403)

  def test_no_chrome_gives_marker_without_launch(self):
    with patch.object(L, 'chrome_path', return_value=None), patch('subprocess.Popen') as pop:
      self.assertEqual(L._chrome_fetch(['https://a.example/1', 'https://a.example/2']),
                       [(L.CHROME_MISSING, b''), (L.CHROME_MISSING, b'')])
    pop.assert_not_called()

  def test_chrome_path_env_first(self):
    with patch.dict('os.environ', {'CHROME_PATH': '/opt/c/chrome'}):
      self.assertEqual(L.chrome_path(), '/opt/c/chrome')


class ChromeCleanupTest(unittest.TestCase):
  """수정 1회차(Minor) — 실제 Chrome 대신 가짜 프로세스·연결로 정리 경로를 본다: 어느 갈래든 그 프로세스만 끝내고 임시 프로필을 지운다."""

  def _run(self, *, connect_error=None, evaluate=None, wait_timeout=False):
    import subprocess
    import tempfile
    made = []
    real_mkdtemp = tempfile.mkdtemp

    def mkdtemp(**kw):
      made.append(real_mkdtemp(**kw))
      return made[-1]
    proc = MagicMock()
    if wait_timeout:
      proc.wait.side_effect = [subprocess.TimeoutExpired('chrome', 10), 0]
    browser = MagicMock()
    browser.contexts = [MagicMock()]
    page = browser.contexts[0].new_page.return_value
    page.evaluate.side_effect = evaluate or (lambda js, args: {'status': 200, 'b64': ''})
    pw = MagicMock()
    pw.chromium.connect_over_cdp.side_effect = connect_error
    pw.chromium.connect_over_cdp.return_value = browser
    sp = MagicMock()
    sp.return_value.__enter__.return_value = pw
    with patch.object(L, 'chrome_path', return_value='chrome-fake'), \
         patch('subprocess.Popen', return_value=proc) as pop, \
         patch('tempfile.mkdtemp', side_effect=mkdtemp), \
         patch.object(L.requests, 'get'), \
         patch('playwright.sync_api.sync_playwright', sp):
      out = L._chrome_fetch(['https://a.example/1', 'https://a.example/2'])
    pop.assert_called_once()
    self.assertEqual(len(made), 1)
    self.assertFalse(pathlib.Path(made[0]).exists(), '임시 프로필이 남았다')
    self.assertIn(f'--user-data-dir={made[0]}', pop.call_args.args[0])
    return out, proc, browser

  def test_normal_run_closes_browser_and_removes_profile(self):
    out, proc, browser = self._run()
    self.assertEqual(out, [(200, b''), (200, b'')])
    browser.new_browser_cdp_session.return_value.send.assert_called_once_with('Browser.close')
    proc.wait.assert_called()
    proc.kill.assert_not_called()

  def test_cdp_connect_failure(self):
    out, proc, _ = self._run(connect_error=RuntimeError('연결 실패'))
    self.assertEqual(out, [(None, b''), (None, b'')])
    proc.wait.assert_called()

  def test_body_error_only_that_url(self):
    def evaluate(js, args):
      if args[0].endswith('/1'):
        raise RuntimeError('본문 처리 예외')
      return {'status': 200, 'b64': ''}
    out, proc, browser = self._run(evaluate=evaluate)
    self.assertEqual(out, [(None, b''), (200, b'')])
    browser.new_browser_cdp_session.return_value.send.assert_called_once_with('Browser.close')
    proc.wait.assert_called()

  def test_hung_process_is_killed(self):
    _, proc, _ = self._run(wait_timeout=True)
    proc.kill.assert_called_once()


# ── 수집기 연결(collect_customer_docs.py) ─────────────────────────────────────

_p = _SCRIPTS / 'collect_customer_docs.py'
_spec = importlib.util.spec_from_file_location('ccd_ir', _p)
ccd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ccd)


class CollectorWiringTest(unittest.TestCase):
  VW = {'id': 'u-vw', 'ticker': 'VOW3.DE', 'sec_cik': None, 'dart_corp_code': None}
  HMC = {'id': 'u-hmc', 'ticker': '005380', 'sec_cik': None, 'dart_corp_code': '00000002'}

  def test_ir_only_company_gets_ir_source(self):
    self.assertEqual([s[0] for s in ccd.sources(self.VW, '2026-01-01', '2026-11-09')], ['ir_list'])

  def test_ir_after_dart(self):
    """IR 날짜 채우기가 DART 적재분을 읽는다 — DART 가 먼저."""
    self.assertEqual([s[0] for s in ccd.sources(self.HMC, '2026-01-01', '2026-11-09')], ['dart_list', 'ir_list'])

  def test_ir_rows_resolve_and_company_id(self):
    client = _fake_client({'customer_documents': [
      {**p, 'company_id': 'u-hmc', 'source': 'dart', 'doc_type': 'prelim_results'} for p in DatesTest.PRELIMS]})
    with patch.dict(ccd.ir_lists.IR_LISTS, {'005380': lambda s, since: _rows('hyundai')}):
      fetch = dict((c, f) for c, _, f in ccd.sources(self.HMC, '2026-01-01', '2026-11-09', client))['ir_list']
      rows = fetch(MagicMock())
    self.assertEqual(len(rows), 2)
    self.assertTrue(all(r['company_id'] == 'u-hmc' and r['published_at'] == '2026-10-29' for r in rows))
    self.assertTrue(all(set(r) == _ROW_KEYS | {'company_id'} for r in rows))
    with patch.object(ccd, '_db') as db:
      ccd.store(rows)  # 금지 칸 없음 → 통과
      db.return_value.upsert_rows.assert_called_once()

  def test_ir_empty_list_is_error(self):
    with patch.dict(ccd.ir_lists.IR_LISTS, {'VOW3.DE': lambda s, since: []}):
      fetch = ccd.sources(self.VW, '2026-01-01', '2026-11-09')[0][2]
      with self.assertRaises(ccd.EmptyListError) as cm:
        fetch(MagicMock())
    self.assertEqual(ccd.failure_status('IR', cm.exception), ('error', 'IR 목록 0건'))

  def test_chrome_fetch_exceptions_ride_existing_classification(self):
    """Task 8 — _chrome_fetch 결과를 받는 쪽이 내는 예외가 failure_status 를 고치지 않고 기존 갈래를 탄다."""
    for status, want in ((403, ('blocked', 'IR 접근 차단(HTTP 403)')), (None, ('error', 'ConnectionError')),
                         (L.CHROME_TOO_LARGE, ('error', 'TooLarge')), (L.CHROME_TIMEOUT, ('error', 'Timeout')),
                         (L.CHROME_MISSING, ('error', 'Chrome 없음'))):
      with self.subTest(status=status), self.assertRaises(Exception) as cm:
        L.chrome_body(status, b'')
      self.assertEqual(ccd.failure_status('IR', cm.exception), want)

  def test_other_reasons_unchanged(self):
    """수정 1회차 — 「Chrome 없음」 갈래를 더해도 다른 회사의 기존 사유 문구는 그대로다."""
    resp = requests.Response()
    resp.status_code = 401
    resp500 = requests.Response()
    resp500.status_code = 500
    cases = ((requests.HTTPError('x', response=resp), 'DART', ('blocked', 'DART 접근 차단(HTTP 401)')),
             (requests.HTTPError('x', response=resp500), 'EDGAR', ('error', 'HTTPError')),
             (requests.ConnectionError('호스트 https://a.example/키'), 'IR', ('error', 'ConnectionError')),
             (requests.Timeout('t'), 'IR', ('error', 'Timeout')),
             (L.EmptyListError('VW ad-hoc 0건'), 'IR', ('error', 'VW ad-hoc 0건')),
             (ValueError('내부 문장'), 'IR', ('error', 'ValueError')))
    for e, label, want in cases:
      with self.subTest(e=type(e).__name__, label=label):
        self.assertEqual(ccd.failure_status(label, e), want)

  def test_sub_list_empty_reason_reaches_status(self):
    """어댑터 안의 하위 목록 0건도 같은 클래스 — 목록 이름이 상태 사유로 그대로 나간다."""
    self.assertIs(ccd.EmptyListError, L.EmptyListError)
    self.assertEqual(ccd.failure_status('IR', L.EmptyListError('VW ad-hoc 0건')), ('error', 'VW ad-hoc 0건'))

  def test_hold_messages_distinguish_waiting_from_never(self):
    client = MagicMock()
    rows = [L._row('presentation', '2026년 2분기', 'https://a.example/q2.pdf', None, 'f', quarter='2026-Q2'),
            L._row('presentation', 'Pressday', 'https://a.example/p.pdf', None, 'f'),
            L._row('presentation', 'ok', 'https://a.example/ok.pdf', '2026-05-01', 'f')]
    with patch.dict(ccd.ir_lists.IR_LISTS, {'VOW3.DE': lambda s, since: rows}), patch('builtins.print') as out:
      got = ccd.ir_rows(MagicMock(), self.VW, '2026-01-01', client)
    self.assertEqual([r['title'] for r in got], ['ok'])
    printed = '\n'.join(c.args[0] for c in out.call_args_list)
    self.assertIn('날짜 보류 1건 — 같은 분기 DART 잠정실적 공시가 아직 없다(다음 실행에 다시 본다)', printed)
    self.assertIn('날짜 없음 1건', printed)
    self.assertIn('다음 실행에도 안 풀린다', printed)

  VFS = {'id': 'u-vfs', 'ticker': 'VFS', 'sec_cik': '1913510', 'dart_corp_code': None}

  def test_edgar_company_dates_from_reported_results(self):
    """EDGAR 회사 — 날짜 근거 = 숫자 수집기가 실적을 읽은 EDGAR 6-K/8-K 접수일. 보류 문장은 'edgar' 사유."""
    rows = [L._row('shareholder_letter', 'Q2', 'https://a.example/q2.pdf', None, 'f', quarter='2026-Q2', wait='edgar'),
            L._row('shareholder_letter', 'Q3', 'https://a.example/q3.pdf', None, 'f', quarter='2026-Q3', wait='edgar')]
    with patch.dict(ccd.ir_lists.IR_LISTS, {'VFS': lambda s, since: rows}), \
         patch.object(ccd, 'edgar_quarter_dates', return_value={'2026-Q2': '2026-10-19'}) as eq, \
         patch.object(ccd, 'prelim_quarter_dates') as pq, patch('builtins.print') as out:
      got = ccd.ir_rows(MagicMock(), self.VFS, '2026-01-01', MagicMock())
    eq.assert_called_once()
    pq.assert_not_called()
    self.assertEqual([(r['title'], r['published_at']) for r in got], [('Q2', '2026-10-19')])
    printed = '\n'.join(c.args[0] for c in out.call_args_list)
    self.assertIn(f'날짜 보류 1건 — {L.HOLD_REASONS["edgar"]}', printed)

  def test_edgar_quarter_dates_query(self):
    """실적 행(분기) → 문서 id → EDGAR 6-K/8-K 접수일. 다른 출처·없는 문서는 버린다."""
    client = MagicMock()
    res = [{'period': '2026-Q2', 'document_id': 7}, {'period': '2026-Q1', 'document_id': 5},
           {'period': '2026-Q1', 'document_id': None}]
    docs = [{'id': 7, 'published_at': '2026-10-19'}]  # id 5 = 질의 조건(edgar·6-K/8-K)에 안 걸린 문서
    t = {'customer_reported_results': MagicMock(), 'customer_documents': MagicMock()}
    t['customer_reported_results'].select.return_value.eq.return_value.eq.return_value.eq.return_value.execute \
      .return_value.data = res
    t['customer_documents'].select.return_value.in_.return_value.eq.return_value.in_.return_value.execute \
      .return_value.data = docs
    client.table.side_effect = lambda name: t[name]
    self.assertEqual(ccd.edgar_quarter_dates(client, 'u-vfs'), {'2026-Q2': '2026-10-19'})
    q = t['customer_documents'].select.return_value
    self.assertEqual(q.in_.call_args.args, ('id', [5, 7]))
    self.assertEqual(q.in_.return_value.eq.call_args.args, ('source', 'edgar'))
    self.assertEqual(q.in_.return_value.eq.return_value.in_.call_args.args, ('form', ['6-K', '8-K']))
    rq = t['customer_reported_results'].select.return_value.eq.return_value.eq.return_value
    self.assertEqual(rq.eq.call_args.args, ('verified', True))  # 미검증 실적 행은 날짜 근거가 아니다

  def test_earnings_dates_failure_keeps_document_status(self):
    """일정 받기가 깨져도 문서는 실리고 상태는 문서 기준 그대로 — 사유에 일정 실패만 덧붙는다."""
    rows = [{'company_id': 'u-vw', **L._row('presentation', 'x', 'https://a.example/x.pdf', '2026-05-01', 'f')}]

    def broken(session, since):
      raise L.EmptyListError('VW 일정 ICS 0건')
    ws = MagicMock()
    with patch.object(ccd, 'sources', return_value=[('ir_list', 'IR', lambda s: rows)]), \
         patch.object(ccd, 'count_new', return_value=1), patch.object(ccd, 'store') as store, \
         patch.dict(ccd.ir_lists.IR_EARNINGS_DATES, {'VOW3.DE': broken}), \
         patch.object(ccd, 'write_status') as ws_call, patch('builtins.print'):
      errors = ccd._run([self.VW], '2026-01-01', '2026-11-09', MagicMock(), MagicMock(), ws, dry_run=False)
    store.assert_called_once()
    self.assertEqual(ws_call.call_args.args[2:], ('ir_list', 'ok', '실적 일정 실패: VW 일정 ICS 0건'))
    self.assertEqual(errors, 1)

  @staticmethod
  def _run_dates_blocked(fetch, new: int):
    """일정 받기가 403 일 때 _run → (errors, write_status 의 (collector, status, reason), 출력)."""
    def blocked(session, since):
      r = requests.Response()
      r.status_code = 403
      raise requests.HTTPError(response=r)
    with patch.object(ccd, 'sources', return_value=[('ir_list', 'IR', fetch)]), \
         patch.object(ccd, 'count_new', return_value=new), patch.object(ccd, 'store'), \
         patch.dict(ccd.ir_lists.IR_EARNINGS_DATES, {'VOW3.DE': blocked}), \
         patch.dict(ccd.os.environ, {'GITHUB_ACTIONS': 'true'}), \
         patch.object(ccd, 'write_status') as ws_call, patch('builtins.print') as out:
      errors = ccd._run([CollectorWiringTest.VW], '2026-01-01', '2026-11-09', MagicMock(), MagicMock(), MagicMock(),
                        dry_run=False)
    return errors, ws_call.call_args.args[2:], '\n'.join(c.args[0] for c in out.call_args_list)

  def test_earnings_dates_blocked_raises_status(self):
    """일정 받기 403 = 접근 차단 — 문서가 문제없었으면(ok·no_new) status 를 blocked 로 올린다(「문서 상태는 그대로」의
    예외 · 안 올리면 화면 수집 문제 목록에 안 뜬다). error 로 세지 않고(2단계-z) GHA 경고로 띄운다."""
    rows = [{'company_id': 'u-vw', **L._row('presentation', 'x', 'https://a.example/x.pdf', '2026-05-01', 'f')}]
    for new in (1, 0):  # ok · no_new
      with self.subTest(new=new):
        errors, status, printed = self._run_dates_blocked(lambda s: rows, new)
        self.assertEqual(errors, 0)
        self.assertEqual(status, ('ir_list', 'blocked', '실적 일정 실패: IR 접근 차단(HTTP 403)'))
        self.assertIn('::warning::VOW3.DE · 실적 일정 실패: IR 접근 차단(HTTP 403)', printed)

  def test_earnings_dates_blocked_keeps_document_error(self):
    """문서가 이미 error 면 그대로 두고 사유만 덧붙인다(error 는 문서 쪽 1건만)."""
    def broken(s):
      raise L.EmptyListError('VW ad-hoc 0건')
    errors, status, _ = self._run_dates_blocked(broken, 1)
    self.assertEqual(errors, 1)
    self.assertEqual(status, ('ir_list', 'error', 'VW ad-hoc 0건 · 실적 일정 실패: IR 접근 차단(HTTP 403)'))

  def test_earnings_dates_ok_no_warning(self):
    rows = [{'company_id': 'u-vw', **L._row('presentation', 'x', 'https://a.example/x.pdf', '2026-05-01', 'f')}]
    dates = [{'period': '2027-Q1', 'event_date': '2027-04-29', 'quote': 'q', 'source': 'ir', 'source_ref': '1', 'url': None}]
    with patch.object(ccd, 'sources', return_value=[('ir_list', 'IR', lambda s: rows)]), \
         patch.object(ccd, 'count_new', return_value=1), patch.object(ccd, 'store'), \
         patch.object(ccd, 'sync_earnings_dates', return_value=1), \
         patch.dict(ccd.ir_lists.IR_EARNINGS_DATES, {'VOW3.DE': lambda s, since: dates}), \
         patch.dict(ccd.os.environ, {'GITHUB_ACTIONS': 'true'}), \
         patch.object(ccd, 'write_status') as ws_call, patch('builtins.print') as out:
      errors = ccd._run([self.VW], '2026-01-01', '2026-11-09', MagicMock(), MagicMock(), MagicMock(), dry_run=False)
    self.assertEqual(errors, 0)
    self.assertEqual(ws_call.call_args.args[2:], ('ir_list', 'ok', None))
    printed = '\n'.join(c.args[0] for c in out.call_args_list)
    self.assertIn('일정 1 · 일정 새/바뀜 1', printed)
    self.assertNotIn('::warning::', printed)

  def test_sync_earnings_dates_skips_known(self):
    client = MagicMock()
    chain = client.table.return_value.select.return_value.eq.return_value
    chain.execute.return_value.data = [{'period': '2026-Q3', 'event_date': '2026-10-27'}]
    rows = [{'period': '2026-Q3', 'event_date': '2026-10-27', 'quote': 'q', 'source': 'ir', 'source_ref': '1', 'url': None},
            {'period': '2027-Q1', 'event_date': '2027-04-29', 'quote': 'q', 'source': 'ir', 'source_ref': '2', 'url': None}]
    with patch.object(ccd, '_db') as db:
      self.assertEqual(ccd.sync_earnings_dates(client, 'u-vw', rows, dry_run=True), 1)
      db.return_value.upsert_rows.assert_not_called()
      self.assertEqual(ccd.sync_earnings_dates(client, 'u-vw', rows, dry_run=False), 1)
      table, sent, conflict = db.return_value.upsert_rows.call_args.args
    self.assertEqual((table, conflict), ('customer_earnings_dates', 'company_id,period'))
    self.assertEqual([(r['company_id'], r['period']) for r in sent], [('u-vw', '2027-Q1')])
    self.assertRegex(sent[0]['published_at'], r'^\d{4}-\d{2}-\d{2}$')


class _FakeTable:
  """postgrest 질의 사슬(select·eq·in_·execute)을 메모리 행에 «실제로» 적용한다 — 질의 조건이 결과를 바꾸는지 본다."""

  def __init__(self, rows: list[dict]):
    self.rows = rows

  def select(self, cols: str):  # 칸은 그대로 둔다 — 뒤의 eq·in_ 가 고르지 않은 칸으로도 거른다(postgrest 와 같다)
    return self

  def eq(self, col: str, val):
    return _FakeTable([r for r in self.rows if r.get(col) == val])

  def in_(self, col: str, vals):
    return _FakeTable([r for r in self.rows if r.get(col) in vals])

  def execute(self):
    return MagicMock(data=[dict(r) for r in self.rows])


def _fake_client(tables: dict[str, list[dict]]) -> MagicMock:
  client = MagicMock()
  client.table.side_effect = lambda name: _FakeTable(tables.get(name, []))
  return client


class DartReportedDatesTest(unittest.TestCase):
  """DART 회사 날짜 근거 = 「연결재무제표기준」 제목 공시 ∪ 숫자 수집기가 «검증» 분기 실적을 읽은 DART 공시(I002) 접수일.
  행 꼴은 2026-11-11 DB 실물(KGM 2025~ 분기 실적·월 판매 제목이 같다 · 기아 정정 실적 공시 제목)."""
  CO = 'u-kgm'
  SALES = '영업(잠정)실적(공정공시)'

  def _doc(self, i: int, day: str, title: str = SALES) -> dict:
    return {'id': i, 'company_id': self.CO, 'source': 'dart', 'form': 'I002', 'doc_type': 'prelim_results',
            'title': title, 'published_at': day}

  def _res(self, period: str, doc_id: int, verified: bool = True) -> dict:
    return {'company_id': self.CO, 'period_grain': 'quarter', 'period': period, 'metric': 'revenue',
            'document_id': doc_id, 'verified': verified}

  def _tables(self, docs, res, volume_doc_ids=(), events=None) -> dict:
    """events = {분기: 실적 발표일} — 숫자 수집기가 IR 개최 공시(I003)에서 읽은 customer_earnings_dates."""
    return {'customer_documents': docs, 'customer_reported_results': res,
            'customer_volume_ir': [{'company_id': self.CO, 'document_id': i} for i in volume_doc_ids],
            'customer_earnings_dates': [{'company_id': self.CO, 'period': p, 'event_date': d}
                                        for p, d in (events or {}).items()]}

  def test_reported_results_give_kgm_dates(self):
    """MUST_HIT: 2026-Q3 = 실적 공시 11-04 · MUST_MISS: 같은 제목 월 판매(11-02)는 날짜가 되지 않는다."""
    docs = [self._doc(40, '2026-11-02'), self._doc(41, '2026-11-04')]
    client = _fake_client(self._tables(docs, [self._res('2026-Q3', 41)], volume_doc_ids=[40]))
    self.assertEqual(ccd.prelim_quarter_dates(client, self.CO), {'2026-Q3': '2026-11-04'})

  def test_titled_and_reported_take_earlier(self):
    """제목 공시와 겹치면 이른 날(현대·기아·모비스는 두 근거가 같은 공시다)."""
    docs = [self._doc(41, '2026-11-04'), self._doc(43, '2026-11-03', '연결재무제표기준영업(잠정)실적(공정공시)')]
    client = _fake_client(self._tables(docs, [self._res('2026-Q3', 41)]))
    self.assertEqual(ccd.prelim_quarter_dates(client, self.CO), {'2026-Q3': '2026-11-03'})

  def test_unverified_results_are_not_dates(self):
    """[검토 Important 2] 원문 대조에 실패한(verified=false) 실적 행만 있으면 그 분기 날짜를 채우지 않는다."""
    docs = [self._doc(41, '2026-11-04')]
    client = _fake_client(self._tables(docs, [self._res('2026-Q3', 41, verified=False)]))
    self.assertEqual(ccd.prelim_quarter_dates(client, self.CO), {})
    got, holds = L.resolve_dates(_rows('kgm'), ccd.prelim_quarter_dates(client, self.CO), '2026-01-01')
    self.assertNotIn('2026년 3분기 경영실적', [r['title'] for r in got])
    self.assertEqual(holds.get('dart'), 3)

  # 정정 체인 표본 — 3분기 실적 원공시 11-04 · 월 판매 10-01·11-02·12-01 · 실적 정정 12-10 · 2분기 실적 07-28.
  # 물량 표도 키에 document_id 가 없어 월 판매 정정본이 물량 참조를 가져갈 수 있다 → 물량 참조는 근거로 쓰지 않는다.
  CORR = f'[기재정정]{SALES}'

  def _chain(self, with_original: bool = True) -> list[dict]:
    docs = [self._doc(30, '2026-10-01'), self._doc(31, '2026-11-02'), self._doc(32, '2026-12-01'),
            self._doc(33, '2026-12-05', self.CORR),  # 12-01 월 판매의 정정본(물량 참조를 가져갔다)
            self._doc(50, '2026-12-10', self.CORR), self._doc(20, '2026-07-28')]
    return docs + [self._doc(41, '2026-11-04')] if with_original else docs

  def test_correction_keeps_original_date(self):
    """[검토 Important 3] 원공시(11-04) 적재 → 정정(12-10)이 실적 행 참조를 갈아 낀 상태 → 다음 목록 수집에도 원공시
    날짜. 원공시 확인 = 같은 분기 실적 발표일(I003 · 11-04)에 낸 같은 제목 비정정 공시."""
    events = {'2026-Q3': '2026-11-04', '2026-Q2': '2026-07-28'}
    before = _fake_client(self._tables(self._chain(), [self._res('2026-Q3', 41)], volume_doc_ids=[30, 31, 33],
                                       events=events))
    after = _fake_client(self._tables(self._chain(), [self._res('2026-Q3', 50)], volume_doc_ids=[30, 31, 33],
                                      events=events))
    self.assertEqual(ccd.prelim_quarter_dates(before, self.CO), {'2026-Q3': '2026-11-04'})
    self.assertEqual(ccd.prelim_quarter_dates(after, self.CO), {'2026-Q3': '2026-11-04'})
    got, _ = L.resolve_dates(_rows('kgm'), ccd.prelim_quarter_dates(after, self.CO), '2026-01-01')
    self.assertEqual(next(r for r in got if r['title'] == '2026년 3분기 경영실적')['published_at'], '2026-11-04')

  def test_correction_never_picks_sales_whose_volume_moved(self):
    """[재검토] MUST_MISS: 월 판매 12-01 의 물량 참조가 정정본(12-05)으로 옮겨 간 상태 — 원실적(11-04)이 없어도 있어도
    12-01 을 고르지 않는다. 원실적이 없으면 날짜 없음(정정일 12-10 도 아니다)."""
    events = {'2026-Q3': '2026-11-04'}
    for with_original, want in ((True, {'2026-Q3': '2026-11-04'}), (False, {})):
      with self.subTest(with_original=with_original):
        client = _fake_client(self._tables(self._chain(with_original), [self._res('2026-Q3', 50)],
                                           volume_doc_ids=[30, 31, 33], events=events))
        self.assertEqual(ccd.prelim_quarter_dates(client, self.CO), want)

  def test_correction_without_event_date_has_no_date(self):
    """원공시 후보가 있어도 같은 분기 실적 발표일(I003)이 없으면 원공시임을 확인할 수 없다 → 날짜 없음."""
    client = _fake_client(self._tables(self._chain(), [self._res('2026-Q3', 50)], volume_doc_ids=[30, 31, 33]))
    self.assertEqual(ccd.prelim_quarter_dates(client, self.CO), {})

  def test_correction_with_consolidated_title(self):
    """기아 실물 꼴 — 「[기재정정]연결재무제표기준…」 → 실적 발표일에 낸 머리 뗀 같은 제목의 원공시."""
    title = '연결재무제표기준영업(잠정)실적(공정공시)'
    docs = [self._doc(60, '2025-04-24', title), self._doc(61, '2025-04-25', f'[기재정정]{title}')]
    client = _fake_client(self._tables(docs, [self._res('2025-Q1', 61)], events={'2025-Q1': '2025-04-24'}))
    self.assertEqual(ccd.prelim_quarter_dates(client, self.CO), {'2025-Q1': '2025-04-24'})

  def test_q4_correction_uses_fy_event(self):
    """4분기 실적 발표일은 일정 표에 'YYYY-FY' 로 있다(kr_dart.parse_ir_date) — 실적 행 'YYYY-Q4' 가 그 키를 찾는다."""
    title = '영업(잠정)실적(공정공시)'
    docs = [self._doc(70, '2026-01-28', title), self._doc(71, '2026-02-10', f'[기재정정]{title}')]
    client = _fake_client(self._tables(docs, [self._res('2025-Q4', 71)], events={'2025-FY': '2026-01-28'}))
    self.assertEqual(ccd.prelim_quarter_dates(client, self.CO), {'2025-Q4': '2026-01-28'})

  def test_original_filing_pure(self):
    corr = {'title': '[기재정정] 영업(잠정)실적(공정공시)', 'published_at': '2026-12-10'}
    pool = [{'id': 1, 'title': '영업(잠정)실적(공정공시)', 'published_at': '2026-11-04'},
            {'id': 2, 'title': '영업(잠정)실적(공정공시)', 'published_at': '2026-12-01'},
            {'id': 3, 'title': '[기재정정]영업(잠정)실적(공정공시)', 'published_at': '2026-11-04'},
            {'id': 4, 'title': '연결재무제표기준영업(잠정)실적(공정공시)', 'published_at': '2026-10-29'}]
    self.assertEqual(ccd.original_filing(corr, pool, '2026-11-04'), '2026-11-04')
    self.assertIsNone(ccd.original_filing(corr, pool, None))  # 발표일 없음 = 확인 불가
    self.assertIsNone(ccd.original_filing(corr, pool, '2026-10-29'))  # 그날 공시는 다른 제목
    self.assertIsNone(ccd.original_filing(corr, [p for p in pool if p['id'] != 1], '2026-11-04'))  # 정정본만


class StellantisListTest(unittest.TestCase):
  """스텔란티스 IR 자료실(2026-12-11 실물 · Playwright 로만 열린다) — 분기 실적 자료실 + Investor Day 쪽."""

  def _mat(self):
    return {r['url'].rsplit('/', 1)[-1]: r for r in L.parse_stla_materials(_text('stla_materials.html'))}

  def test_materials_must_hit(self):
    by = self._mat()
    self.assertEqual(len(by), 37)
    pres = by['Stellantis-Q3-2026-Financial-Results-Presentation.pdf']
    self.assertEqual((pres['doc_type'], pres['form'], pres['published_at']), ('presentation', 'results-presentation', '2026-10-28'))
    self.assertEqual(pres['title'], 'Q3 2026 Results Presentation')
    self.assertEqual(by['Stellantis-Financial-Fact-Sheet-Q3-2026.pdf']['doc_type'], 'fact_sheet')
    self.assertEqual(by['Stellantis-Q3-2026-Financial-Results-Call-Transcript.pdf']['doc_type'], 'ir_event')
    self.assertEqual(by['Stellantis-Q3-2026-Financial-Results-Call-Transcript.pdf']['form'], 'call-transcript')
    self.assertEqual(by['Stellantis-Q32025-Shipments-and-Revenues-Presentation.pdf']['doc_type'], 'presentation')
    prelim = by['Stellantis-Preliminary-Financial-Results-H22025-Presentation-20260206.pdf']
    self.assertEqual((prelim['doc_type'], prelim['published_at']), ('presentation', '2026-02-06'))
    self.assertEqual(sum(r['doc_type'] == 'presentation' for r in by.values()), 12)
    self.assertEqual(sum(r['doc_type'] == 'fact_sheet' for r in by.values()), 11)

  def test_materials_must_miss(self):
    rows = L.parse_stla_materials(_text('stla_materials.html'))
    self.assertTrue(all(r['url'].lower().endswith('.pdf') for r in rows))   # 보도자료 쪽·웹캐스트 링크는 빠진다
    self.assertFalse(any('Webcast' in r['title'] or 'Press Release' in r['title'] for r in rows))

  def test_materials_date_from_block(self):
    by = self._mat()
    # 녹취록 링크의 날짜 속성은 올린 날(2026_02_04)이다 — 같은 묶음 발표자료 날(행사일)을 쓴다
    self.assertEqual(by['Stellantis-H12025-Results-Transcript.pdf']['published_at'], '2025-07-29')
    # 파일명 날짜가 있으면 그 날(속성은 2026_03_11)
    self.assertEqual(by['Stellantis-Q4-2024-Shipments-Pre-Close-Call-Transcript-20250116.pdf']['published_at'], '2025-01-16')
    # 팩트시트·발표자료는 자기 날짜 속성이 맞다 — 확장 팩트시트는 FY 2025 묶음 안이지만 2026_03_26(오퍼스 검토 2026-12-11)
    fs = 'Financial-Fact-Sheet-Expanded-Quarterly-Reporting-for-2025-and-Segment-Reclassification-for-2025-and-2024.pdf'
    self.assertEqual(by[fs]['published_at'], '2026-03-26')
    self.assertEqual(by['Financial-Fact-Sheet-FY-2025.pdf']['published_at'], '2026-02-26')
    self.assertTrue(all(r['published_at'] for r in by.values()))

  def test_blocked_stops_later_downloads(self):
    """403·429 를 한 번 받으면 같은 실행의 남은 스텔란티스 받기는 브라우저를 띄우지 않고 바로 같은 오류(재시도·우회 금지)."""
    from unittest import mock
    import requests
    L._stla_reset_block()
    try:
      with mock.patch('playwright.sync_api.sync_playwright', side_effect=AssertionError('브라우저를 띄우면 안 된다')):
        L._stla_blocked = 403
        with self.assertRaises(requests.HTTPError) as cm:
          L.playwright_download('https://www.stellantis.com/x.pdf')
        self.assertEqual(cm.exception.response.status_code, 403)
        with self.assertRaises(requests.HTTPError):
          L.playwright_pages(['https://www.stellantis.com/y'])
    finally:
      L._stla_reset_block()

  def test_block_recorded_from_page_status(self):
    """자료실 쪽이 403 이면 그 상태를 기록한다(다음 받기가 위 갈래를 탄다) · 404 는 기록하지 않는다."""
    from unittest import mock
    import requests

    def fake(status):
      page = mock.MagicMock()
      page.goto.return_value = mock.MagicMock(status=status)
      p = mock.MagicMock()
      p.chromium.launch.return_value.new_context.return_value.new_page.return_value = page
      cm = mock.MagicMock()
      cm.__enter__.return_value = p
      return mock.patch('playwright.sync_api.sync_playwright', return_value=cm)

    for status, blocked in ((403, 403), (429, 429), (404, None)):
      L._stla_reset_block()
      try:
        with fake(status), self.assertRaises(requests.HTTPError):
          L.playwright_download('https://www.stellantis.com/x.pdf')
        self.assertEqual(L._stla_blocked, blocked)
      finally:
        L._stla_reset_block()

  def test_row_shape(self):
    rows = L.parse_stla_materials(_text('stla_materials.html')) + \
      L.parse_stla_investor_day(_text('stla_investor_day_2026.html'))
    for r in rows:
      self.assertEqual(set(r), _ROW_KEYS, r['url'])
      self.assertIn(r['doc_type'], _DOC_TYPES)
      self.assertEqual(r['source'], 'ir')
      self.assertTrue(r['url'].startswith('https://www.stellantis.com/content/dam/'))

  def test_investor_day_links(self):
    self.assertEqual(L.stla_investor_day_links(_text('stla_investors.html')),
                     ['https://www.stellantis.com/en/investors/events/stellantis-investor-day-2026'])

  def test_investor_day(self):
    rows = L.parse_stla_investor_day(_text('stla_investor_day_2026.html'))
    pres = [r for r in rows if r['doc_type'] == 'investor_day']
    self.assertEqual(len(pres), 9)
    self.assertEqual(len(rows), 20)   # 발표 9 + 녹취록 11(세션 9 + Closing · Q&A)
    self.assertFalse(any('Full' in r['url'].rsplit('/', 1)[-1] for r in rows))
    self.assertFalse(any(r['url'].lower().endswith('.zip') for r in rows))
    self.assertTrue(all(r['published_at'] == '2026-05-21' for r in rows))
    self.assertTrue(all(r['form'] in ('investor-day-2026', 'investor-day-transcript') for r in rows))
    titles = {r['title'] for r in pres}
    self.assertIn('Investor Day 2026 — Strategic Plan', titles)
    self.assertIn('Investor Day 2026 — Asia Pacific', titles)
    self.assertIn('Investor Day 2026 — Q&A Session (Transcript)', {r['title'] for r in rows})

  def test_fetch_wiring(self):
    pages = {L.STLA_MATERIALS: _text('stla_materials.html'), L.STLA_INVESTORS: _text('stla_investors.html'),
             'https://www.stellantis.com/en/investors/events/stellantis-investor-day-2026':
               _text('stla_investor_day_2026.html')}
    with patch.object(L, 'playwright_pages', side_effect=lambda urls: [pages[u] for u in urls]):
      rows = L.fetch_stla(None, '2024-01-01')
    self.assertEqual(len(rows), 57)
    self.assertEqual(len({r['url'] for r in rows}), 57)
    self.assertIs(L.IR_LISTS['STLA'], L.fetch_stla)


if __name__ == '__main__':
  unittest.main()
