#!/usr/bin/env python
"""네이버 리서치 「경제분석」 → 기관별 원/달러 연간 전망 → fx_forecasts 적재.

계획 = docs/plans/2026-12-08-fx-forecast_최초지시.md (확정 결정 D1~D10 · 구현 계획 Task 3)

플로우:
  1. 경제분석 목록을 날짜 하한(--since)까지 넘긴다
  2. 제목 핵심어로 후보를 고른다(`is_candidate_title`) — 이미 읽은 리포트(scans)는 건너뛴다
  3. 상세 → PDF(없으면 상세 본문) → 앞쪽 글 → 하이쿠 → 근거 대조 → 통과분만 적재
  4. 읽은 결과를 fx_forecast_scans 에 남긴다(error 는 다음 실행에서 attempts < 3 까지 다시 읽는다)

🔴 함정 1 — 네이버·pstatic 의 401·403·429 는 「차단」 신호다. 재시도하지 않고 즉시 exit 4
   (전역 규칙: 외부 사이트를 긁을 때 차단 신호면 멈춘다 · 우회 금지).
🔴 함정 2 — 하이쿠의 정상 빈 결과([])와 깨진 응답(None)을 섞지 말 것. 깨진 응답을 「none」 으로
   적으면 그 리포트를 영영 다시 안 읽는다.
🔴 함정 3 — 쓰기 순서: fx_forecasts 먼저, 성공한 뒤에만 scans. 거꾸로면 적재 실패한 리포트가
   「읽음」 으로 남는다. 재추출 때는 이번 결과에 없는 대상 연도의 옛 행을 지운다(낡은 오독 제거).
🔴 함정 4 — 신한투자증권은 첨부 자리에 PDF 가 아니라 자사 사이트 팝업 주소를 건다
   (docs/gotchas-data-collection.md 「5. 증권사가 PDF 를 안 올리면」). 그래서 PDF 는
   stock.pstatic.net 주소일 때만 받고, 아니면 네이버 상세 본문을 원문으로 쓴다(남의 사이트를 긁지 않는다).

플래그:
  --since YYYY-MM-DD  목록 날짜 하한(기본 = scans 의 최신 발표일 − 14일, 비었으면 오늘 − 120일)
  --ids 14062,14003   목록을 건너뛰고 그 리포트만(시험·재처리 — scans 기록 무시)
  --limit N           하이쿠 호출 상한
  --dry-run           DB 에 쓰지 않는다
  --dump DIR          리포트별 {id}.txt(하이쿠에 준 글)·{id}.json(응답) + titles.tsv(목록 전체 제목)

종료 코드:
  0 정상(신규 0건 포함) · 2 DB 쓰기 실패 · 3 목록 구조 변경 · 4 네이버 차단 신호(401·403·429)
  5 일부만 처리(읽은 리포트 전부 실패 · 목록을 끝까지 못 읽음 · 하이쿠 키·권한·크레딧 오류)

사용:
  PYTHONIOENCODING=utf-8 scripts/venv/Scripts/python.exe scripts/collect_fx_forecast.py --dry-run --dump <폴더>
"""
import argparse
import json
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import requests
from loguru import logger

from lib.bootstrap import init_script

init_script(__file__)

import anthropic  # noqa: E402
from anthropic import Anthropic  # noqa: E402

from lib.anthropic_models import latest_haiku  # noqa: E402
from lib.db import WriteSession, get_client  # noqa: E402
from lib.fx_forecast_extract import (  # noqa: E402
    PAIR,
    build_prompt,
    build_rows,
    drop_duplicate_years,
    finalize_forecast,
    front_text,
    is_candidate_title,
    parse_response,
    validate_forecast,
)
from lib.naver_research import (  # noqa: E402
    API_HEADERS,
    KIND_ECONOMY,
    detail_body_text,
    list_url,
    parse_detail_payload,
    parse_list_payload,
    read_url,
)
from lib.retry import with_retry  # noqa: E402

KST = ZoneInfo("Asia/Seoul")
REQUEST_DELAY = 0.35  # 네이버 예의(collect_naver_research.py 와 같은 값)
MAX_PAGES = 10
SINCE_MARGIN_DAYS = 14
DEFAULT_LOOKBACK_DAYS = 120
MAX_ATTEMPTS = 3
BLOCK_CODES = frozenset({401, 403, 429})
PDF_HOST = "stock.pstatic.net"


def resolve_model(env_value: str | None) -> str:
    """환경변수로 모델을 바꿔도 하이쿠 계열만 받는다 — 비싼 모델이 주간 실행에 조용히 붙지 않게."""
    if env_value and env_value.startswith("claude-haiku-"):
        return env_value
    if env_value:
        logger.warning(f"FX_FORECAST_MODEL={env_value} 는 하이쿠가 아니라 무시 — 최신 하이쿠를 쓴다")
    return latest_haiku()


MODEL = resolve_model(os.environ.get("FX_FORECAST_MODEL"))

EXIT_OK = 0
EXIT_WRITE_FAILED = 2
EXIT_STRUCTURE_CHANGED = 3
EXIT_BLOCKED = 4
# 일부만 했다 — 읽은 리포트가 전부 실패 · 목록을 MAX_PAGES 까지 다 못 읽음 · 하이쿠 키·권한·크레딧 오류.
# 0 으로 끝내면 GHA 가 초록이라 아무도 모른다(2026-12-08 최종 검토 — 오퍼스 7 · Codex 8·9).
EXIT_INCOMPLETE = 5


def ai_fatal(e: Exception) -> bool:
    """리포트 탓이 아니라 하이쿠 계정 탓인 오류 — 시도 횟수를 깎지 않고 실행을 멈춘다.
    리포트마다 error 로 남기면 3주 뒤 MAX_ATTEMPTS 에 닿아, 키를 고쳐도 그 리포트들은 다시 안 읽힌다."""
    if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return True
    return isinstance(e, anthropic.BadRequestError) and "credit" in str(e).lower()


class Blocked(Exception):
    """네이버·pstatic 차단 신호. `with_retry` 가 일시 오류로 보지 않아 곧바로 올라온다."""


class StructureChanged(Exception):
    pass


def _get(url: str, label: str, as_json: bool = True):
    def _once():
        r = requests.get(url, headers=API_HEADERS, timeout=30)
        if r.status_code in BLOCK_CODES:
            raise Blocked(f"HTTP {r.status_code} — {label}")
        r.raise_for_status()
        if not as_json:
            return r.content
        try:
            return r.json()
        except ValueError as e:  # 200 인데 HTML(점검 안내 등) — 구조 변경으로 본다(Codex 9)
            raise StructureChanged(f"{label} 응답이 JSON 아님: {e}") from e

    time.sleep(REQUEST_DELAY)
    return with_retry(_once, _label=label)


def _today() -> date:
    return datetime.now(KST).date()


def _ymd(text: str | None) -> date | None:
    """상세 응답 writeDate 는 시간대 없는 "YYYY-MM-DD"(2026-12-08 실측) — 앞 10자만 읽는다."""
    try:
        return date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


def load_scans(client) -> dict[int, dict]:
    out: dict[int, dict] = {}
    offset = 0
    while True:
        rows = (
            client.table("fx_forecast_scans")
            .select("naver_research_id, result, attempts, published_at")
            .order("naver_research_id")
            .range(offset, offset + 999)
            .execute()
            .data
        )
        for r in rows:
            out[r["naver_research_id"]] = r
        if len(rows) < 1000:
            return out
        offset += 1000


def default_since(scans: dict[int, dict]) -> date:
    dates = [_ymd(r.get("published_at")) for r in scans.values()]
    dates = [d for d in dates if d]
    if dates:
        return max(dates) - timedelta(days=SINCE_MARGIN_DAYS)
    return _today() - timedelta(days=DEFAULT_LOOKBACK_DAYS)


def collect_list(since: date) -> tuple[list[dict], bool]:
    """(목록 행, truncated). 응답이 JSON 배열이 아니면 쪽 번호와 무관하게 구조 변경."""
    rows: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        payload = _get(list_url(KIND_ECONOMY, page), f"economy 목록 {page}쪽")
        if not isinstance(payload, list):
            raise StructureChanged(f"{page}쪽 응답이 배열이 아님")
        if not payload:
            return rows, False
        parsed = parse_list_payload(payload, KIND_ECONOMY)
        if not parsed:
            raise StructureChanged(f"{page}쪽 {len(payload)}건을 하나도 못 읽음")
        rows.extend(parsed)
        dated = [r["published_at"] for r in parsed if r["published_at"]]
        if dated and min(dated) < since:
            kept = [r for r in rows if not r["published_at"] or r["published_at"] >= since]
            return kept, False
    return rows, True


def meta_from_detail(nid: int, payload, list_row: dict | None) -> dict:
    content = (payload.get("researchContent") or {}) if isinstance(payload, dict) else {}
    d = parse_detail_payload(payload)
    lr = list_row or {}
    return {
        "naver_research_id": nid,
        "report_title": lr.get("title") or d["title"] or "",
        "broker": lr.get("broker") or (content.get("brokerName") or "").strip() or None,
        "published_at": lr.get("published_at") or _ymd(content.get("writeDate")),
        "pdf_url": d["pdf_url"],
        "model": MODEL,
    }


def report_text(nid: int, detail, pdf_url: str | None) -> str:
    """PDF(pstatic 일 때만) 앞쪽 글, 아니면 네이버 상세 본문."""
    if pdf_url and urlparse(pdf_url).hostname == PDF_HOST:
        blob = _get(pdf_url, f"PDF {nid}", as_json=False)
        text = front_text(blob)
        if text.strip():
            return text
    return detail_body_text(detail)


def extract(ai: Anthropic, nid: int, list_row: dict | None, dump: Path | None) -> dict:
    """리포트 한 편 → {status, note, rows, meta}. 차단 신호(Blocked)는 그대로 올린다."""
    detail = _get(read_url(KIND_ECONOMY, nid), f"economy 상세 {nid}")
    meta = meta_from_detail(nid, detail, list_row)
    text = report_text(nid, detail, meta["pdf_url"])
    if not text.strip():
        return {"status": "none", "note": "no_text", "rows": [], "meta": meta}
    if not meta["broker"] or not meta["published_at"]:
        return {"status": "rejected", "note": "no_meta", "rows": [], "meta": meta}

    prompt = build_prompt(text, meta["report_title"], meta["published_at"])
    msg = ai.messages.create(
        model=MODEL,
        max_tokens=16000,  # 하이쿠 5.5+ 는 생각(thinking) 몫도 이 한도를 쓴다
        messages=[{"role": "user", "content": prompt}],
    )
    raw = "".join(b.text for b in msg.content if b.type == "text")
    forecasts = parse_response(raw)
    if dump:
        (dump / f"{nid}.txt").write_text(text, encoding="utf-8")
        dumped = {"meta": {**meta, "published_at": str(meta["published_at"])}, "raw": raw, "parsed": forecasts}
        (dump / f"{nid}.json").write_text(json.dumps(dumped, ensure_ascii=False, indent=2), encoding="utf-8")
    if forecasts is None:
        return {"status": "error", "note": "bad_json", "rows": [], "meta": meta}

    passed, reasons = [], []
    for f in forecasts:
        ok, why = validate_forecast(f, meta["published_at"], text)
        if not ok:
            reasons.append(f"{f.get('target_year')}: {why}")
            continue
        final = finalize_forecast(f, meta["published_at"])
        if final is None:
            reasons.append(f"{f.get('target_year')}: 지난 분기를 비우니 카드에 쓸 수가 없음")
            continue
        passed.append(final)
    passed, dup_reasons = drop_duplicate_years(passed)
    reasons += dup_reasons
    rows = build_rows(passed, meta)
    if rows:
        status = "found"
    elif not forecasts:
        status = "none"
    else:
        status = "rejected"
    note = "; ".join(reasons)[:500] or (f"text_chars={len(text)}" if status == "none" else None)
    return {"status": status, "note": note, "rows": rows, "meta": meta}


def write_result(w: WriteSession, res: dict, prev: dict | None) -> None:
    """fx_forecasts 먼저(upsert → 낡은 연도 삭제), 그다음 scans.
    적재를 먼저 한다 — 삭제 뒤 적재가 실패하면 그 리포트의 전망이 통째로 사라진다(Codex 7).
    삭제가 실패하면 낡은 연도 줄이 남을 뿐이고 scans 가 안 남아 다음 실행이 다시 읽는다."""
    nid = res["meta"]["naver_research_id"]
    if res["status"] != "error":
        if res["rows"]:
            w.table("fx_forecasts").upsert(
                res["rows"], on_conflict="naver_research_id,pair,target_year"
            ).execute()
        keep_years = [r["target_year"] for r in res["rows"]]
        q = w.table("fx_forecasts").delete().eq("naver_research_id", nid).eq("pair", PAIR)
        if keep_years:
            q = q.not_.in_("target_year", keep_years)
        q.execute()
    pub = res["meta"].get("published_at")
    w.table("fx_forecast_scans").upsert(
        {
            "naver_research_id": nid,
            "title": res["meta"].get("report_title"),
            "broker": res["meta"].get("broker"),
            "published_at": pub.isoformat() if isinstance(pub, date) else pub,
            "result": res["status"],
            "note": res["note"],
            "attempts": (prev or {}).get("attempts", 0) + 1,
            "scanned_at": datetime.now(KST).isoformat(),
        },
        on_conflict="naver_research_id",
    ).execute()


def pick_targets(rows: list[dict], scans: dict[int, dict]) -> list[tuple[int, dict | None]]:
    """후보 중 안 읽은 것 + error(attempts < 3). 목록 밖으로 밀려난 error 도 다시 읽는다."""

    def retryable(nid: int) -> bool:
        s = scans.get(nid)
        return s is None or (s["result"] == "error" and s.get("attempts", 0) < MAX_ATTEMPTS)

    cands = [r for r in rows if is_candidate_title(r["title"])]
    seen = {r["naver_nid"] for r in cands}
    targets: list[tuple[int, dict | None]] = [(r["naver_nid"], r) for r in cands if retryable(r["naver_nid"])]
    targets += [(nid, None) for nid in scans if nid not in seen and scans[nid]["result"] == "error" and retryable(nid)]
    return targets


def main() -> int:
    ap = argparse.ArgumentParser(description="네이버 경제분석 → 원/달러 연간 전망 적재")
    ap.add_argument("--since", type=date.fromisoformat)
    ap.add_argument("--ids", type=lambda s: [int(x) for x in s.split(",") if x.strip()])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--dump", type=Path)
    args = ap.parse_args()

    if args.dump:
        args.dump.mkdir(parents=True, exist_ok=True)

    client = get_client()
    scans = load_scans(client)
    summary = {"candidates": 0, "read": 0, "found_rows": 0, "none": 0, "rejected": 0, "errors": 0, "truncated": False}

    try:
        if args.ids:
            targets: list[tuple[int, dict | None]] = [(i, None) for i in args.ids]
        else:
            since = args.since or default_since(scans)
            logger.info(f"목록 하한 {since}")
            rows, summary["truncated"] = collect_list(since)
            if args.dump:
                lines = ["id\tdate\tbroker\tcandidate\ttitle"] + [
                    f"{r['naver_nid']}\t{r['published_at']}\t{r['broker']}\t{int(is_candidate_title(r['title']))}\t{r['title']}"
                    for r in rows
                ]
                (args.dump / "titles.tsv").write_text("\n".join(lines), encoding="utf-8")
            summary["candidates"] = sum(1 for r in rows if is_candidate_title(r["title"]))
            targets = pick_targets(rows, scans)
    except StructureChanged as e:
        logger.error(f"목록 구조 변경 — {e}")
        print(json.dumps({**summary, "error": str(e)}, ensure_ascii=False))
        return EXIT_STRUCTURE_CHANGED
    except Blocked as e:
        logger.error(f"차단 신호 — 즉시 중단: {e}")
        print(json.dumps({**summary, "blocked": str(e)}, ensure_ascii=False))
        return EXIT_BLOCKED

    if args.limit is not None:
        targets = targets[: args.limit]
    logger.info(f"읽을 리포트 {len(targets)}편 (모델 {MODEL})")

    ai = Anthropic()
    write_failed = False
    with WriteSession() as w:
        for nid, list_row in targets:
            try:
                res = extract(ai, nid, list_row, args.dump)
            except Blocked as e:
                # 우회하지 않고 멈추되, 그 리포트의 시도 횟수는 깎는다 — 영구 403 파일 하나가
                # 매주 같은 자리에서 수집 전체를 멈추지 않게(MAX_ATTEMPTS 뒤엔 건너뛴다)
                logger.error(f"차단 신호 — 즉시 중단: {e}")
                if not args.dry_run:
                    lr, prev = list_row or {}, scans.get(nid) or {}
                    blocked = {
                        "status": "error",
                        "note": f"차단: {e}"[:300],
                        "rows": [],
                        "meta": {
                            "naver_research_id": nid,
                            "report_title": lr.get("title") or prev.get("title"),
                            "broker": lr.get("broker") or prev.get("broker"),
                            "published_at": lr.get("published_at") or prev.get("published_at"),
                        },
                    }
                    try:
                        write_result(w, blocked, scans.get(nid))
                    except Exception as we:
                        logger.error(f"{nid} 차단 기록 실패: {we}")
                print(json.dumps({**summary, "blocked": str(e)}, ensure_ascii=False))
                return EXIT_BLOCKED
            except Exception as e:  # 네트워크·PDF·API 실패 → error 로 남겨 다음에 다시
                if ai_fatal(e):
                    logger.error(f"하이쿠 계정 오류 — 기록 없이 중단(키·크레딧 확인): {e}")
                    print(json.dumps({**summary, "ai_error": str(e)[:300]}, ensure_ascii=False))
                    return EXIT_INCOMPLETE
                logger.warning(f"{nid} 실패: {e}")
                # 목록 밖 error 를 다시 읽다 실패하면 list_row 가 없다 — 앞서 남긴 scans 메타를 그대로 쓴다
                lr = list_row or {}
                prev = scans.get(nid) or {}
                res = {
                    "status": "error",
                    "note": str(e)[:300],
                    "rows": [],
                    "meta": {
                        "naver_research_id": nid,
                        "report_title": lr.get("title") or prev.get("title"),
                        "broker": lr.get("broker") or prev.get("broker"),
                        "published_at": lr.get("published_at") or prev.get("published_at"),
                    },
                }
            summary["read"] += 1
            if res["status"] != "found":
                summary[{"none": "none", "rejected": "rejected", "error": "errors"}[res["status"]]] += 1
            logger.info(f"{nid} {res['meta'].get('broker')} → {res['status']} {res['note'] or ''}")
            if not args.dry_run:
                try:
                    write_result(w, res, scans.get(nid))
                except Exception as e:
                    logger.error(f"{nid} DB 쓰기 실패: {e}")
                    write_failed = True
                    continue
            if res["status"] == "found":  # 쓰기가 성공한(또는 dry-run) 행만 센다
                summary["found_rows"] += len(res["rows"])

    print(json.dumps(summary, ensure_ascii=False))
    if write_failed:
        return EXIT_WRITE_FAILED
    if summary["truncated"] or (summary["read"] and summary["errors"] == summary["read"]):
        logger.error("일부만 처리 — 목록을 끝까지 못 읽었거나 읽은 리포트가 전부 실패")
        return EXIT_INCOMPLETE
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
