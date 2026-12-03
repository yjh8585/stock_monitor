/**
 * 차트 툴팁용 전년 대비 계산 — OEM 차트 YoY 통일(2026-12-03, docs/plans/2026-12-03-oem-tooltip-yoy.md).
 *
 * - 대수(판매·생산·출하·매출)는 증감률 % → `unitsYoy`
 * - 비중·점유율·이익률은 %p(두 비율의 단순 차이) → `shareDiffPp`
 *   (비중에 % 증감률을 붙이면 10%→12% 가 +20% 로 과장된다)
 * 표시는 `components/charts/YoyTail.tsx` 가 맡는다.
 */
import { MIN_YOY_PREV_SALES } from '@/lib/oem/aggregate';

function isNum(n: number | null | undefined): n is number {
  return n != null && Number.isFinite(n);
}

/**
 * 대수 YoY %. 전년 값이 없거나 `minPrev`(기본 10) 미만이면 null —
 * 1대→50대가 +4,900% 로 튀는 것을 막는다(기존 OEM 집계와 같은 문턱).
 */
export function unitsYoy(
  cur: number | null | undefined,
  prev: number | null | undefined,
  minPrev: number = MIN_YOY_PREV_SALES
): number | null {
  if (!isNum(cur) || !isNum(prev) || prev < minPrev || prev <= 0) return null;
  return ((cur - prev) / prev) * 100;
}

/**
 * 비중 차이 %p. 두 값 모두 % 단위(0~100)여야 한다. 한쪽이 없거나
 * 두 해 모두 0 이면(그 계열이 두 해 다 없음) null — `0.0% · 전년비 ▲0.0%p` 꼬리를 막는다.
 */
export function shareDiffPp(
  cur: number | null | undefined,
  prev: number | null | undefined
): number | null {
  if (!isNum(cur) || !isNum(prev)) return null;
  if (cur === 0 && prev === 0) return null;
  return cur - prev;
}

/** ▲/▼ + 소수 1자리 + %p (예: `▲2.0%p`). null 이면 빈 문자열. */
export function fmtChangePp(pp: number | null | undefined): string {
  if (!isNum(pp)) return '';
  const arrow = pp >= 0 ? '▲' : '▼';
  return `${arrow}${Math.abs(pp).toFixed(1)}%p`;
}

/** YYYYMM 정수의 전년 동월 (202608 → 202508). */
export function prevYearYm(ym: number): number {
  return ym - 100;
}

/** 'YYYY-MM'·'YYYY-Qn'·'YYYY' 처럼 앞 4자리가 연도인 기간 키의 전년 키. 형식이 아니면 null. */
export function prevYearKey(key: string): string | null {
  const m = /^(\d{4})(.*)$/.exec(key);
  if (!m) return null;
  return `${Number(m[1]) - 1}${m[2]}`;
}

/** 월·분기 점 — period 는 'YYYY-MM'·'YYYYMM'·'YYYY-Qn', values 는 계열별 대수. */
export interface SubPeriodValues {
  period: string;
  values: Record<string, number>;
}

/** 전년 하위 기간 값들을 계열별로 합한다. 하나라도 없으면(같은 기간으로 못 자르면) null. */
function sumAll(parts: (Record<string, number> | null)[]): Record<string, number> | null {
  if (parts.length === 0 || parts.some((p) => p == null)) return null;
  const out: Record<string, number> = {};
  for (const p of parts) {
    for (const [k, v] of Object.entries(p!)) out[k] = (out[k] ?? 0) + v;
  }
  return out;
}

/**
 * 툴팁 YoY 의 「전년 비교값」을 월(분기) 점만으로 만든다.
 * - `bySub`: 하위 기간 키 → 전년 동월(동분기) 값. 전년 점이 없으면 null.
 * - `byYear`: 'YYYY' → 그 해에 있는 달(분기)만 전년에서 골라 합한 값 — 진행 연도(1~10월)를
 *   전년 1~12월과 견주지 않기 위해서다. 전년에 그 달 중 하나라도 없으면 null.
 *   12개월(4분기)이 다 찬 해는 결과가 전년 연간 합계와 같다.
 * 전년에 아예 없던 계열은 결과에도 키가 없다(→ `unitsYoy` 가 null).
 */
export function prevYearComparables(points: SubPeriodValues[]): {
  bySub: Map<string, Record<string, number> | null>;
  byYear: Map<string, Record<string, number> | null>;
} {
  const byPeriod = new Map(points.map((p) => [p.period, p.values]));
  const bySub = new Map<string, Record<string, number> | null>();
  const prevPartsByYear = new Map<string, (Record<string, number> | null)[]>();
  for (const p of points) {
    const key = prevYearKey(p.period);
    const prev = key ? (byPeriod.get(key) ?? null) : null;
    bySub.set(p.period, prev);
    const y = p.period.slice(0, 4);
    prevPartsByYear.set(y, [...(prevPartsByYear.get(y) ?? []), prev]);
  }
  const byYear = new Map<string, Record<string, number> | null>();
  for (const [y, parts] of prevPartsByYear) byYear.set(y, sumAll(parts));
  return { bySub, byYear };
}
