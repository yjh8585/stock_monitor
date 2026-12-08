'use client';

/**
 * 원/달러 기관별 연간 전망 카드 — 환율 페이지 USD/KRW 차트 옆.
 * 외곽은 SeriesChart 와 같은 카드 클래스 · 선택·요약 규칙은 lib/fx-forecast/select.ts
 */
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/tabs';
import {
  STALE_MONTHS,
  cardState,
  formatNumber,
  formatRange,
  isStale,
  latestPerBroker,
  summarize,
} from '@/lib/fx-forecast/select';
import type { FxForecastRow } from '@/lib/fx-forecast/types';

interface Props {
  rows: FxForecastRow[];
  /** 서울 기준 올해(서버가 currentYear() 로 넘긴다) */
  current: number;
  /** 서울 기준 오늘 YYYY-MM-DD(서버가 todaySeoul() 로 넘긴다) */
  today: string;
}

function YearTable({ rows, year, today }: { rows: FxForecastRow[]; year: number; today: string }) {
  const lines = latestPerBroker(rows, year);
  const s = summarize(lines, today);
  const hasQuarterly = lines.some((r) => r.rangeKind === 'quarterly');
  return (
    <div className="flex flex-col gap-2">
      <table className="w-full text-sm tabular-nums">
        <thead>
          <tr className="text-muted-foreground border-b border-border">
            <th className="text-left font-normal py-1">기관</th>
            <th className="text-right font-normal py-1">연평균</th>
            <th className="text-right font-normal py-1">범위</th>
            <th className="text-right font-normal py-1">발표일</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((r) => (
            <tr
              key={r.researchId}
              className={`border-b border-border/50 ${isStale(r, today) ? 'text-muted-foreground opacity-60' : ''}`}
            >
              <td className="py-1 pr-2">
                {r.pdfUrl ? (
                  <a
                    href={r.pdfUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    title={r.reportTitle}
                    className="hover:underline"
                  >
                    {r.broker}
                  </a>
                ) : (
                  <span title={r.reportTitle}>{r.broker}</span>
                )}
              </td>
              <td className="py-1 text-right font-medium">{formatNumber(r.annualAvg)}</td>
              <td className="py-1 text-right">{formatRange(r)}</td>
              <td className="py-1 text-right text-muted-foreground">{r.publishedAt.slice(5)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="text-sm">
        중앙값 <span className="font-semibold tabular-nums">{formatNumber(s.median)}</span>
        {' · '}최저~최고{' '}
        <span className="font-semibold tabular-nums">
          {formatNumber(s.low)}~{formatNumber(s.high)}
        </span>
        <span className="text-muted-foreground">
          {' '}
          ({STALE_MONTHS}개월 이내 {s.used}곳
          {s.withAvg < s.used ? ` · 중앙값은 연평균 있는 ${s.withAvg}곳 기준` : ''}
          {s.stale > 0 ? ` · 흐린 ${s.stale}곳 제외` : ''})
        </span>
      </div>
      {hasQuarterly && (
        <div className="text-xs text-muted-foreground">
          * 연간 범위 미제시 — 분기 평균 전망의 최저~최고
        </div>
      )}
    </div>
  );
}

export default function FxForecastCard({ rows, current, today }: Props) {
  const { years, defaultYear, empty } = cardState(rows, current);
  return (
    <div className="flex flex-col gap-2 rounded-xl bg-card p-3 ring-1 ring-foreground/10">
      <div className="flex items-start justify-between gap-2">
        <div className="text-base font-medium">원/달러 전망 (기관별)</div>
        <div className="text-xs text-muted-foreground">단위 KRW</div>
      </div>
      {empty || defaultYear === null ? (
        <div className="py-12 text-center text-base text-muted-foreground">수집된 전망 없음</div>
      ) : (
        <Tabs defaultValue={String(defaultYear)}>
          {years.length > 1 && (
            <TabsList>
              {years.map((y) => (
                <TabsTrigger key={y} value={String(y)}>
                  {y}년
                </TabsTrigger>
              ))}
            </TabsList>
          )}
          {years.map((y) => (
            <TabsContent key={y} value={String(y)}>
              {years.length === 1 && (
                <div className="text-sm text-muted-foreground mb-1">{y}년</div>
              )}
              <YearTable rows={rows} year={y} today={today} />
            </TabsContent>
          ))}
        </Tabs>
      )}
      <div className="text-xs text-muted-foreground">
        출처: 네이버 증권 리서치(경제분석) · 하이쿠 추출 · 기관명을 누르면 원문 PDF
      </div>
    </div>
  );
}
