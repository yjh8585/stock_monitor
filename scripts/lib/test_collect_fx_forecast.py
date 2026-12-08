"""collect_fx_forecast 실패 갈래 회귀 검증 — 네트워크·DB·하이쿠 없이.

실행:
  scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_collect_fx_forecast.py -q

2026-12-08 최종 검토(오퍼스 검토자 · Codex)가 재현한 것:
- 삭제 뒤 적재가 실패하면 삭제만 남았다(Codex 7) → 적재 먼저, 낡은 연도 삭제는 나중
- 하이쿠가 전부 실패해도 exit 0(GHA 초록)이고, 키·크레딧 오류가 리포트마다 시도 횟수를 깎아
  3주 뒤엔 영영 건너뛰었다(오퍼스 7 · Codex 8) → exit 5 · 키 오류는 즉시 중단
- 목록이 HTML 로 오면 구조 변경(exit 3)으로 안 갔다(Codex 9)
- 지난 분기를 비운 뒤 숫자 없는 줄 · 같은 연도 2개(오퍼스 5·6 · Codex 5·6)
"""
import importlib.util
import os
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import anthropic
import httpx

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))
os.environ.setdefault("FX_FORECAST_MODEL", "claude-haiku-test")  # 불러올 때 모델 목록을 조회하지 않게

_spec = importlib.util.spec_from_file_location("collect_fx_forecast", SCRIPTS_DIR / "collect_fx_forecast.py")
col = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(col)

META = {
    "naver_research_id": 1,
    "report_title": "환율 전망",
    "broker": "하나증권",
    "published_at": date(2026, 11, 25),
    "pdf_url": None,
    "model": "claude-haiku-test",
}
ROW = {"naver_nid": 1, "title": "환율 전망", "broker": "하나증권", "published_at": date(2026, 11, 25)}


def _run_main(extract_side_effect, truncated=False) -> tuple[int, mock.MagicMock]:
    args = mock.Mock(since=None, ids=None, limit=None, dry_run=False, dump=None)
    with mock.patch.object(col.argparse.ArgumentParser, "parse_args", return_value=args), \
         mock.patch.object(col, "get_client"), \
         mock.patch.object(col, "load_scans", return_value={}), \
         mock.patch.object(col, "collect_list", return_value=([ROW], truncated)), \
         mock.patch.object(col, "Anthropic"), \
         mock.patch.object(col, "extract", side_effect=extract_side_effect), \
         mock.patch.object(col, "write_result") as wr, \
         mock.patch.object(col, "WriteSession"):
        return col.main(), wr


def _auth_error() -> anthropic.AuthenticationError:
    resp = httpx.Response(401, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    return anthropic.AuthenticationError("invalid x-api-key", response=resp, body=None)


class WriteOrderTest(unittest.TestCase):
    def test_upsert_before_deleting_stale_years(self):
        w = mock.MagicMock()
        res = {"status": "found", "note": None, "meta": META, "rows": [{"target_year": 2027}]}
        col.write_result(w, res, None)
        names = [c[0] for c in w.mock_calls]
        upsert = next(i for i, n in enumerate(names) if n.endswith("upsert") and "fx_forecast_scans" not in str(w.mock_calls[i]))
        delete = next(i for i, n in enumerate(names) if n.endswith("delete"))
        self.assertLess(upsert, delete)


class ExitCodeTest(unittest.TestCase):
    def test_all_reports_failed_is_not_ok(self):
        code, _ = _run_main(RuntimeError("bad_json"))
        self.assertEqual(code, col.EXIT_INCOMPLETE)

    def test_truncated_list_is_not_ok(self):
        found = {"status": "found", "note": None, "meta": META, "rows": [{"target_year": 2027}]}
        code, _ = _run_main(lambda *a, **k: found, truncated=True)
        self.assertEqual(code, col.EXIT_INCOMPLETE)

    def test_normal_run_ok(self):
        found = {"status": "found", "note": None, "meta": META, "rows": [{"target_year": 2027}]}
        code, _ = _run_main(lambda *a, **k: found)
        self.assertEqual(code, col.EXIT_OK)

    def test_ai_auth_error_stops_without_recording_scan(self):
        code, wr = _run_main(_auth_error())
        self.assertEqual(code, col.EXIT_INCOMPLETE)
        wr.assert_not_called()  # 시도 횟수를 깎지 않는다 — 키를 고치면 다시 읽힌다


class ListStructureTest(unittest.TestCase):
    def test_html_list_is_structure_changed(self):
        resp = mock.Mock(status_code=200)
        resp.raise_for_status.return_value = None
        resp.json.side_effect = ValueError("Expecting value")
        with mock.patch.object(col.requests, "get", return_value=resp), mock.patch.object(col.time, "sleep"):
            with self.assertRaises(col.StructureChanged):
                col.collect_list(date(2026, 11, 1))


class ExtractFinalizeTest(unittest.TestCase):
    def _extract(self, raw: str) -> dict:
        ai = mock.Mock()
        ai.messages.create.return_value = mock.Mock(content=[mock.Mock(type="text", text=raw)])
        src = "2026년달러-원연평균1,432원. 분기평균2분기1,400원3분기1,420원"
        with mock.patch.object(col, "_get", return_value={}), \
             mock.patch.object(col, "meta_from_detail", return_value=dict(META)), \
             mock.patch.object(col, "report_text", return_value=src):
            return col.extract(ai, 1, ROW, None)

    def test_nothing_left_after_past_quarters_is_not_found(self):
        raw = ('{"forecasts": [{"target_year": 2026, "annual_avg": null, "q2": 1400, "q3": 1420, '
               '"evidence": "2026년달러-원연평균1,432원. 분기평균2분기1,400원3분기1,420원"}]}')
        res = self._extract(raw)
        self.assertEqual(res["rows"], [])
        self.assertEqual(res["status"], "rejected")

    def test_duplicate_years_dropped(self):
        ev = "2026년달러-원연평균1,432원"
        raw = ('{"forecasts": [{"target_year": 2026, "annual_avg": 1432, "evidence": "%s"},'
               ' {"target_year": 2026, "annual_avg": 1432, "evidence": "%s"}]}') % (ev, ev)
        res = self._extract(raw)
        self.assertEqual(res["rows"], [])
        self.assertIn("중복", res["note"])


if __name__ == "__main__":
    unittest.main()
