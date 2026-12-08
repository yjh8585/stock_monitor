"""lib.fx_forecast_extract 단위 테스트.

실행:
  scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_fx_forecast_extract.py -q

근거 원문 SRC 는 2026-12-08 에 받은 하나증권 「[2027년 환율 전망]」(researchId 14062) PDF 4쪽
텍스트를 그대로 잘라 온 것이다. pymupdf 가 띄어쓰기를 지운 모양(「연평균1,358원」)이 실물이다.

🔴 양방향으로 시험한다 — 걸려야 할 것(지어낸 근거·근거에 없는 숫자)과
   걸리면 안 될 것(일부 분기만 적힌 정상 전망). 한쪽만 시험하면 검사가 죽어도 모른다.
"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.fx_forecast_extract import (  # noqa: E402
    build_rows,
    fill_range,
    front_text,
    is_candidate_title,
    parse_response,
    validate_forecast,
)

SRC = (
    "2027년달러-원은연평균1,358원전망. 분기평균기준1분기1,330원에서3분기1,375원까지"
    "상승한뒤4분기1,365원으로소폭하락전망"
)
PUB = date(2026, 11, 25)


def _f(**kw) -> dict:
    base = {
        "target_year": 2027,
        "annual_avg": None,
        "range_low": None,
        "range_high": None,
        "range_kind": None,
        "q1": None,
        "q2": None,
        "q3": None,
        "q4": None,
        "evidence": SRC,
    }
    base.update(kw)
    return base


class TestCandidateTitle(unittest.TestCase):
    MUST_HIT = [
        "[2027년 환율 전망] 흑자는 쌓여도, 원화를 움직이는 건 자금의 방향",
        "신한 FX Check-up",
        "2027 Outlook #3 (해설판) Asymmetry",
        "[2027년 외환시장 전망] 금리차에서 AI 자금 흐름으로",
    ]
    MUST_MISS = [
        "[신흥국 전략] 인도, 기준금리 50bp 인상 배경",
        "2027년 국고채 발행: 장기물 비중 축소가 절실",
    ]

    def test_hits(self):
        for t in self.MUST_HIT:
            self.assertTrue(is_candidate_title(t), t)

    def test_misses(self):
        for t in self.MUST_MISS:
            self.assertFalse(is_candidate_title(t), t)


class TestValidate(unittest.TestCase):
    def test_hana_real_evidence_passes(self):
        ok, why = validate_forecast(
            _f(annual_avg=1358, q1=1330, q3=1375, q4=1365), PUB, SRC
        )
        self.assertTrue(ok, why)
        self.assertEqual(why, "")

    def test_number_not_in_evidence_fails(self):
        ok, why = validate_forecast(_f(annual_avg=1385), PUB, SRC)
        self.assertFalse(ok)
        self.assertIn("annual_avg", why)

    def test_partial_number_match_fails(self):
        # 정수부 「1358」 만 맞는 1358.9 는 근거의 1,358 과 다른 수다
        ok, _ = validate_forecast(_f(annual_avg=1358.9), PUB, SRC)
        self.assertFalse(ok)

    def test_fabricated_evidence_fails(self):
        fake = "연평균1,358원 전망치상향"
        ok, why = validate_forecast(_f(annual_avg=1358, evidence=fake), PUB, SRC)
        self.assertFalse(ok)
        self.assertIn("evidence", why)

    def test_partial_quarters_above_avg_still_pass(self):
        # 3·4분기만 적힌 경우 분기 최저(1,365)가 연평균보다 높아도 정상이다
        ok, why = validate_forecast(_f(annual_avg=1358, q3=1375, q4=1365), PUB, SRC)
        self.assertTrue(ok, why)

    def test_stated_range_order(self):
        src = "연평균1,358원, 연간레인지1,400~1,450원"
        ok, why = validate_forecast(
            _f(
                annual_avg=1358,
                range_low=1400,
                range_high=1450,
                range_kind="stated",
                evidence=src,
            ),
            PUB,
            src,
        )
        self.assertFalse(ok)
        self.assertIn("range", why)

    def test_stated_range_ok(self):
        src = "연평균1,320원, 적정레인지1,210~1,410원"
        ok, why = validate_forecast(
            _f(
                annual_avg=1320,
                range_low=1210,
                range_high=1410,
                range_kind="stated",
                evidence=src,
            ),
            PUB,
            src,
        )
        self.assertTrue(ok, why)

    def test_out_of_sane_range(self):
        src = "연평균135.8원"
        ok, _ = validate_forecast(_f(annual_avg=135.8, evidence=src), PUB, src)
        self.assertFalse(ok)

    def test_target_year_window(self):
        ok_past, _ = validate_forecast(_f(annual_avg=1358, target_year=2025), PUB, SRC)
        ok_far, _ = validate_forecast(_f(annual_avg=1358, target_year=2029), PUB, SRC)
        self.assertFalse(ok_past)
        self.assertFalse(ok_far)

    def test_no_numbers_fails(self):
        ok, _ = validate_forecast(_f(), PUB, SRC)
        self.assertFalse(ok)


class TestFillRange(unittest.TestCase):
    def test_from_quarters(self):
        out = fill_range(_f(annual_avg=1358, q1=1330, q3=1375, q4=1365))
        self.assertEqual(out["range_low"], 1330)
        self.assertEqual(out["range_high"], 1375)
        self.assertEqual(out["range_kind"], "quarterly")

    def test_stated_kept(self):
        out = fill_range(
            _f(range_low=1210, range_high=1410, range_kind="stated", q1=1300, q2=1350)
        )
        self.assertEqual((out["range_low"], out["range_high"]), (1210, 1410))
        self.assertEqual(out["range_kind"], "stated")

    def test_single_quarter_no_range(self):
        out = fill_range(_f(annual_avg=1358, q1=1330))
        self.assertIsNone(out["range_low"])
        self.assertIsNone(out["range_high"])
        self.assertIsNone(out["range_kind"])


class TestParseResponse(unittest.TestCase):
    def test_fenced_json(self):
        raw = '```json\n{"forecasts": [{"target_year": 2027, "annual_avg": 1358}]}\n```'
        out = parse_response(raw)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["annual_avg"], 1358)

    def test_empty_is_list(self):
        self.assertEqual(parse_response('{"forecasts": []}'), [])

    def test_broken_is_none(self):
        self.assertIsNone(parse_response("죄송합니다 {forecasts"))
        self.assertIsNone(parse_response('{"other": 1}'))


class TestBuildRows(unittest.TestCase):
    def test_two_years_two_rows(self):
        meta = {
            "broker": "하나증권",
            "published_at": PUB,
            "naver_research_id": 14062,
            "report_title": "[2027년 환율 전망]",
            "pdf_url": "https://stock.pstatic.net/x.pdf",
            "model": "claude-haiku-test",
        }
        rows = build_rows(
            [_f(target_year=2026, annual_avg=1432), _f(target_year=2027, annual_avg=1358)],
            meta,
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual({r["target_year"] for r in rows}, {2026, 2027})
        self.assertTrue(all(r["pair"] == "USDKRW" for r in rows))
        self.assertEqual(rows[0]["published_at"], "2026-11-25")
        self.assertEqual(rows[0]["naver_research_id"], 14062)


def _pdf(pages: list[str]) -> bytes:
    import fitz

    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        y = 40
        for line in text.split("\n"):
            page.insert_text((40, y), line, fontname="korea", fontsize=8)
            y += 10
    return doc.tobytes()


class FrontTextTest(unittest.TestCase):
    # iM증권 13879(2026-10-06) 80쪽 실물 — 「연평균」 없이 「평균환율」 로만 적혔다
    FX_PAGE = "27년달러-원환율밴드는1,200원~1,450원, 평균환율은1,280원전망"

    def test_fx_page_beyond_front_without_yeonpyeonggyun(self):
        pages = ["앞쪽" * 20] * 10 + [self.FX_PAGE]
        self.assertIn("1,280", front_text(_pdf(pages)))

    def test_fx_page_wins_over_generic_forecast_pages(self):
        # 다른 지표의 「연평균」 쪽이 뒤쪽 한도를 먼저 채워도 원/달러 쪽이 밀려나지 않는다
        filler = "\n".join(["수출증가율연평균3.1% 전망치"] * 70)
        pages = ["앞쪽"] * 8 + [filler] * 12 + [self.FX_PAGE]
        self.assertIn("1,280", front_text(_pdf(pages), extra_chars=4000))


if __name__ == "__main__":
    unittest.main()
