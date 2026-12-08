// 카드 렌더 시험 — vitest 는 lib/**/*.test.ts 만 읽어서 JSX 대신 createElement 를 쓴다
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import FxForecastCard from '@/components/fx/FxForecastCard';
import type { FxForecastRow } from './types';

const base: FxForecastRow = {
  broker: '하나증권',
  targetYear: 2027,
  annualAvg: 1358,
  rangeLow: 1330,
  rangeHigh: 1375,
  rangeKind: 'quarterly',
  publishedAt: '2026-11-25',
  researchId: 14062,
  pdfUrl: null,
  reportTitle: '[2027년 환율 전망]',
};

const render = (rows: FxForecastRow[]) =>
  renderToStaticMarkup(createElement(FxForecastCard, { rows, current: 2026, today: '2026-12-08' }));

describe('FxForecastCard', () => {
  it('행이 없으면 「수집된 전망 없음」', () => {
    expect(render([])).toContain('수집된 전망 없음');
  });

  it('분기 평균으로 채운 범위 한 줄에만 별표가 붙는다', () => {
    const html = render([
      base,
      {
        ...base,
        broker: '한화투자증권',
        researchId: 13947,
        annualAvg: 1300,
        rangeLow: 1250,
        rangeHigh: 1400,
        rangeKind: 'stated',
      },
    ]);
    expect(html).toContain('1,330~1,375*');
    expect(html).toContain('1,250~1,400<');
    expect(html).not.toContain('1,250~1,400*');
  });

  it('연평균 없는 기관이 있으면 중앙값 표본 수를 따로 적는다', () => {
    const html = render([
      base,
      { ...base, broker: '신한투자증권', researchId: 14001, annualAvg: null, rangeKind: 'stated' },
    ]);
    expect(html).toContain('중앙값은 연평균 있는 1곳 기준');
    expect(render([base])).not.toContain('중앙값은 연평균 있는');
  });
});
