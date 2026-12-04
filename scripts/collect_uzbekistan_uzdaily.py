"""UzDaily(영문 뉴스)가 중계한 우즈벡 자동차 통계 → uzbekistan_auto_stats 보조 출처.

왜 (2026-12-04, 계획서 docs/plans/2026-12-04-uzbekistan-collection.md 결정 1·3):
  - 판매: uzavtosanoat 가 2026-06 이후 회사별 판매 발표를 멈췄다. 경제재정부 발표를 UzDaily 가 중계한
    「4개사 1~N월 판매 누계」를 `mef-via-uzdaily` 로 넣어 7월~ 월별을 잇는다(나머지 회사는 빈칸).
  - 생산: 통계위(stat.uz) 원문이 늦게 올라오는 달을 UzDaily 의 통계위 인용 기사로 메운다(`statuz-via-uzdaily`).
  출처 순위는 lib/uz_snapshots.SOURCE_RANK — 원문(stat-uz·uzavtosanoat)이 같은 달에 들어오면 다음 실행에서
  월·연 행이 원문으로 바뀌고 중계 행은 지워진다(사용자 지시 2026-12-04 「공식 통계가 입수되면 자동 치환」).

찾는 법: `sitemap-en-articles-<n>.xml`(1 = 최신 영문 5,000건, 최신순) → slug 필터 → 기사 HTML.
판별·추출 = lib/uz_text.py
  - classify_uzdaily: 「Statistics Committee」 → 생산(차종) · 「Ministry of Economy and Finance」 → 판매(회사)
  - 판매: parse_mef_sales — 「<회사> sold N」 + 「회사 합 = totalled N」 검산
  - 생산: 문장이 자유로워 LLM(최신 하이쿠, tool_use)이 차종·대수를 뽑고 checked_models 가
    「차종 합 = 첫 문장의 승용 합계」일 때만 받는다. 결과는 본문 sha256 으로 캐시(재호출 없음).
    ANTHROPIC_API_KEY 가 없으면 생산 기사는 건너뛴다(판매만).
  - 같은 기사의 경제재정부 「생산」 합계(예 410,861)는 쓰지 않는다(결정 3 — 통계위 인용만).

401·403·429 는 즉시 중단(우회 금지). 실행 끝에 외부 요청 수를 출력한다.

플래그:
  --sitemaps 1      읽을 사이트맵 번호(「1」 또는 「1-6」). 정기 실행은 1, 과거 복원은 1-6
  --dry-run         DB 쓰기 없이 스냅샷·재계산 건수만
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import requests
from loguru import logger

from lib.bootstrap import init_script

init_script(__file__)

from lib.anthropic_models import latest_haiku  # noqa: E402
from lib.db import WriteSession  # noqa: E402
from lib.uz_snapshots import recompute, save_snapshots  # noqa: E402
from lib.uz_text import (  # noqa: E402
  checked_models,
  classify_uzdaily,
  parse_mef_sales,
  uzdaily_article,
  uzdaily_stat_total,
)

BASE = 'https://www.uzdaily.uz'
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
SLUG_RE = re.compile(r'/en/[^/]*(passenger-car|car-production|produces-\d+-passenger|auto-production)[^/]*/$')
CACHE_DIR = Path(__file__).resolve().parent.parent / 'data' / '_uzbekistan_uzdaily_cache'
MODEL_SOURCES = {'stat-uz', 'statuz-via-uzdaily'}
SALES_SOURCES = {'uzavtosanoat', 'mef-via-uzdaily'}
REQUESTS = {'sitemap': 0, 'article': 0, 'llm': 0}

EXTRACT_TOOL = {
  'name': 'submit_models',
  'description': 'Passenger car production by model for the current reporting period.',
  'input_schema': {
    'type': 'object',
    'properties': {
      'models': {
        'type': 'array',
        'items': {
          'type': 'object',
          'properties': {'name': {'type': 'string'}, 'units': {'type': 'integer'}},
          'required': ['name', 'units'],
        },
      },
    },
    'required': ['models'],
  },
}
EXTRACT_PROMPT = (
  'Below is a news article about passenger car production in Uzbekistan by model. List every '
  'passenger car model/brand with its units for the CURRENT reporting period only (not the '
  'previous-year comparison figure). Include the "specialised vehicles" line if present. Exclude '
  'trucks, buses and engines. Write numbers as integers ("two units" -> 2). Keep model names as '
  'written. Call submit_models.\n\n<<<ARTICLE>>>\n{text}\n<<<END>>>'
)


class Blocked(RuntimeError):
  """401·403·429 — 차단 신호. 우회하지 않고 즉시 멈춘다."""


def fetch(url: str, kind: str) -> str | None:
  REQUESTS[kind] += 1
  try:
    r = requests.get(url, headers=HEADERS, timeout=40)
  except requests.RequestException as e:
    logger.warning(f'  fetch 실패 {url[:80]}: {e}')
    return None
  if r.status_code in (401, 403, 429):
    raise Blocked(f'{r.status_code} {url[:80]} — 차단 신호, 즉시 중단')
  if r.status_code != 200:
    logger.warning(f'  fetch 실패 {url[:80]}: HTTP {r.status_code}')
    return None
  return r.text


def sitemap_numbers(spec: str) -> list[int]:
  a, _, b = spec.partition('-')
  return list(range(int(a), int(b or a) + 1))


def discover(numbers: list[int]) -> list[str]:
  urls: list[str] = []
  for n in numbers:
    xml = fetch(f'{BASE}/sitemap-en-articles-{n}.xml', 'sitemap')
    if not xml:
      continue
    urls += [u for u in re.findall(r'<loc>([^<]+)</loc>', xml) if SLUG_RE.search(u) and u not in urls]
    time.sleep(0.5)
  return urls


def extract_models(client, text: str) -> list[tuple[str, int]] | None:
  """LLM 으로 (표기, 대수) 목록. 본문 sha256 캐시. 실패하면 None."""
  sha = hashlib.sha256(text.encode('utf-8')).hexdigest()[:24]
  cache = CACHE_DIR / f'models_{sha}.json'
  if cache.exists():
    raw = json.loads(cache.read_text(encoding='utf-8'))
  else:
    if client is None:
      return None
    REQUESTS['llm'] += 1
    try:
      msg = client.messages.create(
        model=latest_haiku(), max_tokens=1500, tools=[EXTRACT_TOOL],
        tool_choice={'type': 'tool', 'name': 'submit_models'},
        messages=[{'role': 'user', 'content': EXTRACT_PROMPT.format(text=text)}],
      )
    except Exception as e:  # noqa: BLE001 — 외부 API 경계: 이 기사만 건너뛴다
      logger.error(f'  LLM 추출 실패: {e}')
      return None
    raw = next((dict(b.input) for b in msg.content
                if getattr(b, 'type', None) == 'tool_use' and b.name == 'submit_models'), None)
    if raw is None:
      return None
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(raw, ensure_ascii=False), encoding='utf-8')
  return [(m['name'], int(m['units'])) for m in raw.get('models') or []
          if m.get('name') and isinstance(m.get('units'), int)]


def main() -> int:
  parser = argparse.ArgumentParser()
  parser.add_argument('--sitemaps', default='1')
  parser.add_argument('--dry-run', action='store_true')
  args = parser.parse_args()

  client = None
  if os.environ.get('ANTHROPIC_API_KEY'):
    from anthropic import Anthropic
    client = Anthropic(timeout=60, max_retries=2)
  else:
    logger.warning('ANTHROPIC_API_KEY 미설정 → 통계위(생산) 기사는 캐시에 있는 것만 쓴다')

  urls = discover(sitemap_numbers(args.sitemaps))
  logger.info(f'자동차 기사 후보 {len(urls)}개')

  snaps: list = []
  for url in urls:
    html = fetch(url, 'article')
    if not html:
      continue
    art = uzdaily_article(html)
    kind = classify_uzdaily(art['text'])
    slug = url.rstrip('/').rsplit('/', 1)[-1][:60]
    if kind == 'mef':
      sales = parse_mef_sales(art['text'])
      if sales is None:
        logger.info(f'  [mef] 판매 문단 없음·검산 불일치 — 건너뜀 ({slug})')
        continue
      year, month, by_company = sales
      snaps.append({'kind': 'sales', 'year': year, 'last_month': month, 'source_type': 'mef-via-uzdaily',
                    'source_url': url, 'publish_date': art['publish_date'],
                    'values': {(c, '', ''): v for c, v in by_company.items()}})
      logger.info(f'  [mef] 판매 {year} 1-{month}월 {len(by_company)}개사 ({slug})')
    elif kind == 'stat':
      total = uzdaily_stat_total(art['text'])
      pairs = extract_models(client, art['text']) if total else None
      models = checked_models(pairs, total[2]) if pairs and total else None
      if models is None:
        logger.warning(f'  [stat] 합계 문장 없음·추출 실패·합계 불일치 — 건너뜀 ({slug})')
        continue
      year, month, _ = total
      snaps.append({'kind': 'production', 'year': year, 'last_month': month,
                    'source_type': 'statuz-via-uzdaily', 'source_url': url, 'publish_date': art['publish_date'],
                    'values': {('', b, m): v for (b, m), v in models.items()}})
      logger.info(f'  [stat] 생산 {year} 1-{month}월 차종 {len(models)}개 ({slug})')
    time.sleep(0.5)

  logger.info(f'스냅샷 {len(snaps)}건 · 외부 요청 {REQUESTS} · 합 {sum(REQUESTS.values())}')
  with WriteSession() as w:
    saved = save_snapshots(w, snaps, args.dry_run)
    prod = recompute(w, 'production', 'model', MODEL_SOURCES, 'full_year_only', args.dry_run, pending=snaps)
    sales = recompute(w, 'sales', 'company', SALES_SOURCES, 'latest', args.dry_run, pending=snaps)
  logger.info(f'누계 스냅샷 저장 {saved}행 · 생산(차종) {prod} · 판매(회사) {sales}')
  logger.success('dry-run 종료 (DB 쓰기 없음)' if args.dry_run else 'UzDaily 보조 출처 갱신 완료')
  return 0


if __name__ == '__main__':
  try:
    sys.exit(main())
  except KeyboardInterrupt:
    sys.exit(130)
  except Blocked as e:
    logger.error(str(e))
    sys.exit(2)
