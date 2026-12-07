"""collect_market_series._fetchKrIndexRows — 코스피·코스닥 KRX → yfinance 대체 갈래 검증(mock 기반 unittest).

KRX 계정이 「비밀번호 변경 필요」로 로그인이 거부되면 지수 일봉이 통째로 멈췄다(2026-08-14~12-07).
대체 갈래가 «KRX가 안 될 때만» 타고, KRX가 되면 KRX 값을 그대로 쓰는지 양방향으로 본다.

실행:
  python scripts/lib/test_market_series_kr_fallback.py
"""
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import collect_market_series as cms  # noqa: E402

KRX_ROWS = [{'series_code': 'KOSPI', 'trade_date': '2026-12-04', 'close': 1.0}]
YF_ROWS = [{'series_code': 'KOSPI', 'trade_date': '2026-12-04', 'close': 2.0}]
ARGS = ('KOSPI', '코스피', date(2021, 12, 7), date(2026, 12, 7), '2021-12-07', '2026-12-08')


def _call(krx_ready: bool) -> list[dict]:
  code, label, start, end, start_str, yf_end_str = ARGS
  return cms._fetchKrIndexRows(code, label, krx_ready, start, end, start_str, yf_end_str)


class KrIndexFallbackTests(unittest.TestCase):

  @patch.object(cms, '_fetchYfDaily', return_value=YF_ROWS)
  @patch.object(cms, '_fetchKrxIndexDaily', return_value=KRX_ROWS)
  def test_krx_ok_uses_krx_only(self, mock_krx, mock_yf) -> None:
    """KRX 로그인·응답이 정상이면 KRX 값을 쓰고 yfinance 는 부르지 않는다."""
    self.assertEqual(_call(True), KRX_ROWS)
    mock_yf.assert_not_called()

  @patch.object(cms, '_fetchYfDaily', return_value=YF_ROWS)
  @patch.object(cms, '_fetchKrxIndexDaily', return_value=KRX_ROWS)
  def test_login_blocked_falls_back_to_yf(self, mock_krx, mock_yf) -> None:
    """로그인이 막히면 KRX 를 부르지 않고 ^KS11 로 채운다(예전엔 건너뛰어 0행이었다)."""
    self.assertEqual(_call(False), YF_ROWS)
    mock_krx.assert_not_called()
    self.assertEqual(mock_yf.call_args.args[1], '^KS11')

  @patch.object(cms, '_fetchYfDaily', return_value=YF_ROWS)
  @patch.object(cms, '_fetchKrxIndexDaily', side_effect=RuntimeError('빈 응답'))
  def test_krx_error_falls_back_to_yf(self, mock_krx, mock_yf) -> None:
    """로그인은 됐는데 호출이 실패해도 대체한다."""
    self.assertEqual(_call(True), YF_ROWS)

  @patch.object(cms, '_fetchYfDaily', return_value=YF_ROWS)
  @patch.object(cms, '_fetchKrxIndexDaily', return_value=[])
  def test_krx_empty_falls_back_to_yf(self, mock_krx, mock_yf) -> None:
    """KRX 가 빈 결과를 주면 대체한다."""
    self.assertEqual(_call(True), YF_ROWS)

  def test_every_kr_index_has_fallback_symbol(self) -> None:
    """KRX 로 받는 지수마다 대체 기호가 있다(하나라도 빠지면 KeyError 로 수집 전체가 죽는다)."""
    self.assertEqual(set(cms.KRX_INDEX_CODES), set(cms.KRX_YF_FALLBACK))


if __name__ == '__main__':
  unittest.main()
