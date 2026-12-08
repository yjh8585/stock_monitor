-- fx_forecasts · fx_forecast_scans 쓰기 권한 회수 — 20261124000005(market_series_live) 와 같은 이중 잠금.
-- RLS 에 쓰기 정책이 없어 지금도 anon·authenticated 쓰기는 막히지만, 표 권한까지 닫아 둔다.
-- 쓰기는 수집기(scripts/collect_fx_forecast.py)가 service_role 로만 한다.
revoke insert, update, delete, truncate, references, trigger on public.fx_forecasts from anon, authenticated;
revoke all on public.fx_forecast_scans from anon, authenticated;
