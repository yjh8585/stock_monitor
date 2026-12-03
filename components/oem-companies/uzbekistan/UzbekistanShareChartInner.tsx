'use client';

import { useMemo } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TOOLTIP_CONTENT_STYLE_SM } from '@/components/charts/chartTheme';
import { withPp } from '@/components/charts/YoyTail';
import { OEM_COLORS } from '@/components/oem/helpers';
import { useChartHeight } from '@/lib/useChartHeight';
import { shareDiffPp } from '@/lib/yoy';
import type { UzbekistanShareRow } from '@/lib/oem-companies/uzbekistan/source';
import { GRID_STROKE_OPACITY } from '../common/chartStyle';
import { useHiddenSeries } from '../common/useHiddenSeries';

interface Props {
  data: UzbekistanShareRow[];
}

function sortByLatest(data: UzbekistanShareRow[]): string[] {
  if (data.length === 0) return [];
  const last = data[data.length - 1].shares;
  return Object.keys(last).sort((a, b) => (last[b] ?? 0) - (last[a] ?? 0));
}

/**
 * 기간 라벨 → 시리즈별 전년비(%p). lib 가 실어 준 전년 «같은 기간» 비중(`prev_shares`)과의 단순 차이.
 * 진행 연도(YTD)는 전년 같은 달까지의 비중과 견주고, 같은 기간으로 못 자른 해는 `prev_shares` 가
 * 없어 꼬리를 생략한다. 전년에 없던 시리즈도 null(꼬리 생략).
 */
function buildPpByLabel(data: UzbekistanShareRow[]): Map<string, Record<string, number | null>> {
  const out = new Map<string, Record<string, number | null>>();
  for (const d of data) {
    const pp: Record<string, number | null> = {};
    for (const [k, v] of Object.entries(d.shares)) pp[k] = shareDiffPp(v, d.prev_shares?.[k]);
    out.set(d.period_label, pp);
  }
  return out;
}

function fmtPct(v: unknown): string {
  if (v == null) return '';
  const n = Number(v);
  if (!Number.isFinite(n) || n < 5) return '';
  return `${n.toFixed(0)}%`;
}

export default function UzbekistanShareChartInner({ data }: Props) {
  const height = useChartHeight(240, 280, 320);
  const { isHidden, legendProps } = useHiddenSeries();
  const { keys, chartData, ppByLabel } = useMemo(() => {
    const k = sortByLatest(data);
    const rows = data.map((d) => ({
      period_label: d.period_label,
      total: d.total,
      ...Object.fromEntries(k.map((kk) => [kk, d.shares[kk] ?? 0])),
    }));
    return { keys: k, chartData: rows, ppByLabel: buildPpByLabel(data) };
  }, [data]);

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={chartData} margin={{ top: 20, right: 20, bottom: 10, left: 10 }}>
        <CartesianGrid
          strokeDasharray="3 3"
          className="stroke-border"
          strokeOpacity={GRID_STROKE_OPACITY}
          vertical={false}
        />
        <XAxis dataKey="period_label" className="text-sm" tick={{ fontSize: 14 }} />
        <YAxis tickFormatter={(v) => `${v}%`} domain={[0, 100]} className="text-sm" width={50} />
        <Tooltip
          cursor={{ fill: 'var(--muted)' }}
          contentStyle={TOOLTIP_CONTENT_STYLE_SM}
          formatter={(value, name, item) => {
            const label = (item?.payload as { period_label?: string } | undefined)?.period_label;
            const pp = label ? ppByLabel.get(label)?.[String(item?.dataKey)] : null;
            return [withPp(`${Number(value ?? 0).toFixed(1)}%`, pp), String(name)];
          }}
          itemSorter={(item) => -(item.value as number)}
        />
        <Legend
          layout="horizontal"
          verticalAlign="top"
          align="center"
          wrapperStyle={{ fontSize: '14px', paddingBottom: 16 }}
          itemSorter={null}
          {...legendProps}
        />
        {keys.map((k, i) => (
          <Bar
            key={k}
            dataKey={k}
            name={k}
            stackId="share"
            fill={OEM_COLORS[i % OEM_COLORS.length]}
            isAnimationActive={false}
            hide={isHidden(k)}
          >
            <LabelList
              dataKey={k}
              position="center"
              formatter={fmtPct}
              style={{ fill: '#fff', fontSize: 12, fontWeight: 600 }}
            />
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}
