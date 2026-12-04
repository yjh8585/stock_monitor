#!/usr/bin/env python3
"""우즈베키스탄 차종(모델)별 생산량 수집 — stat.uz 뉴스 채널 (news-of-committee).

기존 collect_uzbekistan_production.py(산업 PDF, 회사 합계/엔진 위주)와 달리, 이 채널은
모델별 생산량을 영문 평문으로 발표한다 (원 audit의 src2). 만년 + 월별 YTD 누계가 연속 게시됨.

소스 형식 (en):
  목록: https://stat.uz/en/press-center/news-of-committee?start=N (N=0,20,40,...)
  기사: .../news-of-committee/{id}-{slug}  (div#article-body 텍스트)
  본문 예:
    "... 457,883 passenger cars ... produced in Uzbekistan in 2025. ...
     Cobalt - 161,152 units; Damas - 93,681 units; ... Special passenger cars - 54,301 units."
    "... produced in Uzbekistan in January 2026. ..." / "... in January-March 2026. ..."

기간·차종 파싱 = lib/uz_text.py (parse_period_en · statuz_models = 차종 파싱 + 첫 문장 합계 검산 · map_model)
  - 기간 문형: "between January and September 2026"(2026-09~) · "January-March 2026" · "in January 2026" ·
    만년 "in Uzbekistan in 2025"(→ last_month=12). 1~9월 문형을 못 읽어 생산이 8월에서 멈춘 적이 있다(2026-12-04).
  - 차종: Damas·Labo·Damas Move·특수승용 → Chevrolet 'Damas/Labo' 합산 · KIA/BYD/Chery/Haval → 브랜드 ·
    Tank 500 → ('Tank','500') · 수입 국가명 등 모르는 이름은 버린다.

이미지(인포그래픽) 기사:
  2024 이하·2025 일부는 본문이 그림(인포그래픽)으로만 발행됨. 텍스트 파싱 실패 + 생산 slug일 때
  article-body 이미지 → Anthropic 비전(tool_use submit_production)으로 추출(sha256 캐시, 재호출 방지).
  ANTHROPIC_API_KEY 필요(CI Secrets). 키 없으면 이미지 기사는 skip(텍스트만). --no-vision으로 강제 비활성.

적재 (kind='production', source_type='stat-uz') = lib/uz_snapshots.py:
  - 기사 하나 = 1~N월 누계 스냅샷 → period_type='ytd' 로 저장(쌓인다).
  - month·year 행은 DB 에 쌓인 ytd 전부(UzDaily 중계 'statuz-via-uzdaily' 포함)에서 출처 순위로 다시 계산.
    예전엔 목록에 보이는 기사만으로 덮어써 과거 달이 평균으로 뭉개졌다(2026 1~8월 전부 33,826).
  - 401·403·429 를 받으면 즉시 중단(Blocked). 실행 끝에 외부 요청 수를 출력한다.

플래그:
  --max-start 800   목록 페이지네이션 최대 start (default 800 = 40 페이지)
  --year-from 2022  당년 기준 하한
  --dry-run
환경:
  UZ_VERIFY_SSL=0   로컬에서 SSL 검증 끄기 (CI는 기본 검증)
"""
import argparse
import base64
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from loguru import logger

from lib.bootstrap import init_script

init_script(__file__)

from lib.db import WriteSession  # noqa: E402
from lib.uz_snapshots import recompute, save_snapshots  # noqa: E402
from lib.uz_text import checked_models, parse_period_en, statuz_models  # noqa: E402

MODEL_SOURCES = {'stat-uz', 'statuz-via-uzdaily'}
REQUESTS = {'list': 0, 'article': 0, 'image': 0, 'vision': 0}


class Blocked(RuntimeError):
  """401·403·429 — 차단 신호. 우회하지 않고 즉시 멈춘다."""

BASE = 'https://stat.uz'
LIST_PATH = '/en/press-center/news-of-committee'
RUN_LOG_DIR = Path(__file__).resolve().parent
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
VERIFY_SSL = os.environ.get('UZ_VERIFY_SSL', '1') != '0'
SRC_URL = BASE + LIST_PATH

# 자동차 모델 생산 기사 식별 — 본문에 'passenger cars' + 'produced' + 모델 라인 ≥ MIN_MODEL_LINES
MIN_MODEL_LINES = 4
CAR_KEYWORDS = re.compile(r'passenger cars', re.IGNORECASE)

# 이미지(인포그래픽) 기사 비전 추출 — 2024 이하·2025 일부는 텍스트 없이 그림으로 발행됨.
ANTHROPIC_MODEL = os.environ.get('UZ_VISION_MODEL', 'claude-sonnet-4-6')
IMG_CACHE_DIR = Path(__file__).resolve().parent.parent / 'data' / '_uzbekistan_statuz_cache'
IMG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
# 차종 생산 기사 slug 게이트 (이미지 비전 호출 낭비 방지): 생산 기사만, 수입/좌석/타이어/등록 제외.
PROD_SLUG_RE = re.compile(r'(avtomobil|cobalt|yengil|engil).*ishlab-chi', re.IGNORECASE)
EXCLUDE_SLUG_RE = re.compile(
  r'import|eksport|o-rindi|rindiq|kuzov|bamper|shina|ro-yxat|royxat|uy-xo|top-10|davlat|household',
  re.IGNORECASE,
)

VISION_TOOL = {
  'name': 'submit_production',
  'description': '우즈베키스탄 차종(모델)별 자동차 생산량 추출 결과 제출.',
  'input_schema': {
    'type': 'object',
    'properties': {
      'year': {'type': 'integer', 'description': '연도 (예: 2024)'},
      'last_month': {
        'type': 'integer',
        'description': '누계 마지막 월 (1~12). "January-November"이면 11, 만년/"in YYYY"이면 12.',
      },
      'total_units': {'type': 'integer', 'description': '총 승용차 생산량(대).'},
      'models': {
        'type': 'array',
        'description': '모델/브랜드별 생산량. 이미지에 표기된 라벨 그대로 (Cobalt/Damas/Tracker/Onix/KIA/BYD/Chery/Haval/Lacetti-Gentra/Tank 500/LADA/Special passenger cars 등).',
        'items': {
          'type': 'object',
          'properties': {
            'name': {'type': 'string'},
            'units': {'type': 'integer'},
          },
          'required': ['name', 'units'],
        },
      },
    },
    'required': ['year', 'last_month', 'models'],
  },
}


def fetch(url: str, kind: str = 'article') -> str | None:
  REQUESTS[kind] += 1
  try:
    r = requests.get(url, headers=HEADERS, timeout=40, verify=VERIFY_SSL)
  except Exception as e:
    logger.warning(f'  fetch 실패 {url[:70]}: {e}')
    return None
  if r.status_code in (401, 403, 429):
    raise Blocked(f'{r.status_code} {url[:70]} — 차단 신호, 즉시 중단')
  if r.status_code != 200:
    logger.warning(f'  fetch 실패 {url[:70]}: HTTP {r.status_code}')
    return None
  return r.text


def article_body(html: str) -> str:
  m = re.search(r'<div[^>]*id=["\']article-body["\'][^>]*>(.*?)</div>', html, re.S | re.I)
  if not m:
    m = re.search(r'<div[^>]*class=["\'][^"\']*article-body[^"\']*["\'][^>]*>(.*?)</div>',
                  html, re.S | re.I)
  body = m.group(1) if m else ''
  body = re.sub(r'<[^>]+>', ' ', body)
  return re.sub(r'\s+', ' ', body).strip()


def article_image(html: str) -> str | None:
  """article-body 내 첫 이미지 URL (절대경로)."""
  m = re.search(r'<div[^>]*id=["\']article-body["\'][^>]*>(.*?)</div>', html, re.S | re.I)
  raw = m.group(1) if m else html
  im = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', raw)
  if not im:
    return None
  src = im.group(1)
  if src.startswith('//'):
    return 'https:' + src
  if src.startswith('/'):
    return BASE + src
  return src


def download_image(url: str) -> bytes | None:
  REQUESTS['image'] += 1
  try:
    r = requests.get(url, headers=HEADERS, timeout=40, verify=VERIFY_SSL)
  except Exception as e:
    logger.warning(f'  이미지 다운로드 실패 {url[:70]}: {e}')
    return None
  if r.status_code in (401, 403, 429):
    raise Blocked(f'{r.status_code} {url[:70]} — 차단 신호, 즉시 중단')
  if r.status_code != 200:
    logger.warning(f'  이미지 다운로드 실패 {url[:70]}: HTTP {r.status_code}')
    return None
  return r.content


def call_anthropic_for_image(client, img_bytes: bytes, media_type: str) -> dict | None:
  """인포그래픽 이미지 → 비전 추출. 결과는 sha256 캐시. {year,last_month,models:{(brand,model):units}}."""
  sha = hashlib.sha256(img_bytes).hexdigest()[:24]
  cache_file = IMG_CACHE_DIR / f'vision_{sha}.json'
  if cache_file.exists():
    raw = json.loads(cache_file.read_text(encoding='utf-8'))
  else:
    if client is None:
      return None
    prompt = (
      'This is an Uzbekistan statistics infographic about how many passenger CARS were '
      'PRODUCED (ishlab chiqarilgan), broken down by model/brand. Extract the year, the '
      'last cumulative month (e.g. "January-November" → 11, "in 2024" full year → 12), the '
      'total passenger cars, and each model with its units. Keep model labels exactly as '
      'shown (Cobalt, Damas, Tracker, Onix, KIA, BYD, Chery, Haval, Lacetti-Gentra, '
      'Tank 500, LADA, Special passenger cars, etc.). If this image is NOT about car '
      'production by model (e.g. imports by country, tires, seats, registrations), return '
      'an empty models array. Call submit_production.'
    )
    REQUESTS['vision'] += 1
    try:
      msg = client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=1500,
        tools=[VISION_TOOL],
        tool_choice={'type': 'tool', 'name': 'submit_production'},
        messages=[{
          'role': 'user',
          'content': [
            {'type': 'image', 'source': {'type': 'base64', 'media_type': media_type,
                                         'data': base64.standard_b64encode(img_bytes).decode()}},
            {'type': 'text', 'text': prompt},
          ],
        }],
      )
    except Exception as e:
      logger.error(f'  Anthropic 비전 호출 실패: {e}')
      return None
    raw = None
    for block in msg.content:
      if getattr(block, 'type', None) == 'tool_use' and block.name == 'submit_production':
        raw = dict(block.input)
        break
    if raw is None:
      return None
    cache_file.write_text(json.dumps(raw, ensure_ascii=False), encoding='utf-8')

  models = raw.get('models') or []
  if len(models) < MIN_MODEL_LINES:
    return None
  pairs = [(m['name'], int(m['units'])) for m in models if m.get('name') and m.get('units') is not None]
  # 글 경로와 같은 합계 검산 — 그림을 잘못 읽은 누계는 지우는 경로가 없어 영구히 재료로 남는다(2026-12-04 검토)
  total = raw.get('total_units')
  checked = checked_models(pairs, int(total)) if total else None
  if checked is None:
    logger.warning(f'  비전 판독 합계 불일치·합계 없음 — 버림 (total_units={total})')
    return None
  return {'year': int(raw['year']), 'last_month': int(raw['last_month']), 'models': checked}


def discover_articles(max_start: int) -> list[str]:
  """목록 페이지에서 자동차 모델 생산 기사 후보 slug 수집."""
  kw = re.compile(r'cobalt|avtomobil|engil-avto|passenger|legkov', re.IGNORECASE)
  seen: list[str] = []
  seen_set: set[str] = set()
  fail_streak = 0
  for start in range(0, max_start + 1, 20):
    html = fetch(f'{BASE}{LIST_PATH}?start={start}', 'list')
    if not html:
      fail_streak += 1
      if fail_streak >= 4:  # 연속 fetch 실패 시에만 중단 (빈 결과 페이지는 계속)
        break
      continue
    fail_streak = 0
    for slug in re.findall(r'/en/press-center/news-of-committee/(\d+[\w-]+)', html):
      if kw.search(slug) and slug not in seen_set:
        seen_set.add(slug)
        seen.append(slug)
    time.sleep(0.15)
  return seen


def main() -> int:
  parser = argparse.ArgumentParser()
  parser.add_argument('--max-start', type=int, default=800)
  parser.add_argument('--year-from', type=int, default=2022)
  parser.add_argument('--dry-run', action='store_true')
  parser.add_argument('--no-vision', action='store_true', help='이미지 비전 추출 비활성화')
  args = parser.parse_args()
  if not VERIFY_SSL:
    requests.packages.urllib3.disable_warnings()  # type: ignore[attr-defined]

  # 이미지(인포그래픽) 기사용 Anthropic 클라이언트 (키 없으면 텍스트만)
  client = None
  if not args.no_vision:
    api_key = os.environ.get('ANTHROPIC_API_KEY')
    if api_key:
      try:
        from anthropic import Anthropic
        client = Anthropic(api_key=api_key)
        logger.info(f'비전 추출 활성화 (model={ANTHROPIC_MODEL})')
      except Exception as e:
        logger.warning(f'Anthropic 초기화 실패 (텍스트만 진행): {e}')
    else:
      logger.warning('ANTHROPIC_API_KEY 미설정 → 이미지 기사는 skip (텍스트만)')

  slugs = discover_articles(args.max_start)
  logger.info(f'자동차 기사 후보: {len(slugs)}개')

  snaps: list = []
  vision_n = 0
  for slug in slugs:
    html = fetch(f'{BASE}{LIST_PATH}/{slug}')
    if not html:
      continue
    body = article_body(html)
    year = last_m = None
    models: dict[tuple[str, str], int] = {}

    # 1) 텍스트 경로
    if body and CAR_KEYWORDS.search(body):
      checked = statuz_models(body)
      if checked is None:
        logger.warning(f'  차종 합 ≠ 첫 문장 합계 — 기사 버림(표기 변형을 uz_text 에 추가할 것): {slug[:60]}')
        continue
      models = checked
      per = parse_period_en(body)
      if len(models) >= MIN_MODEL_LINES and per is not None:
        year, last_m = per

    # 2) 이미지(인포그래픽) 경로 — 텍스트 실패 + 생산 slug + 이미지 존재
    if year is None and PROD_SLUG_RE.search(slug) and not EXCLUDE_SLUG_RE.search(slug):
      img_url = article_image(html)
      if img_url and client is not None:
        img = download_image(img_url)
        if img:
          media = 'image/png' if img_url.lower().endswith('.png') else 'image/jpeg'
          ext = call_anthropic_for_image(client, img, media)
          if ext and len(ext['models']) >= MIN_MODEL_LINES:
            year, last_m, models = ext['year'], ext['last_month'], ext['models']
            vision_n += 1
          time.sleep(0.3)

    if year is None or last_m is None or len(models) < MIN_MODEL_LINES:
      continue
    if year < args.year_from:
      continue
    snaps.append({
      'kind': 'production', 'year': year, 'last_month': last_m, 'source_type': 'stat-uz',
      'source_url': f'{BASE}{LIST_PATH}/{slug}', 'publish_date': None,
      'values': {('', brand, model): units for (brand, model), units in models.items()},
    })
    logger.debug(f'  {year} 1-{last_m}월: models={len(models)} ({slug[:30]})')
    time.sleep(0.15)

  logger.info(f'  (이미지 비전 추출 {vision_n}건 포함)')
  by_year = sorted({(s['year'], s['last_month']) for s in snaps})
  logger.info(f'파싱 성공: {len(snaps)}건 / (연도, 마지막 달) {by_year}')
  logger.info(f'외부 요청: {REQUESTS} · 합 {sum(REQUESTS.values())}')
  if not snaps:
    # 기사 형식이 바뀌어 전부 못 읽어도 «갱신 완료» 로 끝나면 생산이 조용히 멈춘다(원래 사고) — 실패로 알린다
    logger.error('파싱된 누계 0건 — 목록·기간 문형·차종 표기 변경을 확인할 것')
    return 1

  with WriteSession() as w:
    saved = save_snapshots(w, snaps, args.dry_run)
    result = recompute(w, 'production', 'model', MODEL_SOURCES, 'full_year_only', args.dry_run,
                       pending=snaps)
  logger.info(f'누계 스냅샷 저장 {saved}행 · 재계산 {result}')

  ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
  log_path = RUN_LOG_DIR / f'_uzbekistan_prodmodels_run_{ts}.json'
  try:
    log_path.write_text(json.dumps({'snapshots': by_year, 'saved': saved, 'recompute': result,
                                    'requests': REQUESTS}, ensure_ascii=False, indent=2), encoding='utf-8')
    logger.info(f'결과 로그: {log_path}')
  except Exception as e:
    logger.warning(f'로그 저장 실패: {e}')

  if args.dry_run:
    logger.success('dry-run 종료 (DB 쓰기 없음)')
  else:
    logger.success('uzbekistan_auto_stats 생산(차종) 갱신 완료')
  return 0


if __name__ == '__main__':
  try:
    sys.exit(main())
  except KeyboardInterrupt:
    sys.exit(130)
  except Exception as e:
    logger.exception(f'예기치 못한 오류: {e}')
    sys.exit(1)
