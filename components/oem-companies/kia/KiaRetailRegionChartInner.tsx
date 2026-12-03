'use client';

import { useMemo, useState } from 'react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  LabelList,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TOOLTIP_CONTENT_STYLE } from '@/components/charts/chartTheme';
import { withYoy } from '@/components/charts/YoyTail';
import { OEM_COLORS } from '@/components/oem/helpers';
import { useChartHeight } from '@/lib/useChartHeight';
import { prevYearComparables, unitsYoy } from '@/lib/yoy';
import type { KiaRetailRegionPoint } from '@/lib/oem-companies/kia/aggregate';
import { DATA_LABEL_STYLE, GRID_STROKE_OPACITY } from '../common/chartStyle';
import { useHiddenSeries } from '../common/useHiddenSeries';

interface Props {
  monthly: KiaRetailRegionPoint[];
  annual: KiaRetailRegionPoint[];
  showTotalLabels?: boolean;
  hideLabelsOnMonth?: boolean;
}

type ViewMode = 'year' | 'month';

function fmtUnitsTick(n: number): string {
  if (n >= 10_000_000) return `${(n / 10_000_000).toFixed(2)}M`;
  if (n >= 10_000) return `${(n / 10_000).toFixed(1)}만`;
  return n.toLocaleString('ko-KR');
}

function fmtTotalLabel(value: unknown): string {
  if (value == null) return '';
  const n = Number(value);
  if (!Number.isFinite(n) || n === 0) return '';
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 10_000) return `${(n / 10_000).toFixed(1)}만`;
  return n.toLocaleString('ko-KR');
}

/**
 * 지역별·합계 YoY. 전년에 없던 지역(2021~2023 의 Korea·Mexico)은 `unitsYoy` 가 null 로 거른다.
 * 합계는 올해 값이 있는 지역이 전년에 통째로 없으면 생략한다 — 집계 범위가 달라진 해라
 * (2024 합계 vs 2023 해외 전용 합계) 증감률이 판매 변화가 아니라 범위 변화를 잰다.
 */
function rowYoy(
  d: KiaRetailRegionPoint,
  names: string[],
  prev: Record<string, number> | null | undefined
): Record<string, number | null> {
  const scopeChanged = names.some((n) => (d.regions[n] ?? 0) > 0 && !(prev && n in prev));
  return {
    ...Object.fromEntries(names.map((n) => [n, unitsYoy(d.regions[n] ?? 0, prev?.[n])])),
    total: scopeChanged ? null : unitsYoy(d.total, prev?.total),
  };
}

function sortRegionsByTotal(data: KiaRetailRegionPoint[]): string[] {
  const totals = new Map<string, number>();
  for (const p of data) {
    for (const [name, v] of Object.entries(p.regions)) {
      totals.set(name, (totals.get(name) ?? 0) + v);
    }
  }
  return [...totals.entries()].sort((a, b) => b[1] - a[1]).map(([n]) => n);
}

export default function KiaRetailRegionChartInner({
  monthly,
  annual,
  showTotalLabels = true,
  hideLabelsOnMonth = true,
}: Props) {
  const [mode, setMode] = useState<ViewMode>('year');
  const height = useChartHeight(240, 280, 320);
  const { isHidden, legendProps } = useHiddenSeries();

  const data = mode === 'year' ? annual : monthly;
  const effectiveShowLabels = showTotalLabels && !(hideLabelsOnMonth && mode === 'month');

  // 전년 비교값 — 월: 전년 동월 · 연: 전년 같은 달까지(진행 연도 YTD 를 전년 1~12월과 견주지 않는다)
  const cmp = useMemo(
    () =>
      prevYearComparables(
        monthly.map((p) => ({ period: p.period, values: { ...p.regions, total: p.total } }))
      ),
    [monthly]
  );

  const { regions, chartData } = useMemo(() => {
    const names = sortRegionsByTotal(data);
    const rows = data.map((d) => {
      const prev = mode === 'year' ? cmp.byYear.get(d.period.slice(0, 4)) : cmp.bySub.get(d.period);
      return {
        period_label: d.period_label,
        total: d.total,
        is_ytd: d.is_ytd ?? false,
        ...Object.fromEntries(names.map((n) => [n, d.regions[n] ?? 0])),
        yoy: rowYoy(d, names, prev),
      };
    });
    return { regions: names, chartData: rows };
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
          aria-selected={mode === 'month'}
          onClick={() => setMode('month')}
          className={`rounded-md border px-3 py-1 transition-colors ${
            mode === 'month'
              ? 'border-foreground bg-foreground text-background'
              : 'border-border text-muted-foreground hover:bg-muted'
          }`}
        >
          월간
        </button>
      </div>

      <ResponsiveContainer width="100%" height={height}>
        <ComposedChart
          data={chartData}
          margin={{ top: effectiveShowLabels ? 28 : 10, right: 20, bottom: 10, left: 10 }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            className="stroke-border"
            strokeOpacity={GRID_STROKE_OPACITY}
            vertical={mode === 'month'}
          />
          <XAxis
            dataKey="period_label"
            className="text-sm"
            tick={{ fontSize: 14 }}
            interval="preserveStartEnd"
            minTickGap={20}
          />
          <YAxis tickFormatter={fmtUnitsTick} className="text-sm" width={60} />
          <Tooltip
            cursor={{ fill: 'var(--muted)' }}
            contentStyle={TOOLTIP_CONTENT_STYLE}
            formatter={(value, name, item) => {
              const v = Number(value ?? 0);
              const row = item?.payload as
                | { total?: number; yoy?: Record<string, number | null> }
                | undefined;
              const total = Number(row?.total ?? 0);
              const pct = total > 0 ? (v / total) * 100 : 0;
              const yoy = row?.yoy?.[String(item?.dataKey)];
              return [
                withYoy(`${v.toLocaleString('ko-KR')}대 (${pct.toFixed(1)}%)`, yoy),
                String(name),
              ];
            }}
            itemSorter={(item) => -(item.value as number)}
          />
          <Legend
            layout="horizontal"
            verticalAlign="top"
            align="center"
            wrapperStyle={{ fontSize: '16px', paddingBottom: 16 }}
            itemSorter={null}
            {...legendProps}
          />
          {regions.map((r, i) => {
            const isLast = i === regions.length - 1;
            return (
              <Bar
                key={r}
                dataKey={r}
                name={r}
                stackId="region"
                fill={OEM_COLORS[i % OEM_COLORS.length]}
                isAnimationActive={false}
                radius={isLast ? [3, 3, 0, 0] : undefined}
                hide={isHidden(r)}
              />
            );
          })}
          {effectiveShowLabels && (
            <Line
              type="linear"
              dataKey="total"
              stroke="transparent"
              dot={false}
              activeDot={false}
              isAnimationActive={false}
              legendType="none"
            >
              <LabelList
                dataKey="total"
                position="top"
                formatter={fmtTotalLabel}
                style={DATA_LABEL_STYLE}
              />
            </Line>
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
