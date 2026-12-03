'use client';

import { useMemo } from 'react';
import { useChartHeight } from '@/lib/useChartHeight';
import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { TOOLTIP_CONTENT_STYLE } from '@/components/charts/chartTheme';
import type { OemSalesTypeSegMonth } from '@/lib/types';
import { targetYear } from '@/lib/oem/aggregate';
import { PpTail, YoyTail } from '@/components/charts/YoyTail';
import { shareDiffPp, unitsYoy } from '@/lib/yoy';
import { fmtFull, fmtUnits } from './helpers';

interface Props {
  typeSegMonth: OemSalesTypeSegMonth[];
  /** 대상 연도 — 기본 targetYear(). 중국 탭은 데이터에서 파생한 마지막 완결 연도를 넘긴다 */
  year?: number;
}

const TYPE_COLORS = [
  '#2563eb',
  '#dc2626',
  '#16a34a',
  '#f59e0b',
  '#9333ea',
  '#0891b2',
  '#ea580c',
  '#65a30d',
  '#db2777',
  '#475569',
];
const SEGMENT_COLORS = [
  '#3b82f6',
  '#ef4444',
  '#22c55e',
  '#f59e0b',
  '#a855f7',
  '#06b6d4',
  '#f97316',
  '#84cc16',
  '#ec4899',
  '#64748b',
  '#7c3aed',
  '#0d9488',
  '#facc15',
];

const TYPE_TOP_N = 5; // 범례 노이즈 방지: TOP5 + Others
const SEGMENT_TOP_N = 13;

/** prev = 전년(완결 연도) 같은 조각의 대수 — 툴팁 YoY·비중 %p 용. 전년 값이 없으면 생략 */
type SliceRow = { name: string; value: number; prev?: number };

/** TOP N + 나머지를 'Others'로 합치기. Others 의 전년 값 = 전년 합계 − TOP N 의 전년 값 */
function topNWithOthers(rows: SliceRow[], n: number, prevTotal: number): SliceRow[] {
  if (rows.length <= n) return rows;
  const top = rows.slice(0, n);
  const others = rows.slice(n).reduce((s, r) => s + r.value, 0);
  if (others <= 0) return top;
  const prevOthers = prevTotal - top.reduce((s, r) => s + (r.prev ?? 0), 0);
  const prev = prevTotal > 0 ? prevOthers : undefined;
  return [...top, { name: 'Others', value: others, prev }];
}

/** 연도 하나의 key별 합계 */
function sumYear(
  rows: OemSalesTypeSegMonth[],
  year: number,
  keyOf: (r: OemSalesTypeSegMonth) => string
): Map<string, number> {
  const m = new Map<string, number>();
  for (const r of rows) {
    if (r.year_month < year * 100 + 1 || r.year_month > year * 100 + 12) continue;
    m.set(keyOf(r), (m.get(keyOf(r)) ?? 0) + r.sales);
  }
  return m;
}

/** 큰 순 정렬 + 전년 값 붙이기 */
function toSlices(cur: Map<string, number>, prev: Map<string, number>): SliceRow[] {
  return [...cur.entries()]
    .sort((a, b) => b[1] - a[1])
    .map(([name, value]) => ({ name, value, prev: prev.get(name) }));
}

/**
 * Type/Segment 구조 — 직전 완결 연도(targetYear()) 도넛 2개.
 * 툴팁은 전년(완결 연도) 대비 대수 YoY + 비중 %p — 두 해 모두 12월까지 찬 해라 연 합계끼리 비교.
 */
export default function TypeSegmentChart({ typeSegMonth, year }: Props) {
  const { typeData, typePrevTotal, segmentData, segmentPrevTotal } = useMemo(() => {
    const tgt = year ?? targetYear();
    const byType = (r: OemSalesTypeSegMonth) => r.vehicle_type;
    const bySeg = (r: OemSalesTypeSegMonth) => r.segment;
    const prevType = sumYear(typeSegMonth, tgt - 1, byType);
    const prevTypeTotal = [...prevType.values()].reduce((a, b) => a + b, 0);
    const typeArr = topNWithOthers(
      toSlices(sumYear(typeSegMonth, tgt, byType), prevType),
      TYPE_TOP_N,
      prevTypeTotal
    );
    const curSeg = sumYear(typeSegMonth, tgt, bySeg);
    const prevSeg = sumYear(typeSegMonth, tgt - 1, bySeg);
    const segArr = toSlices(curSeg, prevSeg).slice(0, SEGMENT_TOP_N);
    // 전년 비중의 분모 — 올해 조각이 전부 보이면(잘린 게 없으면) 전년 «전체» 합. 그래야 전년엔 있고
    // 올해 없는 조각이 분모에서 빠져 전년 비중이 부풀지 않는다. TOP N 으로 잘린 묶음은 보이는 조각끼리.
    const prevSegTotal =
      curSeg.size <= SEGMENT_TOP_N ? [...prevSeg.values()].reduce((a, b) => a + b, 0) : undefined;
    return {
      typeData: typeArr,
      typePrevTotal: prevTypeTotal,
      segmentData: segArr,
      segmentPrevTotal: prevSegTotal,
    };
  }, [typeSegMonth, year]);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <ChartCard
        title="Type별 비중 (TOP5 + Others)"
        data={typeData}
        colors={TYPE_COLORS}
        prevTotal={typePrevTotal}
      />
      <ChartCard
        title={`Segment별 비중 (TOP${SEGMENT_TOP_N})`}
        data={segmentData}
        colors={SEGMENT_COLORS}
        prevTotal={segmentPrevTotal}
      />
    </div>
  );
}

/** 툴팁 값: `45,210 대 (12.0% · 전년비 ▲2.0%p) · YoY ▲5.3%` — 비중은 같은 조각 묶음 안에서 잰다 */
function sliceTooltip(slice: SliceRow | undefined, n: number, total: number, prevTotal: number) {
  const pct = total > 0 ? (n / total) * 100 : 0;
  const prevPct = slice?.prev != null && prevTotal > 0 ? (slice.prev / prevTotal) * 100 : null;
  return (
    <span>
      {fmtFull(n)} 대 ({pct.toFixed(1)}%
      <PpTail pp={shareDiffPp(pct, prevPct)} />)
      <YoyTail pct={unitsYoy(n, slice?.prev)} />
    </span>
  );
}

/** prevTotal = 전년 비중의 분모. 없으면 보이는 조각들의 전년 값 합. */
function ChartCard({
  title,
  data,
  colors,
  prevTotal: prevTotalProp,
}: {
  title: string;
  data: SliceRow[];
  colors: string[];
  prevTotal?: number;
}) {
  const total = data.reduce((a, b) => a + b.value, 0);
  const prevTotal = prevTotalProp ?? data.reduce((a, b) => a + (b.prev ?? 0), 0);
  const h = useChartHeight(220, 300, 360);
  return (
    <div>
      <div className="text-sm font-medium text-muted-foreground mb-2">
        {title} — 합계 {fmtUnits(total)}
      </div>
      <ResponsiveContainer width="100%" height={h}>
        <PieChart>
          <Legend
            layout="horizontal"
            verticalAlign="top"
            align="center"
            wrapperStyle={{ fontSize: '16px', paddingBottom: 4 }}
          />
          <Pie
            data={data}
            dataKey="value"
            nameKey="name"
            cx="50%"
            cy="55%"
            innerRadius={55}
            outerRadius={115}
            label={(p) => {
              const pct = total > 0 ? ((p.value as number) / total) * 100 : 0;
              return pct >= 4 ? `${p.name} ${pct.toFixed(0)}%` : '';
            }}
            labelLine={false}
            stroke="var(--card)"
            strokeWidth={1}
          >
            {data.map((d, i) => (
              <Cell key={d.name} fill={colors[i % colors.length]} />
            ))}
          </Pie>
          <Tooltip
            formatter={(v, name) => {
              const slice = data.find((d) => d.name === String(name));
              return [sliceTooltip(slice, Number(v), total, prevTotal), String(name)];
            }}
            contentStyle={TOOLTIP_CONTENT_STYLE}
          />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}
