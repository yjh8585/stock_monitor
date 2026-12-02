import { describe, expect, it } from 'vitest';
import type { BreakdownRow } from './breakdown';
import { buildSegments, dropAmountSales, hasSegmentRevenue, type SegmentRow } from './segments';

// 가짜 회사 — 사외비 이름을 시험에 쓰지 않는다.
const seg = (o: Partial<SegmentRow>): SegmentRow => ({
  document_id: 1,
  page: 5,
  kind: 'segment',
  metric: 'revenue',
  measure: 'Net sales',
  measure_ko: '매출',
  label_raw: 'North America',
  label_ko: '북미',
  period_grain: 'quarter',
  period: '2026-Q1',
  value: 10_000e6,
  unit: 'USD',
  definition: null,
  published_at: '2026-05-01',
  doc_title: 'Acme Motors Q1 2026',
  doc_url: 'https://example.com/q1.pdf',
  ...o,
});

const QUARTERS = ['2025-Q1', '2025-Q2', '2026-Q1', '2026-Q2'];

/** 북미·해외 두 부문 × 4분기 매출 + 같은 칸의 이익(해외는 적자). */
function sample(): SegmentRow[] {
  const out: SegmentRow[] = [];
  QUARTERS.forEach((p, i) => {
    out.push(seg({ period: p, value: (10_000 + i * 100) * 1e6 }));
    out.push(seg({ period: p, label_raw: 'International', label_ko: '해외', value: 2_000e6 }));
    out.push(
      seg({
        period: p,
        metric: 'profit',
        measure: 'EBIT-adjusted',
        measure_ko: '조정 EBIT',
        value: 1_000e6 + i * 1e8,
      })
    );
    out.push(
      seg({
        period: p,
        metric: 'profit',
        measure: 'EBIT-adjusted',
        measure_ko: '조정 EBIT',
        label_raw: 'International',
        label_ko: '해외',
        value: i < 2 ? 40e6 : -150e6,
      })
    );
  });
  return out;
}

describe('부문·지역 실적 — 탭', () => {
  it('값이 있는 종류만 탭 · 매출은 누적 막대 · 이익은 표', () => {
    const tabs = buildSegments(sample());
    expect(tabs.map((t) => t.kind)).toEqual(['segment']);
    const [t] = tabs;
    expect(t.charts).toHaveLength(1);
    expect(t.charts[0].title).toBe('매출 (백만 USD)');
    const last = t.charts[0].views[0].data.at(-1)!;
    expect(last.regions).toEqual({ 북미: 10_300, 해외: 2_000 });
    expect(last.total).toBe(12_300);
    expect(t.tables.map((x) => x.title)).toEqual(['조정 EBIT (분기)']);
  });

  it('이익 표 — 값(백만) · 이익률(같은 칸 매출) · 전년 동기 대비 증감률', () => {
    const table = buildSegments(sample())[0].tables[0];
    expect(table.unitLabel).toBe('백만 USD');
    expect(table.yoyUnit).toBe('%');
    expect(table.columns.map((c) => c.label)).toEqual(['25Q1', '25Q2', '26Q1', '26Q2']);
    const na = table.rows.find((r) => r.label === '북미')!;
    expect(na.values).toEqual([1_000, 1_100, 1_200, 1_300]);
    expect(na.sub).toEqual([10, 10.9, 11.8, 12.6]); // 1,000 / 10,000 = 10% · 1,300 / 10,300 = 12.6%
    expect(na.yoy).toEqual([null, null, 20, 18.2]); // 1,200 / 1,000 − 1 = 20%
    const intl = table.rows.find((r) => r.label === '해외')!;
    expect(intl.values).toEqual([40, 40, -150, -150]);
    expect(intl.sub).toEqual([2, 2, -7.5, -7.5]);
    expect(intl.yoy).toEqual([null, null, null, null]); // 적자 전환 — 비율로 말하지 않는다
  });

  it('이익률은 같은 구분·기간·통화의 매출이 있을 때만', () => {
    const rows = sample().filter((r) => !(r.metric === 'revenue' && r.period === '2026-Q2'));
    const na = buildSegments(rows)[0].tables[0].rows.find((r) => r.label === '북미')!;
    expect(na.sub?.at(-1)).toBeNull();
  });

  it('이익 지표가 둘이면 지표마다 표(S9)', () => {
    const rows = [
      ...sample(),
      seg({ metric: 'profit', measure: 'Operating income', measure_ko: '영업이익', value: 900e6 }),
    ];
    expect(buildSegments(rows)[0].tables.map((x) => x.title)).toEqual([
      '조정 EBIT (분기)',
      '영업이익 (분기)',
    ]);
  });

  it('반기·연간만 내는 회사 — 두 꼴 다 표로(연간이 반기를 지우지 않는다)', () => {
    const rows = [
      seg({
        metric: 'profit',
        measure: 'Operating result',
        measure_ko: '영업이익',
        period_grain: 'half',
        period: '2026-H1',
        unit: 'EUR',
        value: 5_000e6,
      }),
      seg({
        metric: 'profit',
        measure: 'Operating result',
        measure_ko: '영업이익',
        period_grain: 'year',
        period: '2025',
        unit: 'EUR',
        value: 9_000e6,
      }),
    ];
    expect(buildSegments(rows)[0].tables.map((x) => x.title)).toEqual([
      '영업이익 (반기)',
      '영업이익 (연간)',
    ]);
  });

  it('뜻 상자에 지표 원문 이름 · 출처에 매출·이익 문서 모두', () => {
    const rows = [
      ...sample(),
      seg({
        document_id: 2,
        metric: 'profit',
        measure: 'EBIT-adjusted',
        measure_ko: '조정 EBIT',
        period: '2024-Q4',
        value: 1e9,
        published_at: '2025-02-01',
      }),
    ];
    const t = buildSegments(rows)[0];
    expect(t.terms).toContainEqual({
      label: '조정 EBIT',
      raw: ['EBIT-adjusted'],
      definition: null,
    });
    expect(t.sources.map((s) => s.docId)).toContain(1);
  });
});

describe('S7 — 새 절에 매출이 있으면 기존 탭의 금액 매출을 숨긴다', () => {
  const b = (o: Partial<BreakdownRow>): BreakdownRow => ({
    document_id: 1,
    page: 3,
    kind: 'region',
    metric: 'deliveries',
    label_raw: 'North America',
    label_ko: '북미',
    period_grain: 'quarter',
    period: '2026-Q1',
    value: 100_000,
    unit: 'units',
    definition: null,
    published_at: '2026-05-01',
    doc_title: null,
    doc_url: null,
    ...o,
  });

  it('그려질 매출이 있어야 참 — 이익만 있으면 거짓', () => {
    expect(hasSegmentRevenue(buildSegments(sample()))).toBe(true);
    expect(hasSegmentRevenue(buildSegments(sample().filter((r) => r.metric === 'profit')))).toBe(
      false
    );
  });

  it('금액 단위의 sales·revenue 만 뺀다 — 대수 sales · 구성비는 남긴다', () => {
    const rows = [
      b({ metric: 'sales', unit: 'units' }),
      b({ metric: 'sales', unit: 'KRW' }),
      b({ metric: 'revenue', unit: 'USD' }),
      b({ metric: 'sales_mix', unit: 'pct' }),
    ];
    expect(dropAmountSales(rows).map((r) => `${r.metric}|${r.unit}`)).toEqual([
      'sales|units',
      'sales_mix|pct',
    ]);
  });
});
