#!/usr/bin/env python3
"""
market_series 메타에서 yf_symbol 또는 fred_symbol이 지정된 모든 시리즈의 5년 일봉을
각 데이터 소스(yfinance / FRED)에서 수집해 market_series_daily에 upsert한다.
환율 USD/EUR/CNY → KRW 5년 히스토리는 collect_fx.py가 exchange_rates에 별도 저장한다.
"""
import io
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf
from dotenv import load_dotenv
from loguru import logger

# pykrx는 import 시점에 KRX에 자동 로그인하는데, KRX가 GitHub Actions IP에 간헐적으로 빈
# 응답을 주면 import 자체가 죽는다(상세는 lib/krx_auth). import 전에 자동 로그인을 끄고,
# 수집 직전 ensure_krx_login으로 직접 로그인한다.
from lib.krx_auth import disable_pykrx_autologin, ensure_krx_login

disable_pykrx_autologin()

from pykrx import stock as pykrx_stock

load_dotenv(Path(__file__).parent / '.env')
load_dotenv(Path(__file__).parent.parent / '.env.local')

from lib.db import get_client, upsert_rows
from lib.market_series import HISTORY_YEARS

FRED_CSV_URL = 'https://fred.stlouisfed.org/graph/fredgraph.csv'

# 한국 주요 지수는 yfinance(^KS11/^KQ11)가 당일 종가를 하루 이상 늦게 제공하므로
# KRX(pykrx)에서 직접 수집한다. 값 체계는 yfinance와 동일해 과거 데이터와 연속된다.
KRX_INDEX_CODES = {'KOSPI': '1001', 'KOSDAQ': '2001'}
# KRX 로그인이 막히면 같은 값 체계의 yfinance 지수로 채운다. 2026-08-14부터 KRX 계정이
# 「비밀번호 변경 필요」(CD010)로 로그인이 거부되고 사용자는 비밀번호를 바꾸지 않기로 했다(2026-12-07).
# 겹친 53일(2026-06~08-14) 종가 차이 0%를 실측했다. 대신 당일 종가는 하루 늦게 들어올 수 있다.
KRX_YF_FALLBACK = {'KOSPI': '^KS11', 'KOSDAQ': '^KQ11'}


def _fetchYfDaily(series_code: str, yf_symbol: str, start: str, end: str) -> list[dict]:
  """yfinance로 일봉 종가를 수집해 market_series_daily 행 목록을 반환한다."""
  df = yf.download(yf_symbol, start=start, end=end, progress=False, auto_adjust=True)
  if df.empty:
    logger.warning(f"{series_code}: yfinance 데이터 없음 ({yf_symbol})")
    return []

  # 단일 ticker라도 yfinance가 MultiIndex columns를 반환할 수 있음
  if isinstance(df.columns, pd.MultiIndex):
    df.columns = df.columns.get_level_values(0)

  close_col = df['Close'] if 'Close' in df.columns else df.iloc[:, 0]
  if isinstance(close_col, pd.DataFrame):
    close_col = close_col.iloc[:, 0]

  rows = []
  for dt, val in close_col.items():
    if val is None or pd.isna(val):
      continue
    rows.append({
      'series_code': series_code,
      'trade_date': dt.date().isoformat() if hasattr(dt, 'date') else str(dt),
      'close': float(val),
    })
  return rows


def _fetchFredDaily(series_code: str, fred_symbol: str, start: str, end: str) -> list[dict]:
  """FRED CSV(API 키 불필요)에서 일봉을 수집해 market_series_daily 행 목록을 반환한다."""
  params = {'id': fred_symbol, 'cosd': start, 'coed': end}
  resp = requests.get(FRED_CSV_URL, params=params, timeout=30)
  resp.raise_for_status()

  df = pd.read_csv(io.StringIO(resp.text))
  if df.empty or len(df.columns) < 2:
    logger.warning(f"{series_code}: FRED 데이터 없음 ({fred_symbol})")
    return []

  date_col, val_col = df.columns[0], df.columns[1]
  rows = []
  for _, r in df.iterrows():
    raw = r[val_col]
    # FRED는 결측을 '.'으로 표기
    if raw is None or str(raw).strip() in ('.', '', 'nan'):
      continue
    try:
      val = float(raw)
    except (TypeError, ValueError):
      continue
    rows.append({
      'series_code': series_code,
      'trade_date': str(r[date_col])[:10],
      'close': val,
    })
  return rows


def _fetchKrxIndexDaily(series_code: str, krx_code: str, start: date, end: date) -> list[dict]:
  """pykrx로 KRX 지수 일봉 종가를 수집해 market_series_daily 행 목록을 반환한다.

  get_index_ohlcv의 todate는 inclusive라 yfinance와 달리 +1 보정이 필요 없다.
  """
  df = pykrx_stock.get_index_ohlcv(start.strftime('%Y%m%d'), end.strftime('%Y%m%d'), krx_code)
  if df is None or df.empty:
    logger.warning(f"{series_code}: pykrx 데이터 없음 ({krx_code})")
    return []

  rows = []
  for dt, val in df['종가'].items():
    if val is None or pd.isna(val) or float(val) == 0:
      continue
    rows.append({
      'series_code': series_code,
      'trade_date': dt.date().isoformat() if hasattr(dt, 'date') else str(dt)[:10],
      'close': float(val),
    })
  return rows


def _fetchKrIndexRows(code: str, label: str, krx_ready: bool, start: date, end: date,
                      start_str: str, yf_end_str: str) -> list[dict]:
  """코스피·코스닥 일봉: KRX가 1차, 로그인 불가·호출 실패·빈 응답이면 yfinance로 대체한다."""
  rows: list[dict] = []
  if krx_ready:
    krx_code = KRX_INDEX_CODES[code]
    logger.info(f"{code} ({label}) KRX 수집 — {krx_code}")
    try:
      rows = _fetchKrxIndexDaily(code, krx_code, start, end)
    except Exception as e:
      logger.error(f"{code}: KRX 호출 실패 ({krx_code}) — {e}")
  if rows:
    return rows
  sym = KRX_YF_FALLBACK[code]
  logger.warning(f"{code}: KRX 수집 불가 — yfinance {sym} 로 대체")
  return _fetchYfDaily(code, sym, start_str, yf_end_str)


def collectMarketSeries() -> None:
  """market_series의 yf_symbol/fred_symbol/KRX 지수 시리즈를 수집·upsert한다."""
  end = date.today()
  start = end - timedelta(days=HISTORY_YEARS * 365)
  start_str = start.isoformat()
  end_str = end.isoformat()
  # yfinance의 end는 exclusive — UTC 당일 거래일 데이터가 누락되지 않도록 +1일.
  yf_end_str = (end + timedelta(days=1)).isoformat()

  client = get_client()
  meta = client.table('market_series') \
    .select('series_code, yf_symbol, fred_symbol, label, source') \
    .order('sort_order') \
    .execute().data or []

  collectable = [
    r for r in meta
    if r.get('yf_symbol') or r.get('fred_symbol') or r['series_code'] in KRX_INDEX_CODES
  ]
  if not collectable:
    logger.warning("market_series 메타에 수집 대상이 없습니다. 시드를 먼저 적용하세요.")
    return

  needs_krx = any(r['series_code'] in KRX_INDEX_CODES for r in collectable)
  krx_ready = ensure_krx_login() if needs_krx else False

  total = 0
  for row in collectable:
    code = row['series_code']
    label = row.get('label', '')
    if code in KRX_INDEX_CODES:
      rows = _fetchKrIndexRows(code, label, krx_ready, start, end, start_str, yf_end_str)
    elif row.get('yf_symbol'):
      sym = row['yf_symbol']
      logger.info(f"{code} ({label}) yfinance 수집 — {sym}")
      rows = _fetchYfDaily(code, sym, start_str, yf_end_str)
    else:
      sym = row['fred_symbol']
      logger.info(f"{code} ({label}) FRED 수집 — {sym}")
      try:
        rows = _fetchFredDaily(code, sym, start_str, end_str)
      except Exception as e:
        logger.error(f"{code}: FRED 호출 실패 ({sym}) — {e}")
        rows = []

    if not rows:
      continue
    upsert_rows('market_series_daily', rows, 'series_code,trade_date')
    total += len(rows)
    logger.info(f"{code}: {len(rows)}행 upsert 완료")

  logger.info(f"market_series 수집 완료 — 총 {total}행")


if __name__ == '__main__':
  try:
    collectMarketSeries()
  except Exception as e:
    logger.error(f"market_series 수집 실패: {e}")
    sys.exit(1)
