'use client';

import { useMemo } from 'react';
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
import { fmtChange, arrowColor } from '@/lib/format';
import { withYoy } from '@/components/charts/YoyTail';
import { unitsYoy } from '@/lib/yoy';
import type { OemSalesGroupMonth } from '@/lib/types';
import { currentYear } from '@/lib/currentYear';
import {
  DATA_LABEL_STYLE,
  GRID_STROKE_OPACITY,
} from '@/components/oem-companies/common/chartStyle';
import {
  buildRanking,
  fmtFull,
  fmtUnits,
  findLatestYm,
  shortenOemName,
  sumByGroup,
  OEM_COLORS,
} from './helpers';

interface Props {
  groupMonth: OemSalesGroupMonth[];
  /** 툴팁 값 이름 — 중국 탭은 '생산량'·'수출량' */
  metricLabel?: string;
  /** 표 머리 — 중국 탭은 '모회사'·'브랜드' */
  entityLabel?: string;
  /** YTD 연도 — 기본 currentYear(). 적재가 화면보다 늦는 중국 탭은 데이터 앵커 연도를 넘긴다 */
  year?: number;
}

const TOP_N = 30;

/** 진행 연도(currentYear()) YTD TOP30 — 가로 막대 + 우측 표 */
export default function Top30YtdChart({
  groupMonth,
  metricLabel = '판매량',
  entityLabel = 'OEM',
  year,
}: Props) {
  const { rows, latestMonth, curYr, prevYr } = useMemo(() => {
    const curYr = year ?? currentYear();
    const prevYr = curYr - 1;
    const latestYm = findLatestYm(groupMonth, curYr);
    if (!latestYm) return { rows: [], latestMonth: 0, curYr, prevYr };
    const month = latestYm % 100;
    const cur = sumByGroup(groupMonth, curYr * 100 + 1, latestYm);
    const prev = sumByGroup(groupMonth, prevYr * 100 + 1, prevYr * 100 + month);
    return { rows: buildRanking(cur, prev, TOP_N), latestMonth: month, curYr, prevYr };
  }, [groupMonth, year]);

  if (!rows.length) {
    return <div className="text-sm text-muted-foreground">{curYr}년 데이터 없음</div>;
  }

  const chartData = rows.map((r, i) => ({
    name: shortenOemName(r.oem_group),
    sales: r.sales,
    rank: r.rank,
    // 툴팁 YoY — 전년 같은 달까지(sales_prev)와 비교. 표의 r.yoy 와 달리 전년 10대 미만은 생략
    yoy: unitsYoy(r.sales, r.sales_prev),
    color: OEM_COLORS[i % OEM_COLORS.length],
  }));

  return (
    <div className="grid grid-cols-1 xl:grid-cols-[1fr_500px] gap-4">
      <div>
        <div className="text-sm text-muted-foreground mb-2">
          {curYr}년 1월~{latestMonth}월 누적, 전년 동기({prevYr}.01~{latestMonth}) 대비 YoY
        </div>
        <ResponsiveContainer width="100%" height={Math.max(600, TOP_N * 22)}>
          <BarChart data={chartData} layout="vertical" margin={{ left: 60, right: 40 }}>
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
              width={180}
              tick={{ fontSize: 14 }}
              interval={0}
            />
            <Tooltip
              formatter={(v, _name, item) => [
                withYoy(
                  fmtFull(Number(v)) + ' 대',
                  (item?.payload as { yoy?: number | null } | undefined)?.yoy
                ),
                metricLabel,
              ]}
              cursor={{ fill: 'var(--muted)' }}
              contentStyle={TOOLTIP_CONTENT_STYLE}
            />
            <Bar dataKey="sales" radius={[0, 4, 4, 0]}>
              {chartData.map((entry) => (
                <Cell key={entry.name} fill={entry.color} />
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

      <div className="overflow-auto max-h-[400px] xl:max-h-[700px]">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-card">
            <tr className="border-b border-border">
              <th className="text-left p-2 w-10">#</th>
              <th className="text-left p-2">{entityLabel}</th>
              <th className="text-right p-2 w-24">YTD</th>
              <th className="text-right p-2 w-20">YoY</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.oem_group} className="border-b border-border/50 hover:bg-muted/40">
                <td className="p-2 text-muted-foreground tabular-nums">{r.rank}</td>
                <td className="p-2 truncate max-w-[200px]" title={r.oem_group}>
                  {shortenOemName(r.oem_group)}
                </td>
                <td className="p-2 text-right tabular-nums">{fmtUnits(r.sales)}</td>
                <td className={`p-2 text-right tabular-nums ${arrowColor(r.yoy)}`}>
                  {r.yoy != null ? fmtChange(r.yoy) : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
