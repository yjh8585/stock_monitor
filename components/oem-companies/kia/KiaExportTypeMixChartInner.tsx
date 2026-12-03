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
import { withPp } from '@/components/charts/YoyTail';
import { useChartHeight } from '@/lib/useChartHeight';
import { prevYearComparables, shareDiffPp } from '@/lib/yoy';
import type { KiaExportType, KiaExportTypeMixPoint } from '@/lib/types';
import { GRID_STROKE_OPACITY } from '../common/chartStyle';
import { useHiddenSeries } from '../common/useHiddenSeries';

interface Props {
  monthly: KiaExportTypeMixPoint[];
  annual: KiaExportTypeMixPoint[];
}

type ViewMode = 'year' | 'month';

/** 6 카테고리 → 한국어 라벨 + 색상. 합계 큰 순으로 표시되도록 stack 순서 안정.
 *  PC(파랑) / RV(녹색) / CV(보라) / SV(노랑) / CKD 일반(주황) / CKD 특장(슬레이트). */
const TYPE_SERIES: { key: KiaExportType; label: string; color: string }[] = [
  { key: 'PC', label: '승용', color: '#2563eb' },
  { key: 'RV', label: 'RV', color: '#22c55e' },
  { key: 'CV', label: '상용', color: '#9333ea' },
  { key: 'SV', label: '특장', color: '#fbbf24' },
  { key: 'CKD_ex', label: 'CKD (일반)', color: '#f59e0b' },
  { key: 'CKD_sp', label: 'CKD (특장)', color: '#94a3b8' },
];

interface ChartRow {
  period_label: string;
  total: number;
  PC: number;
  RV: number;
  CV: number;
  SV: number;
  CKD_ex: number;
  CKD_sp: number;
  /** type별 전년비(%p) — 툴팁 꼬리용. 비교할 전년 값이 없으면 null. */
  pp: Partial<Record<KiaExportType, number | null>>;
}

/** 전년 비교값(type별 대수 + total). */
type PrevValues = Record<string, number> | null | undefined;

/** 전년 비중(%). 전년 값이 없거나 합계가 0 이면 null. */
function prevShare(prev: PrevValues, key: KiaExportType): number | null {
  if (!prev || !(prev.total > 0)) return null;
  return ((prev[key] ?? 0) / prev.total) * 100;
}

function toPctRows(
  points: KiaExportTypeMixPoint[],
  prevOf: (p: KiaExportTypeMixPoint) => PrevValues
): ChartRow[] {
  return points.map((p) => {
    const row: ChartRow = {
      period_label: p.period_label,
      total: p.total,
      PC: 0,
      RV: 0,
      CV: 0,
      SV: 0,
      CKD_ex: 0,
      CKD_sp: 0,
      pp: {},
    };
    if (p.total <= 0) return row;
    const prev = prevOf(p);
    for (const { key } of TYPE_SERIES) {
      row[key] = (p[key] / p.total) * 100;
      row.pp[key] = shareDiffPp(row[key], prevShare(prev, key));
    }
    return row;
  });
}

/** 6 type 합계 큰 순으로 정렬 — Legend/stack 모두 같은 순서 (#5). */
function sortTypesByTotal(points: KiaExportTypeMixPoint[]): KiaExportType[] {
  const totals = new Map<KiaExportType, number>();
  for (const { key } of TYPE_SERIES) totals.set(key, 0);
  for (const p of points) {
    for (const { key } of TYPE_SERIES) totals.set(key, (totals.get(key) ?? 0) + p[key]);
  }
  return TYPE_SERIES.map((s) => s.key).sort((a, b) => (totals.get(b) ?? 0) - (totals.get(a) ?? 0));
}

export default function KiaExportTypeMixChartInner({ monthly, annual }: Props) {
  const [mode, setMode] = useState<ViewMode>('year');
  const height = useChartHeight(240, 280, 320);
  const { isHidden, legendProps } = useHiddenSeries();

  // 전년 비교값 — 월: 전년 동월 · 연: 전년 같은 달까지(진행 연도 YTD 를 전년 1~12월과 견주지 않는다)
  const cmp = useMemo(
    () =>
      prevYearComparables(
        monthly.map((p) => ({
          period: p.period,
          values: Object.fromEntries([
            ...TYPE_SERIES.map(({ key }) => [key, p[key]] as const),
            ['total', p.total] as const,
          ]),
        }))
      ),
    [monthly]
  );

  const data = useMemo<ChartRow[]>(
    () =>
      toPctRows(mode === 'year' ? annual : monthly, (p) =>
        mode === 'year' ? cmp.byYear.get(p.period.slice(0, 4)) : cmp.bySub.get(p.period)
      ),
    [mode, monthly, annual, cmp]
  );
  const typeOrder = useMemo(
    () => sortTypesByTotal(mode === 'year' ? annual : monthly),
    [mode, monthly, annual]
  );
  const seriesByKey = useMemo(() => {
    const m = new Map<KiaExportType, (typeof TYPE_SERIES)[number]>();
    for (const s of TYPE_SERIES) m.set(s.key, s);
    return m;
  }, []);

  return (
    <div>
      <div
        role="tablist"
        aria-label="기간 단위 선택"
        className="flex items-center gap-2 mb-3 text-sm"
      >
        <button
          role="tab"
          type="button"
          aria-selected={mode === 'year'}
          onClick={() => setMode('year')}
          className={`px-3 py-1 rounded-md border transition-colors ${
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
          className={`px-3 py-1 rounded-md border transition-colors ${
            mode === 'month'
              ? 'border-foreground bg-foreground text-background'
              : 'border-border text-muted-foreground hover:bg-muted'
          }`}
        >
          월간
        </button>
      </div>

      <ResponsiveContainer width="100%" height={height}>
        <AreaChart
          data={data}
          margin={{ top: 10, right: 20, bottom: 10, left: 10 }}
          stackOffset="expand"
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
          <YAxis
            tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
            className="text-sm"
            width={60}
          />
          <Tooltip
            formatter={(v, name, item) => {
              const row = item?.payload as ChartRow | undefined;
              const pp = row?.pp[String(item?.dataKey) as KiaExportType];
              return [withPp(`${Number(v).toFixed(1)}%`, pp), String(name)];
            }}
            itemSorter={(item) => -(item.value as number)}
            contentStyle={TOOLTIP_CONTENT_STYLE}
          />
          <Legend
            layout="horizontal"
            verticalAlign="top"
            align="center"
            wrapperStyle={{ fontSize: '16px', paddingBottom: 8 }}
            itemSorter={null}
            onClick={legendProps.onClick}
            formatter={(value, entry) => {
              const rawKey = (entry as { dataKey?: string | number })?.dataKey;
              const key = String(rawKey ?? value);
              const isOff = isHidden(key);
              return (
                <span
                  style={{
                    cursor: 'pointer',
                    userSelect: 'none',
                    textDecoration: isOff ? 'line-through' : 'none',
                    opacity: isOff ? 0.5 : 1,
                  }}
                >
                  {value}
                </span>
              );
            }}
          />
          {typeOrder.map((key) => {
            const s = seriesByKey.get(key)!;
            return (
              <Area
                key={s.key}
                type="monotone"
                dataKey={s.key}
                name={s.label}
                stackId="type"
                stroke={s.color}
                fill={s.color}
                fillOpacity={0.85}
                hide={isHidden(s.key)}
              />
            );
          })}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
