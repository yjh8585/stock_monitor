/**
 * 고객사 「부문·지역별 실적」 절 재료 — customer_segment_ir(verified 만)를 탭 2개(사업 부문 · 지역)로 묶는다.
 * 계획 = docs/plans/2026-12-02-customers-segment-financials.md(결정 S1·S2·S7·S9 · Codex 계획 대조 반영 절).
 *
 * - 매출 = 누적 막대 — breakdown.ts 의 chartOf 를 그대로 쓴다(행을 BreakdownRow 로 바꿔 넘긴다 · chartOf 는 kind·metric 을
 *   읽지 않는다). 막대 합계 = «보이는 부문의 합»이지 회사 연결 합계가 아니다(합계·제거 행은 적재 때 버린다).
 * - 이익 = 지표(measure)마다 표(S9) — 칸 = 이익 · 칸 아래 = 이익률(같은 구분·기간·통화의 매출로 계산) ·
 *   호버 = 전년 동기 대비 증감률(전년이 0 이하이거나 올해 적자면 비움 — 적자 전환을 % 로 말하지 않는다).
 * - 이익은 더하지 않는다(분기 합으로 연간을 만들지 않는다) — 회사가 공시한 칸만.
 * - 묶음 = (지표 원문 이름, 통화) · 제목 = 지표 한국어 이름(measure_ko).
 */
import {
  CHART_UNITS,
  GRAIN_LABEL,
  breakdownPeriodLabel,
  chartOf,
  newer,
  periodSortKey,
  prevPeriod,
  sourcesOf,
  type BreakdownChart,
  type BreakdownGrain,
  type BreakdownRow,
  type BreakdownSource,
  type BreakdownTable,
  type BreakdownTerm,
} from './breakdown';

export type SegmentKind = 'segment' | 'region';
export type SegmentGrain = 'quarter' | 'half' | 'ytd' | 'year';
export type SegmentUnit = 'KRW' | 'USD' | 'EUR' | 'VND';

/** 조회 계층이 넘기는 한 행(verified 만 · 문서 제목·URL 은 customer_documents 외래키로). */
export interface SegmentRow {
  document_id: number;
  page: number | null;
  kind: SegmentKind;
  metric: 'revenue' | 'profit';
  measure: string;
  measure_ko: string;
  label_raw: string;
  label_ko: string;
  period_grain: SegmentGrain;
  period: string;
  value: number;
  unit: SegmentUnit;
  definition: string | null;
  published_at: string;
  doc_title: string | null;
  doc_url: string | null;
}

export interface SegmentTab {
  kind: SegmentKind;
  title: string;
  charts: BreakdownChart[];
  tables: BreakdownTable[];
  terms: BreakdownTerm[];
  sources: BreakdownSource[];
}

export const SEGMENT_KINDS: SegmentKind[] = ['segment', 'region'];
export const SEGMENT_KIND_TITLE: Record<SegmentKind, string> = {
  segment: '사업 부문',
  region: '지역',
};

const TABLE_COLUMNS = 8;
const round1 = (v: number) => Math.round(v * 10) / 10;

/** chartOf·sourcesOf 에 넘길 꼴 — kind 는 그 함수들이 읽지 않아 아무 값이나 되지만 타입상 정상 값을 준다. */
function toChartRow(r: SegmentRow): BreakdownRow {
  return {
    document_id: r.document_id,
    page: r.page,
    kind: 'model',
    metric: r.measure,
    label_raw: r.label_raw,
    label_ko: r.label_ko,
    period_grain: r.period_grain,
    period: r.period,
    value: r.value,
    unit: r.unit,
    definition: r.definition,
    published_at: r.published_at,
    doc_title: r.doc_title,
    doc_url: r.doc_url,
  };
}

const latest = (a: SegmentRow | undefined, b: SegmentRow) =>
  !a || newer(toChartRow(b), toChartRow(a)) ? b : a;

/** 표 꼴 — 분기·연간은 있으면 늘 · 반기는 분기가 없을 때 · 누계는 분기·반기 둘 다 없을 때(Codex #12 — 연간이 반기를 지우지 않게). */
function tableGrains(rows: SegmentRow[]): SegmentGrain[] {
  const has = new Set(rows.map((r) => r.period_grain));
  const out: SegmentGrain[] = [];
  if (has.has('quarter')) out.push('quarter');
  if (has.has('half') && !has.has('quarter')) out.push('half');
  if (has.has('ytd') && !has.has('quarter') && !has.has('half')) out.push('ytd');
  if (has.has('year')) out.push('year');
  return out;
}

/** 이익 표 하나(지표 하나 × 꼴 하나). revenue = 같은 종류의 매출 행 전부(이익률 분모). used 에 그린 행을 쌓는다. */
function profitTable(
  key: string,
  title: string,
  rows: SegmentRow[],
  revenue: SegmentRow[],
  grain: SegmentGrain,
  used: SegmentRow[]
): BreakdownTable | null {
  const u = CHART_UNITS[rows[0].unit];
  const k = (label: string, g: string, p: string) => `${g}\u0000${label}\u0000${p}`;
  const cell = new Map<string, SegmentRow>();
  for (const r of rows)
    cell.set(
      k(r.label_ko, r.period_grain, r.period),
      latest(cell.get(k(r.label_ko, r.period_grain, r.period)), r)
    );
  const rev = new Map<string, SegmentRow>();
  for (const r of revenue)
    if (r.unit === rows[0].unit)
      rev.set(
        k(r.label_ko, r.period_grain, r.period),
        latest(rev.get(k(r.label_ko, r.period_grain, r.period)), r)
      );
  const periods = [...new Set(rows.filter((r) => r.period_grain === grain).map((r) => r.period))]
    .sort((a, b) => periodSortKey(grain, a).localeCompare(periodSortKey(grain, b)))
    .slice(-TABLE_COLUMNS);
  if (periods.length === 0) return null;
  const labels = [
    ...new Set(
      rows
        .filter((r) => r.period_grain === grain && periods.includes(r.period))
        .map((r) => r.label_ko)
    ),
  ];
  const round = (v: number) => Number((v / u.div).toFixed(u.digits));
  const tableRows = labels.map((label) => {
    const at = periods.map((p) => cell.get(k(label, grain, p)));
    const values = at.map((r) => (r ? round(r.value) : null));
    const sub = periods.map((p, i) => {
      const r = at[i];
      const m = rev.get(k(label, grain, p));
      if (r && m) used.push(m);
      return r && m && m.value > 0 ? round1((r.value / m.value) * 100) : null;
    });
    const yoy = periods.map((p, i) => {
      const r = at[i];
      const pp = prevPeriod(grain, p);
      const prev = pp ? cell.get(k(label, grain, pp)) : undefined;
      if (r) used.push(r);
      if (r && prev) used.push(prev);
      return r && prev && prev.value > 0 && r.value >= 0
        ? round1((r.value / prev.value - 1) * 100)
        : null;
    });
    return { label, values, yoy, sub };
  });
  const lastFilled = (vs: (number | null)[]) =>
    [...vs].reverse().find((v) => v != null) ?? -Infinity;
  tableRows.sort((a, b) => lastFilled(b.values) - lastFilled(a.values));
  return {
    key,
    title: `${title} (${GRAIN_LABEL[grain as BreakdownGrain]})`,
    unitLabel: u.label,
    yoyUnit: '%',
    columns: periods.map((p) => {
      const pp = prevPeriod(grain, p);
      return {
        period: `${grain}:${p}`,
        label: breakdownPeriodLabel(grain, p),
        prevLabel: pp == null ? null : breakdownPeriodLabel(grain, pp),
      };
    }),
    rows: tableRows,
  };
}

/** 뜻 상자 — 지표(원문 이름) 먼저, 그다음 구분 이름. 같은 한국어 이름은 한 줄. */
function termsOf(used: SegmentRow[]): BreakdownTerm[] {
  const out = new Map<string, { raw: Set<string>; def: SegmentRow | null }>();
  const add = (label: string, raw: string, def: SegmentRow | null) => {
    const t = out.get(label) ?? { raw: new Set<string>(), def: null };
    if (raw !== label) t.raw.add(raw);
    if (def?.definition && (!t.def || latest(t.def, def) === def)) t.def = def;
    out.set(label, t);
  };
  for (const r of used) add(r.measure_ko, r.measure, null);
  for (const r of used) add(r.label_ko, r.label_raw, r);
  return [...out].map(([label, t]) => ({
    label,
    raw: [...t.raw].sort(),
    definition: t.def?.definition ?? null,
  }));
}

/** 탭 목록 — 값이 없는 종류는 빠진다. */
export function buildSegments(rows: SegmentRow[]): SegmentTab[] {
  const tabs: SegmentTab[] = [];
  for (const kind of SEGMENT_KINDS) {
    const inKind = rows.filter((r) => r.kind === kind);
    if (inKind.length === 0) continue;
    const groups = new Map<string, SegmentRow[]>();
    for (const r of inKind) {
      const k = `${r.metric}|${r.measure}|${r.unit}`;
      groups.set(k, [...(groups.get(k) ?? []), r]);
    }
    const revenue = inKind.filter((r) => r.metric === 'revenue');
    const charts: BreakdownChart[] = [];
    const tables: BreakdownTable[] = [];
    const used: SegmentRow[] = [];
    for (const [k, g] of groups) {
      if (g[0].metric === 'revenue') {
        const chartUsed: BreakdownRow[] = [];
        const c = chartOf(`${kind}|${k}`, g[0].measure_ko, g.map(toChartRow), chartUsed);
        if (!c) continue;
        charts.push(c);
        // chartOf 가 그린 행(BreakdownRow)을 원래 행으로 되돌려 출처·뜻 상자에 싣는다.
        const drawn = new Set(
          chartUsed.map((r) => `${r.document_id}|${r.label_raw}|${r.period_grain}|${r.period}`)
        );
        used.push(
          ...g.filter((r) =>
            drawn.has(`${r.document_id}|${r.label_raw}|${r.period_grain}|${r.period}`)
          )
        );
        continue;
      }
      for (const grain of tableGrains(g)) {
        const t = profitTable(`${kind}|${k}|${grain}`, g[0].measure_ko, g, revenue, grain, used);
        if (t) tables.push(t);
      }
    }
    if (charts.length + tables.length === 0) continue;
    tabs.push({
      kind,
      title: SEGMENT_KIND_TITLE[kind],
      charts,
      tables,
      terms: termsOf(used),
      sources: sourcesOf(used.map(toChartRow)),
    });
  }
  return tabs;
}

/** S7 판정 — 새 절에 실제로 그려질 매출 차트가 있는가(원시 행 한 건이 아니라 · Codex #14). */
export function hasSegmentRevenue(tabs: SegmentTab[]): boolean {
  return tabs.some((t) => t.charts.length > 0);
}

/** S7 — 기존 「지역·차종·점유율」 행에서 금액 단위 매출(sales·revenue)만 뺀다. 대수 sales·구성비는 남긴다. */
export function dropAmountSales(rows: BreakdownRow[]): BreakdownRow[] {
  const amount = (u: BreakdownRow['unit']) => u !== 'units' && u !== 'pct' && u !== 'share_pct';
  return rows.filter((r) => !((r.metric === 'sales' || r.metric === 'revenue') && amount(r.unit)));
}
