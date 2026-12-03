'use client';

import { useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TOOLTIP_CONTENT_STYLE } from '@/components/charts/chartTheme';
import { YoyTail, PpTail } from '@/components/charts/YoyTail';
import { useChartHeight } from '@/lib/useChartHeight';
import { prevYearComparables, shareDiffPp, unitsYoy } from '@/lib/yoy';
import type { StellantisNaBrandStackPoint } from '@/lib/types';
import { GRID_STROKE_OPACITY } from '../common/chartStyle';
import { useHiddenSeries } from '../common/useHiddenSeries';
import {
  STELLANTIS_NA_BRAND_COLORS,
  sortBrandsByTotal,
} from '@/lib/oem-companies/stellantis-na/aggregate';

interface Props {
  quarterly: StellantisNaBrandStackPoint[];
  annual: StellantisNaBrandStackPoint[];
}

type ViewMode = 'year' | 'quarter';

interface ChartRow {
  period_label: string;
  total: number;
  /** brand별 비중(%) + 절대값 units·대수 YoY(%)·비중 전년비(%p) (tooltip용 · 없으면 null). */
  [key: string]: number | string | null;
}

/** 전년 비교값(brand별 대수 + total). */
type PrevValues = Record<string, number> | null | undefined;

/** points → 비중(%) + units·YoY·%p(tooltip 보조) 행. */
function toPctRows(
  points: StellantisNaBrandStackPoint[],
  brands: string[],
  prevOf: (p: StellantisNaBrandStackPoint) => PrevValues
): ChartRow[] {
  return points.map((p) => {
    const row: ChartRow = { period_label: p.period_label, total: p.total };
    const totalSafe = p.total > 0 ? p.total : 1;
    const prev = prevOf(p);
    const prevTotal = prev && prev.total > 0 ? prev.total : null;
    for (const b of brands) {
      const v = p.brands[b] ?? 0;
      row[b] = (v / totalSafe) * 100;
      row[`${b}_units`] = v;
      row[`${b}_yoy`] = unitsYoy(v, prev?.[b]);
      const prevPct = prevTotal ? ((prev?.[b] ?? 0) / prevTotal) * 100 : null;
      row[`${b}_pp`] = p.total > 0 ? shareDiffPp(row[b] as number, prevPct) : null;
    }
    return row;
  });
}

export default function StellantisNaBrandMixChartInner({ quarterly, annual }: Props) {
  const [mode, setMode] = useState<ViewMode>('year');
  const height = useChartHeight(240, 280, 320);
  const { isHidden, legendProps } = useHiddenSeries();

  const data = mode === 'year' ? annual : quarterly;

  // 전년 비교값 — 분기: 전년 동분기 · 연: 전년 같은 분기까지
  // (연간 라벨에 YTD 표시가 없어 진행 연도가 전년 4분기 전체와 견줘지지 않게 분기로 자른다)
  const cmp = useMemo(
    () =>
      prevYearComparables(
        quarterly.map((p) => ({ period: p.period, values: { ...p.brands, total: p.total } }))
      ),
    [quarterly]
  );

  const { chartData, brandOrder } = useMemo(() => {
    const order = sortBrandsByTotal(data);
    const rows = toPctRows(data, order, (p) =>
      mode === 'year' ? cmp.byYear.get(p.period.slice(0, 4)) : cmp.bySub.get(p.period)
    );
    return { chartData: rows, brandOrder: order };
  }, [data, mode, cmp]);

  return (
    <div>
      <div
        role="tablist"
        aria-label="기간 단위 선택"
        className="mb-3 flex items-center gap-2 text-sm"
      >
        <button
          role="tab"
          type="button"
          aria-selected={mode === 'year'}
          onClick={() => setMode('year')}
          className={`rounded-md border px-3 py-1 transition-colors ${
            mode === 'year'
              ? 'border-foreground bg-foreground text-background'
              : 'border-border text-muted-foreground hover:bg-muted'
          }`}
        >
          연간
        </button>
        <button
          role="tab"
          type="button"
          aria-selected={mode === 'quarter'}
          onClick={() => setMode('quarter')}
          className={`rounded-md border px-3 py-1 transition-colors ${
            mode === 'quarter'
              ? 'border-foreground bg-foreground text-background'
              : 'border-border text-muted-foreground hover:bg-muted'
          }`}
        >
          분기
        </button>
      </div>

      <ResponsiveContainer width="100%" height={height}>
        <AreaChart
          data={chartData}
          margin={{ top: 10, right: 20, bottom: 10, left: 10 }}
          stackOffset="expand"
        >
          <CartesianGrid
            strokeDasharray="3 3"
            className="stroke-border"
            strokeOpacity={GRID_STROKE_OPACITY}
            vertical={mode === 'quarter'}
          />
          <XAxis
            dataKey="period_label"
            className="text-sm"
            tick={{ fontSize: 14 }}
            interval="preserveStartEnd"
            minTickGap={20}
          />
          <YAxis
            tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
            className="text-sm"
            width={50}
          />
          <Tooltip
            contentStyle={TOOLTIP_CONTENT_STYLE}
            formatter={(value, name, item) => {
              const pct = Number(value ?? 0);
              const key = String(name);
              const row = item?.payload as Record<string, number | null> | undefined;
              const units = row?.[`${key}_units`] ?? 0;
              // 대수엔 YoY %, 비중엔 전년비 %p (확정 결정 3)
              return [
                <span key="value">
                  {`${units.toLocaleString('ko-KR')}대 (${pct.toFixed(1)}%`}
                  <PpTail pp={row?.[`${key}_pp`]} />
                  {')'}
                  <YoyTail pct={row?.[`${key}_yoy`]} />
                </span>,
                key,
              ];
            }}
            itemSorter={(item) => -(item.value as number)}
          />
          <Legend
            layout="horizontal"
            verticalAlign="top"
            align="center"
            wrapperStyle={{ fontSize: '16px', paddingBottom: 8 }}
            itemSorter={null}
            {...legendProps}
          />
          {brandOrder.map((b) => (
            <Area
              key={b}
              type="monotone"
              dataKey={b}
              name={b}
              stackId="brand"
              stroke={STELLANTIS_NA_BRAND_COLORS[b] ?? '#94a3b8'}
              fill={STELLANTIS_NA_BRAND_COLORS[b] ?? '#94a3b8'}
              fillOpacity={0.85}
              isAnimationActive={false}
              hide={isHidden(b)}
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
