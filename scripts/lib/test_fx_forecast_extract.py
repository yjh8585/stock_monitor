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
    build_prompt,
    build_rows,
    drop_past_quarters,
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


class TestTableRowEvidence(unittest.TestCase):
    """근거가 표 한 행(칸이 공백·줄바꿈으로만 갈린 숫자 나열)일 때.

    실물 = 2026-12-08 로컬 적재 덤프(하이쿠에 준 글 그대로). 공백을 먼저 지우고 숫자를 자르면
    「1,364.41,422.0…」 처럼 이웃 칸이 붙어 「1,364.41」 같은 없는 수가 생기고 진짜 칸 값은 사라진다.
    """

    # 신한 14000 연간표(원/달러 평균 행) — 마지막 두 칸이 2026F·2027F
    SHINHAN_SRC = (
        "원/달러 \n(평균) \n 1,180.0   1,144.7   1,292.2   1,305.9   1,364.4   1,422.0   1,422.7   1,330.0  "
    )
    SHINHAN_EV = "원/달러 (평균) 1,180.0 1,144.7 1,292.2 1,305.9 1,364.4 1,422.0 1,422.7 1,330.0"
    SHINHAN_PUB = date(2026, 11, 9)

    # iM증권 13879 83쪽 전망표(칸마다 줄바꿈) + 80쪽 문장
    IM_TABLE = (
        "원/달러환율\n(평균,원)\n1501.9 \n1423.4 \n1335.0 \n1430.0 \n1280.0 \n1265.0 \n1275.0 \n1290.0 \n1280.0 "
    )
    IM_SENT = "– 27년달러-원환율밴드는1,200원~1,450원, 평균환율은1,280원전망"
    IM_EV = (
        "27년달러-원환율밴드는1,200원~1,450원, 평균환율은1,280원전망 | "
        "원/달러환율(평균,원)1501.9 1423.4 1335.0 1430.0 1280.0 1265.0 1275.0 1290.0 1280.0"
    )
    IM_PUB = date(2026, 10, 6)

    def test_shinhan_row_decimal_cell_passes(self):
        ok, why = validate_forecast(
            _f(target_year=2026, annual_avg=1422.7, evidence=self.SHINHAN_EV),
            self.SHINHAN_PUB,
            self.SHINHAN_SRC,
        )
        self.assertTrue(ok, why)

    def test_shinhan_row_last_cell_passes(self):
        ok, why = validate_forecast(
            _f(target_year=2027, annual_avg=1330.0, evidence=self.SHINHAN_EV),
            self.SHINHAN_PUB,
            self.SHINHAN_SRC,
        )
        self.assertTrue(ok, why)

    def test_im_table_and_sentence_pass(self):
        ok, why = validate_forecast(
            _f(
                target_year=2027,
                annual_avg=1280,
                range_low=1200,
                range_high=1450,
                range_kind="stated",
                q1=1280,
                q2=1265,
                q3=1275,
                q4=1290,
                evidence=self.IM_EV,
            ),
            self.IM_PUB,
            self.IM_SENT + "\n" + self.IM_TABLE,
        )
        self.assertTrue(ok, why)

    def test_row_still_rejects_number_not_in_row(self):
        # 표 행에 없는 수(1,385)·칸 값과 소수부만 다른 수(1,422.5)는 여전히 걸려야 한다
        for v in (1385, 1422.5):
            ok, why = validate_forecast(
                _f(target_year=2026, annual_avg=v, evidence=self.SHINHAN_EV),
                self.SHINHAN_PUB,
                self.SHINHAN_SRC,
            )
            self.assertFalse(ok, v)
            self.assertIn("annual_avg", why)

    def test_row_rejects_merged_neighbor_cells(self):
        # 이웃 칸을 붙여 만든 가짜 수(1,364.41)가 통과하면 안 된다
        ok, _ = validate_forecast(
            _f(target_year=2026, annual_avg=1364.41, evidence=self.SHINHAN_EV),
            self.SHINHAN_PUB,
            self.SHINHAN_SRC,
        )
        self.assertFalse(ok)

    def test_truncated_row_is_not_verbatim(self):
        # 신한 13999 실물: 하이쿠가 앞 칸 4개를 빼고 옮긴 행 — 원문 그대로가 아니니 걸려야 맞다
        truncated = "원/달러 (평균) 1,364.4 1,422.0 1,422.7 1,330.0"
        ok, why = validate_forecast(
            _f(target_year=2026, annual_avg=1422.7, evidence=truncated),
            self.SHINHAN_PUB,
            self.SHINHAN_SRC,
        )
        self.assertFalse(ok)
        self.assertIn("evidence", why)


class TestBulletGlyph(unittest.TestCase):
    """PDF 글머리 기호가 글꼴 전용 문자(사용자 정의 영역 U+F09E)로 추출되는 경우.

    실물 = 신한 13999(2026-11-09) 재처리 덤프. 하이쿠는 이 기호를 옮기지 않으므로
    원문에서 이 기호가 두 문장 사이에 끼면 근거가 「원문에 없음」으로 걸렸다.
    """

    SRC = (
        "원/달러 환율 \n1,300~1,420원 \n1,330원 \n \n\uf09e 1분기 성과급·법인세 관련 기업 환전과  \n"
        "한국은행 금리 인상이 겹치며 1,300원  \n내외에서 원화 강세 정점  \n"
        "\uf09e 하반기 한미 이익 모멘텀 역전에 미국으로 \n자금 이동, 연말 1,390원까지 반등 "
    )
    EV = (
        "원/달러 환율 1,300~1,420원 1,330원 1분기 성과급·법인세 관련 기업 환전과 "
        "한국은행 금리 인상이 겹치며 1,300원 내외에서 원화 강세 정점"
    )
    PUB = date(2026, 11, 9)

    def test_bullet_glyph_dropped_by_model_passes(self):
        ok, why = validate_forecast(
            _f(
                target_year=2027,
                annual_avg=1330,
                range_low=1300,
                range_high=1420,
                range_kind="stated",
                evidence=self.EV,
            ),
            self.PUB,
            self.SRC,
        )
        self.assertTrue(ok, why)

    def test_bullet_glyph_does_not_hide_changed_number(self):
        # 기호를 지워도 근거의 숫자를 바꾼 문장(1,330 → 1,350)은 여전히 원문에 없다
        fake = self.EV.replace("1,330원", "1,350원")
        ok, why = validate_forecast(
            _f(target_year=2027, annual_avg=1350, evidence=fake), self.PUB, self.SRC
        )
        self.assertFalse(ok)
        self.assertIn("evidence", why)


class TestPrompt(unittest.TestCase):
    def test_table_row_must_be_copied_whole(self):
        # 13999 에서 하이쿠가 표 행의 앞 칸을 빼고 옮겨 근거 대조에 걸렸다 — 지시문에 못 박는다
        p = build_prompt("본문", "제목", PUB)
        self.assertIn("칸을 건너뛰거나 일부만 고르지 않는다", p)
        self.assertIn("글자 그대로", p)  # 기존 규칙은 남아 있어야 한다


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


class DropPastQuartersTest(unittest.TestCase):
    # 신한 14000(2026-11-09) 분기표 — 2026 1Q~3Q 는 발표일 전에 끝난 실적이다
    def test_current_year_past_quarters_are_dropped(self):
        f = _f(target_year=2026, annual_avg=1422.7, q1=1467.5, q2=1495.0, q3=1418.3, q4=1310.0)
        out = drop_past_quarters(f, date(2026, 11, 9))
        self.assertEqual([out[k] for k in ("q1", "q2", "q3", "q4")], [None, None, None, 1310.0])
        self.assertEqual(out["annual_avg"], 1422.7)

    def test_quarter_ending_on_publication_day_is_kept(self):
        out = drop_past_quarters(_f(target_year=2026, q3=1418.3, q4=1310), date(2026, 9, 30))
        self.assertEqual(out["q3"], 1418.3)

    def test_next_year_untouched(self):
        f = _f(target_year=2027, q1=1300, q2=1310, q3=1340, q4=1370)
        self.assertEqual(drop_past_quarters(f, date(2026, 11, 9)), f)

    def test_filled_range_then_uses_only_remaining_quarters(self):
        f = _f(target_year=2026, q1=1467.5, q2=1495.0, q3=1418.3, q4=1310.0)
        out = fill_range(drop_past_quarters(f, date(2026, 11, 9)))
        self.assertEqual((out["range_low"], out["range_high"], out["range_kind"]), (None, None, None))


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
