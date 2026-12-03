'use client';

import { useMemo, useState } from 'react';
import { useChartHeight } from '@/lib/useChartHeight';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TOOLTIP_CONTENT_STYLE } from '@/components/charts/chartTheme';
import type { OemSalesGroupMonth } from '@/lib/types';
import { GRID_STROKE_OPACITY } from '@/components/oem-companies/common/chartStyle';
import ClickableLegend from '@/components/charts/ClickableLegend';
import { currentYear } from '@/lib/currentYear';
import { targetYear } from '@/lib/oem/aggregate';
import { withYoy } from '@/components/charts/YoyTail';
import { prevYearComparables, unitsYoy } from '@/lib/yoy';
import {
  annualByGroup,
  findLatestYm,
  fmtFull,
  fmtUnits,
  shortenOemName,
  sumByGroup,
  OEM_COLORS,
} from './helpers';
import { annualBarYears } from './yearRange';

interface Props {
  groupMonth: OemSalesGroupMonth[];
}

const TOP_N = 10;
const YOY_SUFFIX = '_yoy'; // 행에 싣는 전년 대비 키 꼬리

/**
 * 연도('YYYY') → 전년의 「같은 달」 OEM별 합계 — 툴팁 YoY 의 비교 기준(`groups` 만).
 * 12월까지 찬 해는 전년 연간, 진행 연도(1~N월)는 전년 1~N월만 합한다
 * (「올해 1~10월 vs 전년 1~12월」 비교 금지 — 2026-12-03 확정 결정). 전년에 그 달이 하나라도
 * 없으면(데이터 첫해가 중간 달부터 등) null — 공용 `prevYearComparables`.
 */
function prevSameSpanByYear(
  groupMonth: OemSalesGroupMonth[],
  groups: string[]
): Map<string, Record<string, number> | null> {
  const wanted = new Set(groups);
  const byYm = new Map<number, Record<string, number>>();
  for (const r of groupMonth) {
    const rec = byYm.get(r.year_month) ?? {};
    if (wanted.has(r.oem_group)) rec[r.oem_group] = (rec[r.oem_group] ?? 0) + r.sales;
    byYm.set(r.year_month, rec); // 그룹 밖 행만 있는 달도 「그 달이 있다」로 남긴다
  }
  const points = [...byYm.entries()].map(([ym, values]) => ({ period: String(ym), values }));
  return prevYearComparables(points).byYear;
}

/** TOP10 OEM 연간 판매량 그룹 막대 차트 (X=연도, Series=OEM)
 *  - 범례: 판매량 큰 순 왼쪽부터 (Recharts 기본 자동 정렬 무시 위해 명시적 payload 사용)
 *  - 범례 클릭 시 해당 막대 hide 토글
 *  - 툴팁: 전년 대비 YoY — 진행 연도는 전년 같은 달까지 잘라 비교
 */
export default function Top10AnnualBars({ groupMonth }: Props) {
  const { chartData, oems, latestMonthCur, tgtYr, curYr } = useMemo(() => {
    const tgt = targetYear();
    const cur = sumByGroup(groupMonth, tgt * 100 + 1, tgt * 100 + 12);
    const top10 = [...cur.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, TOP_N)
      .map(([g]) => g);

    const annual = annualByGroup(groupMonth);
    const labels = top10.map((g) => shortenOemName(g));
    const prevByYear = prevSameSpanByYear(groupMonth, top10);
    const data = annualBarYears().map((yr) => {
      const row: Record<string, number | string | null> = { year: String(yr) };
      const prev = prevByYear.get(String(yr));
      top10.forEach((g, i) => {
        const sales = annual.get(g)?.get(yr) ?? 0;
        row[labels[i]] = sales;
        row[labels[i] + YOY_SUFFIX] = prev ? unitsYoy(sales, prev[g]) : null;
      });
      return row;
    });
    const now = currentYear();
    const latestCur = findLatestYm(groupMonth, now);
    return {
      chartData: data,
      oems: labels,
      latestMonthCur: latestCur ? latestCur % 100 : null,
      tgtYr: tgt,
      curYr: now,
    };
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
        {tgtYr}년 TOP10 기준 ·{' '}
        {latestMonthCur
          ? `${curYr}년은 1~${latestMonthCur}월 누적 (연간 환산 아님)`
          : `${curYr}년 데이터 없음`}{' '}
        · 범례 클릭으로 항목 제외 가능
      </div>
      <ResponsiveContainer width="100%" height={h}>
        <BarChart data={chartData} margin={{ top: 10, right: 20, bottom: 10, left: 10 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            className="stroke-border"
            strokeOpacity={GRID_STROKE_OPACITY}
            vertical={false}
          />
          <XAxis dataKey="year" className="text-sm" />
          <YAxis tickFormatter={(v) => fmtUnits(v)} className="text-sm" width={60} />
          <Tooltip
            formatter={(v, name, item) => {
              const row = item?.payload as Record<string, number | null> | undefined;
              const yoy = row?.[String(item?.dataKey) + YOY_SUFFIX];
              return [withYoy(fmtFull(Number(v)) + ' 대', yoy), String(name)];
            }}
            itemSorter={(item) => -(item.value as number)}
            cursor={{ fill: 'var(--muted)' }}
            contentStyle={TOOLTIP_CONTENT_STYLE}
          />
          <Legend
            verticalAlign="top"
            align="center"
            wrapperStyle={{ paddingBottom: 8 }}
            content={() => <ClickableLegend items={oems} hidden={hidden} onToggle={toggleHidden} />}
          />
          {oems.map((g, i) => (
            <Bar
              key={g}
              dataKey={g}
              fill={OEM_COLORS[i % OEM_COLORS.length]}
              radius={[2, 2, 0, 0]}
              hide={hidden.has(g)}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
