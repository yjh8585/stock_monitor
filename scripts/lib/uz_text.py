"""우즈벡 자동차 통계 본문 파서 — stat.uz 영문 본문(기간·차종 표기) · UzDaily 기사 분류·추출 검증.

stat.uz 본문 형식(영문):
  "... 356,318 passenger cars ... were produced in Uzbekistan between January and September 2026. ...
   Cobalt - 120,672 units; Damas - 63,401 units; ... Chevrolet Damas Move - 2,137 units; ...
   special passenger cars - 43,098 units."
  기간 문형이 기사마다 다르다(2026-12-04 실측: 1~9월부터 `between … and …` — 못 읽어 생산이 8월에서 멈췄다).

모델 정규화(2026-06-01 사용자 확정 + 2026-12-04 표기 변형):
  - `Chevrolet <모델>` 은 접두어를 떼고 매핑(UzDaily 표기)
  - Damas · Labo · Damas Move · 특수승용(special/specialised/specialized …) → Chevrolet 'Damas/Labo' 합산
  - KIA/BYD/Chery/Haval → 브랜드 · Tank 500 → ('Tank','500') · LADA → LADA
  - 그 외(수입 국가명 등) → None(버림)
"""
from __future__ import annotations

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
_DAMAS_RE = re.compile(r'^(damas( move)?|labo|special(i[sz]ed)?( passenger)? (cars?|vehicles?))$')
BRANDS = {'kia': 'KIA', 'byd': 'BYD', 'chery': 'Chery', 'haval': 'Haval'}

_PERIOD_PATTERNS = [
  (re.compile(rf'between\s+{_M}\s+and\s+{_M}\s+(\d{{4}})', re.I), 'range'),
  (re.compile(rf'{_M}\s*[-–—]\s*{_M}\s+(\d{{4}})', re.I), 'range'),
  (re.compile(rf'\bin\s+{_M}\s+(\d{{4}})', re.I), 'single'),
  (re.compile(r'\bin\s+Uzbekistan\s+in\s+(\d{4})\b', re.I), 'year'),
]


def parse_period_en(text: str) -> tuple[int, int] | None:
  """(연도, 누계 마지막 달). 만년('in Uzbekistan in 2025')이면 12. 못 찾으면 None."""
  for pat, kind in _PERIOD_PATTERNS:
    m = pat.search(text)
    if not m:
      continue
    if kind == 'range':
      return (int(m.group(3)), EN_MONTHS[m.group(2).lower()])
    if kind == 'single':
      return (int(m.group(2)), EN_MONTHS[m.group(1).lower()])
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

  found = pairs(r'([A-Za-z][A-Za-z0-9 ]*?)\s*[-–—]\s*([\d,]+)\s*units?\b')
  if not found:
    found = pairs(r'([A-Za-z][A-Za-z0-9 ]*?)\s*:\s*([\d,]+)\b')
  return accumulate_models(found)
