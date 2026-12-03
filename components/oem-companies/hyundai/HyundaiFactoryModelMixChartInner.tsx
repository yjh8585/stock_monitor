'use client';

import { useMemo, useState } from 'react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  LabelList,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TOOLTIP_CONTENT_STYLE_SM } from '@/components/charts/chartTheme';
import { withYoy } from '@/components/charts/YoyTail';
import { OEM_COLORS } from '@/components/oem/helpers';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { useChartHeight } from '@/lib/useChartHeight';
import type { FactoryModelMixPoint } from '@/lib/types';
import { unitsYoy } from '@/lib/yoy';
import { DATA_LABEL_STYLE, GRID_STROKE_OPACITY, Y_AXIS_PADDED_DOMAIN } from '../common/chartStyle';

/** recharts XAxis tick props (정확한 시그니처) */
interface XAxisTickInput {
  x?: number | string;
  y?: number | string;
  payload?: { value?: unknown };
}

function FactoryTick(props: unknown) {
  const p = (props ?? {}) as XAxisTickInput;
  const x = typeof p.x === 'number' ? p.x : Number(p.x ?? 0);
  const y = typeof p.y === 'number' ? p.y : Number(p.y ?? 0);
  const text = String(p.payload?.value ?? '');
  const [code, location] = text.split('\n');
  return (
    <g transform={`translate(${x},${y})`}>
      <text textAnchor="middle" dy={14} fontSize={13} fontWeight={600} fill="currentColor">
        {code}
      </text>
      <text textAnchor="middle" dy={32} fontSize={11} fill="var(--muted-foreground)">
        {location}
      </text>
    </g>
  );
}

interface Props {
  dataByYear: Record<string, FactoryModelMixPoint[]>;
  availableYears: string[];
  /** 1~12월이 다 있는 완결 연도 — 툴팁 YoY 는 올해·전년이 둘 다 여기 있을 때만. */
  completeYears: string[];
}

const OTHERS_KEY = 'Others';
const OTHERS_COLOR = '#cbd5e1';

function fmtUnitsTick(n: number): string {
  if (n >= 10_000_000) return `${(n / 10_000_000).toFixed(2)}M`;
  if (n >= 10_000) return `${(n / 10_000).toFixed(1)}만`;
  return n.toLocaleString('ko-KR');
}

/** 막대 위 합계 라벨 — 큰 수는 만/M (#6 13px bold). */
function fmtTotalLabel(value: unknown): string {
  if (value == null) return '';
  const n = Number(value);
  if (!Number.isFinite(n) || n === 0) return '';
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 10_000) return `${(n / 10_000).toFixed(1)}만`;
  return n.toLocaleString('ko-KR');
}

/** 모든 공장에서 등장하는 모델 합계 desc로 정렬해 stack 키 결정. Others는 항상 마지막. */
function buildModelKeys(data: FactoryModelMixPoint[]): string[] {
  const totals = new Map<string, number>();
  for (const p of data) {
    for (const [m, v] of Object.entries(p.models)) {
      if (m === OTHERS_KEY) continue;
      totals.set(m, (totals.get(m) ?? 0) + v);
    }
  }
  const sortedModels = [...totals.entries()].sort((a, b) => b[1] - a[1]).map(([m]) => m);
  const hasOthers = data.some((p) => (p.models[OTHERS_KEY] ?? 0) > 0);
  return hasOthers ? [...sortedModels, OTHERS_KEY] : sortedModels;
}

/**
 * 툴팁 YoY — 공장 코드 → {합계(total)·차종별 YoY %}. `dataByYear[전년]` 과 비교한다.
 * - 올해·전년이 둘 다 완결 연도(1~12월 다 있음, `completeYears`)일 때만: 이 차트엔 월 정보가 없어
 *   진행 연도를 전년 같은 달까지 자를 수 없고(확정 결정 2), 전년이 데이터 첫해(중간 달 시작)면
 *   전년 값이 작게 잡혀 YoY 가 부풀기 때문이다.
 * - 차종 TOP6 가 해마다 달라 전년에 없는 차종(전년엔 Others 에 묻힌 것)과 Others 자체는 생략한다.
 */
function buildYoyByFactory(
  dataByYear: Record<string, FactoryModelMixPoint[]>,
  completeYears: string[],
  year: string
): Map<string, Record<string, number | null>> {
  const out = new Map<string, Record<string, number | null>>();
  const prevYear = String(parseInt(year, 10) - 1);
  if (!completeYears.includes(year) || !completeYears.includes(prevYear)) return out;
  const prevByFactory = new Map((dataByYear[prevYear] ?? []).map((p) => [p.factory, p]));
  for (const d of dataByYear[year] ?? []) {
    const prev = prevByFactory.get(d.factory);
    const rec: Record<string, number | null> = { total: unitsYoy(d.total, prev?.total) };
    for (const [m, v] of Object.entries(d.models)) {
      if (m !== OTHERS_KEY) rec[m] = unitsYoy(v, prev?.models[m]);
    }
    out.set(d.factory, rec);
  }
  return out;
}

/** 모든 해외 공장 × 차종 stacked bar — 공장 코드 + 위치 X축 라벨, 합계 라벨, 연도 드롭다운. */
export default function HyundaiFactoryModelMixChartInner({
  dataByYear,
  availableYears,
  completeYears,
}: Props) {
  const height = useChartHeight(280, 320, 360);

  // 기본 선택: 가장 최근 완료 연도(현재 연도 아닌 마지막). availableYears 마지막값 사용.
  const defaultYear = availableYears[availableYears.length - 1] ?? '';
  const [selectedYear, setSelectedYear] = useState<string>(defaultYear);

  const { modelKeys, chartData } = useMemo(() => {
    const dataAll = dataByYear[selectedYear] ?? [];
    // 1만대 미만 공장 제외 (사용자 요청).
    const data = dataAll.filter((d) => d.total >= 10_000);
    const keys = buildModelKeys(data);
    const rows = data.map((d) => {
      const row: Record<string, string | number> = {
        factory_label: `${d.factory}\n(${d.factoryLocation || '—'})`,
        factory: d.factory,
        factoryLocation: d.factoryLocation,
        total: d.total,
        _marker: 1,
      };
      for (const m of keys) {
        row[m] = d.models[m] ?? 0;
      }
      return row;
    });
    return { modelKeys: keys, chartData: rows };
  }, [dataByYear, selectedYear]);

  const yoyByFactory = useMemo(
    () => buildYoyByFactory(dataByYear, completeYears, selectedYear),
    [dataByYear, completeYears, selectedYear]
  );

  // availableYears 내림차순으로 드롭다운 표시 (최신이 위)
  const yearOptions = [...availableYears].reverse();

  return (
    <div>
      <div className="mb-3 flex items-center gap-2 text-sm">
        <span className="text-xs text-muted-foreground">연도</span>
        <Select value={selectedYear} onValueChange={(v) => v != null && setSelectedYear(v)}>
          <SelectTrigger className="h-8 w-[120px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {yearOptions.map((y) => (
              <SelectItem key={y} value={y}>
                {y}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <ResponsiveContainer width="100%" height={height}>
        <ComposedChart data={chartData} margin={{ top: 32, right: 20, bottom: 30, left: 10 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            className="stroke-border"
            strokeOpacity={GRID_STROKE_OPACITY}
            vertical={false}
          />
          <XAxis
            dataKey="factory_label"
            className="text-sm"
            tick={FactoryTick}
            interval={0}
            height={50}
          />
          <YAxis
            tickFormatter={fmtUnitsTick}
            className="text-sm"
            width={60}
            domain={Y_AXIS_PADDED_DOMAIN}
          />
          <Tooltip
            cursor={{ fill: 'var(--muted)' }}
            contentStyle={TOOLTIP_CONTENT_STYLE_SM}
            labelFormatter={(label, payload) => {
              const item = payload?.[0]?.payload as
                | { factory?: string; factoryLocation?: string }
                | undefined;
              if (item?.factory && item.factoryLocation) {
                return `${item.factory} (${item.factoryLocation})`;
              }
              return String(label);
            }}
            formatter={(value, name, item) => {
              const v = Number(value ?? 0);
              const p = item?.payload as { total?: number; factory?: string } | undefined;
              const total = Number(p?.total ?? 0);
              const pct = total > 0 ? (v / total) * 100 : 0;
              const yoy = yoyByFactory.get(p?.factory ?? '')?.[String(item?.dataKey)];
              return [
                withYoy(`${v.toLocaleString('ko-KR')}대 (${pct.toFixed(1)}%)`, yoy),
                String(name),
              ];
            }}
            itemSorter={(item) => -(item.value as number)}
          />
          {modelKeys.map((m, i) => {
            const isOthers = m === OTHERS_KEY;
            const isLast = i === modelKeys.length - 1;
            return (
              <Bar
                key={m}
                dataKey={m}
                name={m}
                stackId="model"
                fill={isOthers ? OTHERS_COLOR : OEM_COLORS[i % OEM_COLORS.length]}
                isAnimationActive={false}
                radius={isLast ? [3, 3, 0, 0] : undefined}
              />
            );
          })}
          {/* invisible Line — dataKey=total로 stack 맨 위 좌표(x, total)에 점 → LabelList position=top이 정확히 stack 위. */}
          <Line
            dataKey="total"
            stroke="transparent"
            dot={false}
            activeDot={false}
            isAnimationActive={false}
            legendType="none"
          >
            <LabelList
              dataKey="total"
              position="top"
              formatter={fmtTotalLabel}
              style={DATA_LABEL_STYLE}
            />
          </Line>
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
