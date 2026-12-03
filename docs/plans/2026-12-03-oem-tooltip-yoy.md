# OEM 차트 툴팁 YoY 추가·통일 (2026-12-03)

지시 원문 = [`2026-12-03-oem-tooltip-yoy_최초지시.md`](./2026-12-03-oem-tooltip-yoy_최초지시.md)

## 확정된 결정 (2026-12-03 AskUserQuestion · grill-me)

| #   | 결정        | 내용                                                                                                       |
| --- | ----------- | ---------------------------------------------------------------------------------------------------------- |
| 1   | 형식 통일   | 툴팁 YoY 는 전부 `45,210대 · YoY ▲5.3%`(▲빨강 ▼파랑). 기존 YoY 툴팁도 같은 부품으로 바꾼다                 |
| 2   | 대수 차트   | 전년 동월·동분기·전년 대비 YoY %. 진행 연도 연간 값은 「전년 같은 달(분기)까지」와 비교                    |
| 3   | 비중·이익률 | `12.0% · 전년비 ▲2.0%p` (%p = 두 비율의 단순 차이)                                                         |
| 4   | 추가 조회   | 국가 TOP15 = 전년도 조회 추가 · 중국 Type·Segment = 전년 합계 보존 · 현대 해외공장 차종 구성 = 올해만 생략 |
| 5   | 생략 규칙   | 전년 값이 없거나 `MIN_YOY_PREV_SALES`(10) 미만이면 생략. 진행 연도를 같은 기간으로 못 자르면 생략          |
| 6   | 제외        | 레이더·신차 주기·리콜·재고일수 2종 · 미사용 `ShipmentStackedHBarChartInner`                                |

## 범위 — 툴팁만

막대 위 데이터 라벨·표·KPI 카드의 YoY 는 건드리지 않는다. 툴팁에 YoY 를 이미 보이는 차트만 형식을 바꾼다.

## 공용 부품 (짝짓기 표)

| 필요한 것                      | 기존                                        | 판정                                       |
| ------------------------------ | ------------------------------------------- | ------------------------------------------ |
| 증감률 계산                    | `lib/format.ts` `growthPct`                 | 재사용                                     |
| ▲▼ 문자열·색                   | `lib/format.ts` `fmtChange` · `arrowColor`  | 재사용                                     |
| 전년 문턱                      | `lib/oem/aggregate.ts` `MIN_YOY_PREV_SALES` | 재사용                                     |
| 툴팁 YoY 꼬리 `· YoY ▲5.3%`    | `MarketTrendChart` 인라인 JSX               | 신규 `components/charts/yoy.tsx` 로 공용화 |
| 툴팁 %p 꼬리 `· 전년비 ▲2.0%p` | 없음                                        | 신규 같은 파일                             |

## 대상 (전수 조사 2026-12-03 · A=데이터 안에서 계산 · B=조회·집계 확대 · U=기존 YoY 형식만 통일)

#### 묶음 1 — `components/oem/`

- B: `CountryTop15`(+`lib/oem` 전년 조회) · `TypeSegmentChart` 의 중국 쪽(`lib/oem-companies/china/aggregate.ts` 전년 보존)
- A: `EvLeadersChart`(판매량 YoY · EV 비율 %p) · `PowertrainMix`(%p) · `PowertrainTopOems` · `Top10AnnualBars` · `Top10MonthlyLines` · `UsaOemTrendChart` · `TypeSegmentChart`(/oem)
- U: `MarketTrendChart` · `Top30YtdChart` · `ModelNorthAmericaCharts`

#### 묶음 2 — competition · common · uzbekistan

- A(%p): `ShareTrendChart` · `CompanyPowertrainMixChartInner` · `UzbekistanShareChartInner`
- U(툴팁에 있을 때만): `SalesTrendChart` · `PositionBubble` · `ShareChangeBars` · `CompanyTimeSeriesChartInner` · 우즈벡 `BrandSeries`·`CompanyMonthly`·`ModelCompare`·`ProductionYear`

#### 묶음 3 — hyundai

- A: `AnnualEarnings`·`QuarterlyEarnings`(매출 YoY · 이익률 %p) · `ExportRegion` · `Factory` · `IRRegions` · `MarketShare`(대수 YoY · 점유율 %p) · `VehicleTypeMix`(대수 YoY · 비중 %p) · `FactoryModelMix`(완결 연도만)
- U: `QuarterlyRegions` · `EuRetail`

#### 묶음 4 — kia · kg · stellantis

- A: `KiaDomesticByModel` · `KiaExportRegion` · `KiaFactory` · `KiaRetailRegion` · `KgDomesticExportSplit` · `StellantisNaQuarterlySeries`
- A(%p): `KiaExportTypeMix` · `StellantisNaBrandMix`(대수 YoY 도) · `StellantisNaPtMix`

## 진행

1. 공용 부품 `components/charts/yoy.tsx` + 단위 시험 — 메인
2. 묶음 1~4 — 서브에이전트 4명 동시(파일 겹침 없음 · 커밋은 메인이 마지막에)
3. `npm run check-all` · Codex diff 교차 검토
4. dev 서버 + 헤드리스 호버 촬영

## 완료 기준

- A·B 차트 툴팁에 YoY(또는 %p)가 뜨고, U 차트 툴팁 형식이 같아진다
- 진행 연도 연간 값이 전년 1~12월 전체와 비교되는 곳이 없다
- `npm run check-all` 통과
