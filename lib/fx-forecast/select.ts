/**
 * 환율 전망 카드의 선택·요약 — 순수 함수(날짜는 인자로 받는다).
 * 계획 = docs/plans/2026-12-08-fx-forecast_최초지시.md (D5 기관당 최신 1줄 · D7 6개월 · D8 연도 탭)
 */
import type { FxForecastRow } from './types';

/** 발표일이 이보다 오래되면 흐리게 + 요약에서 뺀다(D7) */
export const STALE_MONTHS = 6;

/**
 * 같은 날 여러 편 중 어느 줄이 나은가 — 연평균 있음 → 기관이 밝힌 범위 있음 → researchId 큰 쪽.
 * 신한은 2026-11-09 하루에 4편(13999·14000·14001·14003)을 냈는데, 번호만 보면 범위를 분기 평균으로
 * 채운 14003 이 골라져 「* 연간 범위 미제시」 각주가 사실과 달라졌다(2026-12-08 최종 검토).
 */
function sameDayRank(r: FxForecastRow): [number, number, number] {
  return [r.annualAvg !== null ? 1 : 0, r.rangeKind === 'stated' ? 1 : 0, r.researchId];
}

function beats(r: FxForecastRow, cur: FxForecastRow): boolean {
  if (r.publishedAt !== cur.publishedAt) return r.publishedAt > cur.publishedAt;
  const a = sameDayRank(r);
  const b = sameDayRank(cur);
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] > b[i];
  return false;
}

/** 기관 × 대상 연도당 최신 1줄(같은 날이면 sameDayRank) · 연평균 오름차순 */
export function latestPerBroker(rows: FxForecastRow[], year: number): FxForecastRow[] {
  const best = new Map<string, FxForecastRow>();
  for (const r of rows) {
    if (r.targetYear !== year) continue;
    const cur = best.get(r.broker);
    if (!cur || beats(r, cur)) best.set(r.broker, r);
  }
  return [...best.values()].sort((a, b) => (a.annualAvg ?? Infinity) - (b.annualAvg ?? Infinity));
}

/** today(YYYY-MM-DD) 에서 STALE_MONTHS 개월 전 같은 날(말일 넘침은 그 달 말일로) */
function staleCutoff(today: string): string {
  const [y, m, d] = today.split('-').map(Number);
  const total = y * 12 + (m - 1) - STALE_MONTHS;
  const cy = Math.floor(total / 12);
  const cm = (total % 12) + 1;
  const lastDay = new Date(Date.UTC(cy, cm, 0)).getUTCDate();
  const cd = Math.min(d, lastDay);
  return `${cy}-${String(cm).padStart(2, '0')}-${String(cd).padStart(2, '0')}`;
}

export function isStale(row: FxForecastRow, today: string): boolean {
  return row.publishedAt < staleCutoff(today);
}

export interface ForecastSummary {
  median: number | null;
  low: number | null;
  high: number | null;
  /** 낡지 않은 줄 수(최저~최고 표본) */
  used: number;
  /** 그중 연평균이 있는 줄 수(중앙값 표본) */
  withAvg: number;
  stale: number;
}

/** 낡지 않은 줄만으로 연평균 중앙값과 최저~최고(범위가 없으면 연평균으로) */
export function summarize(rows: FxForecastRow[], today: string): ForecastSummary {
  const fresh = rows.filter((r) => !isStale(r, today));
  const avgs = fresh
    .map((r) => r.annualAvg)
    .filter((v): v is number => v !== null)
    .sort((a, b) => a - b);
  let median: number | null = null;
  if (avgs.length > 0) {
    const mid = Math.floor(avgs.length / 2);
    median = avgs.length % 2 === 1 ? avgs[mid] : (avgs[mid - 1] + avgs[mid]) / 2;
  }
  const lows = fresh.map((r) => r.rangeLow ?? r.annualAvg).filter((v): v is number => v !== null);
  const highs = fresh.map((r) => r.rangeHigh ?? r.annualAvg).filter((v): v is number => v !== null);
  return {
    median,
    low: lows.length ? Math.min(...lows) : null,
    high: highs.length ? Math.max(...highs) : null,
    used: fresh.length,
    withAvg: avgs.length,
    stale: rows.length - fresh.length,
  };
}

/** 올해 이상 연도만 오름차순 */
export function availableYears(rows: FxForecastRow[], current: number): number[] {
  return [...new Set(rows.map((r) => r.targetYear))]
    .filter((y) => y >= current)
    .sort((a, b) => a - b);
}

/** 내년이 있으면 내년 · 없으면 올해 · 둘 다 없으면 첫 해 */
export function pickDefaultYear(years: number[], current: number): number | null {
  if (years.includes(current + 1)) return current + 1;
  if (years.includes(current)) return current;
  return years[0] ?? null;
}

export function cardState(
  rows: FxForecastRow[],
  current: number
): { years: number[]; defaultYear: number | null; empty: boolean } {
  const years = availableYears(rows, current);
  // 내년 기관이 적으면(예: 2027-01 에 2028 전망이 메리츠 1곳) 내년 탭을 기본으로 열지 않는다
  const nextBrokers = new Set(
    rows.filter((r) => r.targetYear === current + 1).map((r) => r.broker)
  );
  const pool =
    nextBrokers.size < MIN_DEFAULT_BROKERS && years.includes(current)
      ? years.filter((y) => y !== current + 1)
      : years;
  return { years, defaultYear: pickDefaultYear(pool, current), empty: years.length === 0 };
}

/** 내년 탭을 기본으로 열 최소 기관 수 */
export const MIN_DEFAULT_BROKERS = 3;

const fmt = (v: number) => v.toLocaleString('ko-KR', { maximumFractionDigits: 0 });

export function formatNumber(v: number | null): string {
  return v === null ? '–' : fmt(v);
}

/** 분기 평균으로 채운 범위(quarterly)에만 별표 */
export function formatRange(row: FxForecastRow): string {
  if (row.rangeLow === null || row.rangeHigh === null) return '–';
  return `${fmt(row.rangeLow)}~${fmt(row.rangeHigh)}${row.rangeKind === 'quarterly' ? '*' : ''}`;
}
