"""고객사 IR 문서의 부문별·지역별 매출·이익 행 — 모양 검사 · 합계 행 거르기 · 쪽 고르기 · 쪽 글자층 대조 · 적재.

계획 = docs/plans/2026-12-02-customers-segment-financials.md(결정 S1~S9). 표 = customer_segment_ir(사외비).
호출 = scripts/collect_customer_segments.py(--scan 실측 · --company 정기·소급).

- 이익은 회사가 공시한 지표를 이름 그대로(measure · S2) — 한 부문에 지표가 둘이면 둘 다(S9 · 적재 키에 measure).
- 이익은 음수가 정상이다(적자 부문). 매출 음수는 내부거래 제거 행이라 버린다. 합계·제거 행도 버린다(쌓으면 두 번 센다).
- 검증 = 대수·점유율 표(lib.customer_breakdown)와 같은 함수 — quote_check.check_row 를 «그 쪽» 글자층에 ·
  증감률 꼴 거르기 · 배수 표지 검사. 그림 속 숫자는 두 번째 읽기가 없어 'image_only:' 로 남고 화면에 안 뜬다.
  SHORTCUT: 그림 속 숫자는 버려진다 → 많이 빠지면 독립 두 번째 읽기를 붙여 double_read 로 올린다(대수 표 C8 꼴).
- 쪽은 요약기의 C 재료에 기대지 않고 글자층 낱말 점수로 고른다 — 2년 소급 대상 문서 대부분이 요약이 없다(실측 2026-12-02).
- 적재는 문서 단위로 지우고 다시 넣는다 + customer_documents.segment_at 표식(요약 없는 문서에도 찍힌다).
"""
import re
from dataclasses import asdict, dataclass, fields

from lib import quote_check
from lib.customer_breakdown import EXTRACTORS, PERIOD_RE, SourcePages, looks_like_growth, scale_unmarked  # noqa: F401

KINDS = ('segment', 'region')
METRICS = ('revenue', 'profit')
UNITS = ('KRW', 'USD', 'EUR', 'VND')
GRAINS = ('quarter', 'half', 'ytd', 'year')
TABLE = 'customer_segment_ir'
MAX_PAGES = 6
MIN_AMOUNT = 1e4   # 부문 매출·이익은 통화 1단위로 적재한다 — 1만 미만이면 비율·증감률을 잘못 읽은 것

# --scan 이 훑는 문서 종류(부문 실적이 실릴 법한 것) · 정기·소급이 읽는 종류는 회사당 하나(결정 S8 — Task 2 실측으로 정한다).
SCAN_DOC_TYPES = ('presentation', 'earnings_release', 'shareholder_letter', 'periodic', 'prelim_results')
# 2026-12-02 --scan 실측(회사×종류 최신 2건 · 계획서 「Task 2 실측」 표) — PDF 로 쪽을 골라낼 수 있는 종류를 먼저.
# 폭스바겐 periodic·presentation 은 비PDF 안내 페이지라 점수 0 → 부문 영업이익 표가 본문에 있는 보도자료 · 스텔란티스는 PDF 후보 없음.
# GM 은 시범(Task 4)에서 발표자료 → 보도자료로 바꿨다 — 발표자료의 부문(GMNA·GMI) 값은 그림 차트뿐이라 「Automotive 전체」만
# 남았고, 보도자료(EDGAR 표)는 부문 매출·조정 EBIT 35/36 검증.
SEGMENT_DOC_TYPES: dict[str, tuple[str, ...]] = {
  'GM': ('earnings_release',),
  'RIVN': ('shareholder_letter',),
  'PII': ('presentation',),
  'VFS': ('shareholder_letter',),
  'STLA': ('earnings_release',),
  'VOW3.DE': ('earnings_release',),
  'P911.DE': ('periodic',),
  '005380': ('presentation',),
  '000270': ('presentation',),
  '012330': ('presentation',),
  '003620': ('presentation',),
}


class _PathPages(SourcePages):
  """큰 PDF(summarize_customer_docs.LargePdf — raw 없이 임시 파일 경로만)의 쪽별 글자층."""

  def __init__(self, path: str):
    import fitz  # pymupdf

    with fitz.open(path) as doc:
      self.pages = [p.get_text() for p in doc]
    self.whole = '\n'.join(self.pages)


def source_pages(content) -> SourcePages:
  """원문 → 쪽별 글자층. 큰 PDF 는 경로로 연다(SourcePages 는 raw 만 봐서 그 경로면 빈 글이 된다 — Codex #22)."""
  path = getattr(content, 'path', None)
  return _PathPages(path) if path else SourcePages(content)


@dataclass
class SegRow:
  kind: str
  metric: str
  measure: str
  measure_ko: str
  label_raw: str
  label_ko: str
  period_grain: str
  period: str
  value: float
  unit: str
  quote: str
  page: int | None = None
  definition: str | None = None
  extractor: str = 'llm'


_ROW_FIELDS = {f.name for f in fields(SegRow)}


def row_from_dict(d: dict, extractor: str = 'llm') -> SegRow:
  """JSON 한 행 → SegRow. 회사·문서 id 는 받지 않는다(문서 행에서 채운다)."""
  kw = {k: v for k, v in d.items() if k in _ROW_FIELDS}
  kw.setdefault('extractor', extractor)
  return SegRow(**kw)


# 합계·제거 행 — 부문을 쌓는 차트에 넣으면 회사 전체가 두 번 잡힌다. 낱말 경계로만 본다('Totalenergies' 는 부문 이름).
_TOTAL_RE = re.compile(
  r'^(?:group\s+)?total(?:\s|$)|\btotal$|^consolidated\b|elimination|^adjustments?$|^reconciling'
  r'|adjustments?$|합계|총계|^연결(?:\s|$)|연결\s*조정|조정$|내부\s*거래'
)


def is_total_label(label: str) -> bool:
  return _TOTAL_RE.search(label.strip().lower()) is not None


def shape_problem(r: SegRow) -> str | None:
  if r.kind not in KINDS:
    return f'kind:{r.kind}'
  if r.metric not in METRICS:
    return f'metric:{r.metric}'
  if r.unit not in UNITS:
    return f'unit:{r.unit}'
  if r.extractor not in EXTRACTORS:
    return f'extractor:{r.extractor}'
  if r.period_grain not in GRAINS:
    return f'grain:{r.period_grain}'
  if not PERIOD_RE[r.period_grain].match(str(r.period)):
    return f'period:{r.period}'
  for k in ('measure', 'measure_ko', 'label_raw', 'label_ko', 'quote'):
    if not str(getattr(r, k) or '').strip():
      return f'empty:{k}'
  try:
    v = float(r.value)
  except (TypeError, ValueError):
    return 'value'
  if r.metric == 'revenue' and v < 0:
    return 'negative_revenue'
  # 증감률·이익률을 금액으로 잘못 읽은 꼴('EBIT -5%' → -5). 음수는 looks_like_growth 를 그냥 지나가므로 여기서 막는다
  # (그 함수는 부호 붙은 수를 값과 견줄 때 크기가 아니라 부호째 견준다 — Codex 계획 대조 #18).
  if 0 < abs(v) < MIN_AMOUNT:
    return 'too_small'
  return None


# 쪽 점수 낱말 — 이익 지표 · 구분 축 · 매출. 영문은 소문자로 맞춘 글에서 찾는다.
# 「deliveries by region」(대수)·안내 문단(숫자 없음)은 0점이어야 한다(시험 표본).
_PROFIT_RE = re.compile(r'ebit|operating\s+(?:income|profit|result|loss)|\baoi\b|adjusted\s+operating'
                        r'|gross\s+(?:profit|margin)|영업\s*(?:이익|손실)')
_AXIS_RE = re.compile(r'segment|by\s+(?:region|market|geograph)|regional|geographic|부문|지역별')
_REVENUE_RE = re.compile(r'net\s+(?:sales|revenues?)|revenues?|매출')
_NUM_RE = re.compile(r'\(?\d[\d,]*(?:\.\d+)?\)?')
_MIN_NUMBERS = 4


def page_score(text: str) -> float:
  """부문·지역 실적 표가 있을 법한 정도 — 0 이면 읽지 않는다.
  이익 낱말이 있거나(부문 이름만 나열한 VW 「Operating result」 표) 구분 축 + 매출 낱말이 함께 있어야 하고 숫자가 4개 이상."""
  t = text.lower()
  nums = len(_NUM_RE.findall(t))
  if nums < _MIN_NUMBERS:
    return 0.0
  profit, axis, revenue = (len(p.findall(t)) for p in (_PROFIT_RE, _AXIS_RE, _REVENUE_RE))
  if not profit and not (axis and revenue):
    return 0.0
  return 3 * profit + 2 * axis + revenue + min(nums, 40) / 10


def pick_pages(src: SourcePages, max_pages: int = MAX_PAGES) -> list[int]:
  """점수 높은 쪽(1부터) 최대 max_pages 개 — 쪽 순서로. PDF 가 아니면 빈 목록(본문 전체를 읽는다)."""
  if not src.is_pdf:
    return []
  scored = [(page_score(t), i + 1) for i, t in enumerate(src.pages)]
  top = sorted((s for s in scored if s[0] > 0), key=lambda s: (-s[0], s[1]))[:max_pages]
  return sorted(p for _, p in top)


# EDGAR 표 글자의 빈 칸은 홀로 선 '-' 로 나온다('281 - 795' = 빈 칸 다음 795). 그대로 두면 증감률·부호 검사가
# '-795' 로 읽어 정상 값을 버린다(시범 1/36 · Codex 원문 대조로 값은 맞음 확인). 붙은 '-795' 는 진짜 음수라 둔다.
_EMPTY_CELL_RE = re.compile(r'(?<!\S)[-–—](?!\S)')
# % 가 붙은 칸(이익률·증감률) — 그 수를 배수만 바꿔 금액으로 읽은 행을 거른다('(5.0)%' → -5e6 · 최종 검토 탐침).
_PCT_CELL_RE = re.compile(r'(\d[\d,]*(?:\.\d+)?)\s*\)?\s*%')


def _pct_cell(quote: str, value: float) -> bool:
  v = abs(float(value))
  for m in _PCT_CELL_RE.finditer(quote):
    n = float(m.group(1).replace(',', ''))
    if n and any(abs(v - n * 10 ** k) <= 1e-9 * max(v, 1) for k in (0, 3, 6, 8, 9, 12)):
      return True
  return False


def verify(r: SegRow, src: SourcePages) -> tuple[bool, str]:
  """(verified, note). PDF 는 쪽 번호가 있어야 하고 범위 안이어야 한다(다른 쪽 글로 통과하지 않게)."""
  why = shape_problem(r)
  if why:
    return False, f'shape:{why}'
  if is_total_label(r.label_raw):
    return False, 'total_label'
  if looks_like_growth(_EMPTY_CELL_RE.sub(' ', r.quote), r.value):
    return False, 'growth_rate'
  if _pct_cell(r.quote, r.value):
    return False, 'pct_cell'
  if src.is_pdf:
    if r.page is None:
      return False, 'no_page'
    if not 1 <= r.page <= len(src.pages):
      return False, 'page_out_of_range'
  text = src.text_for(r.page)
  ok, note = quote_check.check_row(r, text)
  if ok:
    return (False, 'scale_not_in_source') if scale_unmarked(r, text) else (True, 'ok')
  if r.extractor == 'llm':
    return False, f'image_only:{note}'
  return False, note


def _norm_measure(m: str) -> str:
  return re.sub(r'[^0-9a-z가-힣]', '', str(m).lower())


def cross_check(results: list[tuple[SegRow, bool, str]]) -> list[tuple[SegRow, bool, str]]:
  """같은 문서 안 교차 검사 — 인용 대조는 「숫자가 인용에 있나」만 봐서 한 줄에 나란한 전년·당년, 매출·이익을 서로
  바꿔 붙여도 통과한다(최종 검토 · 시범 76행엔 0건). 싼 두 꼴만 미검증으로 내린다(틀린 값보다 빈 칸이 낫다):
  - 구분·지표·꼴·통화가 같은데 기간만 다른 두 행의 값이 같다 → 둘 다 'dup_across_periods'
  - 같은 칸(구분·꼴·기간·통화)의 이익이 매출과 같다 → 이익 행 'profit_eq_revenue'
  - 같은 기간 매출 묶음(종류·지표 이름·꼴·기간·통화)에서 하나라도 떨어졌다 → 남은 매출 행도 'partial_group'.
    차트는 기간마다 한 문서의 구분을 쌓으니 일부만 남으면 막대가 전체 매출처럼 보인다(2026-12-02 실데이터 ·
    포르쉐 2024 금융서비스만). 합계 줄(total_label)은 원래 빠지는 줄이라 세지 않는다 · 이익은 표가 줄별이라 둔다.
  SHORTCUT: 행·열 머리 대조가 아니다 → 실데이터에서 엇갈림이 보이면 인용을 「행 이름 + 그 칸 숫자」로 좁히고 열 머리를 대조한다."""
  out = list(results)
  verified = [i for i, (_, ok, _n) in enumerate(out) if ok]
  series: dict[tuple, list[int]] = {}
  for i in verified:
    r = out[i][0]
    series.setdefault((r.kind, r.metric, _norm_measure(r.measure), r.label_raw, r.period_grain, r.unit, float(r.value)),
                      []).append(i)
  for idx in series.values():
    if len({out[i][0].period for i in idx}) > 1:
      for i in idx:
        out[i] = (out[i][0], False, 'dup_across_periods')
  revenue = {(r.kind, r.label_raw, r.period_grain, r.period, r.unit, float(r.value))
             for r, ok, _n in out if ok and r.metric == 'revenue'}
  for i, (r, ok, _n) in enumerate(out):
    if ok and r.metric == 'profit' and (r.kind, r.label_raw, r.period_grain, r.period, r.unit, float(r.value)) in revenue:
      out[i] = (r, False, 'profit_eq_revenue')
  group = lambda r: (r.kind, _norm_measure(r.measure), r.period_grain, r.period, r.unit)
  broken = {group(r) for r, ok, n in out if not ok and n != 'total_label' and r.metric == 'revenue'}
  for i, (r, ok, _n) in enumerate(out):
    if ok and r.metric == 'revenue' and group(r) in broken:
      out[i] = (r, False, 'partial_group')
  return out


# 저장할 수 없는 모양 — DB CHECK(종류·지표·통화·꼴·추출기)에 걸리거나 숫자가 아니다. 넣으면 문서 전체 insert 가 깨진다.
_UNSTORABLE = ('kind', 'metric', 'unit', 'extractor', 'grain', 'value', 'empty')   # empty = None 이면 NOT NULL


def _key(r: SegRow) -> tuple:
  # unit 포함 — 현지 통화와 달러 환산을 나란히 싣는 공시가 있다(Codex #25 · 마이그레이션 UNIQUE 와 같은 칸)
  return (r.kind, r.metric, r.measure, r.label_raw, r.period_grain, r.period, r.unit)


def payloads(doc: dict, results: list[tuple[SegRow, bool, str]]) -> tuple[list[dict], int]:
  """(적재 행, 충돌 수). 같은 키가 두 번 오면 하나만(UNIQUE) — 검증된 쪽이 이긴다(대수 표 payloads 와 같은 규칙)."""
  out, seen, conflicts = [], {}, 0
  for r, ok, note in results:
    if note.startswith('shape:') and note.split(':')[1] in _UNSTORABLE:
      continue
    row = {**asdict(r), 'company_id': doc['company_id'], 'document_id': doc['id'], 'published_at': doc['published_at'],
           'value': float(r.value), 'verified': bool(ok), 'verify_note': note}
    k = _key(r)
    if k in seen:
      prev = out[seen[k]]
      if abs(prev['value'] - row['value']) > 1e-9:
        conflicts += 1
      if ok and not prev['verified']:
        out[seen[k]] = row
      continue
    seen[k] = len(out)
    out.append(row)
  return out, conflicts


def save_document(ws, doc_id: int, rows: list[dict], *, now: str) -> None:
  """문서 행을 지우고 다시 넣은 뒤 처리 표식. 0행 문서도 표식은 찍는다(다시 사지 않게).
  🔴 지우기 «전에» 표식부터 지운다 — 넣기가 실패해도 표식이 비어 다음 실행이 다시 집는다(대수 표 save_document 와 같은 순서).
  SHORTCUT: 지우기·넣기가 한 트랜잭션이 아니다 → 그 사이 빈 화면도 안 되면 RPC 하나로 묶는다."""
  ws.table('customer_documents').update({'segment_at': None}).eq('id', doc_id).execute()
  ws.table(TABLE).delete().eq('document_id', doc_id).execute()
  if rows:
    ws.table(TABLE).insert(rows).execute()
  ws.table('customer_documents').update({'segment_at': now}).eq('id', doc_id).execute()
