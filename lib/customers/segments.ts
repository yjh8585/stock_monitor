/**
 * 고객사 「부문·지역별 실적」 절 재료 — customer_segment_ir(verified 만)를 탭 2개(사업 부문 · 지역)로 묶는다.
 * 계획 = docs/plans/2026-12-02-customers-segment-financials.md(결정 S1·S2·S7·S9 · Codex 계획 대조 반영 절).
 *
 * - 매출 = 누적 막대 — breakdown.ts 의 chartOf 를 그대로 쓴다(행을 BreakdownRow 로 바꿔 넘긴다 · chartOf 는 kind·metric 을
 *   읽지 않는다). 막대 합계 = «보이는 부문의 합»이지 회사 연결 합계가 아니다(합계·제거 행은 적재 때 버린다).
 * - 이익 = 지표(measure)마다 표(S9) — 칸 = 이익 · 칸 아래 = 이익률(같은 구분·기간·통화의 매출로 계산) ·
 *   호버 = 전년 동기 대비 증감률(전년이 0 이하면 비움 · 계획서 #11).
 * - 이익은 더하지 않는다(분기 합으로 연간을 만들지 않는다) — 회사가 공시한 칸만.
 * - 묶음 = (지표, 통화) · 제목 = 지표 한국어 이름(measure_ko). 문서마다 갈린 이름은 unify 가 먼저 하나로 맞춘다.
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
  type BreakdownKind,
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

/** 지표 이름 묶음 열쇠 — 문서마다 LLM 이 「EBIT-adjusted」·「EBIT - Adjusted」처럼 다르게 적어도 한 표로(최종 검토). */
const measureKey = (m: string) => m.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');

/** 열쇠 → 행 목록. */
function indexBy(rows: SegmentRow[], key: (r: SegmentRow) => string): Map<string, SegmentRow[]> {
  const out = new Map<string, SegmentRow[]>();
  for (const r of rows) out.set(key(r), [...(out.get(key(r)) ?? []), r]);
  return out;
}

/** 이름 묶음 열쇠 — 대소문자·띄어쓰기·기호와 「(loss)」「(손실)」 꼬리를 무시한다. */
const nameKey = (s: string) =>
  s
    .toLowerCase()
    .replace(/\/?\s*\((?:loss|손실)\)/g, '')
    .replace(/[^\p{L}\p{N}]/gu, '');

/**
 * 문서마다 갈린 이름을 하나로 — 범위(scope) 안에서 열쇠(keysOf) 하나라도 같으면 한 묶음으로 잇고, 묶음의 최신 문서 행을
 * 기준으로 이름을 바꾼다(apply). 실데이터(소급 2026-12-02): 한 회사의 조정 영업이익이 AOI · Adjusted operating income ·
 * …/(loss) 셋으로, 구분 이름이 「금융 서비스 부문」·「금융서비스 부문」으로 갈려 표·줄이 쪼개졌다.
 * SHORTCUT: 원문·한국어 이름이 둘 다 다르면 못 잇는다 → 그런 쌍이 실데이터에 보이면 회사별 별칭 표를 둔다.
 */
function unify(
  rows: SegmentRow[],
  scope: (r: SegmentRow) => string,
  keysOf: (r: SegmentRow) => string[],
  apply: (r: SegmentRow, canon: SegmentRow) => SegmentRow
): SegmentRow[] {
  const parent = rows.map((_, i) => i);
  const find = (i: number): number => (parent[i] === i ? i : (parent[i] = find(parent[i])));
  const first = new Map<string, number>();
  rows.forEach((r, i) => {
    for (const key of keysOf(r)) {
      if (!key.split(':')[1]) continue; // 빈 이름은 잇지 않는다
      const at = `${scope(r)}\u0000${key}`;
      const j = first.get(at);
      if (j === undefined) first.set(at, i);
      else parent[find(i)] = find(j);
    }
  });
  const canon = new Map<number, SegmentRow>();
  rows.forEach((r, i) => canon.set(find(i), latest(canon.get(find(i)), r)));
  return rows.map((r, i) => apply(r, canon.get(find(i))!));
}

/** 지표(같은 종류·지표 안) → 구분(같은 종류 안) 순으로 이름을 맞춘다. */
function unifyNames(rows: SegmentRow[]): SegmentRow[] {
  const measures = unify(
    rows,
    (r) => `${r.kind}|${r.metric}`,
    (r) => [`m:${nameKey(r.measure)}`, `k:${nameKey(r.measure_ko)}`],
    (r, c) => ({ ...r, measure: c.measure, measure_ko: c.measure_ko })
  );
  return unify(
    measures,
    (r) => r.kind,
    (r) => [`k:${nameKey(r.label_ko)}`, `r:${nameKey(r.label_raw)}`],
    (r, c) => ({ ...r, label_ko: c.label_ko })
  );
}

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

/** 이익 표 하나(지표 하나 × 꼴 하나). revenue = 같은 종류의 매출 행 전부(이익률 분모). used 에 그린 행을 쌓는다.
 *  칸 = 그 칸의 최신 문서 값. 이익률 분모·전년 값은 «그 칸을 낸 문서»의 것을 먼저 쓴다 — 회사가 부문을 다시 나누면
 *  문서마다 기준이 달라서(최종 검토 Codex #4·#5). 같은 문서에 매출 지표가 둘이면(전체·외부) 어느 쪽인지 몰라 비운다. */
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
  const keyOf = (r: SegmentRow) => k(r.label_ko, r.period_grain, r.period);
  const all = indexBy(rows, keyOf);
  const cell = new Map(
    [...all].map(([key, rs]) => [key, rs.reduce<SegmentRow | undefined>(latest, undefined)!])
  );
  const rev = indexBy(
    revenue.filter((r) => r.unit === rows[0].unit),
    keyOf
  );
  const sameDocFirst = (cands: SegmentRow[], docId: number) => {
    const same = cands.filter((c) => c.document_id === docId);
    return same.length > 0 ? same : cands;
  };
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
      if (!r) return null;
      const pool = sameDocFirst(rev.get(k(label, grain, p)) ?? [], r.document_id);
      if (new Set(pool.map((m) => measureKey(m.measure))).size !== 1) return null;
      const m = pool.reduce<SegmentRow | undefined>(latest, undefined)!;
      used.push(m);
      return m.value > 0 ? round1((r.value / m.value) * 100) : null;
    });
    const yoy = periods.map((p, i) => {
      const r = at[i];
      const pp = prevPeriod(grain, p);
      if (r) used.push(r);
      if (!r || !pp) return null;
      const prev = sameDocFirst(all.get(k(label, grain, pp)) ?? [], r.document_id).reduce<
        SegmentRow | undefined
      >(latest, undefined);
      if (prev) used.push(prev);
      // 계획서 #11 — 전년 이익이 0 이하일 때만 비운다(올해 적자는 그대로 계산)
      return prev && prev.value > 0 ? round1((r.value / prev.value - 1) * 100) : null;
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
export function buildSegments(input: SegmentRow[]): SegmentTab[] {
  const rows = unifyNames(input);
  const tabs: SegmentTab[] = [];
  for (const kind of SEGMENT_KINDS) {
    const inKind = rows.filter((r) => r.kind === kind);
    if (inKind.length === 0) continue;
    const groups = new Map<string, SegmentRow[]>();
    for (const r of inKind) {
      const k = `${r.metric}|${measureKey(r.measure)}|${r.unit}`;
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

/** S7 짝 — 새 절 탭 → 같은 숫자가 실려 있을 기존 「지역·차종·점유율」 탭. */
const S7_PAIR: Record<SegmentKind, BreakdownKind> = { region: 'region', segment: 'model' };

/**
 * S7 — 새 절에 매출 차트가 «그려지는» 탭과 짝인 기존 탭에서만 금액 단위 매출(sales·revenue · 세분 `_detail` 포함)을 뺀다.
 * 대수·구성비는 남긴다. 짝이 아닌 탭은 그대로(새 절에 부문 매출만 있을 때 기존 지역 매출까지 사라지지 않게 · 최종 검토).
 */
export function dropAmountSales(rows: BreakdownRow[], tabs: SegmentTab[]): BreakdownRow[] {
  const hidden = new Set(tabs.filter((t) => t.charts.length > 0).map((t) => S7_PAIR[t.kind]));
  const amount = (u: BreakdownRow['unit']) => u !== 'units' && u !== 'pct' && u !== 'share_pct';
  const isSales = (m: string) => ['sales', 'revenue'].includes(m.replace(/_detail$/, ''));
  return rows.filter((r) => !(hidden.has(r.kind) && isSales(r.metric) && amount(r.unit)));
}
