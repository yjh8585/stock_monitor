'use client';

import { useMemo } from 'react';
import { useChartHeight } from '@/lib/useChartHeight';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TOOLTIP_CONTENT_STYLE } from '@/components/charts/chartTheme';
import type { OemSalesGroupPtMonth } from '@/lib/types';
import {
  DATA_LABEL_STYLE,
  GRID_STROKE_OPACITY,
} from '@/components/oem-companies/common/chartStyle';
import { targetYear } from '@/lib/oem/aggregate';
import { withPp, withYoy } from '@/components/charts/YoyTail';
import { shareDiffPp, unitsYoy } from '@/lib/yoy';
import { fmtFull, fmtUnits, ptSumByGroup, shortenOemName } from './helpers';

interface Props {
  groupPtMonth: OemSalesGroupPtMonth[];
}

const TOP_N = 10;

/** 연도 하나의 OEM별 EV+PHEV 대수·전체 대수 */
function evByGroupOfYear(
  groupPtMonth: OemSalesGroupPtMonth[],
  year: number
): Map<string, { ev: number; total: number }> {
  const ptByGroup = ptSumByGroup(groupPtMonth, year * 100 + 1, year * 100 + 12);
  // EV 판매량 = EV + PHEV (전동화 통합)
  const evByGroup = new Map<string, { ev: number; total: number }>();
  for (const [g, ptMap] of ptByGroup) {
    const ev = (ptMap.get('EV') ?? 0) + (ptMap.get('PHEV') ?? 0);
    const total = [...ptMap.values()].reduce((a, b) => a + b, 0);
    evByGroup.set(g, { ev, total });
  }
  return evByGroup;
}

/**
 * EV 대전 — 좌: TOP10 EV 판매량 / 우: 같은 OEM의 EV 비율 (%) · 직전 완결 연도(targetYear()) 기준.
 * 툴팁은 전년(완결 연도) 대비 — 판매량은 YoY %, EV 비율은 %p.
 */
export default function EvLeadersChart({ groupPtMonth }: Props) {
  const h = useChartHeight(220, 300, 360);
  const { sales, ratio, tgtYr } = useMemo(() => {
    const tgt = targetYear();
    const evByGroup = evByGroupOfYear(groupPtMonth, tgt);
    const prevByGroup = evByGroupOfYear(groupPtMonth, tgt - 1);

    // 좌: EV 판매량 TOP10
    const top10ByEv = [...evByGroup.entries()]
      .filter(([, v]) => v.ev > 0)
      .sort((a, b) => b[1].ev - a[1].ev)
      .slice(0, TOP_N)
      .map(([rawName, v], i) => ({
        name: shortenOemName(rawName),
        sales: v.ev,
        yoy: unitsYoy(v.ev, prevByGroup.get(rawName)?.ev),
        color: i === 0 ? '#22c55e' : '#16a34a',
      }));

    // 우: EV 비율 TOP10 (전체 판매량 50만 대 이상만 노이즈 제거)
    const MIN_TOTAL = 500_000;
    const top10ByRatio = [...evByGroup.entries()]
      .filter(([, v]) => v.total >= MIN_TOTAL)
      .map(([rawName, v]) => {
        const ratio = (v.ev / v.total) * 100;
        const p = prevByGroup.get(rawName);
        const prevRatio = p && p.total > 0 ? (p.ev / p.total) * 100 : null;
        return { name: shortenOemName(rawName), ratio, pp: shareDiffPp(ratio, prevRatio) };
      })
      .sort((a, b) => b.ratio - a.ratio)
      .slice(0, TOP_N)
      .map((d, i) => ({
        ...d,
        color: i === 0 ? '#22c55e' : '#16a34a',
      }));

    return { sales: top10ByEv, ratio: top10ByRatio, tgtYr: tgt };
  }, [groupPtMonth]);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <div>
        <div className="text-sm font-medium text-muted-foreground mb-2">
          EV+PHEV 판매량 TOP10 ({tgtYr})
        </div>
        <ResponsiveContainer width="100%" height={h}>
          <BarChart data={sales} layout="vertical" margin={{ left: 40, right: 60 }}>
            <CartesianGrid
              strokeDasharray="3 3"
              className="stroke-border"
              strokeOpacity={GRID_STROKE_OPACITY}
              horizontal={false}
            />
            <XAxis type="number" tickFormatter={(v) => fmtUnits(v)} className="text-sm" />
            <YAxis
              type="category"
              dataKey="name"
              width={150}
              tick={{ fontSize: 14 }}
              interval={0}
            />
            <Tooltip
              formatter={(v, _name, item) => [
                withYoy(
                  fmtFull(Number(v)) + ' 대',
                  (item?.payload as { yoy?: number | null } | undefined)?.yoy
                ),
                'EV+PHEV',
              ]}
              cursor={{ fill: 'var(--muted)' }}
              contentStyle={TOOLTIP_CONTENT_STYLE}
            />
            <Bar dataKey="sales" radius={[0, 4, 4, 0]}>
              {sales.map((d) => (
                <Cell key={d.name} fill={d.color} />
              ))}
              <LabelList
                dataKey="sales"
                position="right"
                formatter={(v: unknown) => (v == null ? '' : fmtUnits(Number(v)))}
                style={DATA_LABEL_STYLE}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div>
        <div className="text-sm font-medium text-muted-foreground mb-2">
          EV 비율 TOP10 — 전체 50만 대 이상 OEM ({tgtYr})
        </div>
        <ResponsiveContainer width="100%" height={h}>
          <BarChart data={ratio} layout="vertical" margin={{ left: 40, right: 60 }}>
            <CartesianGrid
              strokeDasharray="3 3"
              className="stroke-border"
              strokeOpacity={GRID_STROKE_OPACITY}
              horizontal={false}
            />
            <XAxis
              type="number"
              tickFormatter={(v) => `${v.toFixed(0)}%`}
              className="text-sm"
              domain={[0, 110]}
              ticks={[0, 25, 50, 75, 100]}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={150}
              tick={{ fontSize: 14 }}
              interval={0}
            />
            <Tooltip
              formatter={(v, _name, item) => [
                withPp(
                  `${Number(v).toFixed(1)}%`,
                  (item?.payload as { pp?: number | null } | undefined)?.pp
                ),
                'EV 비율',
              ]}
              cursor={{ fill: 'var(--muted)' }}
              contentStyle={TOOLTIP_CONTENT_STYLE}
            />
            <Bar dataKey="ratio" radius={[0, 4, 4, 0]}>
              {ratio.map((d) => (
                <Cell key={d.name} fill={d.color} />
              ))}
              <LabelList
                dataKey="ratio"
                position="right"
                formatter={(v: unknown) => (v == null ? '' : `${Number(v).toFixed(1)}%`)}
                style={DATA_LABEL_STYLE}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
