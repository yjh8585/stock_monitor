#!/usr/bin/env python
"""fx_forecasts 검사기 — 적재된 원/달러 전망이 근거와 맞는지 다시 본다.

계획 = docs/plans/2026-12-08-fx-forecast_최초지시.md (Task 4)

기본 실행: DB 의 fx_forecasts 전 행을 `validate_forecast` 로 다시 검사한다.
  원문 PDF 는 DB 에 없으므로 「근거 문장 안의 숫자 일치 · 값 범위 · 범위 순서 · 대상 연도」만 본다
  (근거가 원문에 있는지는 수집 때 이미 대조했다). 범위가 분기 평균으로 채워진 행(quarterly)은
  범위 칸을 빼고 본다 — 그 범위는 근거에 적힌 수가 아니라 분기값의 최저~최고다.
--golden: 정답표(scripts/lib/fixtures/fx_forecast_golden.json)에 «적힌 researchId 만» DB 와 맞댄다.
  정답표 = 로컬 시험(Task 5)에서 사람이 PDF 원문을 직접 읽어 적은 값.

🔴 본 검사 전에 자기 검사를 한다 — 걸려야 할 표본이 안 걸리거나 걸리면 안 될 표본이 걸리면
   검사기가 죽은 것이다(「위반 0건」 과 「검사가 죽음」 은 화면에서 똑같아 보인다).

종료 코드: 0 위반 없음 · 1 위반 있음(또는 정답표와 차이) · 2 자기 검사 실패
사용:
  PYTHONIOENCODING=utf-8 scripts/venv/Scripts/python.exe scripts/verify_fx_forecast.py [--golden]
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

from lib.bootstrap import init_script

init_script(__file__)

from lib.db import get_client  # noqa: E402
from lib.fx_forecast_extract import past_quarter_keys, validate_forecast  # noqa: E402

GOLDEN = Path(__file__).parent / "lib" / "fixtures" / "fx_forecast_golden.json"
FIELDS = ("annual_avg", "range_low", "range_high", "range_kind", "q1", "q2", "q3", "q4")

# 하나증권 「[2027년 환율 전망]」(14062) 4쪽 실물
_SRC = (
    "2027년달러-원은연평균1,358원전망. 분기평균기준1분기1,330원에서3분기1,375원까지"
    "상승한뒤4분기1,365원으로소폭하락전망"
)
MUST_PASS = [
    {"target_year": 2027, "annual_avg": 1358, "q1": 1330, "q3": 1375, "q4": 1365, "evidence": _SRC},
    # 근거 문장에 「달러」 가 없는 실물(14062 2026) — 원문이 없는 검사기에선 앞쪽 표지를 못 본다
    {"target_year": 2026, "annual_avg": 1432, "evidence": "연평균은2026년전망치1,432원보다낮겠으나"},
]
MUST_FAIL = [
    {"target_year": 2027, "annual_avg": 1385, "evidence": _SRC},  # 근거에 없는 수
    {"target_year": 2027, "annual_avg": 1358.9, "evidence": _SRC},  # 정수부만 같은 수
    {"target_year": 2025, "annual_avg": 1358, "evidence": _SRC},  # 대상 연도 범위 밖
    {"target_year": 2027, "annual_avg": 1620, "evidence": "유로-원은2027년1,620원전망"},  # 다른 통화
]
_SELF_PUB = date(2026, 11, 25)
# 행 단위 표본 — 분기로 채운 범위(quarterly)가 분기값 최저~최고와 다르면 걸려야 한다(Codex 11)
_ROW = {
    "id": 0, "broker": "표본", "naver_research_id": 0, "published_at": "2026-11-25", "target_year": 2027,
    "annual_avg": 1358, "q1": 1330, "q2": None, "q3": 1375, "q4": 1365, "evidence": _SRC,
    "range_low": 1330, "range_high": 1375, "range_kind": "quarterly",
}
ROW_MUST_PASS = [_ROW]
ROW_MUST_FAIL = [{**_ROW, "range_low": 1200, "range_high": 1600}, {**_ROW, "range_kind": "stated"}]


def self_test() -> bool:
    ok = True
    for f in MUST_PASS:
        passed, why = validate_forecast(f, _SELF_PUB, f["evidence"], source_is_evidence=True)
        if not passed:
            print(f"자기 검사 실패 — 통과해야 할 표본이 걸림: {why}")
            ok = False
    for f in MUST_FAIL:
        passed, _ = validate_forecast(f, _SELF_PUB, f["evidence"], source_is_evidence=True)
        if passed:
            print(f"자기 검사 실패 — 걸려야 할 표본이 통과: {f}")
            ok = False
    for r in ROW_MUST_PASS:
        if check_rows([r]):
            print(f"자기 검사 실패 — 통과해야 할 행이 걸림: {check_rows([r])}")
            ok = False
    for r in ROW_MUST_FAIL:
        if not check_rows([r]):
            print(f"자기 검사 실패 — 걸려야 할 행이 통과: {r}")
            ok = False
    return ok


def load_rows(client) -> list[dict]:
    rows: list[dict] = []
    offset = 0
    while True:
        page = (
            client.table("fx_forecasts")
            .select("*")
            .order("id")
            .range(offset, offset + 999)
            .execute()
            .data
        )
        rows.extend(page)
        if len(page) < 1000:
            return rows
        offset += 1000


def check_rows(rows: list[dict]) -> list[str]:
    bad = []
    for r in rows:
        f = dict(r)
        if r.get("range_kind") == "quarterly":
            f["range_low"] = f["range_high"] = None
        pub = date.fromisoformat(r["published_at"])
        passed, why = validate_forecast(f, pub, r["evidence"], source_is_evidence=True)
        if not passed:
            bad.append(f"id={r['id']} {r['broker']} {r['target_year']} (#{r['naver_research_id']}): {why}")
        if r.get("range_kind") == "quarterly":  # 분기로 채운 범위는 남은 분기값의 최저~최고여야 한다
            qs = [float(r[k]) for k in ("q1", "q2", "q3", "q4") if r.get(k) is not None]
            lo, hi = r.get("range_low"), r.get("range_high")
            if len(qs) < 2 or lo is None or hi is None or (float(lo), float(hi)) != (min(qs), max(qs)):
                bad.append(f"id={r['id']} {r['broker']} {r['target_year']} (#{r['naver_research_id']}): "
                           f"분기 범위 {lo}~{hi} ≠ 분기값 최저~최고")
        if r.get("range_kind") == "stated" and r.get("range_low") is not None:  # 분기 최저~최고가 stated 로 둔갑
            qs = [float(r[k]) for k in ("q1", "q2", "q3", "q4") if r.get(k) is not None]
            if len(qs) >= 2 and (float(r["range_low"]), float(r["range_high"])) == (min(qs), max(qs)):
                bad.append(f"id={r['id']} {r['broker']} {r['target_year']} (#{r['naver_research_id']}): "
                           "stated 범위가 분기값 최저~최고와 같음")
        past = [k for k in past_quarter_keys(r["target_year"], pub) if r.get(k) is not None]
        if past:  # 발표일 전에 끝난 분기 = 실적이라 전망 칸·분기 범위에 들어오면 안 된다
            bad.append(f"id={r['id']} {r['broker']} {r['target_year']} (#{r['naver_research_id']}): 지난 분기 값 {past}")
    return bad


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):
        return a is not None and b is not None and float(a) == float(b)
    return a == b


def compare_golden(rows: list[dict], golden: dict) -> list[str]:
    diffs = []
    by_key = {(str(r["naver_research_id"]), str(r["target_year"])): r for r in rows}
    for rid, years in golden.items():
        if rid.startswith("_"):
            continue
        for year, expect in (years or {}).items():
            got = by_key.get((rid, year))
            if got is None:
                diffs.append(f"놓침  #{rid} {year}: 정답 {expect}")
                continue
            for k in FIELDS:
                if k in expect and not _same(expect[k], got.get(k)):
                    diffs.append(f"차이  #{rid} {year} {k}: 정답 {expect[k]} / DB {got.get(k)}")
        db_years = {y for (r, y) in by_key if r == rid}
        for y in sorted(db_years - set((years or {}).keys())):
            diffs.append(f"오독 후보 #{rid} {y}: 정답표에 없는 연도")
    return diffs


def main() -> int:
    ap = argparse.ArgumentParser(description="fx_forecasts 검사기")
    ap.add_argument("--golden", action="store_true")
    args = ap.parse_args()

    if not self_test():
        return 2
    rows = load_rows(get_client())
    if args.golden:
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        diffs = compare_golden(rows, golden)
        n = sum(len(v or {}) for k, v in golden.items() if not k.startswith("_"))
        print(f"정답표 {n}줄 대조 — 차이 {len(diffs)}건")
        for d in diffs:
            print("  " + d)
        return 1 if diffs else 0
    bad = check_rows(rows)
    print(f"fx_forecasts {len(rows)}행 검사 — 위반 {len(bad)}건")
    for b in bad:
        print("  " + b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
