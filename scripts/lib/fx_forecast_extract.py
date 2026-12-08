"""원/달러 연간 전망 추출 — 순수 함수만(네트워크·DB 없음).

수집기 `collect_fx_forecast.py` 가 부른다. 계획 = docs/plans/2026-12-08-fx-forecast_최초지시.md

흐름: 제목 필터(`is_candidate_title`) → PDF 앞부분 글(`front_text`) → 하이쿠 지시문(`build_prompt`)
      → 응답 파싱(`parse_response`) → 근거 대조(`validate_forecast`) → 범위 채움(`fill_range`)
      → DB 행(`build_rows`).

🔴 근거 대조가 이 모듈의 핵심이다. 하이쿠가 숫자를 지어내도 걸러지도록
   ① 근거 문장이 PDF 원문에 실제로 있고 ② 각 숫자가 근거 속 «완전한 수» 와 같을 때만 통과시킨다.
   정수부 부분일치(「1358」 in 근거)는 쓰지 않는다 — 1,358.9 로 1358.1 이 통과한다(Codex 대조 6).

🔴 pymupdf 는 한국어 PDF 의 띄어쓰기를 지운다(「연평균1,358원」). 그래서 원문·근거 모두 공백과
   쉼표를 지운 뒤 비교한다.
"""
from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

import fitz  # pymupdf

PAIR = "USDKRW"

# 제목 후보 — 「넓게 읽기」(사용자 선택 2026-12-08). 전망치가 없는 리포트는 하이쿠가 [] 로 돌려준다.
# `Outlook` 은 메리츠 「2027 Outlook #3」 처럼 한국어 「전망」 없이 영어로만 단 제목 때문에 넣었다.
CANDIDATE_RE = re.compile(r"(환율|외환|FX|달러|원화|전망|Outlook)", re.IGNORECASE)

# 뒤쪽 쪽에서 전망표를 찾는 표지
_FORECAST_PAGE_RE = re.compile(r"(연평균|분기\s*평균|전망치|Forecast)", re.IGNORECASE)

# 원/달러 전망 쪽 — 통화쌍 표기와 전망어가 함께 있으면 위 표지보다 먼저 넣는다.
# 「연평균」 없이 「평균환율」·「(평균)」 으로만 적는 리포트가 있다
# (iM증권 13879 80쪽 · 신한 14000 연간표 — 2026-12-08 로컬 시험에서 둘 다 놓쳤다)
_FX_PAIR_RE = re.compile(r"(원\s*/\s*달러|달러\s*[-/]\s*원|USD\s*/\s*KRW|원달러)", re.IGNORECASE)
_FX_WORD_RE = re.compile(r"(전망|평균|밴드|레인지|범위|Forecast)", re.IGNORECASE)

# 원/달러로 상식적인 값의 범위
SANE_MIN = 800
SANE_MAX = 2500

NUM_KEYS = ("annual_avg", "range_low", "range_high", "q1", "q2", "q3", "q4")
QUARTER_KEYS = ("q1", "q2", "q3", "q4")

# 근거를 여러 문장으로 줄 때 하이쿠가 쓰는 구분자(지시문과 짝)
EVIDENCE_SEP = " | "

_NUM_TOKEN_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")

# ── 근거 대조 강화(2026-12-08 최종 검토 — 오퍼스 검토자 · Codex 가 통과 구멍을 재현했다) ──
# 글자(한글·영문)가 이보다 적은 조각은 「숫자 칸」 이다. 홀로 대조하면 원문 어디에든 그 수만 있으면
# 통과하므로, 바로 앞 긴 조각이 원문에 나온 자리 뒤 ANCHOR_WINDOW 자 안에서만 찾는다.
SHORT_PIECE_LETTERS = 2
ANCHOR_WINDOW = 300
# 근거 문장에 달러 표지가 없으면(하나 14062 「연평균은2026년전망치1,432원…」) 원문에서 근거 바로 앞
# DOLLAR_LOOKBACK 자 안에 있어야 한다 — 유로·엔 문단의 수가 원/달러로 실리는 것을 막는다.
DOLLAR_LOOKBACK = 300
_DOLLAR_RE = re.compile(r"(달러|USD|\$)", re.IGNORECASE)
_OTHER_CCY_RE = re.compile(r"(유로|엔화|100엔|원/엔|엔/원|엔-원|위안|EUR|JPY|CNY|CNH)", re.IGNORECASE)
# 연간 범위로 올리면 안 되는 단기 범위 표지(공백 지운 근거에 건다)
_SHORT_TERM_RE = re.compile(r"(주간|이번주|금주|월간|단기|연말까지|남은기간|향후\d+주)")
# 근거에 적힌 연도 — 2027년·2027F·’27년·27년. 「10년물」·「30년간」 같은 기간은 뺀다.
_YEAR_RE = re.compile(
    r"(?<!\d)(20\d{2})(?=년|[EF])|[’'‘`](\d{2})(?!\d)|(?<![\d.])(\d{2})(?=년(?!물|만|간|대|째|동안))"
)
_YEAR4_RE = re.compile(r"(?<!\d)(20\d{2})(?=년)")


def is_candidate_title(title: str) -> bool:
    return bool(CANDIDATE_RE.search(title or ""))


def front_text(
    pdf_bytes: bytes,
    front_pages: int = 8,
    front_chars: int = 15000,
    extra_chars: int = 15000,
) -> str:
    """앞쪽 몇 쪽 + 뒤쪽 전망 쪽(원/달러 전망 쪽 우선 → 일반 전망 표지 쪽, 쪽 순서로 붙인다).
    한도를 나눠 앞쪽이 뒤쪽 전망표를 밀어내지 않게 한다."""
    if not pdf_bytes:
        return ""
    # 판독 실패는 예외로 올린다 — 빈 글로 바꾸면 「전망 없음」 으로 기록돼 다시는 안 읽는다(Codex 4).
    # 수집기가 error 로 남겨 MAX_ATTEMPTS 까지 다시 읽는다. pymupdf 는 HTML 바이트도 예외 없이 「PDF」 로
    # 열어 버리므로(실측) 파일 머리를 직접 본다.
    if not pdf_bytes.lstrip()[:5].startswith(b"%PDF"):
        raise ValueError(f"PDF 가 아님: {pdf_bytes[:20]!r}")
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        pages = [p.get_text() for p in doc]
    front = "\n".join(pages[:front_pages])[:front_chars]
    rest = list(enumerate(pages[front_pages:], start=front_pages + 1))
    fx = [i for i, t in rest if _FX_PAIR_RE.search(t) and _FX_WORD_RE.search(t)]
    generic = [i for i, t in rest if i not in fx and _FORECAST_PAGE_RE.search(t)]
    chosen: list[int] = []
    used = 0
    for i in fx + generic:  # 한도를 넘는 쪽은 건너뛰고 다음 쪽을 본다(큰 쪽 하나가 뒤를 막지 않게)
        size = len(pages[i - 1]) + 8
        if used + size > extra_chars:
            continue
        chosen.append(i)
        used += size
    return front + "".join(f"\n[p{i}]\n{pages[i - 1]}" for i in sorted(chosen))


def build_prompt(text: str, title: str, published_at: date) -> str:
    example_year = published_at.year + 1  # 예시 연도를 박으면 하이쿠가 그 해를 베낀다(Codex 13)
    return f"""다음은 증권사 리포트 「{title}」(발표일 {published_at.isoformat()})의 PDF 텍스트다.
PDF 추출 과정에서 띄어쓰기가 사라졌을 수 있다.

이 리포트가 제시한 **원/달러(USD/KRW, 달러-원) 환율의 연간 전망**을 뽑아라.

규칙:
- 원/달러만. 엔·유로·위안·달러인덱스 등 다른 통화는 무시한다.
- 이 리포트를 낸 기관 «자신의» 전망만. 다른 기관·해외 IB·컨센서스·설문 전망을 모은 표는 옮기지 않는다.
- 리포트에 **숫자로 적힌 것만** 옮긴다. 추정·계산·반올림 금지. 없으면 null.
- annual_avg = 그 연도의 연평균 전망치(「평균환율」·표의 「(평균)」 연간 열도 연평균이다). 연말·기말 값은 연평균이 아니다.
- range_low/range_high = 리포트가 **그 연도 전체의 범위(연간 레인지·밴드·상단/하단)를 직접 밝힌 경우만**. 그때 range_kind = "stated". 아니면 셋 다 null.
  - 연간 범위가 아닌 것: 「연말까지·남은 기간·향후 몇 주」의 등락 범위, 한 분기·반기의 범위, 시나리오별 연말값, 장기 균형 범위.
- q1~q4 = **분기 평균** 전망치일 때만. 분기말(기말) 값이면 비운다.
- 연도별로 항목을 하나씩 만든다(예: 올해 연평균 전망과 내년 연평균 전망이 함께 있으면 2개).
- 단기(주간·월간) 전망만 있고 연간·분기 전망이 없으면 항목을 만들지 않는다.
- evidence = 숫자가 적힌 원문 문장을 **글자 그대로** 복사한다(띄어쓰기 없는 모양 그대로). 문장이 여러 개면 " | " 로 이어 붙인다. 요약·의역 금지.
  - 표의 한 행을 근거로 쓸 때는 행 이름부터 마지막 칸까지 그 행 전체를 옮긴다. 칸을 건너뛰거나 일부만 고르지 않는다.
- 원/달러 연간 전망이 없으면 {{"forecasts": []}}.

출력은 JSON 하나만(설명·코드펜스 없이):
{{"forecasts": [{{"target_year": {example_year}, "annual_avg": 1358, "range_low": null, "range_high": null, "range_kind": null, "q1": 1330, "q2": null, "q3": 1375, "q4": 1365, "evidence": "..."}}]}}

<<<리포트 시작>>>
{text}
<<<리포트 끝>>>
"""


def parse_response(raw: str) -> list[dict] | None:
    """정상 빈 결과는 [], 깨진 JSON·모양 불일치는 None — 둘을 섞으면 깨진 리포트를 영영 건너뛴다."""
    if not raw:
        return None
    s = raw.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    m = re.search(r"\{.*\}", s, re.DOTALL)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("forecasts"), list):
        return None
    items = obj["forecasts"]
    if not all(isinstance(f, dict) for f in items):  # [null, 42] 를 [] 로 접으면 「전망 없음」 이 된다(Codex 3)
        return None
    return items


def _norm(s: str) -> str:
    # 사용자 정의 영역(U+E000~U+F8FF)도 지운다 — PDF 글머리 기호가 글꼴 전용 문자(\uf09e 등)로
    # 추출되는데 하이쿠는 이 기호를 옮기지 않는다(신한 13999 2027 근거가 이것 하나로 걸렸다).
    # 숫자·한글은 이 영역에 없으니 근거의 수를 바꾼 문장은 여전히 걸린다.
    return re.sub(r"[\s,\ue000-\uf8ff]", "", s or "")


def _num(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.replace(",", "").strip())
        except ValueError:
            return None
    return None


def _evidence_numbers(evidence: str) -> set[float]:
    # 공백·줄바꿈은 수의 경계로 남긴다 — 표 한 행은 칸이 공백으로만 갈려 있어서, 먼저 지우면
    # 「1,364.4 1,422.0」 이 「1,364.41,422.0」 으로 붙어 없는 수가 생기고 칸 값은 사라진다
    # (2026-12-08 신한 14000·13948 · iM 13879 놓침).
    return {float(t.replace(",", "")) for t in _NUM_TOKEN_RE.findall(evidence or "")}


def _letters(s: str) -> int:
    return len(re.findall(r"[가-힣A-Za-z]", s))


def _ends_mid_number(src: str, end: int, piece: str) -> bool:
    """근거가 원문의 소수를 잘라 냈나 — 원문 「1358.9」 에 근거 「1358」(Codex 2)."""
    return bool(piece) and piece[-1].isdigit() and re.match(r"\.\d", src[end : end + 2]) is not None


def _locate_evidence(evidence: str, src: str) -> tuple[int | None, str]:
    """근거 조각들을 원문에서 찾는다. (첫 조각의 원문 위치, 실패 사유)."""
    groups: list[list[str]] = []
    for raw in evidence.split("|"):
        p = _norm(raw)
        if not p:
            continue
        if _letters(p) >= SHORT_PIECE_LETTERS or not groups:
            groups.append([p])
        else:
            groups[-1].append(p)
    if not groups:
        return None, "evidence 없음"
    if _letters(groups[0][0]) < SHORT_PIECE_LETTERS:
        return None, f"근거 첫 조각이 숫자뿐: {groups[0][0][:20]}"
    first_pos: int | None = None
    for g in groups:
        head, cells = g[0], g[1:]
        found = None
        start = src.find(head)
        while start >= 0 and found is None:
            cursor = start + len(head)
            ok = not _ends_mid_number(src, cursor, head)
            for c in cells:
                if not ok:
                    break
                i = src.find(c, cursor, cursor + ANCHOR_WINDOW + len(c))
                ok = i >= 0 and not _ends_mid_number(src, i + len(c), c)
                cursor = i + len(c)
            if ok:
                found = start
            else:
                start = src.find(head, start + 1)
        if found is None:
            return None, f"evidence 가 원문에 없음: {head[:40]}"
        if first_pos is None:
            first_pos = found
    return first_pos, ""


def _evidence_years(evidence_norm: str, published_at: date) -> set[int]:
    years = set()
    for m in _YEAR_RE.finditer(evidence_norm):
        y = int(next(g for g in m.groups() if g))
        y = y if y >= 100 else 2000 + y
        if published_at.year - 2 <= y <= published_at.year + 3:
            years.add(y)
    return years


def has_card_numbers(f: dict) -> bool:
    """카드에 쓸 수가 있나 — 연평균 · 범위 양 끝 · 분기 평균 2개 이상 중 하나."""
    if _num(f.get("annual_avg")) is not None:
        return True
    if _num(f.get("range_low")) is not None and _num(f.get("range_high")) is not None:
        return True
    return sum(1 for k in QUARTER_KEYS if _num(f.get(k)) is not None) >= 2


def validate_forecast(
    f: dict, published_at: date, source_text: str, source_is_evidence: bool = False
) -> tuple[bool, str]:
    """하이쿠 원값(`fill_range` 전)을 검사한다. (통과 여부, 탈락 사유).
    source_is_evidence: 원문 없이 근거 자체를 원문으로 넘길 때(검사기) — 근거 «앞쪽» 달러 표지는 볼 수 없어 건너뛴다."""
    evidence = f.get("evidence") or ""
    if not evidence.strip():
        return False, "evidence 없음"
    src = _norm(source_text)
    pos, why = _locate_evidence(evidence, src)
    if pos is None:
        return False, why
    if not _DOLLAR_RE.search(evidence):
        if _OTHER_CCY_RE.search(evidence):
            return False, "근거가 다른 통화"
        if not source_is_evidence and not _DOLLAR_RE.search(src[max(0, pos - DOLLAR_LOOKBACK) : pos]):
            return False, "근거 주변에 원/달러 표지 없음"

    try:
        year = int(f.get("target_year"))
    except (TypeError, ValueError):
        return False, "target_year 없음"
    if not (published_at.year <= year <= published_at.year + 2):
        return False, f"target_year 범위 밖: {year}"
    ev_norm = _norm(evidence)
    years = _evidence_years(ev_norm, published_at)
    if years and year not in years:
        return False, f"근거의 연도 {sorted(years)} ≠ 대상 연도 {year}"
    year_words = {int(y) for y in _YEAR4_RE.findall(ev_norm)}

    nums = {k: _num(f.get(k)) for k in NUM_KEYS}
    in_evidence = _evidence_numbers(evidence)
    for k, v in nums.items():
        if v is None:
            continue
        if not (SANE_MIN <= v <= SANE_MAX):
            return False, f"{k} 값 범위 밖: {v}"
        if v not in in_evidence:
            return False, f"{k}={v:g} 가 근거에 없음"
        if v in year_words:
            return False, f"{k}={v:g} 는 근거의 연도"

    avg, low, high = nums["annual_avg"], nums["range_low"], nums["range_high"]
    if (low is None) != (high is None):
        return False, "range 한쪽만 있음"
    if low is not None and high is not None:
        if _SHORT_TERM_RE.search(ev_norm):
            return False, "범위가 단기(주간·월간·연말까지) 범위"
        if low > high:
            return False, f"range 하단>상단: {low:g}>{high:g}"
        if avg is not None and not (low <= avg <= high):
            return False, f"range 밖 연평균: {low:g}~{high:g} vs {avg:g}"

    if not has_card_numbers(f):
        return False, "카드에 쓸 숫자 없음"
    return True, ""


_QUARTER_END = {"q1": (3, 31), "q2": (6, 30), "q3": (9, 30), "q4": (12, 31)}


def past_quarter_keys(target_year: int, published_at: date) -> list[str]:
    """발표일 전에 이미 끝난 분기 — 그 칸의 값은 전망이 아니라 실적·추정치다."""
    return [
        k for k, (m, d) in _QUARTER_END.items() if date(target_year, m, d) < published_at
    ]


def drop_past_quarters(f: dict, published_at: date) -> dict:
    """올해 분기표의 지난 분기(실적)를 비운다 — 안 비우면 fill_range 가 실적까지 「전망 범위」로 묶는다
    (2026-12-08 신한 14000 의 2026 1Q 1,467.5·2Q 1,495.0). 연평균은 손대지 않는다."""
    try:
        year = int(f.get("target_year"))
    except (TypeError, ValueError):
        return f
    out = dict(f)
    for k in past_quarter_keys(year, published_at):
        out[k] = None
    return out


def fill_range(f: dict) -> dict:
    """명시 범위가 없고 분기 평균이 2개 이상이면 그 최저~최고로 채운다(range_kind='quarterly' → 화면 별표)."""
    out = dict(f)
    quarters = [_num(out.get(k)) for k in QUARTER_KEYS]
    quarters = [q for q in quarters if q is not None]
    low, high = _num(out.get("range_low")), _num(out.get("range_high"))
    if low is not None and high is not None:
        # 양 끝이 분기값 최저·최고와 똑같으면 기관이 밝힌 범위가 아니라 분기 범위다(하이쿠가 stated 로 낸다)
        same = len(quarters) >= 2 and (low, high) == (min(quarters), max(quarters))
        out["range_kind"] = "quarterly" if same else "stated"
        return out
    if len(quarters) >= 2:
        out["range_low"] = min(quarters)
        out["range_high"] = max(quarters)
        out["range_kind"] = "quarterly"
    else:
        out["range_low"] = None
        out["range_high"] = None
        out["range_kind"] = None
    return out


def finalize_forecast(f: dict, published_at: date) -> dict | None:
    """검사를 통과한 항목 → 지난 분기 비움 → 범위 채움. 비운 뒤 카드에 쓸 수가 없으면 None.
    지운 뒤 다시 안 보면 「– / –」 줄이 같은 기관의 이전 정상 줄을 밀어낸다(오퍼스 5 · Codex 5)."""
    g = drop_past_quarters(f, published_at)
    if not has_card_numbers(g):
        return None
    return fill_range(g)


def drop_duplicate_years(forecasts: list[dict]) -> tuple[list[dict], list[str]]:
    """같은 대상 연도 항목이 둘 이상이면(시나리오별 전망 등) 그 연도는 통째로 뺀다 — 어느 쪽이 본 전망인지
    코드가 모르고, 한 번의 upsert 에 같은 키가 두 번 들어가면 Postgres 가 배치 전체를 거부한다."""
    counts: dict[int, int] = {}
    for f in forecasts:
        counts[int(f["target_year"])] = counts.get(int(f["target_year"]), 0) + 1
    dup = {y: n for y, n in counts.items() if n > 1}
    kept = [f for f in forecasts if int(f["target_year"]) not in dup]
    return kept, [f"{y}: 같은 연도 항목 {n}개 중복" for y, n in sorted(dup.items())]


def build_rows(forecasts: list[dict], meta: dict) -> list[dict]:
    """통과한 항목 + 리포트 메타 → fx_forecasts 행. 대상 연도마다 한 행."""
    rows = []
    pub = meta["published_at"]
    for f in forecasts:
        rows.append(
            {
                "pair": PAIR,
                "broker": meta["broker"],
                "target_year": int(f["target_year"]),
                "annual_avg": _num(f.get("annual_avg")),
                "range_low": _num(f.get("range_low")),
                "range_high": _num(f.get("range_high")),
                "range_kind": f.get("range_kind"),
                "q1": _num(f.get("q1")),
                "q2": _num(f.get("q2")),
                "q3": _num(f.get("q3")),
                "q4": _num(f.get("q4")),
                "evidence": f["evidence"],
                "naver_research_id": int(meta["naver_research_id"]),
                "report_title": meta["report_title"],
                "published_at": pub.isoformat() if isinstance(pub, date) else str(pub),
                "pdf_url": meta.get("pdf_url"),
                "model": meta["model"],
            }
        )
    return rows
