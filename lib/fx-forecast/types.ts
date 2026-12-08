/** 기관별 원/달러 연간 전망 한 줄(`fx_forecasts` 한 행). 수집 = scripts/collect_fx_forecast.py */
export interface FxForecastRow {
  broker: string;
  targetYear: number;
  annualAvg: number | null;
  rangeLow: number | null;
  rangeHigh: number | null;
  /** stated = 기관이 연간 범위를 직접 밝힘 · quarterly = 분기 평균 최저~최고로 채움(화면 별표) */
  rangeKind: 'stated' | 'quarterly' | null;
  /** YYYY-MM-DD */
  publishedAt: string;
  researchId: number;
  pdfUrl: string | null;
  reportTitle: string;
}
