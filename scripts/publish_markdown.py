"""이미 쓴 마크다운 한 편을 보고서(posts)로 게시한다 — report.md §2-B·§2-C 의 공용 스크립트.

회차마다 `scripts/_*` 임시 스크립트를 새로 짜던 일을 한 벌로 묶었다(2026-12-07 · 첫 소비처 =
agents 레포 키움 웹의 「머스크 경영 조언」 게시 버튼). 쓰기 키는 이 레포 밖으로 나가지 않는다 —
다른 레포는 이 스크립트를 자식 프로세스로 부르고 stdout 마지막 줄의 JSON 만 읽는다.

중복 가드 (report.md §2-B)
  - 새로 올릴 때(`--update-id` 없음): 같은 제목이 이미 있으면 멈춘다(error duplicate-title + 그 id).
  - 고칠 때(`--update-id N`): id 와 제목이 함께 맞는 행이 정확히 1건일 때만 UPDATE 한다.

출력: 사람용 줄 다음 **마지막 줄에 JSON 한 줄**. 본문은 찍지 않는다(사외비일 수 있다).
  성공 {"ok":true,"action":"insert|update","id":N,"dry_run":bool,"revalidated":{...}}
  실패 {"ok":false,"error":"..."}  (종료코드 2 = 입력·가드, 1 = DB 오류)

사용:
  scripts/venv/Scripts/python.exe scripts/publish_markdown.py --md-file 본문.md --title 제목 \
    --source-name 출처 --category 경영 --date 2026-12-07 [--update-id N] [--confidential] [--prod] [--dry-run]
    --prod    : 프로덕션 캐시까지 무효화(NEXT_REVALIDATE_PROD_URL)
    --dry-run : 중복 가드까지만 확인하고 쓰기·무효화를 하지 않는다
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def utc_midnight(day: str) -> str:
  """'YYYY-MM-DD' → UTC 자정. 모양이 틀리거나 없는 날짜면 ValueError(report.md §1)."""
  parsed = date.fromisoformat(day)
  if parsed.isoformat() != day:
    raise ValueError(f"날짜 모양이 YYYY-MM-DD 가 아니다: {day}")
  return f"{day}T00:00:00Z"


def plan_write(found_rows: list[dict], update_id: int | None, title: str) -> dict:
  """같은 제목으로 찾은 행들과 --update-id 로 무엇을 할지 정한다(DB 를 건드리지 않는다)."""
  if update_id is None:
    if found_rows:
      return {"action": "error", "error": "duplicate-title", "id": found_rows[0]["id"]}
    return {"action": "insert"}
  matched = [r for r in found_rows if r["id"] == update_id]
  if len(matched) != 1:
    return {"action": "error", "error": "update-target-mismatch"}
  return {"action": "update", "id": update_id}


def build_row(
  title: str, source_name: str, category: str, day: str, content: str, confidential: bool
) -> dict:
  """posts 한 행. 직접 작성이라 status=completed, 원문 URL 은 없다(report.md §2-B)."""
  return {
    "source_type": "report",
    "status": "completed",
    "title": title,
    "source_name": source_name,
    "source_url": None,
    "category": category,
    "source_published_at": utc_midnight(day),
    "content": content,
    "is_confidential": confidential,
  }


def _emit(payload: dict) -> None:
  print(json.dumps(payload, ensure_ascii=False))


def _parse_args() -> argparse.Namespace:
  ap = argparse.ArgumentParser(description="마크다운 한 편을 보고서로 게시")
  ap.add_argument("--md-file", required=True)
  ap.add_argument("--title", required=True)
  ap.add_argument("--source-name", required=True)
  ap.add_argument("--category", required=True)
  ap.add_argument("--date", required=True, help="원문 작성일 YYYY-MM-DD")
  ap.add_argument("--update-id", type=int, default=None)
  ap.add_argument("--confidential", action="store_true", help="사외비(is_confidential=true)")
  ap.add_argument("--prod", action="store_true", help="프로덕션 캐시도 무효화")
  ap.add_argument("--dry-run", action="store_true", help="쓰기·무효화 없이 가드만 확인")
  return ap.parse_args()


def _read_row(args: argparse.Namespace) -> dict | None:
  title = args.title.strip()
  if not title:
    _emit({"ok": False, "error": "empty-title"})
    return None
  try:
    content = Path(args.md_file).read_text(encoding="utf-8")
  except OSError as e:
    _emit({"ok": False, "error": f"md-file-unreadable: {e.__class__.__name__}"})
    return None
  if not content.strip():
    _emit({"ok": False, "error": "empty-content"})
    return None
  try:
    return build_row(title, args.source_name, args.category, args.date, content, args.confidential)
  except ValueError as e:
    _emit({"ok": False, "error": f"bad-date: {e}"})
    return None


def _write(row: dict, plan: dict) -> int:
  from lib.db import WriteSession  # noqa: PLC0415 — import 할 때 DB 를 건드리지 않으려고 안에서 부른다

  with WriteSession() as w:
    if plan["action"] == "update":
      res = w.table("posts").update(row).eq("id", plan["id"]).eq("title", row["title"]).execute()
      if len(res.data or []) != 1:
        raise RuntimeError(f"UPDATE 대상이 1건이 아니다({len(res.data or [])}건)")
      return plan["id"]
    res = w.table("posts").insert(row).execute()
    return res.data[0]["id"]


def main() -> int:
  args = _parse_args()
  row = _read_row(args)
  if row is None:
    return 2

  sys.path.insert(0, str(Path(__file__).parent))
  from lib.bootstrap import init_script  # noqa: PLC0415

  init_script(__file__)
  from lib.db import get_client  # noqa: PLC0415
  from lib.revalidate import revalidate_tags, revalidate_tags_prod  # noqa: PLC0415

  try:
    found = get_client().table("posts").select("id").eq("title", row["title"]).execute().data or []
  except Exception as e:  # noqa: BLE001 — 네트워크·인증 경계
    _emit({"ok": False, "error": f"db-read-failed: {e.__class__.__name__}"})
    return 1

  plan = plan_write(found, args.update_id, row["title"])
  if plan["action"] == "error":
    _emit({"ok": False, **{k: v for k, v in plan.items() if k != "action"}})
    return 2

  if args.dry_run:
    print(f"[dry-run] {plan['action']} · 본문 {len(row['content']):,}자 · 사외비={row['is_confidential']}")
    _emit({"ok": True, "action": plan["action"], "id": plan.get("id"), "dry_run": True, "revalidated": {}})
    return 0

  try:
    post_id = _write(row, plan)
  except Exception as e:  # noqa: BLE001 — DB 쓰기 경계
    _emit({"ok": False, "error": f"db-write-failed: {e}"})
    return 1

  tags = ["posts", f"post:{post_id}"]
  revalidated = {"default": revalidate_tags(tags)}
  if args.prod:
    revalidated["prod"] = revalidate_tags_prod(tags)

  print(f"{plan['action']} posts id={post_id} · 본문 {len(row['content']):,}자 · 사외비={row['is_confidential']}")
  _emit({"ok": True, "action": plan["action"], "id": post_id, "dry_run": False, "revalidated": revalidated})
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
