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
import { GRID_STROKE_OPACITY } from '@/components/oem-companies/common/chartStyle';
import ClickableLegend from '@/components/charts/ClickableLegend';
import { PpTail, YoyTail } from '@/components/charts/YoyTail';
import { prevYearYm, shareDiffPp, unitsYoy } from '@/lib/yoy';
import { fmtFull, fmtUnits, OEM_COLORS } from './helpers';

export interface UsaOemTimeSeriesData {
  brands: string[];
  data: Array<Record<string, number | string>>;
}

interface Props {
  series: UsaOemTimeSeriesData;
}

type Row = Record<string, number | string>;

/** 미국 점유율(%) — 그 달 USA 합계 대비. 합계가 없으면 null */
function usaShare(row: Row | undefined, brand: string): number | null {
  const total = Number(row?.usaTotal ?? 0);
  return total > 0 ? (Number(row?.[brand] ?? 0) / total) * 100 : null;
}

/**
 * 툴팁 꼬리: 대수는 전년 동월 대비 YoY %, 미국 점유율은 전년 동월 대비 %p.
 * series 는 서버가 준 props 라 행을 건드리지 않고 `ym → brand → {yoy, pp}` 를 따로 만든다.
 */
function buildYoyIndex(series: UsaOemTimeSeriesData) {
  const byYm = new Map(series.data.map((r) => [Number(r.ym), r]));
  const index = new Map<number, Record<string, { yoy: number | null; pp: number | null }>>();
  for (const [ym, row] of byYm) {
    const prev = byYm.get(prevYearYm(ym));
    const cell: Record<string, { yoy: number | null; pp: number | null }> = {};
    for (const b of series.brands) {
      cell[b] = {
        yoy: unitsYoy(Number(row[b] ?? 0), prev ? Number(prev[b] ?? 0) : null),
        pp: prev ? shareDiffPp(usaShare(row, b), usaShare(prev, b)) : null,
      };
    }
    index.set(ym, cell);
  }
  return index;
}

/** 미국 시장 TOP10 OEM 월별 판매 추이 — 범례 클릭으로 라인 ON/OFF */
export default function UsaOemTrendChart({ series }: Props) {
  const { brands, data } = series;
  const h = useChartHeight(260, 320, 380);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const yoyIndex = useMemo(() => buildYoyIndex(series), [series]);

  const toggleHidden = (key: string) => {
    setHidden((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  if (data.length === 0) {
    return (
      <div className="text-sm text-muted-foreground py-12 text-center">미국 시장 데이터 없음.</div>
    );
  }

  return (
    <div>
      <div className="text-sm text-muted-foreground mb-2">
        전체 기간 USA 판매 합계 기준 TOP10 · 범례 클릭으로 항목 제외 가능
      </div>
      <ResponsiveContainer width="100%" height={h}>
        <LineChart data={data} margin={{ top: 10, right: 20, bottom: 10, left: 10 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            className="stroke-border"
            strokeOpacity={GRID_STROKE_OPACITY}
          />
          <XAxis dataKey="ymLabel" className="text-sm" tick={{ fontSize: 14 }} interval={5} />
          <YAxis tickFormatter={(v) => fmtUnits(v)} className="text-sm" width={60} />
          <Tooltip
            formatter={(v, name, entry) => {
              const row = entry.payload as Record<string, number>;
              const total = row.usaTotal ?? 0;
              const share = total > 0 ? ((Number(v) / total) * 100).toFixed(1) : '—';
              const t = yoyIndex.get(Number(row.ym))?.[String(entry.dataKey)];
              return [
                <span key="v">
                  {fmtFull(Number(v))} 대 ({share}%
                  <PpTail pp={t?.pp} />)
                  <YoyTail pct={t?.yoy} />
                </span>,
                String(name),
              ];
            }}
            itemSorter={(item) => -(item.value as number)}
            contentStyle={TOOLTIP_CONTENT_STYLE}
          />
          <Legend
            verticalAlign="top"
            align="center"
            wrapperStyle={{ paddingBottom: 8 }}
            content={() => (
              <ClickableLegend items={brands} hidden={hidden} onToggle={toggleHidden} />
            )}
          />
          {brands.map((brand, i) => (
            <Line
              key={brand}
              type="monotone"
              dataKey={brand}
              stroke={OEM_COLORS[i % OEM_COLORS.length]}
              strokeWidth={1.5}
              dot={false}
              hide={hidden.has(brand)}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
