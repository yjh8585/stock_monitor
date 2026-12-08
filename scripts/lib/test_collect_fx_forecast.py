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



class RereadFailureMetaTest(unittest.TestCase):
    def test_failed_reread_keeps_previous_scan_meta(self):
        # 오퍼스 m5 — 목록 밖 error 를 다시 읽다 실패하면 scans 의 제목·기관·발표일이 None 으로 덮였다
        prev = {7: {"naver_research_id": 7, "result": "error", "attempts": 1, "title": "옛 제목",
                    "broker": "하나증권", "published_at": "2026-11-01"}}
        args = mock.Mock(since=None, ids=None, limit=None, dry_run=False, dump=None)
        with mock.patch.object(col.argparse.ArgumentParser, "parse_args", return_value=args),              mock.patch.object(col, "get_client"),              mock.patch.object(col, "load_scans", return_value=prev),              mock.patch.object(col, "collect_list", return_value=([], False)),              mock.patch.object(col, "Anthropic"),              mock.patch.object(col, "extract", side_effect=RuntimeError("timeout")),              mock.patch.object(col, "write_result") as wr,              mock.patch.object(col, "WriteSession"):
            col.main()
        meta = wr.call_args[0][1]["meta"]
        self.assertEqual((meta["report_title"], meta["broker"], meta["published_at"]),
                         ("옛 제목", "하나증권", "2026-11-01"))



class BlockedBookkeepingTest(unittest.TestCase):
    def test_blocked_report_is_recorded_then_run_stops(self):
        # 영구 403 PDF 하나가 매주 같은 자리에서 수집을 멈추지 않게 — 시도 횟수를 깎고 멈춘다(우회는 안 한다)
        code, wr = _run_main(col.Blocked("HTTP 403 — PDF"))
        self.assertEqual(code, col.EXIT_BLOCKED)
        res = wr.call_args[0][1]
        self.assertEqual((res["status"], res["meta"]["broker"]), ("error", "하나증권"))
        self.assertIn("403", res["note"])


class FoundRowsCountTest(unittest.TestCase):
    def test_found_rows_not_counted_when_write_fails(self):
        found = {"status": "found", "note": None, "meta": META, "rows": [{"target_year": 2027}]}
        with mock.patch("builtins.print") as pr:
            args = mock.Mock(since=None, ids=None, limit=None, dry_run=False, dump=None)
            with mock.patch.object(col.argparse.ArgumentParser, "parse_args", return_value=args),                  mock.patch.object(col, "get_client"),                  mock.patch.object(col, "load_scans", return_value={}),                  mock.patch.object(col, "collect_list", return_value=([ROW], False)),                  mock.patch.object(col, "Anthropic"),                  mock.patch.object(col, "extract", return_value=found),                  mock.patch.object(col, "write_result", side_effect=RuntimeError("db down")),                  mock.patch.object(col, "WriteSession"):
                code = col.main()
        self.assertEqual(code, col.EXIT_WRITE_FAILED)
        summary = col.json.loads(pr.call_args[0][0])
        self.assertEqual(summary["found_rows"], 0)


class ModelGuardTest(unittest.TestCase):
    def test_non_haiku_env_falls_back(self):
        with mock.patch.object(col, "latest_haiku", return_value="claude-haiku-x"):
            self.assertEqual(col.resolve_model("claude-opus-5-5"), "claude-haiku-x")
            self.assertEqual(col.resolve_model(None), "claude-haiku-x")
            self.assertEqual(col.resolve_model("claude-haiku-4-5"), "claude-haiku-4-5")


class WriteDateTest(unittest.TestCase):
    def test_write_date_is_plain_ymd(self):
        # 2026-12-08 실측: 상세 응답 writeDate = "2026-11-25" (시간대 없음) — 형식이 바뀌면 여기서 드러난다
        self.assertEqual(col._ymd("2026-11-25"), date(2026, 11, 25))
        self.assertIsNone(col._ymd("25.11.2026"))


if __name__ == "__main__":
    unittest.main()
