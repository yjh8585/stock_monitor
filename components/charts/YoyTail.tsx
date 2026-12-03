/**
 * 차트 툴팁의 전년 대비 꼬리 — OEM 차트 YoY 통일 형식(2026-12-03 사용자 선택).
 *
 *   대수:  `45,210대 · YoY ▲5.3%`      (▲빨강 ▼파랑 = `arrowColor`)
 *   비중:  `12.0% · 전년비 ▲2.0%p`
 *
 * 값이 null 이면 꼬리를 아예 그리지 않는다(전년 없음·문턱 미만·진행 연도 비교 불가).
 * 계산은 `lib/yoy.ts`(`unitsYoy`·`shareDiffPp`)에서 한다.
 *
 * Recharts `Tooltip formatter` 는 값 자리에 ReactNode 를 받으므로
 * `formatter={(v, name, item) => [withYoy(`${fmt(v)}대`, yoy), name]}` 처럼 쓴다.
 */
import type { ReactNode } from 'react';
import { arrowColor, fmtChange } from '@/lib/format';
import { fmtChangePp } from '@/lib/yoy';

function isNum(n: number | null | undefined): n is number {
  return n != null && Number.isFinite(n);
}

/**
 * 꼬리 색 — 기본은 OEM 통일 `arrowColor`(▲빨강 ▼파랑).
 * `'signal'` 은 경쟁 탭(`/oem/competition`) 전용: 같은 카드의 막대 라벨·순위 막대가 신호등
 * (상승=초록)이라 툴팁 꼬리도 ▲초록 ▼빨강으로 맞춘다(사용자 선택 2026-12-03 「툴팁만 초록」).
 */
export type YoyTone = 'default' | 'signal';

function toneColor(n: number, tone: YoyTone): string {
  if (tone !== 'signal') return arrowColor(n);
  if (n > 0) return 'text-green-600';
  if (n < 0) return 'text-red-600';
  return 'text-muted-foreground';
}

/** ` · YoY ▲5.3%` (색 포함). pct 가 없으면 null. */
export function YoyTail({
  pct,
  tone = 'default',
}: {
  pct: number | null | undefined;
  tone?: YoyTone;
}) {
  if (!isNum(pct)) return null;
  return <span className={toneColor(pct, tone)}>{` · YoY ${fmtChange(pct)}`}</span>;
}

/** ` · 전년비 ▲2.0%p` (색 포함). pp 가 없으면 null. */
export function PpTail({
  pp,
  tone = 'default',
}: {
  pp: number | null | undefined;
  tone?: YoyTone;
}) {
  if (!isNum(pp)) return null;
  return <span className={toneColor(pp, tone)}>{` · 전년비 ${fmtChangePp(pp)}`}</span>;
}

/**
 * 값 자체가 YoY 인 줄(YoY 꺾은선의 툴팁 값)용 — `▲5.3%` (색 포함). 숫자가 아니면 '—'.
 * 대수 뒤에 붙는 꼬리(`YoyTail`)와 같은 ▲▼·색을 쓴다.
 */
export function YoyValue({ pct }: { pct: unknown }) {
  const n = pct == null ? NaN : Number(pct);
  if (!Number.isFinite(n)) return <>—</>;
  return <span className={arrowColor(n)}>{fmtChange(n)}</span>;
}

/** 본문 + YoY 꼬리. Recharts formatter 의 값 자리에 그대로 넣는다. */
export function withYoy(
  main: ReactNode,
  pct: number | null | undefined,
  tone: YoyTone = 'default'
): ReactNode {
  return (
    <span>
      {main}
      <YoyTail pct={pct} tone={tone} />
    </span>
  );
}

/** 본문 + %p 꼬리. */
export function withPp(
  main: ReactNode,
  pp: number | null | undefined,
  tone: YoyTone = 'default'
): ReactNode {
  return (
    <span>
      {main}
      <PpTail pp={pp} tone={tone} />
    </span>
  );
}
