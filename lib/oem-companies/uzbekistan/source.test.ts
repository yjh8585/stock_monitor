import { describe, expect, it } from 'vitest';
import {
  aggregateAnnualByCompany,
  aggregateCompanySalesShare,
  aggregateKpi,
  aggregateMonthlyByCompany,
  buildSourceNotes,
  type UzbekistanRow,
} from './source';

type Src = UzbekistanRow['source_type'];

function row(
  kind: UzbekistanRow['kind'],
  period_type: UzbekistanRow['period_type'],
  year_period: string,
  company: string,
  units: number,
  source_type: Src,
  brand = '',
  vehicle_model = ''
): UzbekistanRow {
  return {
    kind,
    period_type,
    year_period,
    company,
    brand,
    vehicle_model,
    units,
    source_type,
    source_url: null,
    publish_date: null,
  };
}

const mm = (m: number) => String(m).padStart(2, '0');

/** 2025 1~12월 두 회사 + 2026: UzAuto 1~6 uzavtosanoat · 7~10 경제재정부 / Khorezm 1~6 만. */
function fixture(): UzbekistanRow[] {
  const rows: UzbekistanRow[] = [];
  for (let m = 1; m <= 12; m++) {
    rows.push(row('sales', 'month', `2025-${mm(m)}`, 'UzAuto Motors', 100, 'uzavtosanoat'));
    rows.push(row('sales', 'month', `2025-${mm(m)}`, 'Khorezm Auto', 10, 'uzavtosanoat'));
  }
  rows.push(row('sales', 'year', '2025', 'UzAuto Motors', 1200, 'uzavtosanoat'));
  rows.push(row('sales', 'year', '2025', 'Khorezm Auto', 120, 'uzavtosanoat'));
  for (let m = 1; m <= 6; m++) {
    rows.push(row('sales', 'month', `2026-${mm(m)}`, 'UzAuto Motors', 110, 'uzavtosanoat'));
    rows.push(row('sales', 'month', `2026-${mm(m)}`, 'Khorezm Auto', 12, 'uzavtosanoat'));
  }
  for (let m = 7; m <= 10; m++) {
    rows.push(row('sales', 'month', `2026-${mm(m)}`, 'UzAuto Motors', 120, 'mef-via-uzdaily'));
  }
  rows.push(row('sales', 'year', '2026', 'UzAuto Motors', 1140, 'mef-via-uzdaily'));
  rows.push(row('sales', 'year', '2026', 'Khorezm Auto', 72, 'uzavtosanoat'));
  // 누계 스냅샷 행은 어떤 집계에도 들어가면 안 된다
  rows.push(row('sales', 'ytd', '2026-10', 'UzAuto Motors', 999999, 'mef-via-uzdaily'));
  return rows;
}

describe('aggregateAnnualByCompany — 전년 동기는 회사×월 공통 칸만', () => {
  it('Khorezm 은 2026 1~6월만 있으니 2025 1~6월 합과, UzAuto 는 1~10월 합과 비교', () => {
    const y2026 = aggregateAnnualByCompany(fixture()).find((p) => p.period === '2026')!;
    expect(y2026.companies).toEqual({ 'UzAuto Motors': 1140, 'Khorezm Auto': 72 });
    expect(y2026.prev).toEqual({ 'UzAuto Motors': 1000, 'Khorezm Auto': 60 });
    expect(y2026.period_label).toBe('2026 (1~10월, YTD)');
  });
});

describe('aggregateAnnualByCompany — 전년이 올해 달을 못 덮으면 그해 YoY 생략', () => {
  it('2024 가 1~11월뿐이면 2025 전년값을 비운다(소규모 회사 하나만 전년값을 받아 +13만% 가 됐다)', () => {
    const rows = fixture();
    for (let m = 1; m <= 11; m++) {
      rows.push(row('sales', 'month', `2024-${mm(m)}`, 'UzAuto Motors', 90, 'uzavtosanoat'));
      rows.push(row('sales', 'month', `2024-${mm(m)}`, 'Khorezm Auto', 9, 'uzavtosanoat'));
      rows.push(row('sales', 'month', `2024-${mm(m)}`, 'SamAuto', 1, 'uzavtosanoat'));
    }
    rows.push(row('sales', 'year', '2024', 'UzAuto Motors', 990, 'uzavtosanoat'));
    for (const m of [1, 2]) {
      rows.push(row('sales', 'month', `2025-${mm(m)}`, 'SamAuto', 5, 'uzavtosanoat'));
    }
    rows.push(row('sales', 'year', '2025', 'SamAuto', 10, 'uzavtosanoat'));
    const y2025 = aggregateAnnualByCompany(rows).find((p) => p.period === '2025')!;
    expect(y2025.prev).toBeUndefined();
  });

  it('전년 기록이 아예 없는 신규 회사는 비교에서만 빠지고 나머지 회사는 전년값을 받는다', () => {
    const rows = fixture();
    for (let m = 1; m <= 3; m++) {
      rows.push(row('sales', 'month', `2026-${mm(m)}`, 'Alyans Auto', 3, 'uzavtosanoat'));
    }
    rows.push(row('sales', 'year', '2026', 'Alyans Auto', 9, 'uzavtosanoat'));
    const y2026 = aggregateAnnualByCompany(rows).find((p) => p.period === '2026')!;
    expect(y2026.prev).toEqual({ 'UzAuto Motors': 1000, 'Khorezm Auto': 60 });
  });
});

describe('aggregateKpi — 진행 연도 YoY 는 공통 칸만', () => {
  it('7~10월 Khorezm 빈칸은 전년에서도 빼고 비교한다', () => {
    const kpi = aggregateKpi(aggregateMonthlyByCompany(fixture()));
    expect(kpi.ytdLabel).toBe('2026 1~10월');
    expect(kpi.ytdLatest).toBe(6 * 122 + 4 * 120);
    expect(kpi.ytdPrev).toBe(6 * 110 + 4 * 100);
    expect(kpi.ytdYoyPct).toBeCloseTo(((6 * 122 + 4 * 120) / (6 * 110 + 4 * 100) - 1) * 100, 6);
  });
});

describe('aggregateCompanySalesShare — 판매 출처 집합', () => {
  it('경제재정부 연 행도 점유율에 들어가고 합계 = 판매 연간 합', () => {
    const s2026 = aggregateCompanySalesShare(fixture()).find((p) => p.period === '2026')!;
    expect(s2026.total).toBe(1140 + 72);
    expect(s2026.shares['UzAuto Motors']).toBeCloseTo((1140 / 1212) * 100, 6);
  });
});

describe('buildSourceNotes', () => {
  it('중계 출처 월 행이 있으면 구간과 회사(판매 많은 순)를 적는다', () => {
    const rows = fixture();
    for (let m = 7; m <= 10; m++) {
      rows.push(row('sales', 'month', `2026-${mm(m)}`, 'ADM Jizzakh', 30, 'mef-via-uzdaily'));
      rows.push(
        row('sales', 'month', `2026-${mm(m)}`, 'BYD Uzbekistan Factory', 20, 'mef-via-uzdaily')
      );
      rows.push(row('sales', 'month', `2026-${mm(m)}`, 'Asaka Motors', 1, 'mef-via-uzdaily'));
    }
    for (const m of [9, 10]) {
      rows.push(
        row(
          'production',
          'month',
          `2026-${mm(m)}`,
          '',
          5,
          'statuz-via-uzdaily',
          'Chevrolet',
          'Cobalt'
        )
      );
    }
    expect(buildSourceNotes(rows)).toEqual({
      sales:
        '26.07~26.10: 경제재정부 발표(UzDaily 중계) — UzAuto Motors·ADM Jizzakh·BYD Uzbekistan Factory·Asaka Motors 4개사만',
      production: '26.09~26.10: 통계위 발표 UzDaily 중계 — stat.uz 원문이 나오면 자동 교체',
    });
  });

  it('대수 0 인 중계 행은 구간에 넣지 않는다(원문이 안 적은 Tank 를 중계가 0 으로 적은 달)', () => {
    const rows = fixture().filter((r) => r.source_type === 'uzavtosanoat');
    for (const m of [1, 2, 3]) {
      rows.push(
        row('production', 'month', `2026-${mm(m)}`, '', 0, 'statuz-via-uzdaily', 'Tank', '500')
      );
    }
    rows.push(
      row('production', 'month', '2026-10', '', 5, 'statuz-via-uzdaily', 'Chevrolet', 'Cobalt')
    );
    rows.push(row('production', 'month', '2026-10', '', 0, 'statuz-via-uzdaily', 'Tank', '500'));
    expect(buildSourceNotes(rows).production).toBe(
      '26.10: 통계위 발표 UzDaily 중계 — stat.uz 원문이 나오면 자동 교체'
    );
  });

  it('중계 출처가 없으면 둘 다 null', () => {
    const rows = fixture().filter((r) => r.source_type === 'uzavtosanoat');
    expect(buildSourceNotes(rows)).toEqual({ sales: null, production: null });
  });
});
