#!/usr/bin/env python3
"""우즈베키스탄 자동차 회사별 실적 수집 — uzavtosanoat.uz 보도자료 (판매 + 생산).

플로우:
  1. https://uzavtosanoat.uz/ru/news_category/news 페이지 1~N 순회 (RU)
     ※ EN 페이지는 일부만 번역. RU는 회사별 raw 숫자 일관 표기.
  2. 각 News card에서 보도자료 URL + 발표 날짜 추출.
  3. 제목/본문에 'Данные производителей Узбекистана' 키워드 포함 보도자료만 처리.
  4. 본문 정규식 파싱 (관련뉴스 푸터 제거 후):
       - YTD 기간 식별: 'январь-апрель 2026 года' / 'январь 2025 года'
       - 회사별 라인: 'UzAuto Motors: 58 168' / 'UzAuto Motors — 144 822' / ... (구분자 : – — - 혼용)
       - 합계 라인: 'было реализовано 121 601 единиц автомобилей' (cross-check)
  5. 보도자료 하나 = 1~N월 회사별 누계 스냅샷 → period_type='ytd' 저장 → lib/uz_snapshots.recompute 가
     DB 에 쌓인 누계 전부(경제재정부 UzDaily 중계 'mef-via-uzdaily' 포함)로 month·year 행을 다시 계산.

생산/판매 분류 (사용자 명시 — 절대 혼합 금지):
  - 'реализовано'(판매) → kind='sales'
  - 'выпущено' / 'произведено' / 'собрано'(생산) → kind='production'
  ※ 같은 uzavtosanoat 보도자료라도 용어에 따라 kind를 분리 적재. 월말/연말 보고가
    'произведено'(생산)로 나오는 경우가 있어 연도가 아닌 본문 용어로 판정한다.

월·연 행 계산 = lib/uz_snapshots.py (derive_rows):
  - 회사별 인접 누계 차를 구간 월수로 고르게 나눈다(나머지는 마지막 달) · 첫 발표가 N월이면 1~N월에.
  - period_type='year' = 회사별 마지막 누계(부분연도면 partial — 라벨은 source.ts).
  - 2026-07~ 은 uzavtosanoat 가 발표를 멈춰 경제재정부 4개사 누계(UzDaily 중계)로 잇는다. uzavtosanoat 가
    다시 발표하면 순위가 높아 다음 실행에서 자동으로 원문으로 바뀐다.

회사 enum (7): UzAuto Motors / Khorezm Auto / ADM Jizzakh / BYD Uzbekistan Factory /
              SamAuto / Asaka Motors / Jizzakh Auto.
※ 'BYD Uzbekistan'(보도자료 표기) → 'BYD Uzbekistan Factory'(DB enum) 정규화.

플래그:
  --year-from 2024     수집 시작 연도 (default 2024).
  --year-to <year>     마지막 연도 (default 현재 연도).
  --max-pages 30       News 페이지 최대 페이지 (default 30, 1 페이지 ≈ 9개).
  --dry-run            DB 쓰기 없이 파싱 결과만 print.
  --use-cache-only     캐시된 보도자료만 처리 (개발/재처리).
"""
import argparse
import json
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loguru import logger

from lib.bootstrap import init_script

init_script(__file__)

from lib.db import WriteSession  # noqa: E402
from lib.uz_snapshots import recompute, save_snapshots  # noqa: E402

MANAGED = {'sales': {'uzavtosanoat', 'mef-via-uzdaily'}, 'production': {'uzavtosanoat'}}
BLOCK_STATUS = (401, 403, 429)
REQUESTS = {'list': 0, 'article': 0}


class Blocked(RuntimeError):
  """401·403·429 — 차단 신호. 우회하지 않고 즉시 멈춘다."""

BASE = 'https://uzavtosanoat.uz'
NEWS_LIST_RU = '/ru/news_category/news?page={page}'
RUN_LOG_DIR = Path(__file__).resolve().parent
CACHE_DIR = Path(__file__).resolve().parent.parent / 'data' / '_uzbekistan_news_cache'
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# 회사명 → DB enum 매핑 (보도자료 표기 → enum 표기)
# ⚠ 'adm jizzakh'는 'jizzakh auto'보다 먼저 — 'jizzakh' 부분일치 오매핑 방지 (별도 alias이므로 무관하나 명시).
COMPANY_ALIAS = {
  'uzauto motors': 'UzAuto Motors',
  'uzauto': 'UzAuto Motors',
  'khorezm auto': 'Khorezm Auto',
  'adm jizzakh': 'ADM Jizzakh',
  'adm-jizzakh': 'ADM Jizzakh',
  'byd uzbekistan factory': 'BYD Uzbekistan Factory',
  'byd uzbekistan': 'BYD Uzbekistan Factory',
  'завод byd в узбекистане': 'BYD Uzbekistan Factory',  # 러시아어 표기 변형
  'samauto': 'SamAuto',
  'asaka motors': 'Asaka Motors',
  'jizzakh auto': 'Jizzakh Auto',
  'alyans auto': 'Alyans Auto',
}
ALL_COMPANIES = ['UzAuto Motors', 'Khorezm Auto', 'ADM Jizzakh', 'BYD Uzbekistan Factory',
                 'SamAuto', 'Asaka Motors', 'Jizzakh Auto', 'Alyans Auto']

# 생산/판매 분류 (본문 용어 → kind). 사용자 명시: 생산/판매 절대 혼합 금지.
# 판매: реализовано / продано. 생산: выпущено / произведено / собрано.
SALES_VERB_RE = re.compile(r'реализован|продан', re.IGNORECASE)
PRODUCTION_VERB_RE = re.compile(r'выпущен|произведен|собрано', re.IGNORECASE)

# 월 이름 → 번호 (러시아어)
RU_MONTHS = {
  'январ': 1, 'феврал': 2, 'март': 3, 'апрел': 4, 'май': 5, 'мая': 5, 'июн': 6,
  'июл': 7, 'август': 8, 'сентябр': 9, 'октябр': 10, 'ноябр': 11, 'декабр': 12,
}

# sales 보도자료 키워드 (제목/본문)
TITLE_PATTERNS = [
  re.compile(r'данные\s+производителей', re.IGNORECASE),
  re.compile(r'автомобильная\s+промышленность', re.IGNORECASE),
]

# 본문 회사별 숫자 정규식: 'UzAuto Motors: 58 168' / 'UzAuto Motors – 58 168' / 'UzAuto Motors 58 168'
# 숫자에 공백/non-breaking space 포함 가능.
NUM_RE = r'((?:\d[\d\s  ]{0,12}\d)|\d)'
# 회사 라인 정규식 (greedy 매칭). 구분자: 콜론/하이픈/en-dash(–)/em-dash(—)/figure-dash/minus 혼용.
_SEP = '[:\\-‒–—−]'
def _company_regex(name: str) -> re.Pattern:
  esc = re.escape(name)
  # 이름 뒤 각주 별표(*)·공백·구분자 허용: 'BYD Uzbekistan Factory* — 11 580'
  return re.compile(rf'{esc}\*?\s*{_SEP}?\s*{NUM_RE}', re.IGNORECASE)


def _parse_int_with_spaces(s: str) -> int:
  return int(re.sub(r'[\s  ,]', '', s))


def _normalize(s: str | None) -> str:
  if s is None:
    return ''
  return unicodedata.normalize('NFC', str(s)).strip()


def fetch_news_page(page_ctx, page_num: int) -> list[dict]:
  """News 리스트 페이지에서 보도자료 항목 (url, date) 추출."""
  url = BASE + NEWS_LIST_RU.format(page=page_num)
  REQUESTS['list'] += 1
  resp = page_ctx.goto(url, wait_until='networkidle')
  if resp is not None and resp.status in BLOCK_STATUS:
    raise Blocked(f'{resp.status} {url} — 차단 신호, 즉시 중단')
  if resp is None or resp.status != 200:
    logger.warning(f'  page {page_num}: status={resp.status if resp else "?"}')
    return []
  page_ctx.wait_for_timeout(1500)
  items = page_ctx.eval_on_selector_all('a[href*="news_show"]', '''
    els => els.map(e => ({
      href: e.href,
      title: (e.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 200),
    })).filter(x => x.href)
  ''')
  # 중복 제거
  seen = set()
  uniq = []
  for it in items:
    if it['href'] in seen:
      continue
    seen.add(it['href'])
    uniq.append(it)
  return uniq


def fetch_news_body(page_ctx, news_url: str, use_cache: bool = True) -> str | None:
  """보도자료 본문 텍스트 + 발표 날짜 (cache 우선)."""
  # cache key = URL의 slug 부분
  slug = news_url.rstrip('/').split('/')[-1][:80]
  cache_file = CACHE_DIR / f'{slug}.txt'
  if use_cache and cache_file.exists():
    return cache_file.read_text(encoding='utf-8')
  REQUESTS['article'] += 1
  time.sleep(0.5)
  try:
    resp = page_ctx.goto(news_url, wait_until='networkidle', timeout=30000)
    if resp is not None and resp.status in BLOCK_STATUS:
      raise Blocked(f'{resp.status} {news_url[:60]} — 차단 신호, 즉시 중단')
    if resp is None or resp.status != 200:
      return None
    page_ctx.wait_for_timeout(1500)
    text = page_ctx.eval_on_selector('main, article, body', "el => el.innerText")
    cache_file.write_text(text, encoding='utf-8')
    return text
  except Blocked:
    raise
  except Exception as e:
    logger.warning(f'  fetch {news_url[:60]} 실패: {e}')
    return None


# YTD 기간 파싱 — 본문에서 'январь-апрель 2026 года' 등 추출
PERIOD_RE = re.compile(
  r'((?:с\s+)?(?P<from>январ\w*|феврал\w*|март\w*|апрел\w*|ма[яй]|июн\w*|июл\w*|август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*)\s*[\-–—по\s]+\s*(?P<to>январ\w*|феврал\w*|март\w*|апрел\w*|ма[яй]|июн\w*|июл\w*|август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*)\s+(?P<year>\d{4})|за\s+(?P<single>январ\w*|феврал\w*|март\w*|апрел\w*|ма[яй]|июн\w*|июл\w*|август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*)\s+(?P<year2>\d{4}))',
  re.IGNORECASE
)

def _month_of(word: str) -> int | None:
  w = word.lower()
  for k, v in RU_MONTHS.items():
    if w.startswith(k):
      return v
  return None


def _trim_footer(text: str) -> str:
  """본문 하단의 '관련 뉴스'/'카테고리'/발행정보 푸터 제거 — 다른 기사 기간·숫자 오염 방지."""
  markers = ['\nevent', 'Подпишитесь', 'Похожие новости', 'ПОДПИСАТЬСЯ', 'Категории\n',
             'Поделиться', 'Подробности можно найти']
  cut = len(text)
  for mk in markers:
    idx = text.find(mk)
    if idx != -1:
      cut = min(cut, idx)
  return text[:cut]


def parse_press_release(text: str) -> dict | None:
  """본문에서 (kind, year, last_month, total, by_company) 추출.
  kind는 본문 용어로 판정 (реализовано=sales / выпущено·произведено=production). 실패 시 None."""
  if not text:
    return None
  text = text.replace(' ', ' ').replace(' ', ' ')

  text = _trim_footer(text)

  # 생산/판매 분류 (본문 용어). 판매 우선 — 'реализовано'가 있으면 sales.
  if SALES_VERB_RE.search(text):
    kind = 'sales'
  elif PRODUCTION_VERB_RE.search(text):
    kind = 'production'
  else:
    return None

  # 기간 파싱
  period_m = PERIOD_RE.search(text)
  if not period_m:
    return None
  year_str = period_m.group('year') or period_m.group('year2')
  if not year_str:
    return None
  year = int(year_str)
  if period_m.group('from') and period_m.group('to'):
    last_m = _month_of(period_m.group('to'))
  elif period_m.group('single'):
    last_m = _month_of(period_m.group('single'))
  else:
    last_m = None
  if last_m is None:
    return None

  # 합계 단위 '121 601 единиц автомобилей' (있으면 cross-check)
  total = None
  total_m = re.search(r'(?:реализован\w*|продан\w*|собрано|произведен\w*)\s+([\d\s]+)\s+(?:единиц|шт|автомобил)',
                     text, re.IGNORECASE)
  if total_m:
    try:
      total = _parse_int_with_spaces(total_m.group(1))
    except Exception:
      total = None

  # 회사별 추출
  by_company: dict[str, int] = {}
  for alias, enum_name in COMPANY_ALIAS.items():
    # 같은 enum_name에 이미 값이 있으면 skip
    if enum_name in by_company:
      continue
    pat = _company_regex(alias)
    m = pat.search(text)
    if m:
      try:
        v = _parse_int_with_spaces(m.group(1))
        by_company[enum_name] = v
      except Exception:
        pass
  if not by_company:
    return None
  return {'kind': kind, 'year': year, 'last_month': last_m, 'total': total, 'by_company': by_company}


def main() -> int:
  parser = argparse.ArgumentParser()
  parser.add_argument('--year-from', type=int, default=2024)
  parser.add_argument('--year-to', type=int, default=None)
  parser.add_argument('--max-pages', type=int, default=30)
  parser.add_argument('--dry-run', action='store_true')
  parser.add_argument('--use-cache-only', action='store_true')
  args = parser.parse_args()
  current_year = datetime.now(timezone.utc).year
  year_to = args.year_to or current_year

  from playwright.sync_api import sync_playwright  # noqa: E402

  parsed_list: list[dict] = []
  with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True)
    ctx = b.new_context(locale='ru-RU')
    page = ctx.new_page()
    page.set_default_timeout(60000)

    # News list iterate (페이지별 timeout은 skip — 부분 결과 보존)
    all_news: list[dict] = []
    if not args.use_cache_only:
      for p in range(1, args.max_pages + 1):
        try:
          items = fetch_news_page(page, p)
        except Blocked:
          raise
        except Exception as e:
          logger.warning(f'  page {p} fetch 실패 (skip): {e}')
          continue
        if not items:
          break
        all_news.extend(items)
        time.sleep(0.5)
      logger.info(f'News 리스트 수집: {len(all_news)}개 (페이지 1~{args.max_pages})')
    else:
      # cache 만 처리
      for f in CACHE_DIR.glob('*.txt'):
        all_news.append({'href': f'cache:{f.stem}', 'title': ''})
      logger.info(f'cache 보도자료: {len(all_news)}개')

    # 각 보도자료 본문 fetch + parse
    for n in all_news:
      url = n['href']
      title = n.get('title', '')
      # 제목 빠른 필터 (텍스트 비어있을 수 있으니 우회: 본문 가져와 검사)
      if url.startswith('cache:'):
        slug = url[6:]
        text = (CACHE_DIR / f'{slug}.txt').read_text(encoding='utf-8')
      else:
        text = fetch_news_body(page, url, use_cache=True)
      if not text:
        continue
      # sales 보도자료 키워드 매칭
      if not any(p.search(text) for p in TITLE_PATTERNS):
        continue
      parsed = parse_press_release(text)
      if parsed is None:
        continue
      if parsed['year'] < args.year_from or parsed['year'] > year_to:
        continue
      parsed['source_url'] = url if not url.startswith('cache:') else BASE
      parsed_list.append(parsed)
      logger.debug(f'  parsed {parsed["year"]} 1-{parsed["last_month"]}월: total={parsed["total"]}, '
                   f'companies={len(parsed["by_company"])}')
    b.close()

  logger.info(f'보도자료 파싱: {len(parsed_list)}건 · 외부 요청 {REQUESTS}')
  if not parsed_list:
    # 0건을 성공으로 둔다(사용자 선택 2026-12-04) — uzavtosanoat 가 2026-06 뒤로 판매 발표를 멈춰 짧은 목록 창엔
    # 발표가 없는 달이 정상이다. 쌓인 누계는 DB 에 있어 다시 계산할 것도 없다. 7월~ 은 UzDaily 경제재정부 누계가 잇는다.
    logger.warning('파싱된 보도자료 0건 — 새 발표 없음(목록 창 안). 형식 변경이 의심되면 --max-pages 를 늘려 확인할 것')
    return 0
  snaps = [{
    'kind': p['kind'], 'year': p['year'], 'last_month': p['last_month'], 'source_type': 'uzavtosanoat',
    'source_url': p['source_url'], 'publish_date': None,
    'values': {(c, '', ''): v for c, v in p['by_company'].items()},
  } for p in parsed_list]

  with WriteSession() as w:
    saved = save_snapshots(w, snaps, args.dry_run)
    result = {kind: recompute(w, kind, 'company', MANAGED[kind], 'latest', args.dry_run, pending=snaps)
              for kind in ('sales', 'production')}
  logger.info(f'누계 스냅샷 저장 {saved}행 · 재계산 {result}')

  ts = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
  log_path = RUN_LOG_DIR / f'_uzbekistan_sales_run_{ts}.json'
  try:
    with log_path.open('w', encoding='utf-8') as f:
      json.dump({'parsed_count': len(parsed_list), 'saved': saved, 'recompute': result,
                 'parsed_sample': parsed_list[:3]}, f, ensure_ascii=False, indent=2, default=str)
    logger.info(f'결과 로그: {log_path}')
  except Exception as e:
    logger.warning(f'결과 로그 저장 실패: {e}')

  logger.success('dry-run 종료 (DB 쓰기 없음)' if args.dry_run else 'uzbekistan_auto_stats 회사별 갱신 완료')
  return 0


if __name__ == '__main__':
  try:
    sys.exit(main())
  except KeyboardInterrupt:
    sys.exit(130)
  except Exception as e:
    logger.exception(f'예기치 못한 오류: {e}')
    sys.exit(1)
