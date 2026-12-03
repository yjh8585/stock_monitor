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
import { prevYearKey, shareDiffPp } from '@/lib/yoy';
import type { CompanyPtMixPoint } from '@/lib/types';
import { GRID_STROKE_OPACITY } from './chartStyle';
import { useHiddenSeries } from './useHiddenSeries';

interface Props {
  monthly: CompanyPtMixPoint[];
  annual: CompanyPtMixPoint[];
}

type ViewMode = 'year' | 'month';

/**
 * PT 키 + 색상 + Area stack 순서.
 * 색상 사양 (사용자 피드백 #7):
 *  ICE=#94a3b8 / HV=#fbbf24 / PHEV=#fb923c / EV=#22c55e / FCEV=#06b6d4 / Multi=#eab308 / Unknown=#cbd5e1
 */
const PT_SERIES = [
  { key: 'ICE', color: '#94a3b8' },
  { key: 'HV', color: '#fbbf24' },
  { key: 'PHEV', color: '#fb923c' },
  { key: 'EV', color: '#22c55e' },
  { key: 'FCEV', color: '#06b6d4' },
  { key: 'Multi', color: '#eab308' },
  { key: 'Unknown', color: '#cbd5e1' },
] as const;

interface ChartRow {
  period_label: string;
  total: number;
  /** PT별 비중 % (스택용, 합계 100). */
  ICE: number;
  HV: number;
  PHEV: number;
  EV: number;
  FCEV: number;
  Multi: number;
  Unknown: number;
  /** PT별 전년비(%p) — 툴팁 꼬리용. 비교할 전년 값이 없으면 null. */
  pp: Partial<Record<PtKey, number | null>>;
}

type PtKey = (typeof PT_SERIES)[number]['key'];

/** PT 판매량의 비중(%). 합계가 0 이면 null. */
function sharePct(p: Pick<CompanyPtMixPoint, PtKey | 'total'>, key: PtKey): number | null {
  return p.total > 0 ? (p[key] / p.total) * 100 : null;
}

/**
 * 전년 비교 기준점(PT별 대수 + 합계).
 * - 월간: 전년 동월 점.
 * - 연간: 그 해에 있는 달만 전년에서 골라 합한다 — 진행 연도(1~10월)를 전년 1~12월과 견주지 않기 위해.
 *   전년에 빠진 달이 하나라도 있으면 같은 기간 비교가 안 되므로 null.
 * 월 기간 키는 'YYYY-MM'(현대·기아·KG)·'YYYYMM'(중국) 두 형식이라 연도 접두로 고른다.
 */
function prevBase(
  p: CompanyPtMixPoint,
  mode: ViewMode,
  monthly: CompanyPtMixPoint[],
  monthlyByPeriod: Map<string, CompanyPtMixPoint>
): Pick<CompanyPtMixPoint, PtKey | 'total'> | null {
  if (mode === 'month') {
    const key = prevYearKey(p.period);
    return key ? (monthlyByPeriod.get(key) ?? null) : null;
  }
  const months = monthly.filter((m) => m.period.startsWith(p.period));
  if (months.length === 0) return null;
  const sum = { ICE: 0, HV: 0, PHEV: 0, EV: 0, FCEV: 0, Multi: 0, Unknown: 0, total: 0 };
  for (const m of months) {
    const key = prevYearKey(m.period);
    const prev = key ? monthlyByPeriod.get(key) : undefined;
    if (!prev) return null;
    for (const k of Object.keys(sum) as (PtKey | 'total')[]) sum[k] += prev[k];
  }
  return sum;
}

/** CompanyPtMixPoint[] → 비중(%) 매핑 + 전년비(%p). total=0 행은 0%. */
function toPctRows(
  points: CompanyPtMixPoint[],
  mode: ViewMode,
  monthly: CompanyPtMixPoint[]
): ChartRow[] {
  const monthlyByPeriod = new Map(monthly.map((m) => [m.period, m]));
  return points.map((p) => {
    const base = prevBase(p, mode, monthly, monthlyByPeriod);
    const row: ChartRow = {
      period_label: p.period_label,
      total: p.total,
      ICE: 0,
      HV: 0,
      PHEV: 0,
      EV: 0,
      FCEV: 0,
      Multi: 0,
      Unknown: 0,
      pp: {},
    };
    for (const { key } of PT_SERIES) {
      const cur = sharePct(p, key);
      row[key] = cur ?? 0;
      row.pp[key] = shareDiffPp(cur, base ? sharePct(base, key) : null);
    }
    return row;
  });
}

/** 합계 큰 PT 우선 — Legend/stack 모두 같은 순서 (#5). */
function sortPtByTotal(rows: CompanyPtMixPoint[]): PtKey[] {
  const totals = new Map<PtKey, number>();
  for (const { key } of PT_SERIES) totals.set(key, 0);
  for (const r of rows) {
    for (const { key } of PT_SERIES) {
      totals.set(key, (totals.get(key) ?? 0) + r[key]);
    }
  }
  return PT_SERIES.map((s) => s.key).sort((a, b) => (totals.get(b) ?? 0) - (totals.get(a) ?? 0));
}

export default function CompanyPowertrainMixChartInner({ monthly, annual }: Props) {
  const [mode, setMode] = useState<ViewMode>('year');
  const height = useChartHeight(240, 280, 320);
  const { isHidden, legendProps } = useHiddenSeries();

  const data = useMemo<ChartRow[]>(
    () => toPctRows(mode === 'year' ? annual : monthly, mode, monthly),
    [mode, monthly, annual]
  );
  const ptOrder = useMemo(
    () => sortPtByTotal(mode === 'year' ? annual : monthly),
    [mode, monthly, annual]
  );
  const colorByKey = useMemo(() => {
    const m: Record<string, string> = {};
    for (const { key, color } of PT_SERIES) m[key] = color;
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
              const pp = row?.pp[String(item?.dataKey) as PtKey];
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
            {...legendProps}
          />
          {ptOrder.map((key) => (
            <Area
              key={key}
              type="monotone"
              dataKey={key}
              name={key}
              stackId="pt"
              stroke={colorByKey[key]}
              fill={colorByKey[key]}
              fillOpacity={0.85}
              hide={isHidden(key)}
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
