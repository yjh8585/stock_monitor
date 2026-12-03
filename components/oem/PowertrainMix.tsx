'use client';

import { useMemo } from 'react';
import { useChartHeight } from '@/lib/useChartHeight';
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
import type { OemSalesGroupPtMonth, PowerTrain } from '@/lib/types';
import { GRID_STROKE_OPACITY } from '@/components/oem-companies/common/chartStyle';
import { withPp } from '@/components/charts/YoyTail';
import { prevYearYm, shareDiffPp } from '@/lib/yoy';
import { ymLabel, PT_COLORS, PT_ORDER } from './helpers';

interface Props {
  groupPtMonth: OemSalesGroupPtMonth[];
}

/** PowerTrain Mix 추이 — 100% 스택 영역 차트 (월별 ICE/HV/PHEV/EV/FCV 비중)
 *  'Other'(원본 PowerTrain 분류 불가) 행은 비중 계산에서 제외한다.
 */
const PT_VISIBLE: PowerTrain[] = PT_ORDER.filter((p) => p !== 'Other') as PowerTrain[];
const YM_START = 202101; // 2020년은 PowerTrain 분류 노이즈 많아 제외 — 2021년부터 표시
const PP_SUFFIX = '_pp'; // 행에 싣는 전년 동월 대비 %p 키 꼬리

export default function PowertrainMix({ groupPtMonth }: Props) {
  const h = useChartHeight(200, 260, 320);
  const data = useMemo(() => {
    // ym → pt → sales (Other 제외, 2021년부터)
    const byYm = new Map<number, Map<string, number>>();
    for (const r of groupPtMonth) {
      if (r.powertrain === 'Other') continue;
      if (r.year_month < YM_START) continue;
      if (!byYm.has(r.year_month)) byYm.set(r.year_month, new Map());
      const inner = byYm.get(r.year_month)!;
      inner.set(r.powertrain, (inner.get(r.powertrain) ?? 0) + r.sales);
    }

    const sorted = [...byYm.entries()].sort((a, b) => a[0] - b[0]);
    const shareByYm = new Map<number, Record<string, number>>();
    for (const [ym, ptMap] of sorted) {
      const total = [...ptMap.values()].reduce((a, b) => a + b, 0);
      const shares: Record<string, number> = {};
      for (const pt of PT_VISIBLE)
        shares[pt] = total > 0 ? ((ptMap.get(pt) ?? 0) / total) * 100 : 0;
      shareByYm.set(ym, shares);
    }
    // 툴팁: 전년 동월 비중과의 차이(%p) 를 `${pt}${PP_SUFFIX}` 로 싣는다(2021년은 전년이 없어 생략)
    return sorted.map(([ym]) => {
      const shares = shareByYm.get(ym)!;
      const prev = shareByYm.get(prevYearYm(ym));
      const row: Record<string, number | string | null> = { ym, label: ymLabel(ym) };
      for (const pt of PT_VISIBLE) {
        row[pt] = shares[pt];
        row[pt + PP_SUFFIX] = shareDiffPp(shares[pt], prev?.[pt]);
      }
      return row;
    });
  }, [groupPtMonth]);

  return (
    <div>
      <div className="text-[11px] text-muted-foreground mb-2">
        PowerTrain이 &lsquo;Other&rsquo;(분류 불가)인 판매량은 비중 계산에서 제외됨
      </div>
      <ResponsiveContainer width="100%" height={h}>
        <AreaChart
          data={data}
          margin={{ top: 10, right: 20, bottom: 10, left: 10 }}
          stackOffset="expand"
        >
          <CartesianGrid
            strokeDasharray="3 3"
            className="stroke-border"
            strokeOpacity={GRID_STROKE_OPACITY}
          />
          <XAxis dataKey="label" className="text-sm" tick={{ fontSize: 14 }} interval={5} />
          <YAxis tickFormatter={(v) => `${(v * 100).toFixed(0)}%`} className="text-sm" width={50} />
          <Tooltip
            formatter={(v, name, item) => {
              const row = item?.payload as Record<string, number | null> | undefined;
              const pp = row?.[String(item?.dataKey) + PP_SUFFIX];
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
          />
          {PT_VISIBLE.map((pt) => (
            <Area
              key={pt}
              type="monotone"
              dataKey={pt}
              stackId="1"
              stroke={PT_COLORS[pt]}
              fill={PT_COLORS[pt]}
              fillOpacity={0.85}
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
