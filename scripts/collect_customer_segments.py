"""고객사 IR 문서 → 부문별·지역별 매출·이익(사외비 표 customer_segment_ir).

계획 = docs/plans/2026-12-02-customers-segment-financials.md(결정 S1~S9). 규칙(모양·합계 행·쪽 고르기·글자층 대조·적재)
정본 = scripts/lib/customer_segments.py · 지시문 = scripts/lib/llm_segments.py.

갈래:
  --company TICKER --scan [--since-days 760] [--per-type 2]
        실측 — 회사의 후보 문서 종류(SCAN_DOC_TYPES)마다 최신 --per-type 건을 받아 쪽 점수만 센다.
        API 0 · DB 쓰기 0 · 처리 표식 무시. 종류별 「점수 쪽 있음」 건수와 API 비용 추정을 찍는다(결정 S8 의 근거).
  --company TICKER [--doc-id N ...] [--since-days 400] [--api] [--dry-run]
        정기·소급 — 문서 종류 = SEGMENT_DOC_TYPES[TICKER] · segment_at 비어 있음 · 게시일 --since-days 안.
        쪽 점수가 0 인 문서는 API 를 부르지 않고 0행으로 표식만 찍는다.
        --api 가 없으면 점수 있는 문서는 「API 대기」로 세고 표식을 찍지 않는다(로컬엔 키가 있어 인자 없이 부르면 과금되던
        자리를 막는다 — 대수 표 수집기와 같은 약속). 받기 실패 문서는 표식을 찍지 않는다(다음 실행이 다시 집는다).

  --company TICKER --reverify [--since-days 760] [--dry-run]
        재검사 — 이미 적재한 문서(segment_at 있음)의 행을 DB 에서 읽어 지금 검사기로 다시 판정하고 다시 넣는다.
        원문은 다시 받지만 API 는 0. 검사 규칙을 바꾼 뒤 소급분에 적용할 때(2026-12-02 최종 검토 반영).

  --company TICKER --dump DIR
        직접 읽기 1단계 — 대상 문서마다 고른 쪽 글자층을 DIR/<티커>/<문서 id>/ 에 꺼낸다(meta.json · pN.txt · body.txt).
        API 0 · 쓰기 0. 세션 안 에이전트가 같은 지시문(llm_segments.SYSTEM)으로 읽어 rows.json 을 쓴다.
  --company TICKER --from-json DIR [--dry-run]
        직접 읽기 2단계 — DIR/<티커>/<문서 id>/rows.json 을 API 응답 대신 읽어 같은 검사기·적재를 거친다.
        rows.json 이 없는 문서는 표식 없이 건너뛴다. (사용자 지시 2026-12-02 「API 그만쓰고 너가 직접 해」)

API 응답 중단(Incomplete — 출력 한도·거절)은 0행 표식 + 경고로 닫는다 — 안 닫으면 평일마다 같은 문서를 다시 산다.
비PDF 본문이 MAX_CHARS 를 넘고 점수 낱말이 잘린 뒤쪽에만 있으면 표식 없이 경고(beyond_limit · 읽지 못한 것과 0행을 가른다).

받기 실패: 401·403·429 면 그 회사의 남은 문서를 받지 않고 멈춘다(차단·계정 정지 방지 · 전역 규칙) — 종료 코드는
경고(exit 0 · docs/customers-collection.md 「접근 차단은 실패가 아니다」). 404·크기 초과도 경고 ·
그 밖(5xx·연결·형식)은 오류(exit 1) — 판정은 요약기 fetch_failure_is_warning 한 곳.
글자층이 거의 없는 PDF(스캔본 — docs/gotchas-data-collection.md 「스캔 PDF 는 텍스트 추출이 0자다」)는 쪽 점수가 늘 0이라
「점수 쪽 없음」과 따로 세고 경고한다 — 그림 PDF 는 vision 으로 읽지 않는다(IR 확장 결정 D3)라 표식은 찍는다.
출력엔 건수·검사 사유·토큰만 찍는다(금액은 --dry-run 에서도 찍지 않는다 — 사외비 표).
exit 0 정상(경고 포함) · 1 받기·API·DB 오류 1건 이상 · 2 인자 오류·회사 없음.
"""
import argparse
import contextlib
import os
import pathlib
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

DOC_COLS = 'id,company_id,source,source_id,doc_type,form,items,title,url,published_at'
SINCE_DAYS = 400   # 정기 — 분기 문서 넉넉히(소급은 --since-days 760)
_STOP_HTTP = (401, 403, 429)
_IMG_TOKENS = 1600   # 쪽 PNG 한 장 입력 토큰 추정(RENDER_ZOOM 기준 · 시범 Task 4 실측으로 고친다)
_OUT_TOKENS = 3000   # 문서당 출력 토큰 추정
_ROW_COLS = ('kind,metric,measure,measure_ko,label_raw,label_ko,period_grain,period,value,unit,quote,page,definition,'
             'extractor')
_MIN_TEXT_PER_PAGE = 30   # 쪽당 평균 글자가 이보다 적으면 스캔본으로 본다


def _args(argv):
  p = argparse.ArgumentParser(description='고객사 IR 부문·지역별 매출·이익')
  p.add_argument('--company', metavar='TICKER', required=True)
  p.add_argument('--scan', action='store_true', help='쪽 점수 실측만(API 0 · 쓰기 0)')
  p.add_argument('--per-type', type=int, default=2, help='--scan — 문서 종류마다 최신 몇 건')
  p.add_argument('--doc-id', type=int, nargs='+', default=[], help='이 문서만(처리 표식·게시일·종류 무시)')
  p.add_argument('--since-days', type=int, default=SINCE_DAYS)
  p.add_argument('--api', action='store_true', help='점수 있는 문서를 API 로 읽는다(실제 과금)')
  p.add_argument('--reverify', action='store_true', help='적재된 행을 지금 검사기로 다시 판정(API 0)')
  p.add_argument('--dump', metavar='DIR', help='고른 쪽 글자층을 꺼낸다(API 0 · 쓰기 0)')
  p.add_argument('--from-json', metavar='DIR', help='세션 에이전트가 쓴 rows.json 을 API 응답 대신 읽는다')
  p.add_argument('--dry-run', action='store_true')
  a = p.parse_args(argv)
  if a.scan and (a.api or a.doc_id):
    p.error('--scan 은 --api·--doc-id 와 함께 쓰지 않는다')
  if a.reverify and (a.api or a.scan):
    p.error('--reverify 는 --api·--scan 과 함께 쓰지 않는다')
  if (a.dump or a.from_json) and (a.api or a.scan or a.reverify or (a.dump and a.from_json)):
    p.error('--dump·--from-json 은 서로, 그리고 --api·--scan·--reverify 와 함께 쓰지 않는다')
  if a.per_type < 1:
    p.error('--per-type 은 1 이상')
  return a


def _since(days: int) -> str:
  return (datetime.now(timezone(timedelta(hours=9))).date() - timedelta(days=days)).isoformat()


def load_targets(client, company_id: str, doc_types: tuple[str, ...], doc_ids: list[int], since: str,
                 *, scan_per_type: int = 0, done: bool = False) -> list[dict]:
  """대상 문서 행(게시일 순). doc_ids 를 주면 그 문서만. scan_per_type > 0 이면 종류마다 최신 N건(표식 무시).
  done 이면 표식이 «있는» 문서(재검사)."""
  from collect_customer_numbers import fetch_all

  def q():
    b = client.table('customer_documents').select(DOC_COLS).eq('company_id', company_id)
    if doc_ids:
      return b.in_('id', doc_ids)
    b = b.in_('doc_type', list(doc_types)).gte('published_at', since)
    if scan_per_type:
      return b
    return b.not_.is_('segment_at', 'null') if done else b.is_('segment_at', 'null')
  docs = sorted(fetch_all(q, ('id',)), key=lambda d: (d['published_at'], d['id']))
  if scan_per_type:
    by_type = defaultdict(list)
    for d in docs:
      by_type[d['doc_type']].append(d)
    docs = sorted((d for ds in by_type.values() for d in ds[-scan_per_type:]), key=lambda d: (d['published_at'], d['id']))
  return docs


def _scanned(src) -> bool:
  """글자층이 거의 없는 PDF(스캔본). SHORTCUT: 문서 전체 평균으로만 본다 → 일부 쪽만 그림이면 못 잡는다(그 쪽은 image_only 로 남는다)."""
  return src.is_pdf and len(src.whole.strip()) < _MIN_TEXT_PER_PAGE * max(len(src.pages), 1)


def _est_usd(src, pages: list[int]) -> float:
  """API 비용 추정 — 쪽마다 PNG + 글자층(대략 3자 = 1토큰) · 비PDF 는 본문."""
  from lib.llm_segments import MAX_CHARS, usd
  if src.is_pdf:
    tok_in = sum(_IMG_TOKENS + len(src.text_for(p)) // 3 for p in pages)
  else:
    tok_in = len(src.whole[:MAX_CHARS]) // 3
  return usd(tok_in + 1500, _OUT_TOKENS)


def _dump(root: str, ticker: str, doc: dict, src, pages: list[int], has: bool, scanned: bool) -> None:
  """직접 읽기 1단계 — 에이전트가 읽을 글. PDF 는 고른 쪽 글자층(원래 쪽 번호로) · 비PDF 는 보내던 앞부분."""
  import json
  from lib.llm_segments import MAX_CHARS
  d = pathlib.Path(root) / ticker / str(doc['id'])
  d.mkdir(parents=True, exist_ok=True)
  meta = {k: doc.get(k) for k in ('id', 'doc_type', 'published_at', 'title', 'url')}
  meta.update(ticker=ticker, is_pdf=src.is_pdf, pages=pages, has=has, scanned=scanned)
  (d / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
  if not has:
    return
  if src.is_pdf:
    for pg in pages:
      (d / f'p{pg}.txt').write_text(src.text_for(pg), encoding='utf-8')
  else:
    (d / 'body.txt').write_text(src.whole[:MAX_CHARS], encoding='utf-8')


def _rows_file(root: str, ticker: str, doc_id: int):
  """직접 읽기 2단계 — (행 목록, 버린 수) · 파일이 없으면 None. 형식이 틀린 행은 API 경로처럼 버린다."""
  import json
  from lib.customer_segments import row_from_dict
  f = pathlib.Path(root) / ticker / str(doc_id) / 'rows.json'
  if not f.exists():
    return None
  data = json.loads(f.read_text(encoding='utf-8'))
  rows, bad = [], 0
  for r in (data.get('rows') if isinstance(data, dict) else data) or []:
    try:
      rows.append(row_from_dict(r, extractor='llm'))
    except (TypeError, KeyError, AttributeError):
      bad += 1
  return rows, bad


def _store(ws, doc, ticker, src, rows, totals: Counter, now: str, tag: str) -> bool:
  """검사 → 건수·사유 한 줄 → 적재(ws 가 None 이면 dry-run). 저장 실패면 False — 합계엔 저장된 문서만 센다."""
  from lib.customer_segments import cross_check, payloads, save_document, verify
  if not src.is_pdf:
    for r in rows:
      r.page = None   # 비PDF 는 쪽이 없다 — 모델이 적은 쪽 번호가 출처 링크에 붙지 않게(최종 검토)
  results = cross_check([(r, *verify(r, src)) for r in rows])
  out, conflicts = payloads(doc, results)
  notes = Counter(n.split(':')[0] for _, ok, n in results if not ok)
  ok_n = sum(1 for p in out if p['verified'])
  tail = (' · 실패 ' + ' '.join(f'{k} {v}' for k, v in notes.most_common())) if notes else ''
  print(f'문서 {doc["id"]} · {ticker}{tag} · 행 {len(out)} · verified {ok_n}' + (f' · 충돌 {conflicts}' if conflicts else '')
        + tail)
  if ws is None:
    totals.update(docs=1, rows=len(out), verified=ok_n, conflicts=conflicts)
    return True
  try:
    save_document(ws, doc['id'], out, now=now)
    totals.update(docs=1, rows=len(out), verified=ok_n, conflicts=conflicts)
    return True
  except Exception as e:
    print(f'문서 {doc["id"]} · 저장 실패({type(e).__name__})')
    return False


def run_company(client, session, a) -> int:
  import customer_parsers
  from collect_customer_numbers import _to_doc, http_status
  from lib import db, llm_guidance, llm_segments
  from lib.customer_segments import (SCAN_DOC_TYPES, SEGMENT_DOC_TYPES, TABLE, page_score, pick_pages, row_from_dict,
                                     source_pages)
  from summarize_customer_docs import fetch_failure_is_warning, pdf_source, summary_source

  ticker = a.company
  got = client.table('companies').select('id').eq('ticker', ticker).execute().data
  if not got:
    print(f'회사 없음: {ticker}')
    return 2
  types = SCAN_DOC_TYPES if a.scan else SEGMENT_DOC_TYPES.get(ticker, ())
  if not types and not a.doc_id:
    print(f'{ticker} · 읽을 문서 종류 미정(SEGMENT_DOC_TYPES) — 건너뜀')
    return 0
  since = _since(a.since_days)
  docs = load_targets(client, got[0]['id'], types, a.doc_id, since, scan_per_type=a.per_type if a.scan else 0,
                      done=a.reverify)
  mode = ('scan(API 0 · 쓰기 0)' if a.scan else 'dump(API 0 · 쓰기 0)' if a.dump else 'dry-run' if a.dry_run
          else '재검사(API 0)' if a.reverify else '직접 읽기(API 0)' if a.from_json else 'API' if a.api else 'API 대기')
  print(f'대상 문서 {len(docs)}건 · {ticker} · 게시일 {since} 이후 · {mode}')
  gha = bool(os.environ.get('GITHUB_ACTIONS'))

  def warn(msg: str) -> None:
    print(f'::warning::{msg}' if gha else msg)

  errors = 0
  totals, skipped = Counter(), Counter()
  scan = defaultdict(Counter)
  tok_in = tok_out = 0
  now = datetime.now(timezone.utc).isoformat()
  llm = llm_guidance.make_client() if a.api and docs else None
  if a.api and docs and llm is None:
    warn('ANTHROPIC_API_KEY 없음 — 점수 있는 문서는 API 대기로 남는다(Secret 확인)')
    errors += 1
  mod = customer_parsers.module_for(ticker)
  ctx = contextlib.nullcontext(None) if (a.dry_run or a.scan or a.dump) else db.WriteSession()
  with ctx as ws:
    for doc in docs:
      try:
        with summary_source(mod, session, _to_doc(doc, ticker)) as (content, _sha):
          src = source_pages(content)
          if a.reverify:
            stored = client.table(TABLE).select(_ROW_COLS).eq('document_id', doc['id']).order('id').execute().data
            if not stored:
              skipped['reverify_empty'] += 1
              continue
            rows = [row_from_dict({**d, 'value': float(d['value'])}, extractor=d['extractor']) for d in stored]
            errors += not _store(ws, doc, ticker, src, rows, totals, now, ' · 재검사')
            continue
          pages = pick_pages(src)
          # 비PDF 는 API 에 실제로 보내는 앞부분(MAX_CHARS)으로 판정한다 — 표가 잘린 뒤쪽에만 있으면 읽지 못한 것이다
          has = bool(pages) if src.is_pdf else page_score(src.whole[:llm_segments.MAX_CHARS]) > 0
          if not src.is_pdf and not has and page_score(src.whole) > 0:
            skipped['beyond_limit'] += 1
            warn(f'문서 {doc["id"]} · 비PDF 본문의 실적 낱말이 앞 {llm_segments.MAX_CHARS}자 밖에만 있다 — 표식 안 찍음')
            continue
          scanned = _scanned(src)
          if a.scan:
            c = scan[doc['doc_type']]
            c.update(docs=1, hit=int(has), pages=len(pages), scanned=int(scanned))
            if has:
              c['usd_x100'] += round(_est_usd(src, pages) * 100)
            print(f'문서 {doc["id"]} · {doc["doc_type"]} · {doc["published_at"]} · '
                  + (f'PDF {len(src.pages)}쪽 중 점수 쪽 {pages}' + (' · 스캔본' if scanned else '') if src.is_pdf
                     else f'비PDF 점수 {"있음" if has else "0"}'))
            continue
          if a.dump:
            _dump(a.dump, ticker, doc, src, pages if src.is_pdf else [], has, scanned)
            skipped['dumped' if has else 'dump_no_score'] += 1
            continue
          if not has:
            skipped['scanned_pdf' if scanned else 'no_segment_page'] += 1
            if scanned:
              warn(f'문서 {doc["id"]} · 글자층 없는 PDF(스캔본) — vision 으로 안 읽는다(D3) · 0행으로 표식')
            errors += not _store(ws, doc, ticker, src, [], totals, now, ' · 점수 쪽 없음')   # 0행 표식 — 다시 받지 않게
            continue
          if a.from_json:
            try:
              got_rows = _rows_file(a.from_json, ticker, doc['id'])
            except ValueError as e:   # JSON 깨짐 — 그 문서만 격리(표식 안 찍음)
              errors += 1
              print(f'문서 {doc["id"]} · rows.json 읽기 실패({type(e).__name__})')
              continue
            if got_rows is None:
              skipped['no_rows_file'] += 1
              continue
            rows, bad = got_rows
            errors += not _store(ws, doc, ticker, src, rows, totals, now,
                                 ' · 직접 읽기' + (f' · 형식 오류 {bad}' if bad else ''))
            continue
          if llm is None:
            skipped['api_wait'] += 1
            continue
          try:
            rows, (i, o) = llm_segments.read_document(llm, doc, ticker, src, pages, pdf_source(content))
          except llm_guidance.Incomplete as e:
            # 출력 한도·거절 — 다시 사도 같은 결과라 0행 표식으로 닫는다(최종 검토 · 안 닫으면 400일 동안 평일마다 과금)
            skipped['incomplete'] += 1
            warn(f'문서 {doc["id"]} · API 응답 중단({e}) — 0행으로 표식')
            errors += not _store(ws, doc, ticker, src, [], totals, now, ' · 응답 중단')
            continue
          except Exception as e:
            errors += 1
            print(f'문서 {doc["id"]} · API 읽기 실패({type(e).__name__})')
            continue
          tok_in, tok_out = tok_in + i, tok_out + o
          errors += not _store(ws, doc, ticker, src, rows, totals, now, f' · 쪽 {len(pages)} · API {i}+{o} 토큰')
      except Exception as e:
        status = http_status(e)
        if status in _STOP_HTTP:
          warn(f'문서 {doc["id"]} · 받기 {status} — 차단 방지로 {ticker} 의 남은 문서를 받지 않는다')
          skipped['blocked_stop'] += 1
          break
        if fetch_failure_is_warning(e):
          skipped['fetch_warn'] += 1
          warn(f'문서 {doc["id"]} · 받기 경고({type(e).__name__}{f" {status}" if status else ""}) — 표식 안 찍음')
          continue
        errors += 1
        print(f'문서 {doc["id"]} · 받기 실패({type(e).__name__}{f" {status}" if status else ""})')
  if a.scan:
    for t, c in sorted(scan.items()):
      print(f'종류 {t} · 문서 {c["docs"]} · 점수 쪽 있음 {c["hit"]} · 고른 쪽 합 {c["pages"]}'
            + (f' · 스캔본 {c["scanned"]}' if c['scanned'] else '')
            + (f' · API 추정 {c["usd_x100"] / 100:.2f} USD' if c['hit'] else ''))
    print(' · '.join(f'{k} {v}' for k, v in sorted(skipped.items())) or '받기 경고 0')
    return 1 if errors else 0
  cost = f' · API 토큰 {tok_in}+{tok_out} · 약 {llm_segments.usd(tok_in, tok_out):.2f} USD' if tok_in or tok_out else ''
  print(f'합계 · 문서 {totals["docs"]} · 행 {totals["rows"]} · verified {totals["verified"]} · 충돌 {totals["conflicts"]}'
        + (' · dry-run(쓰기 0)' if a.dry_run else '') + ''.join(f' · {k} {v}' for k, v in sorted(skipped.items())) + cost)
  return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
  sys.stdout.reconfigure(encoding='utf-8', errors='replace')
  from lib.bootstrap import init_script
  init_script(__file__)
  args = _args(argv)
  import requests

  from lib import db
  return run_company(db.get_client(), requests.Session(), args)


if __name__ == '__main__':
  sys.exit(main())
