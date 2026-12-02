import { describe, expect, it } from 'vitest';
import type { BreakdownRow } from './breakdown';
import { buildSegments, dropAmountSales, type SegmentRow } from './segments';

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
    // 계획서 #11 — 전년 이익이 0 이하일 때만 비운다(올해 적자는 계산한다: −150 / 40 − 1 = −475%)
    expect(intl.yoy).toEqual([null, null, -475, -475]);
  });

  it('전년 이익이 0 이하면 증감률을 비운다', () => {
    const rows = sample().map((r) =>
      r.metric === 'profit' && r.label_ko === '북미' && r.period === '2025-Q1'
        ? { ...r, value: -50e6 }
        : r
    );
    const na = buildSegments(rows)[0].tables[0].rows.find((r) => r.label === '북미')!;
    expect(na.yoy).toEqual([null, null, null, 18.2]);
  });

  it('이익률 분모 — 통화가 다른 매출은 쓰지 않는다', () => {
    const rows = sample().map((r) =>
      r.metric === 'revenue' && r.period === '2026-Q2' ? { ...r, unit: 'EUR' as const } : r
    );
    const na = buildSegments(rows)[0].tables[0].rows.find((r) => r.label === '북미')!;
    expect(na.sub?.at(-1)).toBeNull();
  });

  it('이익률 분모 — 같은 문서의 매출을 먼저 쓴다(다른 문서가 더 최신이어도)', () => {
    const rows = [
      ...sample(),
      seg({ document_id: 9, period: '2026-Q2', value: 20_000e6, published_at: '2026-12-01' }),
    ];
    const na = buildSegments(rows)[0].tables[0].rows.find((r) => r.label === '북미')!;
    expect(na.sub?.at(-1)).toBe(12.6); // 문서 1 의 10,300 — 문서 9 의 20,000 이 아니다
  });

  it('이익률 분모 — 같은 칸에 매출 지표가 둘이면 비운다(어느 쪽인지 모른다)', () => {
    const rows = [
      ...sample(),
      seg({
        measure: 'External revenue',
        measure_ko: '외부 매출',
        period: '2026-Q2',
        value: 4_000e6,
      }),
    ];
    const na = buildSegments(rows)[0].tables[0].rows.find((r) => r.label === '북미')!;
    expect(na.sub?.at(-1)).toBeNull();
    expect(na.sub?.[0]).toBe(10);
  });

  it('증감률의 전년 값은 같은 문서의 비교 열을 먼저 쓴다', () => {
    // 문서 7(2026-Q2 공시)이 당기 1,300 과 비교 열 2025-Q2 = 1,000(재작성)을 함께 냈다 · 옛 문서 1 의 2025-Q2 는 1,100
    const rows = [
      ...sample().filter((r) => !(r.metric === 'profit' && r.period === '2026-Q2')),
      seg({
        document_id: 7,
        metric: 'profit',
        measure: 'EBIT-adjusted',
        measure_ko: '조정 EBIT',
        period: '2026-Q2',
        value: 1_300e6,
        published_at: '2026-08-01',
      }),
      seg({
        document_id: 7,
        metric: 'profit',
        measure: 'EBIT-adjusted',
        measure_ko: '조정 EBIT',
        period: '2025-Q2',
        value: 1_000e6,
        published_at: '2026-08-01',
      }),
      // 더 최신 문서 8 이 그 전년 칸만 다른 기준으로 냈다 — 칸 표시는 문서 8 이 이기지만 증감률 분모는 문서 7 의 비교 열
      seg({
        document_id: 8,
        metric: 'profit',
        measure: 'EBIT-adjusted',
        measure_ko: '조정 EBIT',
        period: '2025-Q2',
        value: 1_100e6,
        published_at: '2026-09-01',
      }),
    ];
    const na = buildSegments(rows)[0].tables[0].rows.find((r) => r.label === '북미')!;
    expect(na.yoy.at(-1)).toBe(30); // 1,300 / 1,000 − 1
  });

  it('지표 이름 표기가 조금 달라도(띄어쓰기·대소문자·하이픈) 한 표', () => {
    const rows = sample().map((r) =>
      r.metric === 'profit' && r.period === '2026-Q2' ? { ...r, measure: 'EBIT - Adjusted' } : r
    );
    const t = buildSegments(rows)[0];
    expect(t.tables.map((x) => x.title)).toEqual(['조정 EBIT (분기)']);
    expect(t.tables[0].rows.find((r) => r.label === '북미')!.yoy.at(-1)).toBe(18.2);
  });

  it('같은 지표가 문서마다 다른 이름(약어 · (loss) 꼬리)이어도 한 표 · 제목은 최신 문서 이름', () => {
    // 실데이터(소급 2026-12-02): 한 회사의 조정 영업이익이 AOI · Adjusted operating income · …/(loss) 셋으로 갈려 표가 셋
    const rows = sample().map((r) => {
      if (r.metric !== 'profit') return r;
      if (r.period.startsWith('2025')) return { ...r, measure: 'AOI' }; // 한국어 이름이 같다
      if (r.period === '2026-Q2')
        return {
          ...r,
          document_id: 3,
          published_at: '2026-08-01',
          measure: 'EBIT-adjusted/(loss)', // 원문 이름이 (loss) 꼬리만 다르다
          measure_ko: '조정 EBIT(손실)',
        };
      return r;
    });
    const t = buildSegments(rows)[0];
    expect(t.tables.map((x) => x.title)).toEqual(['조정 EBIT(손실) (분기)']);
    const na = t.tables[0].rows.find((r) => r.label === '북미')!;
    expect(na.yoy.at(-1)).toBe(18.2);
    expect(na.sub?.at(-1)).toBe(12.6);
  });

  it('구분 이름의 띄어쓰기·원문 대소문자만 달라도 한 줄 · 이름은 최신 문서 것', () => {
    const rows = sample().map((r) => {
      const late = r.period.startsWith('2026');
      const doc = late ? { document_id: 3, published_at: '2026-08-01' } : {};
      if (r.label_ko === '해외') return { ...r, ...doc, label_ko: late ? '해외 부문' : '해외부문' };
      return late ? { ...r, ...doc, label_raw: 'NORTH AMERICA', label_ko: '북미 지역' } : r;
    });
    const t = buildSegments(rows)[0];
    expect(t.tables[0].rows.map((r) => r.label).sort()).toEqual(['북미 지역', '해외 부문']);
    const names = new Set(
      t.charts[0].views.flatMap((v) => v.data.flatMap((d) => Object.keys(d.regions)))
    );
    expect([...names].sort()).toEqual(['북미 지역', '해외 부문']);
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
    expect(t.sources.map((s) => s.docId).sort()).toEqual([1, 2]);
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

  const key = (r: BreakdownRow) => `${r.kind}|${r.metric}|${r.unit}`;

  it('새 절에 그려질 매출이 없으면(이익만) 아무것도 안 뺀다', () => {
    const rows = [b({ metric: 'sales', unit: 'KRW' })];
    const tabs = buildSegments(sample().filter((r) => r.metric === 'profit'));
    expect(dropAmountSales(rows, tabs)).toEqual(rows);
  });

  it('짝 단위 — 새 「사업 부문」 매출은 기존 「차종·브랜드·부문」 금액만 · 기존 「지역」 금액은 남긴다', () => {
    const rows = [
      b({ kind: 'model', metric: 'sales', unit: 'KRW' }),
      b({ kind: 'model', metric: 'sales_detail', unit: 'KRW' }),
      b({ kind: 'region', metric: 'revenue', unit: 'USD' }),
    ];
    expect(dropAmountSales(rows, buildSegments(sample())).map(key)).toEqual(['region|revenue|USD']);
  });

  it('새 「지역」 매출은 기존 「지역」 금액(세분 포함)만 뺀다 — 대수 · 구성비(sales 이름이어도)는 남긴다', () => {
    const tabs = buildSegments(sample().map((r) => ({ ...r, kind: 'region' as const })));
    const rows = [
      b({ metric: 'sales', unit: 'units' }),
      b({ metric: 'sales', unit: 'KRW' }),
      b({ metric: 'revenue_detail', unit: 'USD' }),
      b({ metric: 'sales', unit: 'pct' }),
      b({ metric: 'revenue', unit: 'share_pct' }),
      b({ kind: 'model', metric: 'sales', unit: 'KRW' }),
    ];
    expect(dropAmountSales(rows, tabs).map(key)).toEqual([
      'region|sales|units',
      'region|sales|pct',
      'region|revenue|share_pct',
      'model|sales|KRW',
    ]);
  });
});
