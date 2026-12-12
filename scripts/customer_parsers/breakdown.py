"""지역·차종·점유율 «수준» 값 코드 파서(C-3) — 스텔란티스 IR 팩트시트·발표자료(2026-12-11 · EDGAR 6-K 에서 교체) ·
폴라리스 EDGAR 8-K · 포르쉐 팩트시트 XLSX · 폭스바겐 분기 인도 보도자료(2026-11-13 — 사용자 「폭스바겐 지역·차종·점유율이
제대로 집계 안 됐다」).

계획 = docs/plans/2026-11-11-customers-page-revisions.md 「Task C-3」. 행 꼴·검사 = lib/customer_breakdown.py(Row · verify).
숫자 수집기 등록부(customer_parsers.MODULE_NAMES)에 넣지 않는다 — collect_customer_breakdown.py 만 부른다.

parse(ticker, doc, content) →
  None            이 문서는 코드 몫이 아니다(그 회사 파서가 없거나 서식 표지가 없다) → 정기 실행은 API 읽기로
  STAMP_ONLY      코드 몫인데 읽을 표가 없다(스텔란티스 EDGAR · 표 없는 발표자료 · Investor Day) → 행 0개로 표식만
  (rows, unknown) 서식을 알아봤다. rows 가 비면 꼴이 바뀐 것 → 호출부가 처리 표식을 찍지 않고 경고한다.
                  unknown = 처음 보는 권역·차종 라벨(행을 만들지 않는다 — 엉뚱한 권역에 붙이지 않게) → 라벨 사전에 더할 것.

인용(quote)은 원문 표 행의 연속 구간(row_text 의 부분 문자열) · 열 고르기는 머리 글로 한다(quote_check 는 열을 잘못
골라도 같은 행 안의 숫자면 통과시킨다 — 열 선택은 파서 책임).

실물(2026-11-12 · 문서 2·4·8·10 / 2149~2151·2169)로 확인한 꼴:
- 스텔란티스: 아래 「스텔란티스」 절 머리 설명(2026-12-11 실물 — 팩트시트 2쪽 시계열 · 발표자료 KEY COMMERCIAL METRICS 쪽).
- 폴라리스: 문장 「North America sales of $1,815 million represented 89 percent of total Company sales and increased 14
  percent from $1,586 million in the third quarter of 2025」 · International 같은 꼴(전년 값 없음). 4분기판은 전년 값이
  「from $1,481 million in 2024」 라 분기인지 모른다 → 「in the <서수> quarter of YYYY」 일 때만 전년 행을 낸다.
  부문 매출 표 「Q3 2026 | Q3 2025 | Change | …」 다음 「Polaris Powersports | $ | 1,822.1 | $ | 1,543.2 | 18 | % | …」.
- 포르쉐: porsche.fetch 가 만든 시트 표 — '03 - Sales_deliveries by Region'·'04 - Sales_deliveries by Model' 의 분기 단독
  블록(porsche._fs_block — 누계 블록은 안 읽는다). 빈 칸 = 그 분기 없음. 팩트시트의 모든 분기를 담는다(계획서 C 상세).
"""
import re

from customer_parsers.base import to_number
from customer_parsers.porsche import _fs_block, _FS_DLV_SHEET, _FS_INT
from customer_parsers.vw import _DELIV_Q, _END_MONTH, _START_MONTH
from lib.customer_breakdown import Row
from lib.doc_text import norm_text, row_text

_NUM = re.compile(r'\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?')   # 음수·괄호(증감 칸)는 수준 값이 아니다
_ORD = {'first': 1, 'second': 2, 'third': 3, 'fourth': 4}

# ── 공용 ──────────────────────────────────────────────────────────────────────

def _filled(row) -> list[tuple[int, str]]:
  return [(i, norm_text(c)) for i, c in enumerate(row) if norm_text(c)]


def _long_enough(cells: list[str], n: int) -> str:
  """앞 n 칸의 row_text — 정규화 뒤 12자 미만이면 뒤 칸을 이어 붙인다(quote_check 는 '|' 를 지우고 12자 미만 인용은
  글자 라벨이 있어야 인정한다 → '911 | 11,683' 은 숫자뿐이라 원문에 있어도 떨어진다)."""
  from lib.quote_check import MIN_FRAG, normalize
  while n < len(cells) and len(normalize(row_text(cells[:n]))) < MIN_FRAG:
    n += 1
  return row_text(cells[:n])


# 「이 문서는 코드 몫인데 읽을 표가 없다」 — 수집기는 행 0개로 처리 표식만 찍는다(경고 없음 · API 로 넘기지 않음).
# None(코드 몫 아님 → API) · ([], …)(표를 알아봤는데 0행 → 꼴이 바뀜 경고)과 다르다.
STAMP_ONLY = type('StampOnly', (), {'__repr__': lambda self: 'STAMP_ONLY'})()


def _pdf_pages(content) -> list[tuple[int | None, str]]:
  """(쪽 번호, 그 쪽 글자층) — 검사기(SourcePages)와 같은 pymupdf 글이라 인용이 그 쪽에서 그대로 찾아진다.
  PDF 가 아니면 본문 하나(쪽 없음 — 검사기도 본문 전체로 본다)."""
  from lib.customer_breakdown import SourcePages
  src = SourcePages(content)
  if src.is_pdf:
    return [(i + 1, t) for i, t in enumerate(src.pages)]
  return [(None, getattr(content, 'text', '') or '')]


def _lines(text: str) -> list[str]:
  return [s for s in (norm_text(x) for x in text.split('\n')) if s]


# ── 스텔란티스(2026-12-11 출처 교체 · 사용자 선택 S5·S6) ─────────────────────
# 출하 = IR 분기 팩트시트 2쪽 «Shipments» 시계열 · 점유율 = IR 실적 발표자료 「KEY COMMERCIAL METRICS」 쪽 표 ·
# EDGAR 6-K 는 표식만(STAMP_ONLY — 옛 EDGAR 권역 표·점유율 문장 파서는 지웠다). 계획 docs/plans/2026-12-11-customers-stellantis-ir.md.
# 실물(2026-12-11 · Q3 2026 판 · 가장 옛 판 H1 2024)로 확인한 꼴 — pymupdf 쪽 글은 셀이 한 줄씩:
#  - 팩트시트: 기간 머리 「FY '22 · H1 '23 · … · Q3 '26」(FY '24 뒤에 「as reported」·「as adjusted(2)」 줄이 붙어 같은 해가 두 칸
#    — 2026 재분류 반영값 as adjusted 만 읽는다) → 블록 줄 「Combined Shipments - incl. JVs (000 units)(1)」(옛 판
#    「Combined shipments - excl. JVs (000 units) (1)」 — 이름이 excl. 이어도 Combined 다) → 그룹 합계 N칸 → 권역 줄 + N칸 … →
#    「Consolidated …」 블록 → 재고 표(「March '25」)에서 끝. 같은 쪽 아래 재작성 대조표(As reported / Adjustments / As adjusted)에
#    같은 블록 이름이 또 나오지만 기간 머리 바로 뒤가 아니라 읽지 않는다. 옛 판 권역 줄엔 「(000 units)」가 붙고 쉼표 없는 수(1362).
#  - 발표자료: 머리 「Q 3  2 0 2 6  K E Y  C O M M E R C I A L  M E T R I C S」(글자 사이 띄움 · YTD 쪽은 「S E P T  Y T D …」) →
#    묶음 머리 4줄(STLA Combined Sales · STLA Market Share · STLA + LPM Combined Sales* · STLA + LPM Market Share*) → 기간 칸
#    (Q3 '26 · Q3 '25 · Δ) × 4 → 권역 줄 + 12칸 … → Total. 점유율은 둘째 묶음(리프모터 제외 값)의 이번·전년 칸(결정 C7 — 둘 다).
#    2024~2025 판(머리에 연도가 없다 — 「Q1 KEY COMMERCIAL METRICS」·「FULL YEAR …」·「H2 …」·「YTD …」)에도 표는 있지만 글자층이
#    열 순서로 뒤섞여(권역 이름과 점유율 짝이 떨어져 있다 · 2026-12-12 실물 9편) 아래 parse_stla_commercial_old 가 좌표로 읽는다.
STLA_REGIONS = {
  'NORTH AMERICA': '북미',
  'ENLARGED EUROPE': '확대 유럽',
  'MIDDLE EAST & AFRICA': '중동·아프리카',
  'SOUTH AMERICA': '남미',
  'CHINA AND INDIA & ASIA PACIFIC': '중국·인도·아시아태평양',   # 2025 까지의 부문 이름(2026 판 팩트시트도 연결 블록은 이 이름)
  'CHINA & INDIA & ASIA PACIFIC': '중국·인도·아시아태평양',     # 옛 팩트시트(H1 2024) 표기
  'ASIA PACIFIC': '아시아태평양',                                # 2026 1분기판부터의 부문 이름
  'MASERATI': '마세라티(브랜드 부문)',
}
STLA_DEF = {
  'shipments': '스텔란티스 부문별 연결 출하(공장 → 딜러·유통사 · 합작사 제외 · 천 대 단위 발표)',
  'combined_shipments': '스텔란티스 부문별 합산 출하(연결 출하 + 연결하지 않는 합작사 출하 · 천 대 단위 발표)',
}
STLA_SHARE_KO = {'North America': '북미', 'Enlarged Europe': '확대 유럽', 'South America': '남미',
                 'Middle East & Africa': '중동·아프리카', 'Asia Pacific': '아시아태평양'}
STLA_SHARE_DEF = '스텔란티스 발표 시장 점유율(승용+경상용 · 회사가 인용한 제3자 산업 통계 · 리프모터 제외 값)'
_STLA_SKIP = {'Total'}   # 그룹 합계 행 — 권역이 아니다(모르는 라벨로 알리지도 않는다)
_FS_COL = re.compile(r"(FY|H[12]|Q[1-4]) '(\d\d)")
_FS_BASIS = re.compile(r'as (reported|adjusted)(?:\s*\(\d\))?', re.I)
_FS_BLOCK = re.compile(r'(Combined|Consolidated) shipments\b.*\(000 units\)', re.I)
_FS_UNITS = re.compile(r'\s*\(000 units\)$')
_CM_HEAD = re.compile(r'(?:Q([1-4])|H([12])|([A-Z]{3,5})YTD)(20\d\d)KEYCOMMERCIALMETRICS')
_CM_COL = re.compile(r"(Q[1-4]|H[12]|FY|YTD) '(\d\d)")
_CM_CELL = re.compile(r'[+-]?\(?\d[\d,]*(?:\.\d+)?\)?\s*%?(?:\s*bps)?|-%?|—|n\.?m\.?', re.I)   # 「-%」 = 증감 0(Q1 2026 판)
_CM_SHARE = re.compile(r'(\d{1,2}(?:\.\d{1,2})?)%')
_MONTH3 = {m: i + 1 for i, m in enumerate(('JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV',
                                           'DEC'))}


def _fs_period(m: re.Match) -> tuple[str, str]:
  kind, year = m[1], f'20{m[2]}'
  if kind == 'FY':
    return 'year', year
  return ('half', f'{year}-{kind}') if kind[0] == 'H' else ('quarter', f'{year}-{kind}')


def _fs_values(lines: list[str], i: int, n: int) -> list[float] | None:
  cells = lines[i:i + n]
  if len(cells) < n or not all(_NUM.fullmatch(c) for c in cells):
    return None
  return [to_number(c) for c in cells]


def parse_stla_factsheet(pages: list[tuple[int | None, str]]) -> tuple[list[Row], list[str]] | None:
  """팩트시트 쪽들 → (권역 출하 행, 처음 보는 권역·합계 불일치 이름). 출하 표가 어디에도 없으면 None.
  검산: 블록마다 기간 칸별로 권역 합 ≈ 그룹 합계 줄(각 칸이 천 대 반올림이라 ±권역 수 × 0.5) — 안 맞는 «기간 칸»만 그 블록에서 버리고 unknown 에 「합계 불일치」로 알린다(다른 칸은 싣는다)."""
  rows: list[Row] = []
  unknown: list[str] = []
  found = False
  for page, text in pages:
    lines = _lines(text)
    i = 0
    while i < len(lines):
      if not _FS_COL.fullmatch(lines[i]):
        i += 1
        continue
      cols: list[tuple[str, str] | None] = []
      while i < len(lines) and ((m := _FS_COL.fullmatch(lines[i])) or (cols and _FS_BASIS.fullmatch(lines[i]))):
        if m:
          cols.append(_fs_period(m))
        elif _FS_BASIS.fullmatch(lines[i])[1].lower() == 'reported':
          cols[-1] = None   # 같은 해 as adjusted 칸이 뒤따른다
        i += 1
      n = len(cols)
      while n > 1 and i < len(lines) and (bm := _FS_BLOCK.match(lines[i])):
        total = _fs_values(lines, i + 1, n)
        if total is None:
          break
        found = True
        metric = 'combined_shipments' if bm[1].lower() == 'combined' else 'shipments'
        regs: list[tuple[int, list[float]]] = []
        j = i + 1 + n
        while j < len(lines) and not _FS_BLOCK.match(lines[j]) and not _NUM.fullmatch(lines[j]):
          vals = _fs_values(lines, j + 1, n)
          if vals is None:
            m = 0
            while j + 1 + m < len(lines) and m < n and _NUM.fullmatch(lines[j + 1 + m]):
              m += 1
            # 빈 칸이 글자층에서 빠진 «권역» 줄(H1 2026 판 마세라티 17/18) — 어느 칸인지 몰라 행은 안 만들고 표는 계속.
            # 권역 이름이 아니면 표 끝(재고 표 달 머리 등 — 건너뛰면 다른 표 숫자를 출하로 읽는다 · 검토 Codex)
            if 0 < m < n and _FS_UNITS.sub('', lines[j]).upper() in STLA_REGIONS:
              unknown.append(f'{_FS_UNITS.sub("", lines[j])} 칸 수 {m}/{n}(빈 칸 — 행 안 만듦)')
              j += 1 + m
              continue
            break   # 표 끝(재고 표 머리 「March '25」 등)
          regs.append((j, vals))
          j += 1 + n
        bad = {c for c in range(n) if cols[c] and abs(sum(v[c] for _, v in regs) - total[c]) > 0.5 * len(regs) + 0.01}
        for c in sorted(bad):
          unknown.append(f'{metric} {cols[c][1]} 합계 불일치')
        for j0, vals in regs:
          label = _FS_UNITS.sub('', lines[j0])
          key = label.upper()
          if key not in STLA_REGIONS:
            if label not in unknown:
              unknown.append(label)
            continue
          for c, per in enumerate(cols):
            if per is None or c in bad or vals[c] == 0:
              continue
            quote = ' '.join(lines[j0:j0 + 2 + c])   # 권역 줄부터 이 칸까지(쪽 글자층의 연속 구간)
            rows.append(Row('region', metric, label, STLA_REGIONS[key], per[0], per[1], round(vals[c] * 1000), 'units',
                            quote, page, STLA_DEF[metric], 'code'))
        i = j
  return (rows, unknown) if found else None


def _cm_period(m: re.Match, ytd_month: int | None) -> tuple[str, str] | None:
  kind, year = m[1], f'20{m[2]}'
  if kind == 'YTD':
    return ('ytd', f'{year}-{ytd_month}M') if ytd_month else None
  if kind == 'FY':
    return 'year', year
  return ('half', f'{year}-{kind}') if kind[0] == 'H' else ('quarter', f'{year}-{kind}')


def parse_stla_commercial(pages: list[tuple[int | None, str]]) -> tuple[list[Row], list[str]] | None:
  """발표자료 쪽들 → (권역 시장 점유율 행, 처음 보는 권역). 「KEY COMMERCIAL METRICS」 표가 없으면 None."""
  rows: list[Row] = []
  unknown: list[str] = []
  found = False
  for page, text in pages:
    lines = _lines(text)
    head = next((hm for x in lines if (hm := _CM_HEAD.fullmatch(re.sub(r'\s+', '', x).upper()))), None)
    if head is None or 'STLA Market Share' not in lines:
      continue
    ytd_month = _MONTH3.get((head[3] or '')[:3])
    g0 = lines.index('STLA Market Share')
    groups = g0
    while groups > 0 and lines[groups - 1].startswith('STLA'):
      groups -= 1
    share_group = g0 - groups
    i = g0 + 1
    while i < len(lines) and lines[i].startswith('STLA'):
      i += 1
    n_groups = i - groups
    cols = []
    while i < len(lines) and (_CM_COL.fullmatch(lines[i]) or lines[i].startswith('Δ')):
      cols.append(lines[i])
      i += 1
    if not cols or len(cols) % n_groups:
      continue
    per_group = len(cols) // n_groups
    pm = [_CM_COL.fullmatch(c) for c in cols[share_group * per_group:(share_group + 1) * per_group]]
    pers = [_cm_period(m, ytd_month) if m else None for m in pm]
    found = True
    while i < len(lines):
      label, cells = lines[i], lines[i + 1:i + 1 + len(cols)]
      if len(cells) < len(cols) or not all(_CM_CELL.fullmatch(c) for c in cells):
        break   # 표 끝(「000 units」)
      i += 1 + len(cols)
      if label in _STLA_SKIP:
        continue
      if label not in STLA_SHARE_KO:
        unknown.append(label)
        continue
      for k, per in enumerate(pers):
        c = share_group * per_group + k
        sm = _CM_SHARE.fullmatch(cells[c])
        if per is None or not sm:
          continue
        quote = ' '.join([label] + cells[:c + 1])
        rows.append(Row('share', 'market_share', label, STLA_SHARE_KO[label], per[0], per[1], float(sm[1]), 'share_pct',
                        quote, page, STLA_SHARE_DEF, 'code'))
  return (rows, unknown) if found else None


# 옛 판(2024 Q1 ~ FY 2025 · 사용자 선택 2026-12-12 「좌표로 옛 판도 읽기」) — 머리 「Q1 KEY COMMERCIAL METRICS」(연도 없음 · 「FULL
# YEAR」·「H2」·「YTD」) · 막대그래프 아래 「MARKET SHARE (1)」 줄에 권역마다 점유율 두 칸(왼쪽 = 범례 위 해 = 올해 · 오른쪽 = 전년 —
# Q1 2025 판 왼쪽이 새 판 Q1 '25 칸과 같고 오른쪽이 Q1 2024 판 왼쪽과 맞는다) · 권역 이름은 그 위 같은 열(x)에. 글자층 순서는 권역
# 이름과 짝이 떨어져 있어 낱말 좌표로 짝짓는다. 마지막 짝 열은 이름이 글자가 아니라 마세라티 로고라 버린다(이름 없는 열 = 싣지 않음).
# 권역 구분은 그때 회사 발표 그대로(중국 · 인도&아태 따로 — 2026 판은 아시아태평양 하나).
_OLD_CM_HEAD = re.compile(r'(Q[1-4]|H[12]|FULL YEAR|YTD) KEY COMMERCIAL METRICS')
STLA_OLD_COLS = {'NORTH': 'North America', 'ENLARGED': 'Enlarged Europe', 'MIDDLE': 'Middle East & Africa',
                 'SOUTH': 'South America', 'INDIA': 'India & Asia Pacific', 'CHINA': 'China'}
STLA_OLD_SHARE_KO = {**STLA_SHARE_KO, 'India & Asia Pacific': '인도·아시아태평양', 'China': '중국'}
_OLD_COL_TOL = 30   # 칸 가운데 ↔ 권역 이름 가운데 허용 거리(pt · 실물 최대 ≈ 25 · 이웃 열 칸은 ≥ 50)
_OLD_LEGEND_KIND = re.compile(r'FY|Q[1-4]|H[12]|YTD')


def _pdf_words(content) -> list[tuple[int, list[tuple]]]:
  """(쪽 번호, pymupdf 낱말 [(x0, y0, x1, y1, 낱말, …)]) — PDF 가 아니면 []."""
  raw = getattr(content, 'raw', b'') or b''
  if raw[:5] != b'%PDF-':
    return []
  import fitz  # pymupdf

  with fitz.open(stream=raw, filetype='pdf') as doc:
    return [(i + 1, p.get_text('words')) for i, p in enumerate(doc)]


def parse_stla_commercial_old(pages: list[tuple[int, list[tuple]]]) -> tuple[list[Row], list[str]] | None:
  """옛 판 발표자료 쪽 낱말들 → (권역 점유율 행, 알림). 옛 꼴 점유율 쪽이 없으면 None.
  누계(YTD) 쪽은 같은 문서 분기 쪽(Q3 → 9월)에서 달을 정한다 — 분기 쪽이 없으면 싣지 않고 알린다."""
  heads = []
  for page, ws in pages:
    top = ' '.join(w[4] for w in sorted((w for w in ws if w[1] < 45), key=lambda w: w[0]))
    if hm := _OLD_CM_HEAD.search(top):
      heads.append((page, ws, hm[1]))
  if not heads:
    return None
  rows: list[Row] = []
  unknown: list[str] = []
  tables = []   # (쪽, 낱말, 종류, 범례 [올해, 전년], MARKET 줄 y)
  for page, ws, kind in heads:
    mk = next((w for w in ws if w[4] == 'MARKET' and any(v[4] == 'SHARE' and abs(v[1] - w[1]) < 3 for v in ws)), None)
    if mk is None:
      unknown.append(f'p.{page} MARKET SHARE 줄 없음')
      continue
    y = mk[1]
    # 범례 = 「FY 2025」·「Q3 2024」·「YTD 2024」 — 연도 바로 왼쪽 같은 줄에 종류 낱말이 있어야 한다(위 = 올해 = 짝의 왼쪽)
    legend = sorted((w for w in ws if re.fullmatch(r'20\d\d', w[4]) and w[0] < 110 and 45 < w[1] < y
                     and any(abs(v[1] - w[1]) < 3 and 0 <= w[0] - v[2] < 8 and _OLD_LEGEND_KIND.fullmatch(v[4])
                             for v in ws)), key=lambda w: w[1])
    if len(legend) != 2 or int(legend[0][4]) != int(legend[1][4]) + 1:
      unknown.append(f'p.{page} 범례 꼴 다름')
      continue
    tables.append((page, ws, kind, [legend[0][4], legend[1][4]], y))
  for page, ws, kind, years, y in tables:
    if kind == 'YTD':   # 누계 달 = 같은 해 범례를 가진 분기 표 쪽(Q3 → 9월)
      q = next((int(k[1]) for _, _, k, yrs, _ in tables if k[0] == 'Q' and yrs == years), None)
      if q is None:
        unknown.append(f'p.{page} 누계 달 모름(같은 해 분기 표 없음)')
        continue
    pers = [('year', yr) if kind == 'FULL YEAR' else ('ytd', f'{yr}-{3 * q}M') if kind == 'YTD'
            else ('half' if kind[0] == 'H' else 'quarter', f'{yr}-{kind}') for yr in years]
    anchors = [((w[0] + w[2]) / 2, STLA_OLD_COLS[w[4]]) for w in ws if w[4] in STLA_OLD_COLS and y - 45 < w[1] < y]
    cells = sorted((w for w in ws if abs(w[1] - y) < 4 and _CM_SHARE.fullmatch(w[4])), key=lambda w: w[0])
    # 칸마다 가장 가까운 권역 이름(허용 거리 안)에 붙인다 — 이름 없는 로고 열 칸은 어디에도 안 붙는다.
    # 권역마다 정확히 두 칸일 때만 싣는다(칸이 빠졌는데 왼쪽부터 둘씩 묶으면 짝이 밀려 남의 값이 인용 대조까지 통과한다).
    by_label: dict[str, list] = {label: [] for _, label in anchors}
    for c in cells:
      cx = (c[0] + c[2]) / 2
      near = min(anchors, key=lambda a: abs(a[0] - cx), default=None)
      if near is not None and abs(near[0] - cx) <= _OLD_COL_TOL:
        by_label[near[1]].append(c)
    for label, cs in by_label.items():
      if len(cs) != 2:
        unknown.append(f'p.{page} {label} 점유율 칸 {len(cs)}개(2 아님 — 행 안 만듦)')
        continue
      for j, per in enumerate(pers):
        k = cells.index(cs[j])
        quote = ' '.join(['MARKET SHARE (1)'] + [c[4] for c in cells[:k + 1]])   # 글자층 연속 구간(칸 순서 = x 순서)
        rows.append(Row('share', 'market_share', label, STLA_OLD_SHARE_KO[label], per[0], per[1],
                        float(_CM_SHARE.fullmatch(cs[j][4])[1]), 'share_pct', quote, page, STLA_SHARE_DEF, 'code'))
  return rows, unknown


# 원문을 읽는 종류 — 회사가 여기 있으면 그 밖의 종류는 원문 없이 표식만(수집기가 받지도 않는다 · 2026-12-12 Investor Day
# 54.7MB 가 받기 상한에 걸려 표식을 못 찍고 정기 실행마다 다시 집혔다).
CONTENT_TYPES = {'STLA': ('fact_sheet', 'presentation')}


def stamp_only(ticker: str, doc: dict) -> bool:
  """종류만으로 「표식만」이 정해지는 문서인가(원문 불필요)."""
  return ticker in CONTENT_TYPES and doc.get('doc_type') not in CONTENT_TYPES[ticker]


def parse_stellantis(doc: dict, content) -> tuple[list[Row], list[str]] | object:
  """팩트시트 → 출하 · 실적 발표자료 → 점유율(2026 판 글자층 · 없으면 옛 판 좌표) · 그 밖(EDGAR 6-K 전부 · Investor Day) → STAMP_ONLY.
  팩트시트에 출하 표가 없으면 ([], [])(꼴이 바뀜 — 수집기가 경고하고 표식을 안 찍는다) · 발표자료에 표가 없으면 STAMP_ONLY."""
  if stamp_only('STLA', doc):
    return STAMP_ONLY
  dt = doc.get('doc_type')
  if dt == 'fact_sheet':
    return parse_stla_factsheet(_pdf_pages(content)) or ([], [])
  if dt == 'presentation':
    new = parse_stla_commercial(_pdf_pages(content))
    if new and new[0]:
      return new
    old = parse_stla_commercial_old(_pdf_words(content))   # 새 판 머리를 알아봤어도 0행이면 옛 판으로(([], []) 은 참이다)
    return old if old and old[0] else (new or old or STAMP_ONLY)
  return STAMP_ONLY


# ── 폴라리스 ────────────────────────────────────────────────────────────────
PII_REGIONS = {'North America': '북미', 'International': '북미 외(International)'}
# 2026 부문 = Powersports·Marine·Aixam & Goupil · 2025 4분기판까지 = Off Road·On Road·Marine(회사 구분 그대로 · 이어 붙이지 않는다)
PII_SEGMENTS = {'Polaris Powersports': '파워스포츠 부문', 'Marine': '마린 부문', 'Aixam & Goupil': '아이삼·구필 부문',
                'Off Road': '오프로드 부문', 'On Road': '온로드 부문'}
PII_SKIP = {'Corporate'}   # 부문이 아니라 본사 조정 행
PII_DEF = {
  'sales': '폴라리스 지역별 매출(백만 달러 발표 · 북미 / 그 밖 International 둘로만 나눈다)',
  'sales_mix': '폴라리스 지역별 매출이 회사 전체 매출에서 차지하는 비중(%)',
  'segment': '폴라리스 사업 부문별 매출(백만 달러 발표 · 차종이 아니라 부문)',
}
_PII_SENT = re.compile(
  r'(North America|International) sales of \$(\d{1,3}(?:,\d{3})*(?:\.\d+)?) million represented (\d{1,3}) percent of '
  r'total [Cc]ompany sales(?:[^.$]*?(from \$(\d{1,3}(?:,\d{3})*(?:\.\d+)?) million in the (first|second|third|fourth) '
  r'quarter of (20\d\d)))?')
_PII_HEAD = re.compile(r'Q([1-4]) (20\d\d)')


def parse_polaris(doc: dict, content) -> tuple[list[Row], list[str]] | None:
  tables = getattr(content, 'tables', None) or []
  head = None
  for t in tables:
    for i, raw in enumerate(t):
      cells = [c for _, c in _filled(raw)]
      if len(cells) >= 3 and (a := _PII_HEAD.fullmatch(cells[0])) and (b := _PII_HEAD.fullmatch(cells[1])) \
          and cells[2] == 'Change' and a[1] == b[1] and int(a[2]) == int(b[2]) + 1:
        head = (t, i, int(a[1]), int(a[2]))
        break
    if head:
      break
  text = norm_text(getattr(content, 'text', '') or '')
  sents = list(_PII_SENT.finditer(text))
  if head is None or not sents:
    return None
  t, i, q, y = head
  cur, prv = f'{y}-Q{q}', f'{y - 1}-Q{q}'
  rows: list[Row] = []
  seen = set()
  for m in sents:
    lab = m[1]
    if lab in seen:
      continue
    seen.add(lab)
    ko = PII_REGIONS[lab]
    q1 = m[0][:m[0].index(' percent') + len(' percent')]   # 「… sales of $X million represented N percent」
    rows.append(Row('region', 'sales', lab, ko, 'quarter', cur, round(to_number(m[2]) * 1e6), 'USD', q1, None,
                    PII_DEF['sales'], 'code'))
    rows.append(Row('region', 'sales_mix', lab, ko, 'quarter', cur, float(m[3]), 'pct', q1, None, PII_DEF['sales_mix'],
                    'code'))
    if m[4] and _ORD[m[6]] == q and int(m[7]) == y - 1:
      rows.append(Row('region', 'sales', lab, ko, 'quarter', prv, round(to_number(m[5]) * 1e6), 'USD', m[4], None,
                      PII_DEF['sales'], 'code'))
  unknown: list[str] = []
  for raw in t[i + 1:i + 8]:   # 부문 표는 머리 바로 아래 몇 행 — 매출총이익 표의 같은 이름 행까지 내려가지 않는다
    cells = _filled(raw)
    if not cells:
      continue
    lab = cells[0][1]
    nums = [(k, c) for k, c in cells[1:] if c != '$']
    if len(nums) < 2 or not (_NUM.fullmatch(nums[0][1]) and _NUM.fullmatch(nums[1][1])):
      break   # 표가 끝났다
    if lab in PII_SKIP:
      continue
    if lab not in PII_SEGMENTS:
      unknown.append(lab)
      continue
    quote = row_text(raw[cells[0][0]:nums[1][0] + 1])
    for per, (_, val) in ((cur, nums[0]), (prv, nums[1])):
      rows.append(Row('model', 'sales', lab, PII_SEGMENTS[lab], 'quarter', per, round(to_number(val) * 1e6), 'USD',
                      quote, None, PII_DEF['segment'], 'code'))
  return rows, unknown


# ── 포르쉐 ──────────────────────────────────────────────────────────────────
PORSCHE_REGIONS = {
  'Germany': '독일',
  'North America (excluding Mexico)': '북미(멕시코 제외)',
  'China (including Hong Kong)': '중국(홍콩 포함)',
  'Europe (excluding Germany)': '유럽(독일 제외)',
  'Overseas and Emerging Markets': '해외·신흥시장',
}
PORSCHE_MODELS = {
  '911': '911', '718': '718', 'Cayenne': '카이엔', 'Cayenne ICE/PHEV': '카이엔 내연·PHEV', 'Cayenne BEV': '카이엔 전기차',
  'Panamera': '파나메라', 'Macan': '마칸', 'Macan ICE': '마칸 내연', 'Macan BEV': '마칸 전기차', 'Taycan': '타이칸',
}
PORSCHE_SKIP = {'Deliveries to customers', 'Vehicle sales'}   # 합계(물량 표에 있다)·판매(인도와 다른 지표)
PORSCHE_DEF = {'region': '포르쉐 AG 지역별 고객 인도(IR 팩트시트 · 분기 단독)',
               'model': '포르쉐 AG 차종별 고객 인도(IR 팩트시트 · 분기 단독 · 파생 모델 행은 회사 구분 그대로)'}
_MODEL_SHEET = re.compile(r'deliveries by Model', re.I)


def parse_porsche(doc: dict, content) -> tuple[list[Row], list[str]] | None:
  if doc.get('doc_type') != 'fact_sheet':
    return None
  sheets = {t[0][0]: t[1:] for t in getattr(content, 'tables', None) or [] if t and t[0]}
  rows: list[Row] = []
  unknown: list[str] = []
  found = False
  for kind, sheet_rx, names in (('region', _FS_DLV_SHEET, PORSCHE_REGIONS), ('model', _MODEL_SHEET, PORSCHE_MODELS)):
    body = next((r for n, r in sheets.items() if sheet_rx.search(n)), None)
    block = _fs_block(body, 'Units') if body is not None else None
    if block is None:
      continue
    found = True
    cols, brows = block
    for raw in brows:
      lab = norm_text(raw[0]) if raw else ''
      if not lab or lab in PORSCHE_SKIP:
        continue
      if lab not in names:
        if lab not in unknown:
          unknown.append(lab)
        continue
      for k, (y, q) in sorted(cols.items()):
        cell = norm_text(raw[k]) if k < len(raw) else ''
        if not cell:
          continue
        if not _FS_INT.fullmatch(cell) or to_number(cell) <= 0:
          continue
        quote = _long_enough([c for c in raw if norm_text(c)], sum(1 for c in raw[:k + 1] if norm_text(c)))
        rows.append(Row(kind, 'deliveries', lab, names[lab], 'quarter', f'{y}-Q{q}', round(to_number(cell)), 'units',
                        quote, None, PORSCHE_DEF[kind], 'code'))
  return (rows, unknown) if found else None


# ── 폭스바겐 ────────────────────────────────────────────────────────────────
# 분기 인도 보도자료(doc_type sales_release · 요약 대상 밖이라 c_materials 가 없다 → 수집기가 CODE_ONLY_TYPES 로 따로 집는다).
# 표 머리 'Deliveries to customers by market | Jul. - Sep. 2026 | Jul. - Sep. 2025 | Delta (%) | Jan. - Sep. 2026 | …'
# (1분기판은 앞 세 칸뿐) 다음 시장 7행 + World · 이어서 'by brand' 표(브랜드그룹 4행 + 산하 브랜드 + Volkswagen Group (total)).
# 같은 머리의 BEV 표가 뒤에 한 벌 더 있다 → 합계 행 값이 가장 큰 표(전 동력원)만 읽는다(vw.parse_deliveries 와 같은 판정).
# 2025-01~2026-10 실물 8편(문서 2042·2040·2039·1512·1511·2034·1509·1508)이 같은 꼴(2026-11-13 확인).
VW_REGIONS = {
  'Western Europe': '서유럽',
  'Central and Eastern Europe': '중·동유럽',
  'North America': '북미',
  'South America': '남미',
  'China': '중국',
  'Rest of Asia-Pacific': '기타 아시아태평양',
  'Asia-Pacific Rest': '기타 아시아태평양',   # 2026-04 판 한 편의 표기
  'Middle East/Africa': '중동·아프리카',
}
VW_BRAND_GROUPS = {
  'Brand Group Core': '브랜드그룹 코어',
  'Brand Group Progressive': '브랜드그룹 프로그레시브(아우디)',
  'Brand Group Sport Luxury': '브랜드그룹 스포츠 럭셔리(포르쉐 자동차)',
  'Brand Group Trucks / TRATON': '브랜드그룹 트럭(트라톤)',
}
VW_BRANDS = {   # 브랜드그룹 아래 — 같은 표에 상위 합계가 있어 `_detail` 로 가른다(이중 집계 방지)
  'Volkswagen Passenger Cars': '폭스바겐 승용차', 'Škoda': '스코다', 'SEAT/CUPRA': '쿠프라/세아트',
  'Volkswagen Commercial Vehicles': '폭스바겐 상용차', 'Audi': '아우디', 'Bentley': '벤틀리', 'Lamborghini': '람보르기니',
  'Porsche': '포르쉐', 'Scania': '스카니아', 'MAN': 'MAN', 'International': '인터내셔널',
  'Volkswagen Truck & Bus': '폭스바겐 트럭·버스',
}
VW_SKIP = {'World', 'Volkswagen Group (total)'}
VW_DEF = '폭스바겐 그룹 고객 인도(중국 지분법 합작사 포함 · 분기 인도 보도자료 · 대 단위)'
# 브랜드별 인도는 차종 탭의 BEV 상위 차종 인도(metric deliveries)와 섞이지 않게 metric 을 따로 둔다.
_VW_TABLES = (('by market', 'region', 'deliveries', 'World'),
              ('by brand', 'model', 'deliveries_by_brand', 'Volkswagen Group (total)'))


def _vw_period(cell: str) -> tuple[str, str] | None:
  """'Jul. - Sep. 2026' → ('quarter','2026-Q3') · 'Jan. - Sep. 2026' → ('ytd','2026-9M') · 'Jan. - Dec.' → ('year', …)."""
  m = _DELIV_Q.fullmatch(norm_text(cell))
  if not m or m[2] not in _END_MONTH:
    return None
  end, year = _END_MONTH[m[2]], m[3]
  if _START_MONTH[end] == m[1]:
    return 'quarter', f'{year}-Q{end // 3}'
  if m[1] == 'Jan':
    return ('year', year) if end == 12 else ('ytd', f'{year}-{end}M')
  return None


def parse_vw(doc: dict, content) -> tuple[list[Row], list[str]] | None:
  if doc.get('doc_type') != 'sales_release':
    return None   # 실적·정기 보고서 속 같은 표는 API 읽기 몫(점유율 등 다른 재료까지 함께 읽는다)
  tables = getattr(content, 'tables', None) or []
  rows: list[Row] = []
  unknown: list[str] = []
  found = False
  for tail, kind, metric, total in _VW_TABLES:
    cands = []
    for t in tables:
      head = [norm_text(c) for c in t[0]] if t else []
      if not head or head[0].lower() != f'deliveries to customers {tail}':
        continue
      tot = next((r for r in t[1:] if norm_text(r[0]) == total), None)
      cands.append((to_number(norm_text(tot[1])) or 0 if tot and len(tot) > 1 else 0, head, t))
    if not cands:
      continue
    found = True
    if any(c[0] <= 0 for c in cands):   # 합계 칸을 못 읽으면 전 동력원 표와 BEV 표를 못 가른다 → 이 표는 싣지 않는다
      unknown.append(f'{tail} 합계({total}) 칸 못 읽음')
      continue
    _, head, t = max(cands, key=lambda c: c[0])
    cols = [(i, p) for i, c in enumerate(head) if i > 0 and (p := _vw_period(c))]
    unknown += [f'기간 머리 「{c}」' for i, c in enumerate(head)
                if i > 0 and not _vw_period(c) and not c.startswith('Delta')]
    for raw in t[1:]:
      cells = [norm_text(c) for c in raw]
      lab = cells[0] if cells else ''
      if not lab or lab in VW_SKIP:
        continue
      if kind == 'region':
        names, m = VW_REGIONS, metric
      else:
        names, m = (VW_BRAND_GROUPS, metric) if lab in VW_BRAND_GROUPS else (VW_BRANDS, f'{metric}_detail')
      if lab not in names:
        if lab not in unknown:
          unknown.append(lab)
        continue
      if len(cells) != len(head):   # 빈 칸이 빠진 행 — 값이 옆 기간으로 밀려 실린다(vw.py 숫자 파서와 같은 방어)
        unknown.append(f'{lab}(칸 {len(cells)}/{len(head)})')
        continue
      for i, (grain, period) in cols:
        cell = cells[i]
        if not _FS_INT.fullmatch(cell) or to_number(cell) <= 0:
          continue   # '-' = 그 브랜드 그 기간 없음
        rows.append(Row(kind, m, lab, names[lab], grain, period, round(to_number(cell)), 'units',
                        _long_enough(cells, i + 1), None, VW_DEF, 'code'))
  if found:
    return rows, unknown
  # 표 제목 문구는 글에 있는데 표를 못 찾음 = 머리 꼴이 바뀌었다 → 빈 결과로 돌려 수집기의 「0행」 경고 갈래로 보낸다
  # (None 이면 「표 없는 보도자료」로 조용히 건너뛴다).
  return ([], []) if 'deliveries to customers by' in (getattr(content, 'text', '') or '').lower() else None


PARSERS = {'STLA': parse_stellantis, 'PII': parse_polaris, 'P911.DE': parse_porsche, 'VOW3.DE': parse_vw}
# 요약 대상 밖(c_materials 없음)이지만 코드 파서가 읽는 문서 종류 — 수집기 load_targets 가 따로 집는다.
# 이 종류에서 parse 가 None(서식 없음)이면 API 로 넘기지 않는다(요약 재료가 없어 읽을 쪽을 모른다).
# 스텔란티스 팩트시트 — 요약(정기 API)이 c_materials 를 비워도 출하 분해가 빠지지 않게(Codex·오퍼스 검토 2026-12-11).
# 발표자료는 점유율 표 없는 판이 있어 넣지 않는다(표 없는 코드 전용 문서는 1년 동안 매일 다시 받는다 — 15MB · 차단 위험).
CODE_ONLY_TYPES = {'VOW3.DE': ('sales_release',), 'STLA': ('fact_sheet',)}


def parse(ticker: str, doc: dict, content) -> tuple[list[Row], list[str]] | None:
  fn = PARSERS.get(ticker)
  return fn(doc, content) if fn else None
