"""
publish_markdown.py 순수 함수 단위 시험 (DB·네트워크 없음).

실행
  cd scripts && python -m pytest tests/test_publish_markdown.py -v
"""
from __future__ import annotations

import unittest

import publish_markdown as pm


class UtcMidnightTest(unittest.TestCase):
  def test_date_becomes_utc_midnight(self):
    # report.md §1 — +09:00 이면 하루 앞당겨 보인다
    self.assertEqual(pm.utc_midnight("2026-12-07"), "2026-12-07T00:00:00Z")

  def test_impossible_date_raises(self):
    with self.assertRaises(ValueError):
      pm.utc_midnight("2026-02-30")

  def test_wrong_shape_raises(self):
    with self.assertRaises(ValueError):
      pm.utc_midnight("2026/12/07")


class PlanWriteTest(unittest.TestCase):
  def test_new_title_inserts(self):
    self.assertEqual(pm.plan_write([], None, "제목"), {"action": "insert"})

  def test_same_title_without_update_id_stops(self):
    self.assertEqual(
      pm.plan_write([{"id": 41}], None, "제목"),
      {"action": "error", "error": "duplicate-title", "id": 41},
    )

  def test_update_when_id_and_title_match(self):
    self.assertEqual(pm.plan_write([{"id": 7}], 7, "제목"), {"action": "update", "id": 7})

  def test_update_id_not_among_title_rows_stops(self):
    self.assertEqual(
      pm.plan_write([{"id": 8}], 7, "제목"),
      {"action": "error", "error": "update-target-mismatch"},
    )

  def test_update_with_no_title_rows_stops(self):
    self.assertEqual(
      pm.plan_write([], 7, "제목"),
      {"action": "error", "error": "update-target-mismatch"},
    )

  def test_update_with_duplicated_matches_stops(self):
    # 같은 id 가 두 번 잡히는 일은 없지만, 1건이 아니면 멈춘다(report.md §2-B)
    self.assertEqual(
      pm.plan_write([{"id": 7}, {"id": 7}], 7, "제목"),
      {"action": "error", "error": "update-target-mismatch"},
    )


class BuildRowTest(unittest.TestCase):
  def test_row_fields(self):
    row = pm.build_row("제목", "머스크(경영 조언)", "경영", "2026-12-07", "본문", True)
    self.assertEqual(
      row,
      {
        "source_type": "report",
        "status": "completed",
        "title": "제목",
        "source_name": "머스크(경영 조언)",
        "source_url": None,
        "category": "경영",
        "source_published_at": "2026-12-07T00:00:00Z",
        "content": "본문",
        "is_confidential": True,
      },
    )

  def test_public_flag_is_passed_through(self):
    row = pm.build_row("제목", "출처", "경영", "2026-12-07", "본문", False)
    self.assertIs(row["is_confidential"], False)


if __name__ == "__main__":
  unittest.main()
