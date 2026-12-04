"""uz_text 파서 시험 — stat.uz 본문 기간·차종 표기 · UzDaily 분류·추출 검증.

실행:
  scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_uz_text.py -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.uz_text import (  # noqa: E402
  accumulate_models,
  checked_models,
  classify_uzdaily,
  map_model,
  parse_mef_sales,
  parse_models_en,
  parse_period_en,
  statuz_models,
  statuz_total,
  uzdaily_article,
  uzdaily_stat_total,
)

TESTDATA = Path(__file__).resolve().parent / 'testdata'


class StatUzTests(unittest.TestCase):
  def test_parse_period_variants(self):
    cases = {
      'were produced in Uzbekistan between January and September 2026. This figure': (2026, 9),
      'produced in Uzbekistan in January-March 2026.': (2026, 3),
      'produced in January–October 2026, compared': (2026, 10),
      'produced in Uzbekistan in January 2026.': (2026, 1),
      'passenger cars were produced in Uzbekistan in 2025. Cobalt': (2025, 12),
    }
    for text, want in cases.items():
      self.assertEqual(parse_period_en(text), want, text)
    self.assertIsNone(parse_period_en('compared to the corresponding period of 2025'))
    # 1월에서 시작하지 않는 기간은 누계가 아니다(Codex 지적 8) — 3~10월을 1~10월로 읽으면 1~2월에 값이 생긴다
    self.assertIsNone(parse_period_en('produced in March-October 2026.'))
    self.assertIsNone(parse_period_en('produced between March and October 2026.'))
    self.assertIsNone(parse_period_en('produced in Uzbekistan in October 2026.'))

  def test_map_model_variants(self):
    self.assertEqual(map_model('Chevrolet Cobalt'), ('Chevrolet', 'Cobalt'))
    self.assertEqual(map_model('Cobalt'), ('Chevrolet', 'Cobalt'))
    for damas in ('Chevrolet Damas Move', 'Damas', 'special passenger cars', 'Specialised vehicles',
                  'Specialized passenger cars'):
      self.assertEqual(map_model(damas), ('__DAMAS__', ''), damas)
    self.assertEqual(map_model('Kia'), ('KIA', ''))
    self.assertEqual(map_model('KIA'), ('KIA', ''))
    self.assertEqual(map_model('TANK 500'), ('Tank', '500'))
    self.assertEqual(map_model('Lacetti-Gentra'), ('Chevrolet', 'Lacetti-Gentra'))
    self.assertIsNone(map_model('Uzbekistan'))
    self.assertIsNone(map_model('China'))

  def test_parse_models_70996(self):
    text = (TESTDATA / 'statuz_70996_en.txt').read_text(encoding='utf-8')
    self.assertEqual(parse_period_en(text), (2026, 9))
    m = parse_models_en(text)
    self.assertEqual(m[('Chevrolet', 'Cobalt')], 120672)
    self.assertEqual(m[('Chevrolet', 'Damas/Labo')], 63401 + 2137 + 43098)
    self.assertEqual(m[('Tank', '500')], 2)
    self.assertEqual(len(m), 9)
    self.assertEqual(sum(m.values()), 356318)

  def test_parse_models_70633_special_purpose(self):
    # 2026-12-04 실측: 「special-purpose passenger cars — 38,215 units」를 버려 1~8월 Damas 가 1~5월보다 작아졌다
    text = (TESTDATA / 'statuz_70633_en.txt').read_text(encoding='utf-8')
    self.assertEqual(map_model('special-purpose passenger cars'), ('__DAMAS__', ''))
    m = parse_models_en(text)
    self.assertEqual(m[('Chevrolet', 'Damas/Labo')], 55022 + 1530 + 38215)
    self.assertEqual(sum(m.values()), 310389)

  def test_statuz_total_and_checked_models(self):
    t70633 = (TESTDATA / 'statuz_70633_en.txt').read_text(encoding='utf-8')
    t70996 = (TESTDATA / 'statuz_70996_en.txt').read_text(encoding='utf-8')
    self.assertEqual(statuz_total(t70633), 310389)
    self.assertEqual(statuz_total(t70996), 356318)
    self.assertEqual(sum(statuz_models(t70996).values()), 356318)
    # 차종 합이 첫 문장 합계와 다르면 기사 전체를 버린다(None)
    self.assertIsNone(statuz_models(t70633.replace('38,215 units', '1 units')))
    # 차종을 하나도 못 읽은 기사(수입 국가별 등)는 «생산 기사 아님» = 빈 dict(버림 신호 None 이 아니다)
    self.assertEqual(statuz_models('51,234 passenger cars were imported: China - 30,000 units; Russia - 21,234 units.'), {})
    # 합계 문장이 없는 옛 문형은 그대로 받는다
    self.assertEqual(statuz_models('Cobalt - 1,200 units; Damas - 300 units.'),
                     {('Chevrolet', 'Cobalt'): 1200, ('Chevrolet', 'Damas/Labo'): 300})

  def test_parse_models_colon_form_only_when_no_dash_form(self):
    self.assertEqual(parse_models_en('Cobalt: 1,200; Damas: 300; China: 50'),
                     {('Chevrolet', 'Cobalt'): 1200, ('Chevrolet', 'Damas/Labo'): 300})
    # 두 형식이 섞이면 대시 형식만(같은 차종을 두 번 더하지 않는다)
    self.assertEqual(parse_models_en('Cobalt - 1,200 units. Cobalt: 1,200'), {('Chevrolet', 'Cobalt'): 1200})

  def test_accumulate_models_merges_damas(self):
    self.assertEqual(accumulate_models([('Damas', 10), ('Labo', 2), ('Cobalt', 5), ('China', 99)]),
                     {('Chevrolet', 'Damas/Labo'): 12, ('Chevrolet', 'Cobalt'): 5})


STAT_HTML = 'uzdaily_uzbekistan-produces-399341-passenger-cars-in-ten-months.html'
MEF_HTML = 'uzdaily_uzbekistans-passenger-car-production-rises-97-in-2026.html'

# 통계위 1~10월 기사의 차종 문장을 LLM 이 뽑았다고 가정한 결과(올해 값만 · 트럭 포함 — 걸러져야 한다).
# 근거: 「Specialised vehicles accounted for 48,549 of the passenger cars produced」 — 승용 합계 안의 특수승용이라
# Damas/Labo 묶음에 넣고, 「Production of trucks reached 4,904」는 승용 밖이라 버린다.
STAT_PAIRS = [('Chevrolet Cobalt', 134917), ('Damas', 72443), ('Tracker', 36813), ('Onix', 31919),
              ('BYD', 31541), ('Kia', 25931), ('Chery', 7411), ('Haval', 7087),
              ('Chevrolet Damas Move', 2728), ('Tank 500', 2), ('Specialised vehicles', 48549),
              ('trucks', 4904)]


class UzDailyTests(unittest.TestCase):
  def setUp(self):
    self.stat = uzdaily_article((TESTDATA / STAT_HTML).read_text(encoding='utf-8'))
    self.mef = uzdaily_article((TESTDATA / MEF_HTML).read_text(encoding='utf-8'))

  def test_article_fields(self):
    self.assertEqual(self.stat['publish_date'], '2026-11-28')
    self.assertEqual(self.mef['publish_date'], '2026-12-02')
    self.assertTrue(self.stat['text'].startswith('Tashkent, Uzbekistan (UzDaily.uz)'))
    self.assertNotIn('Telegram', self.stat['text'])
    self.assertIn('January–October 2026', self.mef['text'])  # &ndash; 를 풀었다

  def test_classify(self):
    self.assertEqual(classify_uzdaily(self.stat['text']), 'stat')
    self.assertEqual(classify_uzdaily(self.mef['text']), 'mef')
    self.assertIsNone(classify_uzdaily('Uzbekistan Airways receives its sixth Airbus A321neo'))

  def test_stat_total_and_checked_models(self):
    self.assertEqual(uzdaily_stat_total(self.stat['text']), (2026, 10, 399341))
    m = checked_models(STAT_PAIRS, 399341)
    self.assertEqual(m[('Chevrolet', 'Cobalt')], 134917)
    self.assertEqual(m[('Chevrolet', 'Damas/Labo')], 72443 + 2728 + 48549)
    self.assertNotIn(('', ''), m)
    self.assertEqual(sum(m.values()), 399341)
    # 하나라도 틀리면(합계 불일치) 기사 전체를 버린다
    self.assertIsNone(checked_models([(n, v + 1 if n == 'Onix' else v) for n, v in STAT_PAIRS], 399341))
    # 음수는 상쇄돼 합계를 통과할 수 있다(Cobalt −1 + Onix 11 = 10 · Codex 지적) — 하나라도 음수면 버린다
    self.assertIsNone(checked_models([('Cobalt', -1), ('Onix', 11)], 10))

  def test_mef_sales(self):
    self.assertEqual(parse_mef_sales(self.mef['text']), (2026, 10, {
      'UzAuto Motors': 158752, 'ADM Jizzakh': 25368, 'BYD Uzbekistan Factory': 19848, 'Asaka Motors': 175,
    }))
    self.assertIsNone(parse_mef_sales(self.stat['text']))

  def test_mef_sales_rejects_sum_mismatch_and_unknown_company(self):
    bad_sum = self.mef['text'].replace('sold 175 cars', 'sold 176 cars')
    self.assertIsNone(parse_mef_sales(bad_sum))
    unknown = self.mef['text'].replace('Asaka Motors sold', 'Roodell sold')
    self.assertIsNone(parse_mef_sales(unknown))


if __name__ == '__main__':
  unittest.main()
