"""uz_text 파서 시험 — stat.uz 본문 기간·차종 표기 · UzDaily 분류·추출 검증.

실행:
  scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_uz_text.py -q
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.uz_text import accumulate_models, map_model, parse_models_en, parse_period_en  # noqa: E402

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

  def test_parse_models_colon_form_only_when_no_dash_form(self):
    self.assertEqual(parse_models_en('Cobalt: 1,200; Damas: 300; China: 50'),
                     {('Chevrolet', 'Cobalt'): 1200, ('Chevrolet', 'Damas/Labo'): 300})
    # 두 형식이 섞이면 대시 형식만(같은 차종을 두 번 더하지 않는다)
    self.assertEqual(parse_models_en('Cobalt - 1,200 units. Cobalt: 1,200'), {('Chevrolet', 'Cobalt'): 1200})

  def test_accumulate_models_merges_damas(self):
    self.assertEqual(accumulate_models([('Damas', 10), ('Labo', 2), ('Cobalt', 5), ('China', 99)]),
                     {('Chevrolet', 'Damas/Labo'): 12, ('Chevrolet', 'Cobalt'): 5})


if __name__ == '__main__':
  unittest.main()
