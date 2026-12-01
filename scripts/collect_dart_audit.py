#!/usr/bin/env python3
"""
국내 비상장 외감법인의 연결감사보고서를 DART에서 직접 파싱해 재무 데이터를 수집한다.

흐름:
  1) companies 테이블에서 data_source='dart' 회사 로드(dart_corp_code 수동 매핑 포함).
  2) _resolve_corp_code: DB 매핑 우선 → corpCode.xml 양방향 정규화 매치 → 부분 일치 +
     자동차 업종(induty prefix) 우선.
  3) _get_audit_rcpt: 회계연도 N 보고서 후보 수집(검색 기간 N년부터 N+5년) →
     [기재정정] > 연결 > 별도 + 최신 rcept_dt 점수로 1건 선택.
  4) _get_main_doc_url: sub_docs 우선, 실패 시 main.do 트리 노드 직접 파싱(length 최대값 본문).
  5) _fetch_tables: HTML 테이블 다운로드(지수 백오프 3회 재시도). PDF 전용 보고서는 검출 후 WARN.
  6) _parse_financial_tables: 표 단위(백만원/천원/원) 자동 인식 + 동적 숫자 컬럼 감지로 파싱.
  7) financials upsert. dedup은 같은 (company_id, fiscal_year)에 대해 더 최근 보고서가 우선,
     값이 다른 컬럼은 WARN 로그(정정 추적).

단위: DART 문서의 원(KRW) 단위 → 백만원으로 변환해 저장.
"""
import calendar
import contextlib
import io as _io_mod
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from dotenv import dotenv_values, load_dotenv
from loguru import logger

load_dotenv(Path(__file__).parent / '.env')
load_dotenv(Path(__file__).parent.parent / '.env.local')

from lib.db import get_client, upsert_rows
from lib.financial_sources import SOURCE_DART

DART_KEY = ''
try:
  _env = dotenv_values(Path(__file__).parent / '.env')
  DART_KEY = _env.get('DART_API_KEY', '')
except Exception:
  pass
DART_KEY = DART_KEY or os.environ.get('DART_API_KEY', '')

MILLION = 1_000_000
GENERATED_COLS = frozenset({'operating_margin', 'gross_margin', 'net_margin', 'debt_ratio'})
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

# DART는 매번 새 연결을 열면 SSL_EOF가 폭증한다 — 모듈 싱글톤 세션으로 keep-alive 유지.
_session = requests.Session()
_session.headers.update(HEADERS)

# 회사 간 sleep (DART rate limit 완화)
COMPANY_SLEEP = float(os.environ.get('COMPANY_SLEEP', '0.5'))
# 정정본 추적용 검색 기간 확장 (회계연도 N → N+AUDIT_LOOKBACK_YEARS년까지 정정 추적)
AUDIT_LOOKBACK_YEARS = int(os.environ.get('AUDIT_LOOKBACK_YEARS', '5'))
# 수집 대상 회계연도 — 직전 회계연도부터 과거 N년치
YEARS_BACK = int(os.environ.get('YEARS_BACK', '4'))
# corp_code 해소 1회당 최대 대기 (단일 회사 hang 방지)
RESOLVE_CORP_CODE_TIMEOUT = int(os.environ.get('RESOLVE_CORP_CODE_TIMEOUT', '60'))
# 회사 단위 처리 최대 대기 (HTTP 호출 5년치 누적 hang 방지)
COMPANY_TIMEOUT = int(os.environ.get('COMPANY_TIMEOUT', '1800'))

# DART 계정명 → DB 컬럼 매핑 (완전 일치 우선, 부분 일치 fallback)
ACCT_TO_DB: dict[str, str] = {
  '매출액': 'revenue',
  '매출': 'revenue',
  '영업수익': 'revenue',
  '수익(매출액)': 'revenue',
  '매출(영업수익)': 'revenue',
  '매출원가': 'cogs',
  '판매비와관리비': 'sga',
  '판매비및관리비': 'sga',
  '판관비': 'sga',
  '영업이익': 'operating_income',
  '영업이익(손실)': 'operating_income',
  '영업손실': 'operating_income',
  '당기순이익': 'net_income',
  '당기순손실': 'net_income',
  '당기순이익(손실)': 'net_income',
  '지배기업주주귀속순이익': 'net_income',
  '자산총계': 'total_assets',
  '부채총계': 'total_liabilities',
  '자본총계': 'total_equity',
  '재고자산': 'inventory',
}

# 이름이 「손실」인 줄은 회사마다 적는 법이 둘이다 — (가) 손실을 양수로, 이익을 괄호로
# (나) 보통 부호대로 손실을 괄호로. 이름이 「손실」이면 당기는 손실이므로 당기 칸이 양수면 (가) →
# 줄 전체(당기·전기)를 뒤집고, 괄호면 (나) → 그대로 둔다(`_parse_financial_tables`).
# 2026-12-02 국내기업DB 대조: 부호 그대로 넣어 손실이 이익으로 적재된 행을 원문 산식(매출총이익 − 판관비)으로
# 12행 확인(케이비와이퍼시스템 FY2023 −78억 → +78억 등). 「영업이익(손실)」은 손실 이름 줄이 아니다.
LOSS_LABELS = ('영업손실', '당기순손실')

# 키워드 부분 일치로 잘못 잡힐 가능성이 있는 함정 계정명 — 매칭 거부.
ACCT_REJECT = frozenset({
  '매출원가율',
  '매출총이익', '매출총손익',
  '매출채권', '매출채권및기타채권',
  '단기차입금', '장기차입금',
  '영업외수익', '영업외비용', '기타수익', '기타영업수익',
  '금융수익', '금융비용', '미실현수익', '이연수익',
  '이연법인세자산', '이연법인세부채',
  '영업이익률', '영업비용',
  '비지배지분순이익', '비지배지분', '비지배주주순이익',
  '매출액및영업이익',
  '판매관리비',
})

# 자동차/운송장비/부품 가능 업종 KSIC prefix (한국표준산업분류 대분류 2자리).
# 24=1차금속, 25=금속가공, 26=전자부품, 27=정밀기기, 28=전기장비, 29=기타기계,
# 30=자동차, 31=기타운송장비, 32=가구, 33=기타제품, 46=도매업.
_AUTO_INDUTY_PREFIXES = ('24', '25', '26', '27', '28', '29', '30', '31', '32', '33', '46')

# 법인 형태 접미사/접두사 정규화 — DB(짧음) ↔ DART(정식명) 매칭용.
_LEGAL_FORM_RE = re.compile(r'(주식회사|유한책임회사|유한회사|\(주\)|\(유\))')

# 한글 음역 → 영문 발음 (greedy longest match용 — 긴 자모가 먼저).
_JAMO_TO_ENG: dict[str, str] = {
  '에이치': 'h', '더블유': 'w', '더블류': 'w',  # '더블류'는 흔한 이형 표기
  '에이': 'a', '에스': 's', '에프': 'f', '와이': 'y', '엑스': 'x',
  '제이': 'j', '제트': 'z', '브이': 'v', '아이': 'i', '케이': 'k',
  '비': 'b', '시': 'c', '디': 'd', '이': 'e', '지': 'g',
  '엘': 'l', '엠': 'm', '엔': 'n', '오': 'o', '피': 'p',
  '큐': 'q', '알': 'r', '티': 't', '유': 'u',
}

# 자동차 부품 업계 한국어 단어 → 영문 (음역 변환과 동시에 적용).
_KOR_WORD_TO_ENG: dict[str, str] = {
  '오토모티브': 'automotive', '모티브': 'motiv',
  '시스템즈': 'systems', '시스템스': 'systems', '시스템': 'system',
  '테크놀로지스': 'technologies', '테크놀로지': 'technology', '테크': 'tech',
  '모듈': 'module', '모빌리티': 'mobility',
  '에너지': 'energy', '솔루션': 'solution', '인더스트리': 'industry',
  '글로벌': 'global', '코리아': 'korea', '아메리카': 'america',
  '오토텍': 'autotech', '일렉트로닉스': 'electronics', '인터내셔널': 'international',
  '컴포넌트': 'component', '컴포넌츠': 'components',
  '머티리얼스': 'materials', '머티리얼': 'material',
  '엔지니어링': 'engineering', '디자인': 'design',
  '센서스': 'sensors', '센서': 'sensor', '컨트롤스': 'controls', '컨트롤': 'control',
  '와이퍼': 'wiper', '미러': 'mirror', '씰': 'seal',
  '메탈': 'metal', '플라스틱': 'plastic', '러버': 'rubber', '폴리머': 'polymer',
  '바디': 'body', '섀시': 'chassis', '엔진': 'engine',
  '브레이크스': 'brakes', '브레이크': 'brake',
  '트랜스미션': 'transmission', '미션': 'mission', '드라이브': 'drive',
  '액슬': 'axle', '베어링스': 'bearings', '베어링': 'bearing',
  '클러치': 'clutch', '필터': 'filter', '램프': 'lamp',
  '디스플레이': 'display', '카메라': 'camera',
  '커넥티비티': 'connectivity', '커넥터': 'connector',
  '하니스': 'harness', '하네스': 'harness', '와이어링': 'wiring', '와이어': 'wire',
  '인터페이스': 'interface', '한국': 'korea',
  '홀딩스': 'holdings', '홀딩': 'holding', '그룹': 'group',
  '인베스트먼트': 'investment', '캐피탈': 'capital', '캐피털': 'capital',
}

# greedy longest match용 변환 테이블 (단어 사전 + 자모 매핑, 키 길이 내림차순).
_KOR_TO_ASCII_TABLE: list[tuple[str, str]] = sorted(
  list(_KOR_WORD_TO_ENG.items()) + list(_JAMO_TO_ENG.items()),
  key=lambda kv: -len(kv[0]),
)

# 영문 약어 → 한글 자모 음역 (DB 'HL클레무브' ↔ DART '에이치엘클레무브' 매칭용).
_ENG_TO_JAMO: dict[str, str] = {
  'A': '에이', 'B': '비', 'C': '씨', 'D': '디', 'E': '이', 'F': '에프',
  'G': '지', 'H': '에이치', 'I': '아이', 'J': '제이', 'K': '케이', 'L': '엘',
  'M': '엠', 'N': '엔', 'O': '오', 'P': '피', 'Q': '큐', 'R': '알',
  'S': '에스', 'T': '티', 'U': '유', 'V': '브이', 'W': '더블유', 'X': '엑스',
  'Y': '와이', 'Z': '제트',
}


def _normalize_corp_name(name: str) -> str:
  """회사명에서 법인 형태와 공백을 제거해 매칭 키 형태로 정규화."""
  s = _LEGAL_FORM_RE.sub('', name or '')
  return re.sub(r'\s+', '', s).strip()


def _name_contains_match(corp_norm: str, target_norm: str) -> bool:
  """정규화된 DART corp명(corp_norm)과 우리 회사명(target_norm)의 부분일치 여부.

  방향별로 위험도가 다르다:
    - target_norm(우리 전체 이름)이 corp_norm에 포함 → 안전(우리 이름이 더 긴 corp명의 부분).
      허용.
    - corp_norm(DART의 짧은 이름)이 target_norm에 포함 → 오매칭 위험. 과거 길이가드가 없어
      '워트' in '한국파워트레인', '지디' in '인지디스플레이'가 참이 되어 엉뚱한 상장사로
      해소됐다. 최소 3자 + 우리 이름 길이의 50% 이상 + 접두/접미 경계일 때만 허용
      (중간 부분문자열 매칭 차단).
  """
  if not corp_norm or not target_norm:
    return False
  if target_norm in corp_norm:
    return True
  if corp_norm in target_norm:
    return (
      len(corp_norm) >= 3
      and len(corp_norm) >= len(target_norm) * 0.5
      and (target_norm.startswith(corp_norm) or target_norm.endswith(corp_norm))
    )
  return False


def _corp_name_for_code(dart, corp_code: str) -> str | None:
  """corp_code로 DART corp_name을 역조회한다(자동캐시 전 완전일치 재검증용)."""
  codes = getattr(dart, 'corp_codes', None)
  if codes is None or codes.empty:
    return None
  hit = codes[codes['corp_code'].astype(str) == str(corp_code)]
  if hit.empty:
    return None
  return str(hit.iloc[0].get('corp_name') or '')


# ── 동명이인 엔티티 검증 ─────────────────────────────────────────────────────
# 이름으로 해석한 corp_code가 "진짜 그 회사"인지 DART 프로필(상장코드/주소/홈페이지)로
# 확증한다. find_corp_code(name)는 동명 여럿 중 첫 행만 돌려줘 다스·삼송·워트/지디류
# 오배정을 막지 못했다(메모리 project_domestic_data_contamination_2026_07_17).
#
# 2단계 국가 SLD(.co.kr/.or.kr 등) — 이 경우 등록가능 도메인이 3라벨이라 서브도메인을 흡수.
_CCTLD_SLDS = frozenset({'co', 'or', 'ne', 'go', 're', 'pe', 'ac', 'com', 'net', 'org', 'gov', 'edu'})


def _domain_key(url: str | None) -> str:
  """홈페이지 URL을 비교용 등록가능 도메인 코어로 정규화.

  스킴·www·경로·쿼리·포트를 제거하고 소문자화. '.co.kr'류 2단계 SLD는 3라벨을 남긴다.
  예: 'https://www.kftec.com/'→'kftec.com', 'www.samsung.com/sec'→'samsung.com',
      'http://sub.foo.co.kr'→'foo.co.kr'. 파싱 불가/빈값은 ''.
  """
  if not url:
    return ''
  s = str(url).strip().lower()
  s = re.sub(r'^[a-z][a-z0-9+.\-]*://', '', s)  # 스킴 제거
  s = re.split(r'[/?#]', s, maxsplit=1)[0]  # 경로/쿼리/프래그먼트 제거
  s = s.split('@')[-1]  # userinfo 제거
  s = s.split(':')[0]  # 포트 제거
  if s.startswith('www.'):
    s = s[4:]
  s = s.strip('.')
  if not s or '.' not in s:
    return s
  labels = s.split('.')
  if len(labels) >= 3 and labels[-2] in _CCTLD_SLDS:
    return '.'.join(labels[-3:])
  return '.'.join(labels[-2:])


def _verify_corp_identity(info: dict | None, profile: dict | None) -> str:
  """DART company.json(info)과 우리 회사 프로필(profile)의 개체 동일성 판정.

  반환:
    'confirm' — 강한 일치(상장코드 일치, 또는 홈페이지 도메인 일치).
    'reject'  — 강한 모순(상장코드 불일치, 상장/비상장 구분 어긋남, 비상장 placeholder의 상장 승격).
    'unknown' — 판별 근거 부족.

  ⚠️ hm_url은 모회사/JV 도메인 잡음이 섞이므로(우진공업 hm_url=ngkntk.co.kr) 도메인
     '불일치'만으로는 reject하지 않는다 — 일치할 때만 confirm 근거로 쓴다.
  profile 키: ticker, data_source, market, homepage_url. info 키: stock_code, corp_cls, hm_url.
  """
  if not isinstance(info, dict) or not isinstance(profile, dict):
    return 'unknown'

  dart_stock = re.sub(r'\D', '', str(info.get('stock_code') or ''))
  corp_cls = str(info.get('corp_cls') or '').strip().upper()
  dart_listed = bool(dart_stock) or corp_cls in ('Y', 'K', 'N')

  our_ticker = re.sub(r'\D', '', str(profile.get('ticker') or ''))
  our_source = str(profile.get('data_source') or '').strip().lower()
  our_market = str(profile.get('market') or '').strip()
  our_listed = bool(our_market) or our_source in ('fnguide', 'pykrx', 'pykrx+dart')

  # 신호1: 상장코드 교차검증 (결정적). KRX 코드는 6자리, '0015S0'류는 숫자만 5자리.
  if our_listed and len(our_ticker) >= 5:
    if dart_stock:
      return 'confirm' if dart_stock == our_ticker else 'reject'
    return 'reject'  # 우리는 상장인데 resolved corp가 비상장 → 다른 개체
  if not our_listed and our_source == 'dart' and dart_listed:
    return 'reject'  # 비상장 placeholder가 상장 동명사로 승격(워트/지디형)

  # 신호2: 홈페이지 도메인 일치 (불일치는 reject 안 함 — 도메인 잡음 방어)
  our_dom = _domain_key(profile.get('homepage_url'))
  dart_dom = _domain_key(info.get('hm_url'))
  if our_dom and dart_dom and our_dom == dart_dom:
    return 'confirm'

  return 'unknown'


def _identity_allows(verdict: str, candidate_count: int) -> bool:
  """동명이인 방어 정책: 'confirm'→통과, 'reject'→차단, 'unknown'→동명(후보 2개↑)일 때만 차단.

  즉 동명이인이 존재해 오배정 위험이 실재할 때만 미확증 해석을 막고, 동명이 없으면(후보 1개)
  홈페이지 확증이 없어도 그대로 수집한다(사용자 결정 — '동명 있을 때만 차단')."""
  if verdict == 'confirm':
    return True
  if verdict == 'reject':
    return False
  return candidate_count < 2


def _fetch_corp_info(corp_code: str) -> dict | None:
  """DART company.json 조회 → status=='000' dict, 실패/미존재는 None."""
  if not corp_code or not DART_KEY:
    return None
  try:
    info = _with_retry(
      _session.get,
      'https://opendart.fss.or.kr/api/company.json',
      params={'crtfc_key': DART_KEY, 'corp_code': str(corp_code)},
      timeout=(10, 15),
      _attempts=2,
      _deadline=30,
    ).json()
  except Exception as e:
    logger.debug(f'company.json 조회 실패 ({corp_code}): {e}')
    return None
  return info if isinstance(info, dict) and info.get('status') == '000' else None


def _identity_verdict_for_code(corp_code: str, profile: dict | None) -> str:
  """corp_code의 DART 프로필을 조회해 profile과 동일성 판정.

  네트워크/조회 실패 시 'unknown' — 일시 장애가 대량 오차단(no_match 폭증)으로 번지지 않게."""
  info = _fetch_corp_info(corp_code)
  if info is None:
    return 'unknown'
  return _verify_corp_identity(info, profile)


def _ascii_part(s: str) -> str:
  """문자열에서 ASCII 영문/숫자만 추출(소문자화). 영문/한글 혼용 매칭용.

  예: 'SNT모티브' → 'snt', 'SNT Motiv' → 'sntmotiv', '에스엔티모티브' → ''
  """
  return re.sub(r'[^A-Za-z0-9]+', '', s or '').lower()


def _ascii_to_korean(s: str) -> str:
  """영문 알파벳을 한글 자모 음역으로, 한글/숫자는 그대로 유지.

  DB가 영문 약어를 그대로 쓰지만(예: 'HL클레무브') DART corp_name은
  완전 한글 음역(예: '에이치엘클레무브')일 때의 매칭 보완용.

  예: 'HL클레무브' → '에이치엘클레무브', 'KBI메탈' → '케이비아이메탈',
      'SNT다이내믹스' → '에스엔티다이내믹스'
  """
  if not s:
    return ''
  result: list[str] = []
  for ch in s:
    if ch.isascii() and ch.isalpha():
      result.append(_ENG_TO_JAMO.get(ch.upper(), ''))
    else:
      result.append(ch)
  return ''.join(result)


def _korean_to_ascii(s: str) -> str:
  """한글 음역·자동차 업계 한국어 단어를 영문 ASCII로 변환.

  greedy longest match: 긴 단어/자모를 먼저 매칭(예: '에이치'→'h'가 '에이'→'a'보다 우선).
  변환된 영문과 원본 ASCII만 살리고 소문자화. 변환 불가 한글은 제거.

  예: '에스에이치비' → 'shb', '에스엠알오토모티브모듈코리아' → 'smrautomotivemodulekorea',
      '케이비와이퍼시스템' → 'kbwipersystem', '한국에스케이에프씰' → 'koreaskfseal'
  """
  if not s:
    return ''
  result: list[str] = []
  i = 0
  n = len(s)
  while i < n:
    matched = False
    for kor, eng in _KOR_TO_ASCII_TABLE:
      if s.startswith(kor, i):
        result.append(eng)
        i += len(kor)
        matched = True
        break
    if not matched:
      ch = s[i]
      if 'A' <= ch <= 'Z' or 'a' <= ch <= 'z' or '0' <= ch <= '9':
        result.append(ch)
      i += 1
  return re.sub(r'[^A-Za-z0-9]+', '', ''.join(result)).lower()


def _is_transient_error(e: Exception) -> bool:
  """일시적 네트워크/SSL 에러만 재시도 대상으로 판정."""
  if isinstance(e, FuturesTimeout):
    return True
  msg = str(e).lower()
  return (
    isinstance(e, (requests.exceptions.ConnectionError, requests.exceptions.Timeout))
    or 'ssleof' in msg
    or 'connection reset' in msg
    or 'connection broken' in msg
    or 'timed out' in msg
  )


def _with_retry(
  fn,
  *args,
  _attempts: int = 5,
  _backoff: float = 1.0,
  _deadline: float | None = None,
  _silence_stdout: bool = False,
  **kwargs,
):
  """지수 백오프 재시도. 일시적 네트워크/SSL 에러만 재시도, 다른 예외는 즉시 raise.
  기본 2회(즉시+1회 재시도, 0.5s 대기). _deadline 지정 시 별도 스레드에서 실행해 시간 초과면
  강제로 TimeoutError 발생(OpenDartReader 내부의 무한 hang 방어용).
  _silence_stdout=True 시 fn 호출 동안 stdout을 캡처(OpenDartReader가 status 013 같은
  빈 응답을 raw print하는 노이즈 차단)."""
  last = None

  def _silencer():
    return (
      contextlib.redirect_stdout(_io_mod.StringIO())
      if _silence_stdout
      else contextlib.nullcontext()
    )

  for i in range(_attempts):
    try:
      with _silencer():
        if _deadline is None:
          return fn(*args, **kwargs)
        # `with ThreadPoolExecutor` 패턴은 __exit__에서 shutdown(wait=True) 호출 →
        # FuturesTimeout fire 후에도 백그라운드 thread가 SSL 핸드셰이크에서 무한
        # hang하면 with 블록을 못 빠져나가 outer 호출도 마비. shutdown(wait=False,
        # cancel_futures=True)로 thread leak 허용하되 메인 흐름은 즉시 다음 시도로.
        ex = ThreadPoolExecutor(max_workers=1)
        try:
          return ex.submit(fn, *args, **kwargs).result(timeout=_deadline)
        finally:
          ex.shutdown(wait=False, cancel_futures=True)
    except Exception as e:
      last = e
      if i < _attempts - 1 and _is_transient_error(e):
        wait = _backoff * (2 ** i)
        logger.debug(f'  재시도 {i+1}/{_attempts} ({type(e).__name__}: {e}) → {wait}s 대기')
        time.sleep(wait)
        continue
      raise
  raise last  # 도달하지 않음


def _target_years() -> list[int]:
  """직전 회계연도부터 과거 YEARS_BACK 년치 (최신 우선)."""
  this_year = datetime.now().year
  return list(range(this_year - 1, this_year - 1 - YEARS_BACK, -1))


def _get_dart():
  """OpenDartReader 클라이언트 반환."""
  try:
    from opendartreader import OpenDartReader as ODR
  except ImportError:
    try:
      import OpenDartReader as ODR  # 구버전(단일 파일 모듈) 호환
    except ImportError as e:
      logger.error(f'OpenDartReader import 실패: {e!r}')
      return None
  if not DART_KEY:
    logger.error('DART_API_KEY 없음')
    return None
  return ODR(DART_KEY)


def _normalize(s: str) -> str:
  """공백·비공백(\xa0) 문자 제거해 계정명을 정규화한다."""
  return re.sub(r'[\s\xa0]+', '', s)


def _parse_num(s: str) -> float | None:
  """문자열에서 숫자 파싱. 괄호는 음수로 처리.

  콤마는 한국 회계 천 단위 구분자만 허용 (3자리 그룹).
  주석번호 셀(예: '6,27,35', '17,18')은 콤마 위치가 비표준이라 None을 반환.
  """
  s = s.strip().replace(' ', '')
  negative = s.startswith('(') and s.endswith(')')
  s = s.strip('()')
  if not s or s in ('-', '', 'None'):
    return None
  if ',' in s:
    body = s.lstrip('-')
    parts = body.split(',')
    if not parts[0].isdigit() or not (1 <= len(parts[0]) <= 3):
      return None
    for p in parts[1:]:
      head = p.split('.')[0]
      if not head.isdigit() or len(head) != 3:
        return None
    s = s.replace(',', '')
  try:
    v = float(s)
    return -v if negative else v
  except (ValueError, TypeError):
    return None


def _clean_acct(raw: str) -> str:
  """계정명 정규화: 공백 제거 → 주석·서수 접두어 제거."""
  s = _normalize(raw)
  s = re.sub(r'\(주석\d+.*?\)', '', s)
  s = re.sub(r'^[Ⅰ-Ⅿⅰ-ⅿ가-힣]+\.', '', s)
  s = re.sub(r'^\(\d+\)\.?', '', s)
  s = re.sub(r'^\d+\.', '', s)
  return s.strip()


def _match_acct(raw: str) -> str | None:
  """계정명을 ACCT_TO_DB에서 찾는다. 완전 일치 → 부분 일치 순. ACCT_REJECT는 거부."""
  clean = _clean_acct(raw)
  if not clean:
    return None
  if clean in ACCT_REJECT or any(rej in clean for rej in ACCT_REJECT):
    return None
  if clean in ACCT_TO_DB:
    return ACCT_TO_DB[clean]
  for key, col in ACCT_TO_DB.items():
    if key in clean:
      return col
  return None


_UNIT_TO_DIVIDER = {'백만원': 1, '천원': 1000, '원': MILLION}

# 「(단위:원)」·「(단위 : 백만원)」처럼 **표가 스스로 밝힌** 단위 선언.
# 🔴 «백만원» 을 «원» 보다 먼저 재야 한다 — '백만원' 안에 '원' 이 들어 있다.
_UNIT_DECL_RE = re.compile(r'단위\s*[:：]?\s*\(?\s*(백만원|천원|원)')


def _detect_unit_divider(tbl_text: str) -> int:
  """텍스트에서 단위(백만원/천원/원) 인식 → 백만원 환산 divider 반환.

  🔴 **선언(`(단위:원)`)이 있으면 그것만 믿는다**(2026-09-11 실측). 종전엔 선언과
  무관하게 '천원'·'백만원' 이 **아무 데나** 들어 있으면 잡았다. 진영산업 FY2023
  연결손익계산서는 선언이 `(단위:원)` 인데 본문 어딘가에 '천원' 이 있어 divider 가
  1,000 으로 잡혔고, 매출이 **1,000배**(1,488억 → 148.8조)로 적재됐다.
  ⚠️ 급변 검사(3배)로는 못 잡는다 — 잡히긴 하지만 «어느 쪽이 틀렸는지» 를 못 가른다.
  """
  m = _UNIT_DECL_RE.search(tbl_text)
  if m:
    return _UNIT_TO_DIVIDER[m.group(1)]
  # 선언이 없으면 옛 방식(맨 키워드)으로 폴백한다 — 선언을 생략한 보고서가 있다.
  if '백만원' in tbl_text:
    return 1
  if '천원' in tbl_text:
    return 1000
  return MILLION


def _table_unit_divider(table) -> int:
  """표 본문 + 직전 5개 sibling 텍스트에서 단위 인식.
  단위 표기가 표 위 sibling 요소(예: '(단위:백만원)')에 있는 보고서 대응.

  🔴 **sibling 의 선언이 표 본문의 맨 키워드를 이긴다** — 실제 보고서에서 단위 선언은
  표 «바로 위» 에 있고(`(단위:원)`), 표 본문에 스쳐 든 '천원' 은 계정명·주석 문구다.
  그래서 sibling 부터 차례로 «선언» 을 찾고, 아무 데도 선언이 없을 때만 본문 키워드로
  폴백한다(진영산업 FY2023 실측 · 위 `_detect_unit_divider` 참조).
  """
  own = _normalize(table.get_text())
  # 🔴 **표 «머리» → 표 «위» → 표 «본문» 순서다**(2026-09-11 실측 2건).
  #    표 본문 아래쪽에는 **다른 행을 위한 단위 선언**이 또 있다 — 현대위아 FY2021
  #    연결손익계산서 맨 끝 주당이익 줄의 `(단위:원)` 을 표 단위로 읽어 매출이
  #    7.53조 → **7.5백만원**(100만분의 1)이 됐다. 표 단위 선언은 표 바로 위에 있고
  #    (`(단위:백만원)`), 표 안에 있다면 첫 두 행이다.
  head = ' '.join(_normalize(tr.get_text()) for tr in table.find_all('tr')[:2])
  texts = [head]
  prev = table
  for _ in range(5):
    prev = prev.find_previous(['p', 'div', 'td', 'b', 'strong', 'span', 'th'])
    if prev is None:
      break
    texts.append(_normalize(prev.get_text()))
  texts.append(own)

  for t in texts:
    m = _UNIT_DECL_RE.search(t)
    if m:
      return _UNIT_TO_DIVIDER[m.group(1)]
  return _detect_unit_divider(' '.join(texts))


def _filter_annotation_nums(nums: list[float]) -> list[float]:
  """주석번호처럼 자릿수가 본 데이터보다 4자리 이상 작은 값을 제거.
  예: 손익계산서 매출액 행 [33, 125_356_270_873, 117_677_526_325]에서 '33'은 주석번호."""
  if len(nums) < 2:
    return nums
  nonzero = [abs(v) for v in nums if v != 0]
  if not nonzero:
    return nums
  mx = max(nonzero)
  threshold = mx / 10000
  return [v for v in nums if v == 0 or abs(v) >= threshold]


def _strip_leading_note_no(nums: list[float]) -> list[float]:
  """계정명 바로 뒤에 붙은 «주석 번호» 를 떼어낸다.

  🔴 2026-09-11 실측: 현대트랜시스 FY2022 연결손익계산서의 영업이익 행이
  `['영업이익', '34', '151,726', '95,016']` 이라 **주석 번호 34 가 당기 영업이익**으로
  적재됐다(실제 1,517억). `_filter_annotation_nums` 의 «최댓값의 1/10,000» 문턱은
  34 vs 151,726(4,462배)을 못 넘어 그대로 통과시킨다.

  판정은 **주석 번호의 생김새 셋을 모두** 만족할 때만 한다(정상 값을 지우지 않기 위해):
    ① 개수가 홀수다 — 떼면 «당기·전기» 짝이 맞는다
    ② 맨 앞이 1,000 미만의 **정수**다 (주석 번호는 한두 자리)
    ③ 나머지 값이 그보다 **1,000배 이상** 크다
  """
  if len(nums) < 3 or len(nums) % 2 == 0:
    return nums
  head, rest = nums[0], nums[1:]
  if not head or abs(head) >= 1000 or not float(head).is_integer():
    return nums
  mx = max((abs(v) for v in rest), default=0)
  return rest if abs(head) * 1000 <= mx else nums


# 손익계산서/재무상태표 '본표' 계정 스코프 — 주석(note) 표에서 계정이 새어드는 것 차단.
_INCOME_STMT_COLS = frozenset({'revenue', 'cogs', 'sga', 'operating_income', 'net_income'})
_BALANCE_STMT_COLS = frozenset({'total_assets', 'total_liabilities', 'total_equity', 'inventory'})


def _parse_financial_tables(tables: list) -> dict[str, dict[str, float | None]]:
  """재무제표 테이블 목록에서 {db_col: {current, prior}} 형태로 파싱한다.

  주석(note) 유출 차단: 손익계정(매출원가 등)은 '손익계산서 본표'(매출액 + 영업이익/
  당기순이익 동시 보유)에서만, 대차계정은 '재무상태표 본표'(자산총계 + 부채/자본총계
  동시 보유)에서만 추출한다. 성질별 손익계산서엔 매출원가 행이 없어, 문서 전체(재무제표+
  주석 200여 표)를 훑으면 매출원가를 주석에서 잘못 집어 단위(천원 미변환 1000×)·계정
  (세부라인) 오적재가 났다(케이비오토텍·평화기공 실측 2026-07-18).

  표 구조 처리: 계정명 셀(첫 셀) 다음의 모든 셀에서 숫자 컬럼을 동적으로 추출.
  - 짝수 개 숫자: [당기세부..당기합계, 전기세부..전기합계] 가정 → 양쪽 마지막(합계) 사용.
  - 홀수 개 숫자(또는 2개): 첫 두 개를 당기/전기로 사용.
  - 단일: 당기만.
  """
  result: dict[str, dict[str, float | None]] = {}
  seen: set[str] = set()
  income_done = False    # 첫 손익계산서 본표 소비 여부
  balance_done = False   # 첫 재무상태표 본표 소비 여부

  for tbl in tables:
    tbl_text = _normalize(tbl.get_text())
    if not any(kw in tbl_text for kw in ACCT_TO_DB):
      continue

    # 행별 (cells, db_col) 선계산 → 표가 손익계산서/재무상태표 본표인지 판별
    rows: list[tuple[list[str], str | None]] = []
    for row in tbl.find_all('tr'):
      cells = [td.get_text(strip=True) for td in row.find_all(['th', 'td'])]
      if len(cells) < 2:
        continue
      rows.append((cells, _match_acct(cells[0])))

    row_cols = {c for _, c in rows if c}
    is_income = 'revenue' in row_cols and ('operating_income' in row_cols or 'net_income' in row_cols)
    is_balance = 'total_assets' in row_cols and ('total_liabilities' in row_cols or 'total_equity' in row_cols)

    # 첫 본표만 소비한다. 뒤쪽 요약표(전 계정 보유·단위 상이)가 본표에 없던 계정
    # (성질별 손익계산서엔 매출원가 없음)을 다른 단위로 채우는 오적재를 차단.
    allowed: set[str] = set()
    if is_income and not income_done:
      allowed |= _INCOME_STMT_COLS
    if is_balance and not balance_done:
      allowed |= _BALANCE_STMT_COLS
    if not allowed:
      continue  # 본표 아님(주석) 또는 이미 소비한 본표 유형(뒤 요약표) — 스킵

    divider = _table_unit_divider(tbl)

    for cells, db_col in rows:
      if db_col is None or db_col not in allowed or db_col in GENERATED_COLS or db_col in seen:
        continue

      # 계정명 셀 이후의 모든 셀에서 숫자만 추출 (주석 번호·빈 셀·기호 무시)
      nums = [v for c in cells[1:] for v in (_parse_num(c),) if v is not None]
      if not nums:
        continue
      # 자릿수가 본 데이터보다 4자리 이상 작은 값(주석번호 등)을 제거
      nums = _filter_annotation_nums(nums)
      nums = _strip_leading_note_no(nums)

      n = len(nums)
      if n == 1:
        curr, prior = nums[0], None
      elif n == 2:
        curr, prior = nums[0], nums[1]
      elif n % 2 == 0:
        # 짝수: [당기..당기합계, 전기..전기합계] → 양쪽 마지막
        half = n // 2
        curr, prior = nums[half - 1], nums[n - 1]
      else:
        curr, prior = nums[0], nums[1]

      # 손실 이름 줄: 당기 칸이 양수(또는 0)면 «손실을 양수로 적는» 회사 → 당기·전기 모두 뒤집는다(LOSS_LABELS 주석)
      if any(lab in _clean_acct(cells[0]) for lab in LOSS_LABELS) and curr >= 0:
        curr, prior = -curr, (-prior if prior is not None else None)

      result[db_col] = {
        'current': curr / divider,
        'prior': prior / divider if prior is not None else None,
      }
      seen.add(db_col)

    # 이 본표를 소비했으면 해당 유형을 완료 처리 — 뒤 요약표는 무시
    if is_income:
      income_done = True
    if is_balance:
      balance_done = True

  return result


def _score_report(report_nm: str, rcept_dt: str) -> tuple[int, str]:
  """보고서 우선순위 점수. (등급, rcept_dt) — 큰 값이 우선.

  등급 가중치:
    + 4점: [기재정정] 포함 (정정본 우선)
    + 2점: '연결' 포함 (연결재무제표 우선)
    + 1점: '감사보고서' 포함 (다른 공시 제외)
  rcept_dt: 동률일 때 최신순.
  """
  score = 0
  if '[기재정정]' in report_nm:
    score += 4
  if '연결' in report_nm:
    score += 2
  if '감사보고서' in report_nm:
    score += 1
  return (score, rcept_dt)


# 보고서명에 박힌 회계연도 — '감사보고서 (2022.12)' · '[기재정정]연결감사보고서 (2021.12)'.
_STATED_FY_RE = re.compile(r'\((\d{4})\.(\d{2})\)')


def _stated_fiscal_year(report_nm: str) -> int | None:
  """보고서명이 «스스로 밝힌» 회계연도. 없으면 None.

  🔴 이것이 있으면 제출일 추정보다 **항상 우선**한다. 제출일 추정은 정정 공시 앞에서
  무력하기 때문이다 — 2025년 11월에 낸 `[기재정정]감사보고서 (2022.12)` 를 제출일로
  재면 FY2025 가 되어, 진짜 FY2025 보고서를 제치고 3년 전 실적이 적재된다
  (2026-09-11 실측: 세진 FY2025 → 2022 정정본 · 동희하이테크 FY2025 → 2023 정정본).
  """
  m = _STATED_FY_RE.search(report_nm or '')
  if not m:
    return None
  year, month = int(m.group(1)), int(m.group(2))
  if not 1 <= month <= 12:
    return None
  return year


def _period_keys(report_nm: str | None, year: int) -> tuple[tuple[int, str], tuple[int, str]]:
  """보고서 → 당기·전기의 `(fiscal_year, period_end_date)`.

  보고서명 「(YYYY.MM)」의 결산월이 12월이 아니면 AGENTS.md 「비-12월 결산 fiscal_year」 규칙대로
  결산일이 속한 해 − 1 을 회계연도로, 실제 결산일을 `period_end_date` 로 쓴다(감사보고서 (2024.03) →
  FY2023 · 2024-03-31). 예전엔 늘 `{year}-12-31` 이라 3월 결산 22곳이 한 해 밀려 있었다(2026-12-02).
  결산월을 안 밝힌 보고서는 요청 연도의 12월로 둔다.
  """
  m = _STATED_FY_RE.search(report_nm or '')
  month = int(m.group(2)) if m else 12
  if not m or month == 12 or not 1 <= month <= 12:
    return (year, f'{year}-12-31'), (year - 1, f'{year - 1}-12-31')
  end_year = int(m.group(1))

  def end(y: int) -> str:
    return f'{y}-{month:02d}-{calendar.monthrange(y, month)[1]:02d}'

  return (end_year - 1, end(end_year)), (end_year - 2, end(end_year - 1))


def _request_years(years: list[int], fiscal_year_end_month: int | None) -> list[int]:
  """보고서 표기 연도로 찾을 목록. 12월이 아닌 회사는 표기 연도가 회계연도보다 1 크므로 한 해씩 민다
  (안 밀면 가장 최근 사업연도 — 예: 2026.03 결산 = FY2025 — 를 영영 못 받는다)."""
  if fiscal_year_end_month in (None, 12):
    return list(years)
  return [y + 1 for y in years]


def _infer_fiscal_year_from_rcept(rcept_dt: str) -> int | None:
  """rcept_dt(YYYYMMDD)에서 회계연도 추정. 1~6월 제출이면 N-1, 7~12월이면 N.

  ⚠️ **보고서명에 연도가 있으면 쓰지 말 것** — `_stated_fiscal_year` 가 우선이다.
  이 함수는 연도를 안 밝힌 보고서에만 쓰는 마지막 수단이다.
  """
  if not rcept_dt or len(rcept_dt) != 8:
    return None
  try:
    y = int(rcept_dt[:4])
    m = int(rcept_dt[4:6])
  except ValueError:
    return None
  return y - 1 if m <= 6 else y


def _get_audit_candidates(
  dart, corp_code: str, fiscal_year: int
) -> list[tuple[str, str, bool]]:
  """회계연도 fiscal_year의 보고서 후보를 **점수 내림차순**으로 돌려준다.

  1순위: 감사보고서. 없으면 연간 사업보고서 fallback (분기·반기 제외).

  🔴 **1등 하나만 쓰면 안 되는 이유**(2026-09-11 실측 · 화승코퍼레이션 FY2021):
  `[첨부정정]사업보고서 (2021.12)` 는 점수가 원본과 같고 접수일만 늦어 1등이 되는데,
  그 문서 트리에는 **정정한 첨부 하나**(`(첨부)재무제표` = 별도)밖에 없다. 원본
  사업보고서에는 `2.연결재무제표` 가 멀쩡히 있다. 1등만 보면 「연결 우선」 정책이
  조용히 뒤집혀 매출이 1/20(별도 777억 vs 연결 1.5조)으로 적재된다.
  → 호출부(`_collect_company`)가 연결을 못 찾으면 다음 후보로 내려간다.

  Returns:
    `[(rcept_no, report_nm, is_consolidated_by_name), ...]` — 없으면 빈 리스트.
  """
  today = datetime.now()
  end_year = min(today.year, fiscal_year + AUDIT_LOOKBACK_YEARS)
  end_date = today.strftime('%Y-%m-%d') if end_year == today.year else f'{end_year}-12-31'

  try:
    filings = _with_retry(
      dart.list,
      corp_code,
      start=f'{fiscal_year}-01-01',
      end=end_date,
      final=False,
      _deadline=60,
      _silence_stdout=True,
    )
  except Exception as e:
    logger.warning(f'{corp_code} {fiscal_year}년: dart.list 실패 — {e}')
    return []

  if filings is None or filings.empty:
    return []

  def _scan(predicate) -> list[tuple[tuple[int, str], str, str, bool]]:
    out: list[tuple[tuple[int, str], str, str, bool]] = []
    for _, row in filings.iterrows():
      rpt = str(row.get('report_nm', ''))
      rcept_no = str(row.get('rcept_no', ''))
      rcept_dt = str(row.get('rcept_dt', ''))
      if not predicate(rpt):
        continue
      # 🔴 보고서가 연도를 밝혔으면 그것만 믿는다. 다르면 «무조건» 버린다 —
      #    옛 코드는 `str(fiscal_year) in rpt` 가 거짓이어도 제출일 추정이 우연히
      #    맞으면 후보로 넣었고, `[기재정정]` 가산점(+4)이 정답을 이겨 3년 전 실적이
      #    최신 연도로 적재됐다(2026-09-11 실측 · 경위 = docs/gotchas-data-collection.md).
      stated = _stated_fiscal_year(rpt)
      if stated is not None:
        if stated != fiscal_year:
          continue
      elif _infer_fiscal_year_from_rcept(rcept_dt) != fiscal_year:
        continue
      score = _score_report(rpt, rcept_dt)
      out.append((score, rcept_no, rpt, '연결' in rpt))
    return out

  # 1순위: 감사보고서
  # 🔴 **「감사보고서제출」은 감사보고서가 아니다**(2026-09-11 실측). 상장사가 내는
  #    «제출했다는 알림» 공시로, 연도 표기가 없어 제출일 추정에 의존하게 되고 첨부가
  #    별도재무제표뿐인 경우가 있다. 이것을 1순위로 집으면 사업보고서(연결 포함)로
  #    폴백하지 못한다 — 상장사 FY2021~22 보강이 전부 별도로 들어간 원인이었다.
  #    ⚠️ 「기타경영사항(자율공시)(감사보고서 제출 지연)」처럼 **제목 안에 '감사보고서'가
  #    스쳐 지나가는** 공시도 걸린다(화승코퍼레이션 FY2021 실측) — 재무제표가 없어 결국
  #    빈손이 되므로 종류를 밝히는 앞머리로 배제한다.
  candidates = _scan(
    lambda rpt: '감사보고서' in rpt
    and '감사보고서제출' not in rpt
    and '기타경영사항' not in rpt
  )

  # 2순위 fallback: 연간 사업보고서 (분기·반기 제외)
  if not candidates:
    candidates = _scan(
      lambda rpt: '사업보고서' in rpt and '분기' not in rpt and '반기' not in rpt
    )
    if candidates:
      logger.info(f'{corp_code} {fiscal_year}년: 감사보고서 부재 → 사업보고서 fallback')

  if not candidates:
    return []

  candidates.sort(reverse=True)
  return [(no, nm, is_cons) for _, no, nm, is_cons in candidates]


def _get_audit_rcpt(dart, corp_code: str, fiscal_year: int) -> tuple[str | None, str | None, bool]:
  """`_get_audit_candidates` 의 1등만 돌려주는 얇은 wrapper (하위 호환)."""
  cands = _get_audit_candidates(dart, corp_code, fiscal_year)
  return cands[0] if cands else (None, None, False)


# main.do 좌측 트리 노드 블록 (OpenDartReader 0.1.6의 pattern을 줄바꿈 관대화).
_TREE_NODE_RE = re.compile(
  r"node[12]\['text'\]\s*=\s*\"([^\"]*)\";.*?"
  r"node[12]\['rcpNo'\]\s*=\s*\"([^\"]*)\";.*?"
  r"node[12]\['dcmNo'\]\s*=\s*\"([^\"]*)\";.*?"
  r"node[12]\['eleId'\]\s*=\s*\"([^\"]*)\";.*?"
  r"node[12]\['offset'\]\s*=\s*\"([^\"]*)\";.*?"
  r"node[12]\['length'\]\s*=\s*\"([^\"]*)\";.*?"
  r"node[12]\['dtd'\]\s*=\s*\"([^\"]*)\";",
  re.DOTALL,
)

_VIEWDOC_RE = re.compile(
  r'viewDoc\(\s*["\'](\d+)["\']\s*,\s*["\'](\d+)["\']\s*,\s*["\']([^"\']*)["\']\s*,\s*'
  r'["\'](\d+)["\']\s*,\s*["\'](\d+)["\']\s*,\s*["\']([^"\']+)["\']'
)


# 재무제표 «본문» 으로 인정할 최소 길이. 「해당사항 없음」 한 줄짜리 껍데기가 128~132B
# 였고 실제 본문은 수만 B 다(2026-09-11 실측). 표 하나도 이 값보다 크다.
_MIN_STATEMENT_LENGTH = 2_000


def _pick_statement_node(nodes: list) -> tuple | None:
  """main.do 좌측 트리 노드 중 재무제표 '본문' 노드를 선택한다.

  노드 = (text, rcpNo, dcmNo, eleId, offset, length, dtd). 제목은 글자 사이 공백이
  섞이므로(예: '연 결 손 익 계 산 서') 정규화 후 매칭한다. 주석·외부감사 등 비-본문을
  배제하고 '재무제표/재무상태표/손익계산서/포괄손익' 본문을 우선하며, 후보 중 최대 길이
  (합본 첨부문서)를 고른다. 재무제표 노드가 없으면 전체 최대 길이로 폴백.
  (과거엔 무조건 최대 길이만 골라 주석이 재무제표보다 길면 주석을 잘못 집었다.)"""
  if not nodes:
    return None

  def _norm(t: str) -> str:
    return re.sub(r'\s+', '', t or '')

  def _length(n: tuple) -> int:
    return int(n[5]) if str(n[5]).isdigit() else 0

  exclude = ('주석', '외부감사', '독립된감사인', '감사의견')
  stmt_kw = ('재무제표', '재무상태표', '손익계산서', '포괄손익')
  stmt = [
    n for n in nodes
    if any(k in _norm(n[0]) for k in stmt_kw)
    and not any(x in _norm(n[0]) for x in exclude)
  ]
  # 🔴 **연결이 있으면 연결을 고른다**(2026-09-11 신설). 정책이 「연결 우선, 종속회사가
  #    없을 때만 별도」인데(AGENTS.md), 상장사 사업보고서에는 연결과 별도가 «둘 다» 들어
  #    있고 별도 쪽이 더 길 때가 있다. 길이만 보면 별도를 집어, 종속회사가 많은 회사에서
  #    매출이 통째로 작아진다(화승코퍼레이션 FY2021 실측: 별도 777억 vs 연결 약 1.5조).
  #
  # 🔴 단 **빈 껍데기 연결 노드를 조심할 것.** 종속회사가 없는 회사는 「2.연결재무제표」를
  #    «해당사항 없음» 한 줄로 남긴다 — 일진하이솔루스 FY2021 실측에서 그 노드가 len=128
  #    이었고, 그걸 집는 바람에 「테이블 없음」으로 수집이 통째로 실패했다(실제 내용은
  #    `4.재무제표` len=55,404). 그래서 **내용이 있는 연결만** 후보로 본다.
  consolidated = [
    n for n in stmt if '연결' in _norm(n[0]) and _length(n) >= _MIN_STATEMENT_LENGTH
  ]
  return max(consolidated or stmt or nodes, key=_length)


def _fallback_viewer_url(rcpt_no: str) -> tuple[str | None, bool]:
  """`(본문 viewer URL, 고른 노드가 «연결» 인가)`.

  🔴 연결 여부를 **실제로 고른 노드 제목**으로 판정한다(2026-09-11). 보고서명만 보면
  상장사 사업보고서에는 '연결' 이라는 말이 없어 **연결 본문을 읽고도 별도로 기록**된다.

  OpenDartReader.sub_docs는 DART main.do 형식 변경으로 정규식 미스매치 시 라이브러리
  내부에서 NameError(dart_utils.py 'url' 미정의)를 던지므로 의존하지 않고 직접 파싱한다."""
  url = f'http://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcpt_no}'
  try:
    r = _with_retry(_session.get, url, timeout=(10, 30), _deadline=60)
  except Exception as e:
    logger.warning(f'fallback main.do 요청 실패 (rcpNo={rcpt_no}): {e}')
    return None, False

  nodes = _TREE_NODE_RE.findall(r.text)
  if nodes:
    picked = _pick_statement_node(nodes)
    text, rcp, dcm, ele, off, lng, dtd = picked
    logger.info(f'트리 본문 선택 (rcpNo={rcpt_no}): eleId={ele} length={lng} text={text}')
    picked_consolidated = '연결' in re.sub(r'\s+', '', text or '')
    return (
      f'http://dart.fss.or.kr/report/viewer.do?'
      f'rcpNo={rcp}&dcmNo={dcm}&eleId={ele}&offset={off}&length={lng}&dtd={dtd}'
    ), picked_consolidated

  m = _VIEWDOC_RE.search(r.text)
  if not m:
    logger.warning(f'fallback: 트리/viewDoc 모두 못 찾음 (rcpNo={rcpt_no})')
    return None, False
  rcp, dcm, ele, off, lng, dtd = m.groups()
  return (
    f'http://dart.fss.or.kr/report/viewer.do?'
    f'rcpNo={rcp}&dcmNo={dcm}&eleId={ele}&offset={off}&length={lng}&dtd={dtd}'
  ), False


def _get_main_doc_url(rcpt_no: str) -> tuple[str | None, bool]:
  """재무제표 본문 viewer URL을 반환한다 (main.do 트리 직접 파싱, 주석 배제·본문 우선).

  OpenDartReader.sub_docs는 DART main.do 형식 변경으로 정규식 미스매치 시 라이브러리
  내부에서 NameError(dart_utils.py:141 'url' 미정의)를 던져 매 감사보고서마다 예외+경고를
  냈다. 어차피 예외 후 main.do 직접 파싱으로 폴백했으므로, 처음부터 직접 파싱한다.
  (2026-09-11: 쓰이지 않던 `dart` 인자를 제거했다.)"""
  return _fallback_viewer_url(rcpt_no)


def _is_pdf_only_report(rcpt_no: str) -> bool:
  """main.do에서 PDF 다운로드 링크가 있고 HTML 본문 트리/viewDoc 리터럴이 없으면 True."""
  try:
    r = _with_retry(
      _session.get,
      f'http://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcpt_no}',
      timeout=(10, 30),
      _deadline=60,
    )
  except Exception:
    return False
  has_pdf = 'openPdfDownload' in r.text or '.pdf' in r.text
  has_tree = bool(_TREE_NODE_RE.search(r.text))
  has_viewdoc = bool(_VIEWDOC_RE.search(r.text))
  return has_pdf and not (has_tree or has_viewdoc)


def _fetch_tables(url: str) -> list:
  """DART 뷰어 URL에서 HTML 테이블 목록을 반환."""
  try:
    r = _with_retry(_session.get, url, timeout=(10, 30), _deadline=60)
    soup = BeautifulSoup(r.content, 'html.parser')
    return soup.find_all('table')
  except Exception as e:
    logger.error(f'HTML 수집 실패 ({url}): {e}')
    return []


# 연결을 찾아 후보를 몇 개까지 내려가 볼 것인가. 정정 공시가 여러 번 나온 해가 있어 3.
_MAX_REPORT_CANDIDATES = 3


def _read_year(
  corp_code: str, year: int, candidates: list[tuple[str, str, bool]]
) -> tuple[dict, str, str | None]:
  """후보 보고서를 순서대로 열어 «연결» 본문을 찾는다. `(parsed, consolidation, 읽은 보고서명)`.

  보고서명은 호출부가 결산월(`_period_keys`)을 읽는 데 쓴다.

  🔴 **정정 공시가 별도만 담고 있을 때 원본으로 내려가기 위한 고리다**(2026-09-11 실측).
  화승코퍼레이션 FY2021 의 1등은 `[첨부정정]사업보고서` 였고 그 트리에는 정정한 첨부
  하나(별도)뿐이었다 — 원본 `사업보고서 (2021.12)` 에는 `2.연결재무제표` 가 있다.

  ⚠️ **정정 공시가 아닌데 연결이 없으면 거기서 멈춘다.** 종속회사가 없어 정말 별도만
  내는 회사(비상장 다수)까지 후보를 훑으면 HTTP 호출만 3배로 늘고 결과는 같다.
  """
  first: tuple[dict, str, str | None] | None = None

  for rcept_no, report_nm, is_cons in candidates[:_MAX_REPORT_CANDIDATES]:
    logger.info(f'{corp_code} {year}년: rcpNo={rcept_no} | {report_nm}')
    doc_url, node_is_cons = _get_main_doc_url(rcept_no)
    if not doc_url:
      logger.warning(f'{corp_code} {year}년: 문서 URL 없음')
      continue

    tables = _fetch_tables(doc_url)
    if not tables:
      if _is_pdf_only_report(rcept_no):
        logger.warning(f'{corp_code} {year}년: PDF 전용 보고서 — HTML 파싱 불가, 스킵')
      else:
        logger.warning(f'{corp_code} {year}년: 테이블 없음')
      continue

    parsed = _parse_financial_tables(tables)
    if not parsed:
      logger.warning(f'{corp_code} {year}년: 재무 데이터 파싱 실패')
      continue

    # 보고서명에 '연결' 이 있거나(비상장 연결감사보고서) 실제로 연결 본문을 읽었으면 연결이다.
    if is_cons or node_is_cons:
      return parsed, 'consolidated', report_nm

    if first is None:
      first = (parsed, 'separate', report_nm)
    if '정정' not in report_nm:
      break  # 정정본이 아닌데 연결이 없다 = 이 회사는 정말 별도뿐이다
    logger.info(f'{corp_code} {year}년: 정정 공시에 연결 본문 없음 → 다음 후보 확인')

  if first is None:
    return {}, 'separate', None
  return first


def _collect_company(
  dart, company_id: str, corp_code: str, years: list[int]
) -> list[dict]:
  """비상장사의 연도별 감사보고서를 파싱해 financials 행 목록을 반환한다.

  각 행에 메타필드 _report_fiscal_year(보고서 회계연도) + consolidation을 포함.
  upsert 전에 _report_fiscal_year는 제거된다.
  """
  rows: list[dict] = []

  for year in years:
    candidates = _get_audit_candidates(dart, corp_code, year)
    if not candidates:
      logger.warning(f'{corp_code} {year}년: 감사보고서·사업보고서 모두 없음')
      continue

    parsed, consolidation, report_nm = _read_year(corp_code, year, candidates)
    if not parsed:
      continue
    # 결산월이 12월이 아니면 회계연도·결산일이 보고서 표기 연도와 다르다(_period_keys)
    (fy, end), (prior_fy, prior_end) = _period_keys(report_nm, year)

    # 당기 행
    row: dict = {
      'company_id': company_id,
      'period_type': 'annual',
      'fiscal_year': fy,
      'fiscal_quarter': None,
      'period_end_date': end,
      'currency': 'KRW',
      'consolidation': consolidation,
      'source': SOURCE_DART,
      '_report_fiscal_year': year,
    }
    for db_col, vals in parsed.items():
      row[db_col] = round(vals['current'], 4) if vals['current'] is not None else None
    rows.append(row)
    logger.info(f'{corp_code} {year}년(FY{fy} · {end}): {len(parsed)}개 항목 수집 ({consolidation}) — {list(parsed.keys())}')

    # 전기 행
    prior_vals = {col: v['prior'] for col, v in parsed.items() if v['prior'] is not None}
    if prior_vals:
      prior_row: dict = {
        'company_id': company_id,
        'period_type': 'annual',
        'fiscal_year': prior_fy,
        'fiscal_quarter': None,
        'period_end_date': prior_end,
        'currency': 'KRW',
        'consolidation': consolidation,
        'source': SOURCE_DART,
        '_report_fiscal_year': year,
      }
      for db_col, val in prior_vals.items():
        prior_row[db_col] = round(val, 4)
      rows.append(prior_row)
      logger.debug(f'{corp_code} FY{prior_fy}(전기): {len(prior_vals)}개 항목')

  return rows


def _resolve_corp_code(
  dart, name: str, db_corp_code: str | None, profile: dict | None = None
) -> str | None:
  """`_resolve_corp_code_impl`을 회사 단위 timeout 가드로 감싼 wrapper.

  과거 일부 회사에서 corp_codes 조회·company.json 호출이 무한 hang하며
  shard 전체를 240분 timeout으로 cancelled 시키는 사례가 있어 도입.
  타임아웃 시 None 반환 + 호출부는 그 회사를 unmapped로 처리하고 다음 회사로 진행.
  shutdown(wait=False)로 thread leak 허용 — `with ThreadPoolExecutor` 패턴은
  __exit__에서 무한 대기라 nested hang을 만든다.

  profile(ticker/data_source/market/homepage_url)을 주면 이름 해석 결과를 개체검증으로
  게이트한다(동명이인 방어). 미제공이면 기존 induty 우선 로직만 동작.
  """
  ex = ThreadPoolExecutor(max_workers=1)
  try:
    return ex.submit(_resolve_corp_code_impl, dart, name, db_corp_code, profile).result(
      timeout=RESOLVE_CORP_CODE_TIMEOUT
    )
  except FuturesTimeout:
    logger.warning(
      f'{name}: corp_code 해소 {RESOLVE_CORP_CODE_TIMEOUT}s timeout — 스킵'
    )
    return None
  finally:
    ex.shutdown(wait=False, cancel_futures=True)


def _resolve_corp_code_impl(
  dart, name: str, db_corp_code: str | None, profile: dict | None = None
) -> str | None:
  """회사명에서 DART corp_code를 식별. 동명/표기 차이/이름 변경 모두 대응.

  우선순위:
    1) companies.dart_corp_code 수동 매핑 (검증 없이 사용).
    2) corp_codes에서 corp_name 완전 일치 (정규화 후 양쪽 비교).
    3) 정규화 부분 일치(포함 관계).
    4) 후보 여럿이면 induty_code prefix(자동차 30/31/33 외 24~33,46)로 자동차 우선,
       자동차 후보 없으면 None 반환 + WARN.

  profile 제공 시(ticker/data_source/market/homepage_url) 동명이인 엔티티 검증 게이트를 건다:
    - 단일 후보는 개체검증이 'reject'(명백 모순)일 때만 스킵.
    - 다중 후보는 후보별 company.json 1회로 induty와 identity를 함께 판정 →
      개체 확증(confirm)된 후보 우선, 아무도 확증 못하면 오배정 방지 위해 스킵.
  profile=None이면(범위 밖 호출부) 기존 induty 우선 로직만 동작(회귀 없음).
    5) 자동차 후보 안에서 modify_date 최신.
  """
  if db_corp_code:
    return db_corp_code

  codes = getattr(dart, 'corp_codes', None)
  if codes is None or codes.empty:
    return None

  target = _normalize_corp_name(name)
  if not target:
    return None

  # 1차: corp_name 정규화 완전 일치 (원본 + 영문→한글 음역 변환본 둘 다 시도)
  norms = codes['corp_name'].fillna('').apply(_normalize_corp_name)
  candidates = codes[norms == target]
  target_eng2kor = _normalize_corp_name(_ascii_to_korean(name))
  if candidates.empty and target_eng2kor and target_eng2kor != target:
    candidates = codes[norms == target_eng2kor]
    if not candidates.empty:
      logger.info(
        f'{name}: 영문→한글 음역 완전 일치 {len(candidates)}개 '
        f'(변환: {target_eng2kor!r}) — 자동차 업종 우선 선택'
      )

  # 2차: corp_name 정규화 부분 일치 (양방향 contains). 변환본도 함께 시도.
  if candidates.empty:
    keys = [target]
    if target_eng2kor and target_eng2kor != target:
      keys.append(target_eng2kor)
    import pandas as _pd
    mask = _pd.Series(False, index=codes.index)
    for k in keys:
      # _name_contains_match: 짧은 corp명이 우리 이름 중간에 박혀 오매칭되는 것 차단
      # (예: '워트' in '한국파워트레인', '지디' in '인지디스플레이'). 안전 방향은 그대로 허용.
      mask = mask | norms.apply(lambda x, _k=k: _name_contains_match(x, _k))
    candidates = codes[mask]
    if not candidates.empty:
      suffix = f' (영문→한글: {target_eng2kor!r})' if len(keys) > 1 else ''
      logger.info(
        f'{name}: corp_name 부분 일치 {len(candidates)}개{suffix} — 자동차 업종 우선 선택'
      )

  # 3차: 영문/숫자 부분(ascii_part) 매치 — 'SNT모티브' ↔ 'SNT Motiv' 같은 영한 혼용 케이스
  if candidates.empty:
    target_ascii = _ascii_part(name)
    eng_col = 'corp_eng_name' if 'corp_eng_name' in codes.columns else None
    if len(target_ascii) >= 3 and eng_col:
      eng_ascii = codes[eng_col].fillna('').apply(_ascii_part)
      name_ascii = codes['corp_name'].fillna('').apply(_ascii_part)
      mask = (
        eng_ascii.str.contains(re.escape(target_ascii), na=False)
        | name_ascii.str.contains(re.escape(target_ascii), na=False)
      )
      candidates = codes[mask]
      if not candidates.empty:
        logger.info(f'{name}: 영문 ASCII 부분 일치 {len(candidates)}개 — 자동차 업종 우선 선택')

  # 4차: 한글 음역 변환(_korean_to_ascii) 매치 — '에스에이치비'↔'SHB' 같은 완전 음역 케이스
  if candidates.empty:
    target_kor = _korean_to_ascii(name)
    eng_col = 'corp_eng_name' if 'corp_eng_name' in codes.columns else None
    if len(target_kor) >= 3 and eng_col:
      eng_ascii = codes[eng_col].fillna('').apply(_ascii_part)
      name_ascii = codes['corp_name'].fillna('').apply(_ascii_part)
      mask = (
        eng_ascii.str.contains(re.escape(target_kor), na=False)
        | name_ascii.str.contains(re.escape(target_kor), na=False)
      )
      candidates = codes[mask]
      if not candidates.empty:
        logger.info(
          f'{name}: 한글 음역 변환 부분 일치 {len(candidates)}개 '
          f'(변환: {target_kor!r}) — 자동차 업종 우선 선택'
        )

  if candidates.empty:
    return None

  cand_count = len(candidates)

  # 단일 후보 — 정규화 이름이 같은 순수 동명이인도 완전일치로 여기에 온다.
  if cand_count == 1:
    code = str(candidates.iloc[0]['corp_code'])
    if profile is None:
      return code
    # 개체검증 'reject'(명백 모순)만 차단, 'unknown'은 동명 없음(후보1)이라 통과.
    verdict = _identity_verdict_for_code(code, profile)
    if _identity_allows(verdict, 1):
      return code
    logger.warning(f'{name}: 단일 후보 {code} 개체검증 reject — 오배정 방지 스킵(수동 매핑 권장)')
    return None

  # 다중 후보 — 후보별 company.json 1회로 induty(자동차 業種)와 identity를 함께 판정.
  logger.info(f'{name}: 동명/유사명 회사 {cand_count}개 — 자동차 업종·개체검증으로 선택')
  scored: list[tuple[int, int, str, str]] = []  # (is_auto, is_confirmed, modify_date, corp_code)
  any_auto = False
  for _, row in candidates.iterrows():
    code = str(row['corp_code'])
    modify = str(row.get('modify_date') or '')
    info = _fetch_corp_info(code)
    if info is None:
      logger.warning(f'  {code}: company.json 조회 실패')
      scored.append((0, 0, modify, code))
      continue
    induty = str(info.get('induty_code') or '')
    is_auto = 1 if any(induty.startswith(p) for p in _AUTO_INDUTY_PREFIXES) else 0
    verdict = _verify_corp_identity(info, profile) if profile is not None else 'unknown'
    if verdict == 'reject':
      logger.info(f'  {code} induty={induty} — 개체검증 reject(제외)')
      continue  # 명백 모순 후보는 배제
    if is_auto:
      any_auto = True
    is_conf = 1 if verdict == 'confirm' else 0
    scored.append((is_auto, is_conf, modify, code))
    logger.info(
      f'  {code} induty={induty} modify={modify}'
      f'{" ←자동차" if is_auto else ""}{" ←확증" if is_conf else ""}'
    )

  if not scored:
    logger.warning(f'{name}: 동명/유사 후보 {cand_count}개 전부 개체검증 reject/조회실패 — 스킵')
    return None

  # profile 있으면: 개체 확증(confirm) 후보 우선. 아무도 확증 못하면(동명 미확증)
  # 오배정 방지 위해 스킵 — 사용자 정책 '동명 있을 때만 차단'의 다중후보 적용.
  if profile is not None:
    confirmed = [s for s in scored if s[1] == 1]
    if confirmed:
      confirmed.sort(key=lambda t: (t[0], t[2]), reverse=True)  # 자동차>비자동차, modify 최신
      return confirmed[0][3]
    logger.warning(
      f'{name}: 동명/유사 후보 {cand_count}개 중 개체 확증 없음 — 오배정 방지 스킵(수동 매핑 권장)'
    )
    return None

  # profile 없음(범위 밖) → 기존 동작: 자동차 매치 우선 + modify 최신, 자동차 없으면 스킵.
  if not any_auto:
    logger.warning(
      f'{name}: 동명/유사명 후보 {cand_count}개 중 자동차 업종 매치 없음 — '
      f'companies.dart_corp_code 수동 매핑 권장. 스킵.'
    )
    return None
  auto_only = [s for s in scored if s[0] == 1]
  auto_only.sort(key=lambda t: t[2], reverse=True)
  return auto_only[0][3]


def _dedup_rows(all_rows: list[dict]) -> list[dict]:
  """(company_id, fiscal_year) 기준 dedup.
  더 최근 보고서(_report_fiscal_year 큰)가 우선. 값이 다른 컬럼은 WARN 로그.
  """
  deduped: dict[tuple, dict] = {}
  for r in all_rows:
    key = (r['company_id'], r['fiscal_year'])
    existing = deduped.get(key)
    if existing is None:
      deduped[key] = r
      continue
    existing_year = existing.get('_report_fiscal_year', 0)
    new_year = r.get('_report_fiscal_year', 0)
    if new_year > existing_year:
      # 새 행이 더 최신 보고서 — 값 변경 감지
      for col, new_val in r.items():
        if col.startswith('_') or col in ('company_id', 'period_type', 'fiscal_year',
                                          'fiscal_quarter', 'period_end_date', 'currency'):
          continue
        old_val = existing.get(col)
        if old_val is not None and new_val is not None and old_val != new_val:
          logger.warning(
            f'  [정정 감지] company={r["company_id"]} year={r["fiscal_year"]} '
            f'{col}: {old_val} → {new_val} (보고서 {existing_year}→{new_year})'
          )
      deduped[key] = r

  # 메타필드 제거
  out = []
  for r in deduped.values():
    clean = {k: v for k, v in r.items() if not k.startswith('_')}
    out.append(clean)
  return out


def collectDartAudit() -> None:
  """data_source='dart'인 비상장사의 연결감사보고서 재무 데이터를 수집한다."""
  if not DART_KEY:
    logger.error('DART_API_KEY 없음. scripts/.env에 추가하세요.')
    sys.exit(1)

  dart = _get_dart()
  if not dart:
    sys.exit(1)

  client = get_client()
  raw = os.environ.get('TARGET_TICKERS', '').strip()
  target_filter: set[str] = {t.strip() for t in raw.split(',') if t.strip()}

  # 🔴 `status='active'` 가 아닌 회사는 수집하지 않는다(2026-09-11 신설).
  #    이 필터가 없어서 **hidden 회사가 계속 수집됐다** — 「일진복합소재」(= 일진하이솔루스의
  #    옛 사명, hidden)가 「일진」의 `dart_corp_code` 를 물려받은 채로 남아 있어, 5년치
  #    재무가 «일진의 값 그대로» 복제돼 쌓였다(소수점까지 동일). 화면은 hidden 을 걸러 주니
  #    아무도 못 봤고, 「연도만 다르고 값이 같은 행」 검사에서야 드러났다.
  companies = [
    r for r in client.table('companies')
    .select('id,ticker,name_kr,data_source,market,homepage_url,dart_corp_code,status,fiscal_year_end_month')
    .execute().data
    if r.get('data_source') == 'dart'
    and r.get('status') == 'active'
    and (not target_filter or r.get('ticker') in target_filter)
  ]
  if target_filter:
    logger.info(f'TARGET_TICKERS 필터 적용: {sorted(target_filter)} → {len(companies)}개')

  # GitHub Actions matrix 분할: SHARD_INDEX/SHARD_COUNT가 주어지면 id 기준 round-robin.
  shard_index = int(os.environ.get('SHARD_INDEX', '0'))
  shard_count = int(os.environ.get('SHARD_COUNT', '1'))
  if shard_count > 1:
    companies.sort(key=lambda r: r['id'])
    total = len(companies)
    companies = [c for i, c in enumerate(companies) if i % shard_count == shard_index]
    logger.info(f'SHARD {shard_index}/{shard_count} 슬라이싱: 전체 {total} → 본 shard {len(companies)}개')

  if not companies:
    logger.info('DART 수집 대상 기업 없음')
    return

  all_rows: list[dict] = []
  unmapped: list[dict] = []  # corp_code 미해소 회사 명단
  for company in companies:
    name = company['name_kr']
    company_id = company['id']

    db_corp_code = company.get('dart_corp_code')
    profile = {
      'ticker': company.get('ticker'),
      'name_kr': name,
      'data_source': company.get('data_source'),
      'market': company.get('market'),
      'homepage_url': company.get('homepage_url'),
    }
    logger.info(f'{name} DART 코드 검색 중...' + (f' (DB 매핑: {db_corp_code})' if db_corp_code else ''))
    try:
      corp_code = _resolve_corp_code(dart, name, db_corp_code, profile)
    except Exception as e:
      logger.error(f'{name} corp_code 검색 실패: {e}')
      unmapped.append({'id': company_id, 'name_kr': name, 'reason': f'예외: {e}'})
      continue

    if not corp_code:
      logger.warning(f'{name}: DART 코드 없음 — 스킵')
      unmapped.append({'id': company_id, 'name_kr': name, 'reason': 'corp_code 미해소'})
      continue

    logger.info(f'{name}: corp_code={corp_code}')
    # DB에 corp_code 미저장이면 자동 매핑 결과를 SET — 다음 run에서 resolve 과정 skip.
    # 신규 회사가 onboard 없이 등록돼도 첫 GHA run 이후 DB에 corp_code 채워짐.
    if not db_corp_code:
      # 부분/ascii/음역 매칭 결과는 자동 캐시 금지 — 완전일치(원본 또는 영문→한글 음역)만 SET.
      # 과거엔 검증 없이 캐시해 오배정 corp_code(워트→한국파워트레인 등)가 영구화됐다.
      cn = _corp_name_for_code(dart, corp_code)
      cn_norm = _normalize_corp_name(cn or '')
      exact_targets = {
        _normalize_corp_name(name),
        _normalize_corp_name(_ascii_to_korean(name)),
      }
      if cn_norm and cn_norm in exact_targets:
        try:
          get_client().table('companies').update({'dart_corp_code': corp_code}).eq('id', company_id).execute()
          logger.debug(f'  → DB dart_corp_code SET: {corp_code}')
        except Exception as e:
          logger.warning(f'  → DB SET 실패: {e}')
      else:
        logger.warning(
          f'  → {name}: 부분매칭 corp_code={corp_code}({cn}) 자동캐시 skip '
          f'(오배정 방지 — 필요 시 manual_dart_mapping.json에 수동 등록)'
        )
    # `with ThreadPoolExecutor`는 __exit__에서 wait=True라 백그라운드 thread가
    # SSL 핸드셰이크에서 hang하면 무한 대기 → 다음 회사로 못 넘어감. 명시적
    # shutdown(wait=False)로 thread leak 허용하되 메인 흐름은 즉시 진행.
    ex = ThreadPoolExecutor(max_workers=1)
    try:
      rows = ex.submit(
        _collect_company, dart, company_id, corp_code,
        _request_years(_target_years(), company.get('fiscal_year_end_month')),
      ).result(timeout=COMPANY_TIMEOUT)
    except FuturesTimeout:
      logger.warning(f'{name}({corp_code}): 회사 처리 {COMPANY_TIMEOUT}s timeout — 스킵')
      rows = []
    except Exception as e:
      logger.error(f'{name}({corp_code}): 회사 처리 예외 — {type(e).__name__}: {e}')
      rows = []
    finally:
      ex.shutdown(wait=False, cancel_futures=True)
    all_rows.extend(rows)
    logger.info(f'{name}({corp_code}): {len(rows)}행 수집')
    time.sleep(COMPANY_SLEEP)

  if all_rows:
    final = _dedup_rows(all_rows)
    upsert_rows('financials', final, 'company_id,period_type,fiscal_year,fiscal_quarter')
    logger.info(f'DART 감사보고서 수집 완료 — {len(final)}행')
  else:
    logger.warning('수집된 재무 데이터 없음')

  # corp_code 미해소 회사 종합 리포트 — 사용자가 dart_corp_code 수동 매핑 참고용
  if unmapped:
    logger.warning(f'\n=== corp_code 미해소 회사 {len(unmapped)}개 (수동 매핑 권장) ===')
    for u in unmapped:
      logger.warning(f"  {u['name_kr']:30}  ({u['reason']})  id={u['id']}")
    logger.warning(
      "  ↳ DART(https://dart.fss.or.kr)에서 해당 회사 검색 → corp_code 확인 후\n"
      "    UPDATE public.companies SET dart_corp_code='########' WHERE id='<id>';\n"
      "    로 매핑하면 다음 워크플로부터 정상 수집됩니다."
    )


if __name__ == '__main__':
  try:
    collectDartAudit()
  except Exception as e:
    logger.error(f'DART 감사보고서 수집 실패: {e}')
    os._exit(1)
  # _with_retry / 회사 단위 가드에서 leak된 ThreadPool worker thread가 daemon=False라
  # SSL 핸드셰이크 hang 시 Python interpreter가 main exit 후에도 종료 안 함 → GHA job이
  # 240분 timeout까지 cancelled로 표시. os._exit(0)로 강제 종료해 thread leak 해소.
  os._exit(0)
