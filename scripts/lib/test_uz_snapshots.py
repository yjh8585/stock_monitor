"""uz_snapshots 순수 함수 시험 — 누계 스냅샷 → 월·연 행, 출처 순위, 지울 행.

실행:
  scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_uz_snapshots.py -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.uz_snapshots import (  # noqa: E402
  derive_rows,
  in_scope,
  keep_newer_snapshot_rows,
  rows_to_snapshots,
  snapshot_to_rows,
  stale_rows,
  years_to_recompute,
)


def snap(kind, year, m, src, values, pub=None):
  return {
    'kind': kind, 'year': year, 'last_month': m, 'source_type': src,
    'source_url': f'https://example/{src}/{year}-{m}', 'publish_date': pub, 'values': values,
  }


COBALT = ('', 'Chevrolet', 'Cobalt')
UZAUTO = ('UzAuto Motors', '', '')
KHOREZM = ('Khorezm Auto', '', '')


def months(rows, key=None):
  out = {}
  for r in rows:
    if r['period_type'] != 'month':
      continue
    if key and (r['company'], r['brand'], r['vehicle_model']) != key:
      continue
    out[r['year_period']] = (r['units'], r['source_type'])
  return out


def year_rows(rows):
  return [r for r in rows if r['period_type'] == 'year']


class DeriveTests(unittest.TestCase):
  def test_uniform_split_with_remainder_on_last_month(self):
    snaps = [snap('production', 2026, 3, 'stat-uz', {COBALT: 300}),
             snap('production', 2026, 6, 'stat-uz', {COBALT: 901})]
    m = months(derive_rows(snaps, 'production', 2026, 'full_year_only'))
    self.assertEqual([m[f'2026-0{i}'][0] for i in range(1, 7)], [100, 100, 100, 200, 200, 201])
    self.assertEqual(sum(v for v, _ in m.values()), 901)

  def test_higher_rank_replaces_and_stale_rows_listed(self):
    relay = snap('production', 2026, 10, 'statuz-via-uzdaily', {COBALT: 1000}, '2026-11-28')
    origin = snap('production', 2026, 10, 'stat-uz', {COBALT: 990})
    base = snap('production', 2026, 9, 'stat-uz', {COBALT: 900})
    old = derive_rows([base, relay], 'production', 2026, 'full_year_only')
    self.assertEqual(months(old)['2026-10'], (100, 'statuz-via-uzdaily'))
    new = derive_rows([base, relay, origin], 'production', 2026, 'full_year_only')
    self.assertEqual(months(new)['2026-10'], (90, 'stat-uz'))
    stale = stale_rows(old, new)
    self.assertEqual([(r['year_period'], r['source_type']) for r in stale],
                     [('2026-10', 'statuz-via-uzdaily')])

  def test_negative_delta_drops_worse_rank_both_directions(self):
    # 하위 출처가 뒤에서 작다 → 하위 점(뒤) 버림
    a = derive_rows([snap('sales', 2026, 6, 'uzavtosanoat', {UZAUTO: 175}),
                     snap('sales', 2026, 10, 'mef-via-uzdaily', {UZAUTO: 150})], 'sales', 2026, 'latest')
    self.assertNotIn('2026-07', months(a))
    self.assertEqual([r['units'] for r in year_rows(a)], [175])
    # 하위 출처가 앞에서 크다 → 하위 점(앞) 버림
    b = derive_rows([snap('sales', 2026, 8, 'mef-via-uzdaily', {UZAUTO: 1000}),
                     snap('sales', 2026, 10, 'uzavtosanoat', {UZAUTO: 900})], 'sales', 2026, 'latest')
    mb = months(b)
    self.assertEqual(len(mb), 10)
    self.assertTrue(all(v >= 0 for v, _ in mb.values()))
    self.assertEqual(sum(v for v, _ in mb.values()), 900)
    # 같은 순위 하향 정정 → 앞 점 버림
    c = derive_rows([snap('sales', 2026, 8, 'uzavtosanoat', {UZAUTO: 1000}),
                     snap('sales', 2026, 10, 'uzavtosanoat', {UZAUTO: 900})], 'sales', 2026, 'latest')
    self.assertEqual(sum(v for v, _ in months(c).values()), 900)
    self.assertTrue(all(v >= 0 for v, _ in months(c).values()))

  def test_entities_missing_in_later_snapshot_stop(self):
    rows = derive_rows([snap('sales', 2026, 6, 'uzavtosanoat', {UZAUTO: 600, KHOREZM: 60}),
                        snap('sales', 2026, 10, 'mef-via-uzdaily', {UZAUTO: 1000})], 'sales', 2026, 'latest')
    self.assertNotIn('2026-07', months(rows, KHOREZM))
    self.assertEqual(months(rows, UZAUTO)['2026-07'], (100, 'mef-via-uzdaily'))
    self.assertEqual(months(rows, UZAUTO)['2026-06'], (100, 'uzavtosanoat'))
    yr = {r['company']: (r['units'], r['source_type']) for r in year_rows(rows)}
    self.assertEqual(yr, {'UzAuto Motors': (1000, 'mef-via-uzdaily'), 'Khorezm Auto': (60, 'uzavtosanoat')})

  def test_idempotent_rerun_has_no_stale(self):
    snaps = [snap('production', 2026, 3, 'stat-uz', {COBALT: 300}),
             snap('production', 2026, 9, 'statuz-via-uzdaily', {COBALT: 1000})]
    first = derive_rows(snaps, 'production', 2026, 'full_year_only')
    # 2회차는 «DB 에 저장된 누계 행을 다시 읽어» 계산한다(저장·재조회 왕복)
    stored = [r for s in snaps for r in snapshot_to_rows(s)]
    second = derive_rows(rows_to_snapshots(stored), 'production', 2026, 'full_year_only')
    self.assertEqual(len(first), 9)  # 1~9월 — 빈 결과로도 통과하던 시험(Codex·검토자 지적)
    self.assertEqual(first, second)
    self.assertEqual(stale_rows(first, second), [])

  def test_full_year_only_vs_latest_year_row(self):
    snaps = [snap('production', 2025, 11, 'stat-uz', {COBALT: 1100})]
    self.assertEqual(year_rows(derive_rows(snaps, 'production', 2025, 'full_year_only')), [])
    self.assertEqual([r['units'] for r in year_rows(derive_rows(snaps, 'production', 2025, 'latest'))], [1100])
    full = snaps + [snap('production', 2025, 12, 'stat-uz', {COBALT: 1200})]
    yr = year_rows(derive_rows(full, 'production', 2025, 'full_year_only'))
    self.assertEqual([(r['year_period'], r['units']) for r in yr], [('2025', 1200)])


class RowsTests(unittest.TestCase):
  def test_rows_roundtrip(self):
    s = snap('sales', 2026, 10, 'mef-via-uzdaily', {UZAUTO: 1000, KHOREZM: 50}, '2026-12-02')
    rows = snapshot_to_rows(s)
    self.assertTrue(all(r['period_type'] == 'ytd' and r['year_period'] == '2026-10' for r in rows))
    self.assertEqual(rows_to_snapshots(rows), [s])

  def test_recompute_scope_excludes_other_rows(self):
    brand_annual = {'kind': 'production', 'period_type': 'year', 'year_period': '2025',
                    'company': '', 'brand': 'Chevrolet', 'vehicle_model': '', 'source_type': 'uzavtosanoat'}
    company_prod = {'kind': 'production', 'period_type': 'month', 'year_period': '2024-03',
                    'company': 'UzAuto Motors', 'brand': '', 'vehicle_model': '', 'source_type': 'uzavtosanoat'}
    model_row = {'kind': 'production', 'period_type': 'month', 'year_period': '2026-01',
                 'company': '', 'brand': 'Chevrolet', 'vehicle_model': 'Cobalt', 'source_type': 'stat-uz'}
    model_src = {'stat-uz', 'statuz-via-uzdaily'}
    self.assertFalse(in_scope(brand_annual, 'model', model_src))
    self.assertFalse(in_scope(company_prod, 'model', model_src))
    self.assertTrue(in_scope(model_row, 'model', model_src))
    self.assertTrue(in_scope(company_prod, 'company', {'uzavtosanoat'}))
    self.assertFalse(in_scope(brand_annual, 'company', {'uzavtosanoat'}))

  def test_year_skipped_when_snapshots_end_before_existing_months(self):
    existing = [{'kind': 'production', 'period_type': 'month', 'year_period': f'2026-{m:02d}',
                 'company': '', 'brand': 'Chevrolet', 'vehicle_model': 'Cobalt', 'units': 10,
                 'source_type': 'stat-uz'} for m in range(1, 9)]
    snaps = [snap('production', 2026, 3, 'stat-uz', {COBALT: 300}),
             snap('production', 2025, 12, 'stat-uz', {COBALT: 1200})]
    years, skipped = years_to_recompute(snaps, existing)
    self.assertEqual(years, [2025])
    self.assertEqual(skipped, [2026])

  def test_year_skipped_when_existing_source_has_no_snapshot(self):
    # 원문 월 행(stat-uz)만 있고 그 해 원문 스냅샷이 아직 없다 → 중계만으로 다시 계산하면 원문이 평균으로 덮인다
    existing = [{'kind': 'production', 'period_type': 'month', 'year_period': f'2026-{m:02d}',
                 'company': '', 'brand': 'Chevrolet', 'vehicle_model': 'Cobalt', 'units': 10,
                 'source_type': 'stat-uz'} for m in range(1, 9)]
    relay_only = [snap('production', 2026, 10, 'statuz-via-uzdaily', {COBALT: 1000})]
    self.assertEqual(years_to_recompute(relay_only, existing), ([], [2026]))
    with_origin = relay_only + [snap('production', 2026, 8, 'stat-uz', {COBALT: 800})]
    self.assertEqual(years_to_recompute(with_origin, existing), ([2026], []))

  def test_year_skipped_when_existing_year_row_source_has_no_snapshot(self):
    # 월 행 없이 원문 연 행만 있는 해에 중계 12월 누계만 오면 원문 연 행이 지워졌다(Codex 지적 2)
    year_row = {'kind': 'production', 'period_type': 'year', 'year_period': '2025', 'company': '',
                'brand': 'Chevrolet', 'vehicle_model': 'Cobalt', 'units': 1250, 'source_type': 'stat-uz'}
    relay_only = [snap('production', 2025, 12, 'statuz-via-uzdaily', {COBALT: 1200})]
    self.assertEqual(years_to_recompute(relay_only, [year_row]), ([], [2025]))

  def test_year_row_kept_without_snapshot(self):
    old_2022 = {'kind': 'production', 'period_type': 'year', 'year_period': '2022', 'company': '',
                'brand': 'Chevrolet', 'vehicle_model': 'Cobalt', 'units': 5, 'source_type': 'stat-uz'}
    derived = derive_rows([snap('production', 2026, 3, 'stat-uz', {COBALT: 300})],
                          'production', 2026, 'full_year_only')
    self.assertEqual(stale_rows([old_2022], derived), [])
    # 스냅샷 없는 해의 월 행도 지우지 않는다(다른 연도는 재계산 범위 밖)
    old_month = dict(old_2022, period_type='month', year_period='2022-05')
    self.assertEqual(stale_rows([old_month], derived), [])

  def test_older_publish_date_does_not_overwrite(self):
    existing = snapshot_to_rows(snap('sales', 2026, 10, 'mef-via-uzdaily', {UZAUTO: 1000}, '2026-12-02'))
    older = snapshot_to_rows(snap('sales', 2026, 10, 'mef-via-uzdaily', {UZAUTO: 999}, '2026-11-30'))
    newer = snapshot_to_rows(snap('sales', 2026, 10, 'mef-via-uzdaily', {UZAUTO: 1001}, '2026-12-03'))
    undated = snapshot_to_rows(snap('sales', 2026, 10, 'mef-via-uzdaily', {UZAUTO: 1002}, None))
    self.assertEqual(keep_newer_snapshot_rows(existing, older), [])
    self.assertEqual([r['units'] for r in keep_newer_snapshot_rows(existing, newer)], [1001])
    self.assertEqual([r['units'] for r in keep_newer_snapshot_rows(existing, undated)], [1002])

  def test_same_month_twice_in_one_run_keeps_one_row(self):
    # 같은 달을 다룬 기사 2건 — 한 배치에 같은 PK 두 번이면 upsert 가 거부된다. 발표일이 늦은 쪽 하나만.
    a = snapshot_to_rows(snap('production', 2026, 10, 'statuz-via-uzdaily', {COBALT: 1000}, '2026-12-01'))
    b = snapshot_to_rows(snap('production', 2026, 10, 'statuz-via-uzdaily', {COBALT: 999}, '2026-11-28'))
    self.assertEqual([r['units'] for r in keep_newer_snapshot_rows([], a + b)], [1000])
    self.assertEqual([r['units'] for r in keep_newer_snapshot_rows([], b + a)], [1000])


if __name__ == '__main__':
  unittest.main()
