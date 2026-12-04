"""우즈벡 자동차 통계 본문 파서 — stat.uz 영문 본문(기간·차종 표기) · UzDaily 기사 분류·추출 검증.

stat.uz 본문 형식(영문):
  "... 356,318 passenger cars ... were produced in Uzbekistan between January and September 2026. ...
   Cobalt - 120,672 units; Damas - 63,401 units; ... Chevrolet Damas Move - 2,137 units; ...
   special passenger cars - 43,098 units."
  기간 문형이 기사마다 다르다(2026-12-04 실측: 1~9월부터 `between … and …` — 못 읽어 생산이 8월에서 멈췄다).

모델 정규화(2026-06-01 사용자 확정 + 2026-12-04 표기 변형):
  - `Chevrolet <모델>` 은 접두어를 떼고 매핑(UzDaily 표기)
  - Damas · Labo · Damas Move · 특수승용(special/specialised/specialized/special-purpose …) → Chevrolet 'Damas/Labo' 합산
  - KIA/BYD/Chery/Haval → 브랜드 · Tank 500 → ('Tank','500') · LADA → LADA
  - 그 외(수입 국가명 등) → None(버림)
"""
from __future__ import annotations

import html as html_lib
import re

EN_MONTHS = {
  'january': 1, 'february': 2, 'march': 3, 'april': 4, 'may': 5, 'june': 6,
  'july': 7, 'august': 8, 'september': 9, 'october': 10, 'november': 11, 'december': 12,
}
_M = '(' + '|'.join(EN_MONTHS) + ')'

CHEVROLET_MODELS = {
  'cobalt', 'tracker', 'onix', 'spark', 'nexia', 'gentra', 'lacetti',
  'captiva', 'malibu', 'equinox', 'traverse', 'tahoe',
}
DAMAS_KEY = ('__DAMAS__', '')
_DAMAS_RE = re.compile(r'^(damas( move)?|labo|special(i[sz]ed|[- ]purpose)?( passenger)? (cars?|vehicles?))$')
BRANDS = {'kia': 'KIA', 'byd': 'BYD', 'chery': 'Chery', 'haval': 'Haval'}

_PERIOD_PATTERNS = [
  (re.compile(rf'between\s+{_M}\s+and\s+{_M}\s+(\d{{4}})', re.I), 'range'),
  (re.compile(rf'{_M}\s*[-–—]\s*{_M}\s+(\d{{4}})', re.I), 'range'),
  (re.compile(rf'\bin\s+{_M}\s+(\d{{4}})', re.I), 'single'),
  (re.compile(r'\bin\s+Uzbekistan\s+in\s+(\d{4})\b', re.I), 'year'),
]


def parse_period_en(text: str) -> tuple[int, int] | None:
  """(연도, 누계 마지막 달). 만년('in Uzbekistan in 2025')이면 12. 못 찾으면 None.
  1월에서 시작하지 않는 기간(`March-October`·`in October`)은 누계가 아니라 건너뛴다 — 1~10월로 읽으면
  1~2월에 값이 생긴다(2026-12-04 Codex 지적). 버리지 않고 다음 문형으로 넘어가 만년 문장을 놓치지 않는다."""
  for pat, kind in _PERIOD_PATTERNS:
    m = pat.search(text)
    if not m:
      continue
    if kind == 'range':
      if EN_MONTHS[m.group(1).lower()] != 1:
        continue
      return (int(m.group(3)), EN_MONTHS[m.group(2).lower()])
    if kind == 'single':
      if EN_MONTHS[m.group(1).lower()] != 1:
        continue
      return (int(m.group(2)), 1)
    return (int(m.group(1)), 12)
  return None


def map_model(name: str) -> tuple[str, str] | None:
  """표기 → (brand, vehicle_model). Damas 묶음은 DAMAS_KEY. 모르는 이름은 None."""
  low = re.sub(r'\s+', ' ', name.lower().strip().strip('"“”'))
  if low.startswith('chevrolet '):
    low = low[len('chevrolet '):]
  if _DAMAS_RE.match(low):
    return DAMAS_KEY
  if 'lacetti' in low or 'gentra' in low:
    return ('Chevrolet', 'Lacetti-Gentra')
  if low in CHEVROLET_MODELS:
    return ('Chevrolet', low.title())
  if low in BRANDS:
    return (BRANDS[low], '')
  if low.startswith('tank'):
    rest = low.split(maxsplit=1)
    return ('Tank', rest[1] if len(rest) > 1 else '')
  if low.startswith('lada'):
    return ('LADA', '')
  return None


def accumulate_models(pairs: list[tuple[str, int]]) -> dict[tuple[str, str], int]:
  """(표기, 대수) 목록 → {(brand, model): 대수}. Damas 묶음은 ('Chevrolet','Damas/Labo') 로 합산."""
  out: dict[tuple[str, str], int] = {}
  damas = 0
  for name, units in pairs:
    k = map_model(name)
    if k is None:
      continue
    if k == DAMAS_KEY:
      damas += units
      continue
    out[k] = out.get(k, 0) + units
  if damas > 0:
    out[('Chevrolet', 'Damas/Labo')] = out.get(('Chevrolet', 'Damas/Labo'), 0) + damas
  return out


def parse_models_en(text: str) -> dict[tuple[str, str], int]:
  """stat.uz 영문 본문의 `Name - N units` 를 모두 읽어 차종별로 묶는다.
  대시 형식이 하나도 없을 때만 `Name: N` 형식을 읽는다(섞여 있으면 같은 차종을 두 번 더한다)."""
  def pairs(pattern: str) -> list[tuple[str, int]]:
    return [(m.group(1).strip(), int(m.group(2).replace(',', ''))) for m in re.finditer(pattern, text)]

  found = pairs(r'([A-Za-z][A-Za-z0-9 -]*?)\s*[-–—]\s*([\d,]+)\s*units?\b')
  if not found:
    found = pairs(r'([A-Za-z][A-Za-z0-9 ]*?)\s*:\s*([\d,]+)\b')
  return accumulate_models(found)



def statuz_total(text: str) -> int | None:
  """첫 문장의 승용 합계(「356,318 passenger cars of various models were produced …」). 없으면 None."""
  m = re.search(r'([\d,]{3,})\s+passenger cars', text)
  return int(m.group(1).replace(',', '')) if m else None


def statuz_models(text: str) -> dict[tuple[str, str], int] | None:
  """parse_models_en + 합계 검산 — 첫 문장 합계가 있는데 차종 합과 다르면 None(기사를 버린다).
  2026-12-04: 「special-purpose」 표기를 못 읽어 1~8월 특수차 38,215대가 빠진 채 들어갈 뻔했다."""
  models = parse_models_en(text)
  if not models:
    return {}  # 차종을 하나도 못 읽었다 = 생산 차종 기사가 아니다(수입 국가별 등) — 버림 신호와 구분
  total = statuz_total(text)
  if total is not None and sum(models.values()) != total:
    return None
  return models

# ── UzDaily(영문 뉴스) — 통계위·경제재정부 발표 중계 ─────────────────────────────
# 문장이 자유롭다(「rising from 15,010 to 31,541」·「stood at two units」) → 차종 값은 LLM 이 뽑고
# 여기선 「차종 합 = 기사 첫 문장의 승용 합계」가 정확히 맞을 때만 받는다(checked_models).
# 판매(경제재정부)는 「<회사> sold N」 문형이 고정이라 정규식 + 「회사 합 = totalled N」 검산.

KNOWN_COMPANIES = {
  'UzAuto Motors', 'ADM Jizzakh', 'BYD Uzbekistan Factory', 'Asaka Motors',
  'SamAuto', 'Khorezm Auto', 'Jizzakh Auto', 'Alyans Auto',
}


def _clean(fragment: str) -> str:
  return re.sub(r'\s+', ' ', html_lib.unescape(re.sub(r'<[^>]+>', ' ', fragment))).strip()


def uzdaily_article(html: str) -> dict:
  """{'title', 'publish_date'(YYYY-MM-DD | None), 'text'(본문 문단을 줄바꿈으로)}."""
  m = re.search(r'itemprop="articleBody"[^>]*>(.*?)</article>', html, re.S)
  paras = re.findall(r'<p[^>]*>(.*?)</p>', m.group(1), re.S) if m else []
  d = re.search(r'article:published_time"\s+content="(\d{4}-\d{2}-\d{2})', html)
  t = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
  return {
    'title': _clean(t.group(1)) if t else '',
    'publish_date': d.group(1) if d else None,
    'text': '\n'.join(c for c in (_clean(p) for p in paras) if c),
  }


def classify_uzdaily(text: str) -> str | None:
  """'stat'(통계위 인용) · 'mef'(경제재정부 인용) · 둘 다이거나 둘 다 아니면 None."""
  stat = 'Statistics Committee' in text
  mef = 'Ministry of Economy and Finance' in text
  if stat == mef:
    return None
  return 'stat' if stat else 'mef'


def uzdaily_stat_total(text: str) -> tuple[int, int, int] | None:
  """첫 문장 「produced N passenger cars in <기간>」 → (연도, N월, 승용 합계)."""
  m = re.search(r'produced\s+([\d,]+)\s+passenger cars\s+in\s+([^,.]*?\d{4})', text)
  if not m:
    return None
  per = parse_period_en('in ' + m.group(2))
  return (per[0], per[1], int(m.group(1).replace(',', ''))) if per else None


def checked_models(pairs: list[tuple[str, int]], total: int) -> dict[tuple[str, str], int] | None:
  """(표기, 대수) → 차종별. 합이 total 과 정확히 같을 때만 — 하나라도 틀리면 None(그 기사 전체를 버린다).
  음수가 하나라도 있으면 버린다 — 상쇄돼 합계를 통과할 수 있다(Cobalt −1 + Onix 11 = 10)."""
  if any(n < 0 for _, n in pairs):
    return None
  m = accumulate_models(pairs)
  return m if m and sum(m.values()) == total else None


def parse_mef_sales(text: str) -> tuple[int, int, dict[str, int]] | None:
  """경제재정부 판매 문단 → (연도, N월, {회사: 누계}). 모르는 회사·합계 불일치면 None."""
  tot = re.search(r'Sales of passenger cars by the \w+ manufacturers totalled ([\d,]+) in ([^.]*?\d{4})', text)
  if not tot:
    return None
  per = parse_period_en('in ' + tot.group(2))
  if per is None:
    return None
  out: dict[str, int] = {}
  for name, n in re.findall(r'([A-Z][A-Za-z&.\- ]+?) sold ([\d,]+)', text):
    name = re.sub(r'^(LLC|JSC)\s+', '', name.strip())
    if name not in KNOWN_COMPANIES:
      return None
    out.setdefault(name, int(n.replace(',', '')))  # 첫 언급 = 올해(뒤의 「In 2025, …」 는 소문자 주어라 안 잡힌다)
  if not out or sum(out.values()) != int(tot.group(1).replace(',', '')):
    return None
  return (per[0], per[1], out)
