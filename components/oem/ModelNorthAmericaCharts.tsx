'use client';

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TOOLTIP_CONTENT_STYLE } from '@/components/charts/chartTheme';
import type { ModelMonthlySeries } from '@/lib/types';
import { useChartHeight } from '@/lib/useChartHeight';
import { GRID_STROKE_OPACITY } from '@/components/oem-companies/common/chartStyle';
import { withYoy } from '@/components/charts/YoyTail';
import { fmtFull, fmtUnits } from './helpers';

interface Props {
  series: ModelMonthlySeries[];
  /** 상단 대상 설명 문구. 미지정 시 북미 차종 기본 문구. */
  caption?: React.ReactNode;
}

const DEFAULT_CAPTION = (
  <>
    대상: 미국(USA) 시장 · Stellantis(Grand Cherokee·Pacifica·Ram P/U) / Rivian(R1T+R1S) /
    Volkswagen(Atlas)
  </>
);

/**
 * 핵심 차종 월별 판매량(막대) + YoY %(선) 콤보 차트 그리드.
 * 북미 핵심 차종·기타 핵심 차종 두 섹션이 동일 차트 유형을 공유한다 (caption만 다름).
 */
export default function ModelNorthAmericaCharts({ series, caption }: Props) {
  if (series.length === 0) {
    return (
      <div className="text-sm text-muted-foreground py-12 text-center">
        차종 데이터 없음. <code>oem_sales_model_country_month</code> 적재가 필요합니다.
      </div>
    );
  }

  return (
    <div>
      <div className="text-[11px] text-muted-foreground mb-3">{caption ?? DEFAULT_CAPTION}</div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {series.map((s) => (
          <ModelChart key={s.key} series={s} />
        ))}
      </div>
    </div>
  );
}

function ModelChart({ series }: { series: ModelMonthlySeries }) {
  const data = series.data;
  const h = useChartHeight(220, 280, 320);
  return (
    <div className="rounded-md border border-border bg-card p-3">
      <div className="text-sm font-medium mb-1">{series.label}</div>
      <div className="text-[10px] text-muted-foreground mb-2">{series.oemGroup}</div>
      <ResponsiveContainer width="100%" height={h}>
        <ComposedChart data={data} margin={{ top: 5, right: 10, bottom: 5, left: 5 }}>
          <CartesianGrid
            horizontal={false}
            strokeDasharray="3 3"
            className="stroke-border"
            strokeOpacity={GRID_STROKE_OPACITY}
          />
          <ReferenceLine
            yAxisId="right"
            y={0}
            stroke="currentColor"
            strokeDasharray="3 3"
            className="stroke-border"
          />
          <XAxis dataKey="ymLabel" tick={{ fontSize: 14 }} interval={11} />
          <YAxis
            yAxisId="left"
            tickFormatter={(v) => fmtUnits(v)}
            tick={{ fontSize: 14 }}
            width={45}
          />
          <YAxis
            yAxisId="right"
            orientation="right"
            tickFormatter={(v) => `${v.toFixed(0)}%`}
            tick={{ fontSize: 14 }}
            width={35}
          />
          <Tooltip
            // 전년 동월 YoY 는 판매량 줄 꼬리로 붙인다(공용 형식) — YoY 선은 툴팁에서 빼 중복을 없앤다
            formatter={(v, _name, item) => {
              const yoy = (item?.payload as { yoy?: number | null } | undefined)?.yoy;
              return [withYoy(`${fmtFull(Number(v))} 대`, yoy), '판매량'];
            }}
            contentStyle={TOOLTIP_CONTENT_STYLE}
          />
          <Bar
            yAxisId="left"
            dataKey="sales"
            name="판매량"
            fill="#2563eb"
            radius={[2, 2, 0, 0]}
            barSize={6}
          />
          <Line
            yAxisId="right"
            type="monotone"
            dataKey="yoy"
            name="YoY"
            tooltipType="none"
            stroke="#dc2626"
            strokeWidth={1.5}
            dot={false}
            connectNulls
          />
          <Legend verticalAlign="top" wrapperStyle={{ fontSize: '16px', paddingBottom: 4 }} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
