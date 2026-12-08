/**
 * 캐시 무효화 API — Python 데이터 수집 스크립트가 DB UPDATE 후 호출.
 *
 * 사용:
 *   POST /api/revalidate
 *   Headers: { "x-revalidate-secret": "<NEXT_REVALIDATE_SECRET>" }
 *   Body: { "tags": ["related_stocks_view", "exchange_rates_live"] }
 *
 * 또는 단순(비밀값은 여전히 헤더로):
 *   POST /api/revalidate?tag=related_stocks_view
 *
 * 🔴 비밀값은 헤더로만 받는다 — 주소(`?secret=`)에 실으면 접속 기록·프록시 로그에 평문으로 남는다
 * (2026-11-20 코드 리뷰 「낮음·참고」 · 호출부 3곳 모두 헤더라 2026-11-23 주소 방식을 뺐다).
 *
 * tag=all → 모든 페이지 캐시 무효화
 */
import { revalidateTag } from 'next/cache';
import { NextRequest, NextResponse } from 'next/server';

// 실제 사용 중인 cacheTag 전수 — git grep 'cacheTag('로 도출.
// 동적 태그(company:${id}, post:${id})는 특정 id 단위라 ALL에 포함하지 않음.
const ALL_TAGS = [
  'related_stocks_view',
  'domestic_stocks_view',
  'parts_top100_stocks_view',
  'humanoid_stocks_view',
  'motor_stocks_view',
  'research_reports',
  'exchange_rates_live',
  'exchange_rates',
  'fx_forecasts',
  'market_series_daily',
  'market_series_live',
  'market_series',
  'macro_outlook_notes',
  'oem_sales_group_month',
  'oem_sales_group_pt_month',
  'oem_sales_group_country_month',
  'oem_sales_type_seg_month',
  'oem_sales_model_country_month',
  'oem_production_model_country_month',
  'oem_china_production_month',
  'oem_china_segment_month',
  'oem_china_export_month',
  'oem_model_outlook',
  'oem_model_brand',
  // OEM 회사별 탭 (PR2~5)
  'oem-kg-mobility-sales',
  'oem-hyundai-sales',
  'oem-hyundai-export-regions',
  'oem-hyundai-quarterly',
  'oem-hyundai-retail',
  'oem-kia-sales',
  'oem-kia-export-regions',
  'oem-kia-retail',
  'oem-stellantis-na-sales',
  'stellantis-shipments',
  'uzbekistan-auto-stats',
  'vehicle-powertrain-map',
  'cox_brand_inventory',
  'org_charts',
  'pnl_entries',
  'customer_accounts',
  'customer_documents',
  'customer_guidance',
  'customer_volume_ir',
  'customer_reported_results',
  'customer_earnings_dates',
  'customer_collect_status',
  'customer_doc_summaries',
  'customer_news_weekly',
  'customer_breakdown_ir',
  'customer_segment_ir',
  'pnl_cost_structure',
  'pnl_fixed_variable',
  'pnl_plan',
  'inventory_entries',
  'personnel_entries',
  'finance_entries',
  'loan_entries',
  'longterm_revenue_plan',
  'posts',
  'companies',
  'financials',
  'stock_prices',
  'stock_quotes_5min',
];

export async function POST(req: NextRequest) {
  const secret = req.headers.get('x-revalidate-secret');
  const expected = process.env.NEXT_REVALIDATE_SECRET;
  if (!expected) {
    return NextResponse.json(
      { error: 'NEXT_REVALIDATE_SECRET 미설정 (.env.local 추가 필요)' },
      { status: 500 }
    );
  }
  if (secret !== expected) {
    return NextResponse.json({ error: 'invalid secret' }, { status: 401 });
  }

  let tags: string[] = [];
  const queryTag = req.nextUrl.searchParams.get('tag');
  if (queryTag) tags = [queryTag];

  try {
    const body = await req.json().catch(() => ({}));
    if (Array.isArray(body.tags)) tags = body.tags as string[];
  } catch {}

  if (tags.length === 0) {
    return NextResponse.json({ error: 'tags 누락 (body.tags 또는 ?tag=)' }, { status: 400 });
  }

  // tag='all' → 모든 페이지 무효화
  if (tags.includes('all')) tags = ALL_TAGS;

  const revalidated: string[] = [];
  for (const t of tags) {
    revalidateTag(t, 'max');
    revalidated.push(t);
  }

  return NextResponse.json({ ok: true, revalidated, at: new Date().toISOString() });
}
