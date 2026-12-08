/**
 * 환율 전망 카드 조회 — `fx_forecasts`(공개 테이블, anon 읽기).
 * 수집은 주 1회라 cacheLife('days') · 무효화는 수집기의 WriteSession 이 `fx_forecasts` 태그로 한다.
 */
import { cacheLife, cacheTag } from 'next/cache';
import { createSupabaseAnonClient } from '@/lib/supabase/anon';
import logger from '@/lib/logger';
import type { FxForecastRow } from './types';

const PAGE_SIZE = 1000;
const MAX_PAGES = 10;

interface DbRow {
  broker: string;
  target_year: number;
  annual_avg: number | null;
  range_low: number | null;
  range_high: number | null;
  range_kind: string | null;
  published_at: string;
  naver_research_id: number;
  pdf_url: string | null;
  report_title: string;
}

const num = (v: number | string | null): number | null => (v === null ? null : Number(v));

export async function getUsdKrwForecasts(): Promise<FxForecastRow[]> {
  'use cache';
  cacheLife('days');
  cacheTag('fx_forecasts');
  const sb = createSupabaseAnonClient();

  const rows: DbRow[] = [];
  for (let page = 0; page < MAX_PAGES; page++) {
    const from = page * PAGE_SIZE;
    const { data, error } = await sb
      .from('fx_forecasts')
      .select(
        'broker,target_year,annual_avg,range_low,range_high,range_kind,published_at,naver_research_id,pdf_url,report_title'
      )
      .eq('pair', 'USDKRW')
      .order('published_at', { ascending: false })
      .order('id')
      .range(from, from + PAGE_SIZE - 1);
    if (error) {
      logger.error({ err: error, page }, 'fx_forecasts 조회 실패');
      return [];
    }
    if (!data || data.length === 0) break;
    rows.push(...(data as DbRow[]));
    if (data.length < PAGE_SIZE) break;
  }

  return rows.map((r) => ({
    broker: r.broker,
    targetYear: r.target_year,
    annualAvg: num(r.annual_avg),
    rangeLow: num(r.range_low),
    rangeHigh: num(r.range_high),
    rangeKind: r.range_kind === 'stated' || r.range_kind === 'quarterly' ? r.range_kind : null,
    publishedAt: r.published_at,
    researchId: r.naver_research_id,
    pdfUrl: r.pdf_url,
    reportTitle: r.report_title,
  }));
}
