// 「부문·지역별 실적」 절 — 탭 2개(사업 부문 · 지역 · 값 없는 탭은 숨김). 서버 컴포넌트 — 탭 틀(components/ui/tabs)만 클라이언트.
// 계획 = docs/plans/2026-12-02-customers-segment-financials.md(결정 S1·S2·S9) · 짝짓기 표대로 「지역·차종·점유율」 절 부품을 그대로 쓴다:
// 매출 = HyundaiQuarterlyRegionsChart · 이익 = CustomerBreakdownTable(이익률·증감률 선택 칸) · 뜻 상자·출처 = TermsBox·SourceLink.
import HyundaiQuarterlyRegionsChart from '@/components/oem-companies/hyundai/HyundaiQuarterlyRegionsChart';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import type { SegmentTab } from '@/lib/customers/segments';
import { SourceLink, TermsBox } from './CustomerBreakdown';
import CustomerBreakdownTable from './CustomerBreakdownTable';

export default function CustomerSegments({
  tabs,
  anchoredDocIds,
}: {
  tabs: SegmentTab[];
  /** 상세의 「공식 문서 요약」에 카드가 올라온 문서 id — 출처를 그 카드로 잇는다. */
  anchoredDocIds: number[];
}) {
  if (tabs.length === 0) return null;
  const anchored = new Set(anchoredDocIds);
  return (
    <section className="space-y-3">
      <h2 className="text-base font-semibold">부문·지역별 실적</h2>
      <Tabs defaultValue={tabs[0].kind}>
        <TabsList>
          {tabs.map((t) => (
            <TabsTrigger key={t.kind} value={t.kind}>
              {t.title}
            </TabsTrigger>
          ))}
        </TabsList>
        {tabs.map((t) => (
          <TabsContent key={t.kind} value={t.kind} className="pt-3 space-y-4">
            {t.charts.map((c) => (
              <HyundaiQuarterlyRegionsChart
                key={c.key}
                data={c.views[0].data}
                views={c.views}
                title={c.title}
                unit={c.unit}
              />
            ))}
            {t.tables.map((tb) => (
              <CustomerBreakdownTable key={tb.key} table={tb} />
            ))}
            <TermsBox terms={t.terms} />
            {t.sources.length > 0 && (
              <div className="text-xs text-muted-foreground space-y-0.5">
                <p>
                  출처 — 회사 IR 문서(원문 글자와 대조해 맞은 값만 · 이익은 회사가 쓴 지표 그대로 ·
                  막대 합계 = 보이는 부문의 합):
                </p>
                <ul className="space-y-0.5">
                  {t.sources.map((s) => (
                    <li key={s.docId}>
                      <SourceLink s={s} anchored={anchored.has(s.docId)} />
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </TabsContent>
        ))}
      </Tabs>
    </section>
  );
}
