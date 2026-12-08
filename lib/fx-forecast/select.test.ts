import { describe, expect, it } from 'vitest';
import {
  availableYears,
  cardState,
  formatRange,
  isStale,
  latestPerBroker,
  pickDefaultYear,
  summarize,
} from './select';
import type { FxForecastRow } from './types';

function row(p: Partial<FxForecastRow>): FxForecastRow {
  return {
    broker: '하나증권',
    targetYear: 2027,
    annualAvg: 1358,
    rangeLow: null,
    rangeHigh: null,
    rangeKind: null,
    publishedAt: '2026-11-25',
    researchId: 14062,
    pdfUrl: null,
    reportTitle: '[2027년 환율 전망]',
    ...p,
  };
}

describe('latestPerBroker', () => {
  it('같은 기관 같은 날 두 편이면 researchId 큰 쪽 1줄', () => {
    const out = latestPerBroker(
      [
        row({ broker: '신한투자증권', researchId: 13948, annualAvg: 1300 }),
        row({ broker: '신한투자증권', researchId: 13999, annualAvg: 1310 }),
      ],
      2027
    );
    expect(out).toHaveLength(1);
    expect(out[0].researchId).toBe(13999);
  });

  it('늦게 발표된 값이 이기고 연평균 오름차순으로 정렬한다', () => {
    const out = latestPerBroker(
      [
        row({ broker: 'A', publishedAt: '2026-10-01', annualAvg: 1400 }),
        row({ broker: 'A', publishedAt: '2026-11-01', annualAvg: 1350, researchId: 1 }),
        row({ broker: 'B', annualAvg: 1300 }),
        row({ broker: 'C', targetYear: 2026, annualAvg: 1432 }),
      ],
      2027
    );
    expect(out.map((r) => [r.broker, r.annualAvg])).toEqual([
      ['B', 1300],
      ['A', 1350],
    ]);
  });
});

describe('isStale · summarize', () => {
  const today = '2026-12-08';

  it('정확히 6개월 전은 낡지 않았고 하루 더 오래되면 낡았다', () => {
    expect(isStale(row({ publishedAt: '2026-06-08' }), today)).toBe(false);
    expect(isStale(row({ publishedAt: '2026-06-07' }), today)).toBe(true);
  });

  it('낡은 줄은 요약에서 빠지고 stale 로 센다', () => {
    const s = summarize(
      [
        row({ broker: 'A', annualAvg: 1320 }),
        row({ broker: 'B', annualAvg: 1358, rangeLow: 1330, rangeHigh: 1375 }),
        row({ broker: 'C', annualAvg: 1300 }),
        row({ broker: 'D', annualAvg: 1500, publishedAt: '2026-05-01' }),
      ],
      today
    );
    expect(s).toEqual({ median: 1320, low: 1300, high: 1375, used: 3, stale: 1 });
  });

  it('빈 배열이면 전부 비어 있다', () => {
    expect(summarize([], today)).toEqual({
      median: null,
      low: null,
      high: null,
      used: 0,
      stale: 0,
    });
  });
});

describe('연도 탭', () => {
  it('pickDefaultYear — 내년이 있으면 내년, 없으면 올해, 둘 다 없으면 첫 해', () => {
    expect(pickDefaultYear([2027], 2027)).toBe(2027);
    expect(pickDefaultYear([2026, 2027], 2026)).toBe(2027);
    expect(pickDefaultYear([2029], 2027)).toBe(2029);
    expect(pickDefaultYear([], 2026)).toBeNull();
  });

  it('availableYears — 올해 이전 연도는 뺀다', () => {
    const rows = [row({ targetYear: 2026 }), row({ targetYear: 2027 }), row({ targetYear: 2025 })];
    expect(availableYears(rows, 2026)).toEqual([2026, 2027]);
  });

  it('cardState — 행이 없으면 empty', () => {
    expect(cardState([], 2026)).toEqual({ years: [], defaultYear: null, empty: true });
    expect(cardState([row({})], 2026)).toEqual({ years: [2027], defaultYear: 2027, empty: false });
  });
});

describe('formatRange', () => {
  it('분기 평균으로 채운 범위에만 별표', () => {
    expect(formatRange(row({ rangeLow: 1330, rangeHigh: 1375, rangeKind: 'quarterly' }))).toBe(
      '1,330~1,375*'
    );
    expect(formatRange(row({ rangeLow: 1210, rangeHigh: 1410, rangeKind: 'stated' }))).toBe(
      '1,210~1,410'
    );
    expect(formatRange(row({}))).toBe('–');
  });
});
