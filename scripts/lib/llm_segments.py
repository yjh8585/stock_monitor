"""부문별·지역별 매출·이익 읽기(API) — 코드가 고른 쪽(lib.customer_segments.pick_pages)만 보낸다.

계획 = docs/plans/2026-12-02-customers-segment-financials.md(결정 S2·S9). 호출 꼴 = llm_breakdown 과 같다
(summarize_customer_docs._call · 구조화 출력 · 같은 모델·단가 · max_tokens·refusal 은 Incomplete).

- 입력 = 고른 쪽마다 PNG + 그 쪽 글자층(많아야 MAX_PAGES 쪽) · 비PDF 는 본문(상한 MAX_CHARS).
- 응답 행은 extractor='llm' 으로 lib.customer_segments.verify 를 지난다(그 쪽 글자층에 값이 있어야 verified).
- 🔴 검사기가 거르는 규칙(수준 값만 · 합계·제거 행 제외 · 인용은 그 쪽 글자 그대로 · 기간 꼴 · 통화 목록)은
  SYSTEM 에도 같은 말로 적는다. 지시문을 바꾸면 PROMPT_VERSION 을 올린다.
"""
import base64

from lib.llm_breakdown import MAX_CHARS, usd  # noqa: F401 — 단가·본문 상한은 대수 표 읽기와 같다

PROMPT_VERSION = 's1-2026-12-02'

SYSTEM = """너는 자동차 회사 IR 문서에서 사업 부문별·지역별 «매출»과 «이익» 수준 값만 뽑는다.

규칙:
1. kind: segment(사업 부문 — 예 GMNA·GM Financial·차량부문·금융부문·브랜드 그룹) · region(지역·시장별 매출·이익).
   metric: revenue(매출) · profit(이익). 판매 대수·점유율·현금흐름·자산은 내지 않는다.
2. measure 는 문서의 지표 이름 그대로(예 「Net sales and revenue」「EBIT-adjusted」「Adjusted operating income」
   「Operating result」「매출액」「영업이익」), measure_ko 는 한국어 이름. 한 부문에 이익 지표가 여럿이면
   (예 Operating income 과 Adjusted operating income) 지표마다 따로 낸다. 지표를 바꿔 부르거나 합치지 않는다.
3. 수준 값만 — 증감률(「+11%」「−20% y/y」)·이익률(%)·비중(%)은 내지 않는다.
4. 합계·연결 합계·내부거래 제거·조정 행(Total · Consolidated · Eliminations · Adjustments · 합계 · 연결 · 내부거래)은 내지 않는다.
   상위 부문과 그 안의 하위 구분이 함께 실리면 상위만 낸다.
5. value 는 단위를 푼 전체 값이다 — 「$1,815 million」 → 1815000000 · 「12.3 bn EUR」 → 12300000000 · 「350,000 (단위: 억원)」
   → 35000000000000. 손실은 음수다(괄호 「(150)」·「△150」·「−150」).
6. unit 은 통화(KRW·USD·EUR·VND). 같은 표를 두 통화로 실으면(현지 통화와 달러 환산) 둘 다 낸다.
7. quote 는 그 쪽 글자층(아래 「p.N 글자층」)에 있는 글을 한 글자도 바꾸지 않고 연속 구간으로 옮긴다. 값이 그 안에 있어야 한다.
   값이 그림 속에만 있고 글자층에 없으면 그 쪽 글자층에서 그 항목 이름이 든 구간을 quote 로 적는다(검증에서 따로 처리된다).
8. page 는 PDF 쪽 번호(1부터), 쪽이 없는 문서는 null.
9. period_grain·period 꼴: quarter=YYYY-Qn · half=YYYY-H1/H2 · ytd=YYYY-NM(1~N월 누계, 예 2026-9M) · year=YYYY.
   회계연도가 1월에 시작하지 않으면 문서가 붙인 연도·분기 이름을 그대로 따른다.
10. 문서가 전년 같은 기간 값을 같은 표에 실으면 그 값도 낸다(기간이 다른 행). 없는 값을 짐작해 채우지 않는다.
11. definition 은 그 지표·부문의 뜻을 한국어 한 줄로(문서에 정의가 있으면 그 뜻) — 모르면 null.
값이 하나도 없으면 rows 를 빈 배열로."""

_NULLABLE_INT = {'anyOf': [{'type': 'integer'}, {'type': 'null'}]}
_NULLABLE_STR = {'anyOf': [{'type': 'string'}, {'type': 'null'}]}
SCHEMA = {
  'type': 'object', 'additionalProperties': False, 'required': ['rows'],
  'properties': {'rows': {'type': 'array', 'items': {
    'type': 'object', 'additionalProperties': False,
    'required': ['kind', 'metric', 'measure', 'measure_ko', 'label_raw', 'label_ko', 'period_grain', 'period', 'value',
                 'unit', 'quote', 'page', 'definition'],
    'properties': {
      'kind': {'type': 'string', 'enum': ['segment', 'region']},
      'metric': {'type': 'string', 'enum': ['revenue', 'profit']},
      'measure': {'type': 'string'},
      'measure_ko': {'type': 'string'},
      'label_raw': {'type': 'string'},
      'label_ko': {'type': 'string'},
      'period_grain': {'type': 'string', 'enum': ['quarter', 'half', 'ytd', 'year']},
      'period': {'type': 'string'},
      'value': {'type': 'number'},
      'unit': {'type': 'string', 'enum': ['KRW', 'USD', 'EUR', 'VND']},
      'quote': {'type': 'string'},
      'page': _NULLABLE_INT,
      'definition': _NULLABLE_STR,
    }}}},
}


def build_content(doc: dict, ticker: str, src, pages: list[int], pdf) -> list[dict]:
  """user 메시지 content 블록 — 머리 글 · (PDF) 고른 쪽마다 PNG + 그 쪽 글자층 · (비PDF) 본문.
  pdf = 쪽 렌더에 넘길 바이트 또는 파일 경로(summarize_customer_docs.pdf_source — 큰 PDF 는 경로)."""
  from lib.customer_doc_pages import render_page
  head = f'회사 {ticker} · {doc.get("doc_type")} · {doc.get("published_at")} · 제목 {doc.get("title")}'
  blocks = [{'type': 'text', 'text': head}]
  if src.is_pdf:
    for p in pages:
      png = render_page(pdf, p)
      if png:
        blocks.append({'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png',
                                                   'data': base64.b64encode(png).decode('ascii')}})
      blocks.append({'type': 'text', 'text': f'p.{p} 글자층:\n{src.text_for(p)}'})
    return blocks
  blocks.append({'type': 'text', 'text': f'본문(쪽 없음):\n{src.whole[:MAX_CHARS]}'})
  return blocks


def read_document(llm, doc: dict, ticker: str, src, pages: list[int], pdf) -> tuple[list, tuple[int, int]]:
  """(SegRow 목록, (입력 토큰, 출력 토큰)). 스키마 밖 행(필드 빠짐·형식 오류)은 버린다. API·JSON·Incomplete 예외는
  호출자가 그 문서만 격리한다(표식을 안 찍어 다음 실행이 다시 집는다)."""
  from lib.customer_segments import row_from_dict
  from summarize_customer_docs import _call
  messages = [{'role': 'user', 'content': build_content(doc, ticker, src, pages, pdf)}]
  result, _body, tok = _call(llm, SYSTEM, SCHEMA, messages)
  rows = []
  for r in result.get('rows') or []:
    try:
      rows.append(row_from_dict(r, extractor='llm'))
    except TypeError:
      continue
  return rows, tok
