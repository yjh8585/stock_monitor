'use client';

import { useMemo, useState } from 'react';
import { useChartHeight } from '@/lib/useChartHeight';
import {
  Bar,
  BarChart,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TOOLTIP_CONTENT_STYLE } from '@/components/charts/chartTheme';
import type { OemSalesGroupPtMonth, PowerTrain } from '@/lib/types';
import { DATA_LABEL_STYLE } from '@/components/oem-companies/common/chartStyle';
import { targetYear } from '@/lib/oem/aggregate';
import { withYoy } from '@/components/charts/YoyTail';
import { unitsYoy } from '@/lib/yoy';
import { fmtFull, fmtUnits, shortenOemName, OEM_COLORS, PT_COLORS, PT_ORDER } from './helpers';

interface Props {
  groupPtMonth: OemSalesGroupPtMonth[];
}

const TABS: PowerTrain[] = ['EV', 'PHEV', 'HV', 'ICE'];
const TOP_N = 10;

/** PowerTrain별 OEM TOP10 — 탭 전환 + 가로 막대 · 직전 완결 연도(targetYear()) 기준 */
export default function PowertrainTopOems({ groupPtMonth }: Props) {
  const [active, setActive] = useState<PowerTrain>('EV');
  const h = useChartHeight(240, 320, 400);

  const { data, total } = useMemo(() => {
    const tgt = targetYear();
    const yearStart = tgt * 100 + 1;
    const yearEnd = tgt * 100 + 12;
    const sumByGroup = new Map<string, number>();
    // 툴팁 YoY 용 전년(완결 연도) 합계 — 두 해 모두 12월까지 찬 해라 연 합계끼리 비교한다
    const prevByGroup = new Map<string, number>();
    let allSum = 0;
    for (const r of groupPtMonth) {
      if (r.powertrain !== active) continue;
      if (r.year_month >= yearStart - 100 && r.year_month <= yearEnd - 100) {
        prevByGroup.set(r.oem_group, (prevByGroup.get(r.oem_group) ?? 0) + r.sales);
      }
      if (r.year_month < yearStart || r.year_month > yearEnd) continue;
      sumByGroup.set(r.oem_group, (sumByGroup.get(r.oem_group) ?? 0) + r.sales);
      allSum += r.sales;
    }
    const rows = [...sumByGroup.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, TOP_N)
      .map(([rawName, sales], i) => ({
        name: shortenOemName(rawName),
        sales,
        yoy: unitsYoy(sales, prevByGroup.get(rawName)),
        color: OEM_COLORS[i % OEM_COLORS.length],
      }));
    return { data: rows, total: allSum };
  }, [groupPtMonth, active]);

  return (
    <div>
      <div role="tablist" aria-label="PowerTrain 선택" className="flex gap-1 mb-3">
        {TABS.map((pt) => (
          <button
            key={pt}
            role="tab"
            type="button"
            aria-selected={active === pt}
            onClick={() => setActive(pt)}
            className={`px-3 py-1 text-sm rounded-md border transition-colors ${
              active === pt
                ? 'border-foreground bg-foreground text-background'
                : 'border-border text-muted-foreground hover:bg-muted'
            }`}
            style={
              active === pt ? undefined : { borderLeftWidth: 3, borderLeftColor: PT_COLORS[pt] }
            }
          >
            {pt}
          </button>
        ))}
        {PT_ORDER.filter((p) => !TABS.includes(p as PowerTrain)).map((pt) => (
          <button
            key={pt}
            role="tab"
            type="button"
            aria-selected={active === pt}
            onClick={() => setActive(pt as PowerTrain)}
            className={`px-3 py-1 text-sm rounded-md border transition-colors ${
              active === pt
                ? 'border-foreground bg-foreground text-background'
                : 'border-border text-muted-foreground hover:bg-muted'
            }`}
          >
            {pt}
          </button>
        ))}
      </div>

      {data.length === 0 ? (
        <div className="text-sm text-muted-foreground py-12 text-center">{active} 데이터 없음</div>
      ) : (
        <ResponsiveContainer width="100%" height={h}>
          <BarChart data={data} layout="vertical" margin={{ left: 60, right: 40 }}>
            <XAxis type="number" tickFormatter={(v) => fmtUnits(v)} className="text-sm" />
            <YAxis
              type="category"
              dataKey="name"
              width={180}
              tick={{ fontSize: 14 }}
              interval={0}
            />
            <Tooltip
              formatter={(v, _name, item) => {
                const n = Number(v);
                const pct = total > 0 ? ((n / total) * 100).toFixed(1) : '0.0';
                const yoy = (item?.payload as { yoy?: number | null } | undefined)?.yoy;
                return [withYoy(`${fmtFull(n)} 대 (${pct}%)`, yoy), '판매량'];
              }}
              cursor={{ fill: 'var(--muted)' }}
              contentStyle={TOOLTIP_CONTENT_STYLE}
            />
            <Bar dataKey="sales" radius={[0, 4, 4, 0]}>
              {data.map((d) => (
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
      )}
    </div>
  );
}
