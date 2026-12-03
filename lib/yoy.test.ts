import { describe, expect, it } from 'vitest';
import {
  fmtChangePp,
  prevYearComparables,
  prevYearKey,
  prevYearYm,
  shareDiffPp,
  unitsYoy,
} from './yoy';

describe('unitsYoy', () => {
  it('전년 대비 증감률 %', () => {
    expect(unitsYoy(110, 100)).toBeCloseTo(10);
    expect(unitsYoy(90, 100)).toBeCloseTo(-10);
  });
  it('전년이 없거나 문턱(10) 미만이면 null', () => {
    expect(unitsYoy(50, null)).toBeNull();
    expect(unitsYoy(50, undefined)).toBeNull();
    expect(unitsYoy(50, 1)).toBeNull();
    expect(unitsYoy(50, 9)).toBeNull();
    expect(unitsYoy(50, 10)).toBeCloseTo(400);
  });
  it('현재 값이 없거나 NaN 이면 null', () => {
    expect(unitsYoy(null, 100)).toBeNull();
    expect(unitsYoy(Number.NaN, 100)).toBeNull();
  });
  it('문턱을 바꿀 수 있다(매출 등 단위가 다른 값)', () => {
    expect(unitsYoy(2, 1, 0.5)).toBeCloseTo(100);
  });
});

describe('shareDiffPp', () => {
  it('두 비율의 단순 차이', () => {
    expect(shareDiffPp(12, 10)).toBeCloseTo(2);
    expect(shareDiffPp(9.4, 10)).toBeCloseTo(-0.6);
  });
  it('한쪽이 없으면 null', () => {
    expect(shareDiffPp(12, null)).toBeNull();
    expect(shareDiffPp(undefined, 10)).toBeNull();
  });
  it('두 해 모두 0 이면 null (한쪽만 0 이면 차이를 낸다)', () => {
    expect(shareDiffPp(0, 0)).toBeNull();
    expect(shareDiffPp(0, 3)).toBeCloseTo(-3);
    expect(shareDiffPp(3, 0)).toBeCloseTo(3);
  });
});

describe('fmtChangePp', () => {
  it('화살표 + %p', () => {
    expect(fmtChangePp(2)).toBe('▲2.0%p');
    expect(fmtChangePp(-0.64)).toBe('▼0.6%p');
    expect(fmtChangePp(null)).toBe('');
  });
});

describe('전년 키', () => {
  it('YYYYMM 정수', () => {
    expect(prevYearYm(202608)).toBe(202508);
    expect(prevYearYm(202601)).toBe(202501);
  });
  it('문자열 기간 키', () => {
    expect(prevYearKey('2026-08')).toBe('2025-08');
    expect(prevYearKey('2026-Q3')).toBe('2025-Q3');
    expect(prevYearKey('2026')).toBe('2025');
    expect(prevYearKey('Q3 2026')).toBeNull();
  });
});

describe('prevYearComparables', () => {
  const months = (y: number, from: number, to: number, v: number) =>
    Array.from({ length: to - from + 1 }, (_, i) => ({
      period: `${y}-${String(from + i).padStart(2, '0')}`,
      values: { A: v, total: v },
    }));

  it('월: 전년 동월 값 · 전년 점이 없으면 null', () => {
    const { bySub } = prevYearComparables([
      ...months(2025, 1, 12, 100),
      ...months(2026, 1, 3, 120),
    ]);
    expect(bySub.get('2026-02')).toEqual({ A: 100, total: 100 });
    expect(bySub.get('2025-02')).toBeNull();
  });

  it('진행 연도는 전년 같은 달까지만 합한다(1~3월 vs 1~3월)', () => {
    const { byYear } = prevYearComparables([
      ...months(2025, 1, 12, 100),
      ...months(2026, 1, 3, 120),
    ]);
    expect(byYear.get('2026')).toEqual({ A: 300, total: 300 });
  });

  it('12개월이 찬 해는 전년 연간 합계', () => {
    const { byYear } = prevYearComparables([
      ...months(2024, 1, 12, 10),
      ...months(2025, 1, 12, 20),
    ]);
    expect(byYear.get('2025')).toEqual({ A: 120, total: 120 });
  });

  it('전년에 빠진 달이 있으면 null(같은 기간으로 못 자른다)', () => {
    const { byYear } = prevYearComparables([
      ...months(2024, 1, 10, 10),
      ...months(2025, 1, 12, 20),
    ]);
    expect(byYear.get('2025')).toBeNull();
    expect(byYear.get('2024')).toBeNull(); // 2023 이 없다
  });

  it('분기 키(YYYY-Qn)·붙은 월 키(YYYYMM)도 같은 규칙', () => {
    const q = prevYearComparables([
      { period: '2025-Q1', values: { J: 50 } },
      { period: '2025-Q2', values: { J: 60 } },
      { period: '2026-Q1', values: { J: 70 } },
    ]);
    expect(q.byYear.get('2026')).toEqual({ J: 50 });
    const ym = prevYearComparables([
      { period: '202508', values: { X: 5 } },
      { period: '202608', values: { X: 7 } },
    ]);
    expect(ym.bySub.get('202608')).toEqual({ X: 5 });
  });

  it('전년에 없던 계열은 키가 없다', () => {
    const { byYear } = prevYearComparables([
      { period: '2025-01', values: { A: 10 } },
      { period: '2026-01', values: { A: 12, B: 3 } },
    ]);
    expect(byYear.get('2026')).toEqual({ A: 10 });
  });
});
