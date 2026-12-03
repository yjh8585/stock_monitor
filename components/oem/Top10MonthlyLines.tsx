'use client';

import { useMemo, useState } from 'react';
import { useChartHeight } from '@/lib/useChartHeight';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TOOLTIP_CONTENT_STYLE } from '@/components/charts/chartTheme';
import type { OemSalesGroupMonth } from '@/lib/types';
import { GRID_STROKE_OPACITY } from '@/components/oem-companies/common/chartStyle';
import ClickableLegend from '@/components/charts/ClickableLegend';
import { withYoy } from '@/components/charts/YoyTail';
import { prevYearYm, unitsYoy } from '@/lib/yoy';
import { fmtFull, fmtUnits, shortenOemName, sumByGroup, ymLabel, OEM_COLORS } from './helpers';

interface Props {
  groupMonth: OemSalesGroupMonth[];
}

const TOP_N = 10;
const YOY_SUFFIX = '_yoy'; // 행에 싣는 전년 동월 대비 키 꼬리

/** TOP10 OEM 월별 판매량 멀티라인 차트 (X=YYYY.MM)
 *  - 범례 차트 위, 판매량 큰 순(왼쪽부터)
 *  - 범례 클릭 시 라인 hide 토글
 */
export default function Top10MonthlyLines({ groupMonth }: Props) {
  const { chartData, oems } = useMemo(() => {
    const cur = sumByGroup(groupMonth, 202501, 202512);
    const top10 = [...cur.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, TOP_N)
      .map(([g]) => g);
    const top10Set = new Set(top10);

    const labelMap = new Map(top10.map((g) => [g, shortenOemName(g)]));
    const labels = top10.map((g) => labelMap.get(g)!);
    const byYm = new Map<number, Record<string, number | string | null>>();
    for (const r of groupMonth) {
      if (!top10Set.has(r.oem_group)) continue;
      const lbl = labelMap.get(r.oem_group)!;
      if (!byYm.has(r.year_month)) {
        byYm.set(r.year_month, { ym: r.year_month, label: ymLabel(r.year_month) });
      }
      byYm.get(r.year_month)![lbl] = r.sales;
    }
    // 툴팁 YoY(전년 동월) — 0 채우기 전에 잰다(없는 달을 0대로 보고 ▼100% 를 만들지 않게)
    for (const [ym, row] of byYm) {
      const prev = byYm.get(prevYearYm(ym));
      for (const g of labels) {
        row[g + YOY_SUFFIX] = unitsYoy(
          row[g] as number | undefined,
          prev?.[g] as number | undefined
        );
      }
    }
    const data = [...byYm.values()].sort((a, b) => Number(a.ym) - Number(b.ym));
    for (const row of data) {
      for (const g of labels) {
        if (row[g] == null) row[g] = 0;
      }
    }
    return { chartData: data, oems: labels };
  }, [groupMonth]);

  const h = useChartHeight(260, 360, 440);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const toggleHidden = (key: string) => {
    setHidden((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  return (
    <div>
      <div className="text-sm text-muted-foreground mb-2">
        2025년 TOP10 기준 · 범례 클릭으로 항목 제외 가능
      </div>
      <ResponsiveContainer width="100%" height={h}>
        <LineChart data={chartData} margin={{ top: 10, right: 20, bottom: 10, left: 10 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            className="stroke-border"
            strokeOpacity={GRID_STROKE_OPACITY}
          />
          <XAxis dataKey="label" className="text-sm" tick={{ fontSize: 14 }} interval={5} />
          <YAxis tickFormatter={(v) => fmtUnits(v)} className="text-sm" width={60} />
          <Tooltip
            formatter={(v, name, item) => {
              const row = item?.payload as Record<string, number | null> | undefined;
              const yoy = row?.[String(item?.dataKey) + YOY_SUFFIX];
              return [withYoy(fmtFull(Number(v)) + ' 대', yoy), String(name)];
            }}
            itemSorter={(item) => -(item.value as number)}
            contentStyle={TOOLTIP_CONTENT_STYLE}
          />
          <Legend
            verticalAlign="top"
            align="center"
            wrapperStyle={{ paddingBottom: 8 }}
            content={() => <ClickableLegend items={oems} hidden={hidden} onToggle={toggleHidden} />}
          />
          {oems.map((g, i) => (
            <Line
              key={g}
              type="monotone"
              dataKey={g}
              stroke={OEM_COLORS[i % OEM_COLORS.length]}
              strokeWidth={1.5}
              dot={false}
              hide={hidden.has(g)}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
