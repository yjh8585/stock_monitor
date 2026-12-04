"""우즈벡 자동차 통계 — 누계 스냅샷 저장 · 출처 순위 · 월/연 행 재계산.

왜 있나 (2026-12-04, 계획서 docs/plans/2026-12-04-uzbekistan-collection.md):
  수집기가 「목록에 보이는 기사」만으로 그해 월별을 다시 계산해 덮어써서, 과거 기사가 목록 밖으로
  밀려나면 그 달들이 평균으로 뭉개졌다(2026 1~8월 생산 전부 33,826).
  → 기사 하나 = 1~N월 누계 스냅샷 하나를 `period_type='ytd'` 행으로 출처별로 쌓고,
    월·연 행은 매 실행 때 **DB 에 쌓인 스냅샷 전부**에서 다시 계산한다.

출처 순위 (사용자 지시 2026-12-04 「더 신뢰성 있는 공식 통계가 입수되면 그것으로 자동 치환」):
  같은 (kind, 연도, N월, 엔티티) 값이 여러 출처에 있으면 SOURCE_RANK 가 작은 쪽, 같으면 발표일이 늦은 쪽.
  원문이 나중에 들어오면 다음 실행에서 월·연 행이 원문으로 바뀌고 중계 출처 행은 지워진다.
  새 출처 = 여기 한 줄 + source_type CHECK 마이그레이션 + lib/oem-companies/uzbekistan/source.ts 출처 집합.

범위(scope) — 읽기·파생·삭제를 같은 범위로 (같은 표에 남의 행이 섞여 있다):
  model   : company='' · brand≠''   (stat.uz 차종별 생산)
  company : company≠''              (uzavtosanoat·경제재정부 회사별 판매·생산)
  그 밖(uzavtosanoat 브랜드별 연간 생산 등)은 건드리지 않는다.
"""
from __future__ import annotations

from typing import Literal, TypedDict

from loguru import logger

TABLE = 'uzbekistan_auto_stats'
PK_COLS = ('kind', 'period_type', 'year_period', 'company', 'brand', 'vehicle_model', 'source_type')
ON_CONFLICT = ','.join(PK_COLS)

SOURCE_RANK: dict[str, int] = {
  'stat-uz': 1,              # 통계위 차종별 생산 원문
  'statuz-via-uzdaily': 2,   # 통계위 발표의 UzDaily 중계
  'uzavtosanoat': 1,         # 회사별 판매·생산 원문
  'mef-via-uzdaily': 2,      # 경제재정부 회사별 판매의 UzDaily 중계
}

Key = tuple[str, str, str]  # (company, brand, vehicle_model)
Scope = Literal['model', 'company']
YearRow = Literal['full_year_only', 'latest']


class Snapshot(TypedDict):
  kind: str
  year: int
  last_month: int
  source_type: str
  source_url: str
  publish_date: str | None
  values: dict[Key, int]


def _key(r: dict) -> Key:
  return (r['company'], r['brand'], r['vehicle_model'])


def _pk(r: dict) -> tuple:
  return tuple(r[c] for c in PK_COLS)


def in_scope(row: dict, scope: Scope, managed_sources: set[str]) -> bool:
  if row['source_type'] not in managed_sources:
    return False
  if scope == 'model':
    return row['company'] == '' and row['brand'] != ''
  return row['company'] != ''


def snapshot_to_rows(s: Snapshot) -> list[dict]:
  return [{
    'kind': s['kind'], 'period_type': 'ytd', 'year_period': f"{s['year']}-{s['last_month']:02d}",
    'company': k[0], 'brand': k[1], 'vehicle_model': k[2], 'units': int(v),
    'source_type': s['source_type'], 'source_url': s['source_url'], 'publish_date': s['publish_date'],
  } for k, v in s['values'].items()]


def rows_to_snapshots(rows: list[dict]) -> list[Snapshot]:
  groups: dict[tuple[str, str, str], Snapshot] = {}
  for r in rows:
    if r['period_type'] != 'ytd':
      continue
    g = (r['kind'], r['year_period'], r['source_type'])
    s = groups.get(g)
    if s is None:
      y, m = r['year_period'].split('-')
      s = groups[g] = {
        'kind': r['kind'], 'year': int(y), 'last_month': int(m), 'source_type': r['source_type'],
        'source_url': r.get('source_url') or '', 'publish_date': r.get('publish_date'), 'values': {},
      }
    elif (r.get('publish_date') or '') > (s['publish_date'] or ''):
      s['publish_date'] = r.get('publish_date')
      s['source_url'] = r.get('source_url') or s['source_url']
    s['values'][_key(r)] = int(r['units'])
  return sorted(groups.values(), key=lambda s: (s['kind'], s['year'], s['last_month'], s['source_type']))


def keep_newer_snapshot_rows(existing: list[dict], new: list[dict]) -> list[dict]:
  """같은 출처·같은 달 재발표 — 기존 발표일이 더 늦으면 새 행을 버린다(늦게 긁힌 구판이 신판을 덮지 않게).
  둘 중 하나라도 발표일이 없으면 새 행을 쓴다(stat.uz 는 발표일을 모른다 — 기존 동작).
  new 안에서 같은 PK 가 겹치면(같은 달 기사 2건) 발표일이 늦은 쪽 하나만 — 한 배치에 같은 PK 둘이면 upsert 가 거부된다."""
  have = {_pk(r): r.get('publish_date') for r in existing}
  out: dict[tuple, dict] = {}
  for r in new:
    old = have.get(_pk(r))
    if old and r.get('publish_date') and old > r['publish_date']:
      continue
    prev = out.get(_pk(r))
    if prev is not None and (prev.get('publish_date') or '') > (r.get('publish_date') or ''):
      continue
    out[_pk(r)] = r
  return list(out.values())


class _Point(TypedDict):
  units: int
  source_type: str
  source_url: str
  publish_date: str | None


def _best_points(snaps: list[Snapshot], kind: str, year: int) -> dict[Key, dict[int, _Point]]:
  """엔티티 × 마지막 달마다 순위가 가장 좋은(같으면 발표일이 늦은) 값 하나."""
  best: dict[Key, dict[int, _Point]] = {}
  for s in snaps:
    if s['kind'] != kind or s['year'] != year:
      continue
    for k, v in s['values'].items():
      cand: _Point = {'units': int(v), 'source_type': s['source_type'],
                      'source_url': s['source_url'], 'publish_date': s['publish_date']}
      cur = best.setdefault(k, {}).get(s['last_month'])
      if cur is None or _better(cand, cur):
        best[k][s['last_month']] = cand
  return best


def _better(a: _Point, b: _Point) -> bool:
  ra, rb = SOURCE_RANK[a['source_type']], SOURCE_RANK[b['source_type']]
  if ra != rb:
    return ra < rb
  return (a['publish_date'] or '') > (b['publish_date'] or '')


def _drop_negative(points: dict[int, _Point], key: Key, year: int) -> dict[int, _Point]:
  """누계가 줄어드는 인접 두 점 → 순위가 나쁜 점을 버린다. 같은 순위면 앞 점(늦은 발표를 정정으로 본다)."""
  pts = dict(points)
  changed = True
  while changed:
    changed = False
    ms = sorted(pts)
    for a, b in zip(ms, ms[1:]):
      if pts[b]['units'] >= pts[a]['units']:
        continue
      ra, rb = SOURCE_RANK[pts[a]['source_type']], SOURCE_RANK[pts[b]['source_type']]
      drop = b if rb > ra else a
      logger.warning(f'  누계 감소 {year} {key} {a}월 {pts[a]["units"]}({pts[a]["source_type"]}) → '
                     f'{b}월 {pts[b]["units"]}({pts[b]["source_type"]}) — {drop}월 점 버림')
      del pts[drop]
      changed = True
      break
  return pts


def derive_rows(snaps: list[Snapshot], kind: str, year: int, year_row: YearRow) -> list[dict]:
  """한 해의 스냅샷 → 월 행(인접 누계 차를 구간 월수로 고르게, 나머지는 마지막 달) + 연 행.
  월 행의 출처 = 그 구간 끝 점의 출처."""
  rows: list[dict] = []
  for key, points in sorted(_best_points(snaps, kind, year).items()):
    pts = _drop_negative(points, key, year)
    company, brand, model = key
    prev_m, prev_v = 0, 0
    for m in sorted(pts):
      p = pts[m]
      span = m - prev_m
      delta = p['units'] - prev_v
      base, rem = divmod(delta, span)
      for mm in range(prev_m + 1, m + 1):
        rows.append({
          'kind': kind, 'period_type': 'month', 'year_period': f'{year}-{mm:02d}',
          'company': company, 'brand': brand, 'vehicle_model': model,
          'units': base + (rem if mm == m else 0),
          'source_type': p['source_type'], 'source_url': p['source_url'], 'publish_date': p['publish_date'],
        })
      prev_m, prev_v = m, p['units']
    last = max(pts)
    if year_row == 'latest' or last == 12:
      p = pts[last]
      rows.append({
        'kind': kind, 'period_type': 'year', 'year_period': str(year),
        'company': company, 'brand': brand, 'vehicle_model': model, 'units': p['units'],
        'source_type': p['source_type'], 'source_url': p['source_url'], 'publish_date': p['publish_date'],
      })
  return rows


def stale_rows(existing: list[dict], derived: list[dict]) -> list[dict]:
  """지울 옛 파생 행. 호출자는 existing 을 같은 kind·scope·관리 출처로 걸러 넘긴다.
  - 월 행: derived 가 다룬 연도 안에서 derived 에 같은 PK 가 없는 것.
  - 연 행: 같은 (엔티티, 연도)에 다른 출처의 새 연 행이 생겼을 때만(스냅샷 없는 해의 연 행은 남긴다)."""
  new_pks = {_pk(r) for r in derived}
  years = {r['year_period'][:4] for r in derived}
  new_year_src = {(_key(r), r['year_period']): r['source_type'] for r in derived if r['period_type'] == 'year'}
  out = []
  for r in existing:
    if r['period_type'] == 'month':
      if r['year_period'][:4] in years and _pk(r) not in new_pks:
        out.append(r)
    elif r['period_type'] == 'year':
      src = new_year_src.get((_key(r), r['year_period']))
      if src is not None and src != r['source_type']:
        out.append(r)
  return out


def years_to_recompute(snaps: list[Snapshot], existing: list[dict]) -> tuple[list[int], list[int]]:
  """스냅샷이 있는 연도 중 다음 둘을 모두 만족하는 해만 다시 계산한다. → (다시 계산할 연도, 건너뛴 연도)
  ① 스냅샷의 마지막 달 ≥ 그 해 기존 월 행의 마지막 달(복원이 덜 된 해를 더 뭉개지 않게)
  ② 그 해 기존 월·연 행의 출처마다 같은 해 스냅샷이 있다 — 원문 스냅샷이 쌓이기 전에 중계만으로 계산하면
     원문 월 행이 평균으로 덮이고 지워진다(이관 첫 실행 · 원문 수집기보다 보조 수집기가 먼저 돈 경우).
     연 행도 센다 — 월 행 없이 원문 연 행만 있는 해에 중계 12월 누계만 오면 원문 연 행이 지워졌다(Codex 지적)."""
  snap_max: dict[int, int] = {}
  snap_src: dict[int, set[str]] = {}
  for s in snaps:
    snap_max[s['year']] = max(snap_max.get(s['year'], 0), s['last_month'])
    snap_src.setdefault(s['year'], set()).add(s['source_type'])
  have_max: dict[int, int] = {}
  have_src: dict[int, set[str]] = {}
  for r in existing:
    y = int(r['year_period'][:4])
    if r['period_type'] in ('month', 'year'):
      have_src.setdefault(y, set()).add(r['source_type'])
    if r['period_type'] == 'month':
      have_max[y] = max(have_max.get(y, 0), int(r['year_period'][5:7]))
  ok, skipped = [], []
  for y in sorted(snap_max):
    covered = have_src.get(y, set()) <= snap_src[y]
    (ok if snap_max[y] >= have_max.get(y, 0) and covered else skipped).append(y)
  return ok, skipped


# ── DB 입출력 ────────────────────────────────────────────────────────────

PAGE = 1000


def _read_all(w, kind: str, managed_sources: set[str], period_types: list[str]) -> list[dict]:
  """PK 순으로 끝까지 읽는다. 실패하면 예외 — 호출자는 삭제 전에 멈춘다."""
  out: list[dict] = []
  start = 0
  while True:
    q = (w.table(TABLE).select('*').eq('kind', kind)
         .in_('source_type', sorted(managed_sources)).in_('period_type', period_types))
    for c in PK_COLS:
      q = q.order(c)
    page = q.range(start, start + PAGE - 1).execute().data or []
    out.extend(page)
    if len(page) < PAGE:
      return out
    start += PAGE


def save_snapshots(w, snaps: list[Snapshot], dry_run: bool) -> int:
  """스냅샷을 ytd 행으로 저장(같은 출처·같은 달은 발표일이 늦은 쪽만). 저장한 행 수."""
  if not snaps:
    return 0
  rows = [r for s in snaps for r in snapshot_to_rows(s)]
  kinds = {s['kind'] for s in snaps}
  srcs = {s['source_type'] for s in snaps}
  existing = [r for k in kinds for r in _read_all(w, k, srcs, ['ytd'])]
  rows = keep_newer_snapshot_rows(existing, rows)
  if not dry_run:
    for i in range(0, len(rows), 500):
      w.table(TABLE).upsert(rows[i:i + 500], on_conflict=ON_CONFLICT).execute()
  return len(rows)


def recompute(w, kind: str, scope: Scope, managed_sources: set[str], year_row: YearRow,
              dry_run: bool, pending: list[Snapshot] | None = None) -> dict:
  """그 kind·scope·출처의 ytd 전부 → 월·연 행 재계산 → upsert → 옛 행 삭제 → 이중 집계 감시.
  pending = 이번 실행에서 막 파싱한 스냅샷(dry-run 은 DB 에 안 써서 여기로 넘겨야 미리보기가 맞다)."""
  rows = [r for r in _read_all(w, kind, managed_sources, ['ytd', 'month', 'year'])
          if in_scope(r, scope, managed_sources)]
  ytd = {_pk(r): r for r in rows if r['period_type'] == 'ytd'}
  extra = [r for s in (pending or []) if s['kind'] == kind for r in snapshot_to_rows(s)
           if in_scope(r, scope, managed_sources)]
  for r in keep_newer_snapshot_rows(list(ytd.values()), extra):
    ytd[_pk(r)] = r
  snaps = rows_to_snapshots(list(ytd.values()))
  existing = [r for r in rows if r['period_type'] in ('month', 'year')]
  years, skipped = years_to_recompute(snaps, existing)
  for y in skipped:
    logger.warning(f'  {kind}/{scope} {y}: 스냅샷이 기존 월 행보다 짧거나 기존 행 출처의 스냅샷이 없다 '
                   f'— 기존 행 유지(재계산 건너뜀 · 원문 수집기를 먼저 돌려 누계를 쌓을 것)')
  derived = [r for y in years for r in derive_rows(snaps, kind, y, year_row)]
  stale = stale_rows([r for r in existing if int(r['year_period'][:4]) in years], derived)
  result = {'upserted': len(derived), 'deleted': len(stale), 'years': years, 'skipped_years': skipped}
  if dry_run:
    return result
  for i in range(0, len(derived), 500):
    w.table(TABLE).upsert(derived[i:i + 500], on_conflict=ON_CONFLICT).execute()
  for r in stale:
    q = w.table(TABLE).delete()
    for c in PK_COLS:
      q = q.eq(c, r[c])
    q.execute()
  after = [r for r in _read_all(w, kind, managed_sources, ['month', 'year'])
           if in_scope(r, scope, managed_sources) and int(r['year_period'][:4]) in years]
  seen: dict[tuple, str] = {}
  dup = 0
  for r in after:
    k = (r['period_type'], r['year_period'], *_key(r))
    if k in seen:
      dup += 1
    seen[k] = r['source_type']
  if dup:
    raise RuntimeError(f'{kind}/{scope}: 출처만 다른 같은 칸 {dup}건 — 화면이 두 번 더한다')
  return result
