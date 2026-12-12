"""customer_parsers/breakdown.py 시험 — 스텔란티스·폴라리스·포르쉐 지역·차종·점유율 코드 파서(C-3).

고정값 = 2026-11-12 공개 IR 실물(EDGAR 6-K·8-K 본문 줄 · 포르쉐 팩트시트 XLSX)을 자른 조각. 네트워크·DB 없음.
실행:
  PYTHONIOENCODING=utf-8 scripts/venv/Scripts/python.exe -m pytest scripts/lib/test_breakdown_parsers.py -q
"""
import pathlib
import sys
import unittest

_SCRIPTS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_SCRIPTS))

from customer_parsers import breakdown as bd  # noqa: E402
from customer_parsers.base import Content  # noqa: E402
from customer_parsers.porsche import fs_content  # noqa: E402
from lib import customer_breakdown as cb  # noqa: E402

# 스텔란티스 Q3 2026 6-K 본문 줄(문서 229) — 그룹 요약 표 + 권역 표 + 점유율 문장
STLA_Q3 = '\n'.join([
  '€ million, except as otherwise stated | Q3 2026 | Q3 2025 | Change | YTD 2026 | YTD 2025 | Change',
  'Consolidated shipments (6) | 1,286 | 1,300 | (1)% | 4,244 | 3,964 | +7%',
  'NORTH AMERICA | ENLARGED EUROPE',
  '€ million, except as otherwise stated | Q3 2026 | Q3 2025 | Change | € million, except as otherwise stated | Q3 2026 | Q3 2025 | Change',
  'Shipments (000s) | 357 | 404 | (47) | Shipments (000s) | 588 | 534 | +54',
  'Net revenues | 15,586 | 16,087 | (3)% | Net revenues | 14,062 | 13,631 | +3%',
  'AOI margin | 0.4% | (3.0)% | +340 | bps | AOI margin | (2.2)% | 1.2% | (340) | bps',
  'MIDDLE EAST & AFRICA | SOUTH AMERICA',
  '€ million, except as otherwise stated | Q3 2026 | Q3 2025 | Change | € million, except as otherwise stated | Q3 2026 | Q3 2025 | Change',
  'Combined shipments (6) (000s) | 95 | 128 | (33) | Shipments (000s) | 251 | 252 | (1)',
  'Consolidated shipments (6) (000s) | 75 | 95 | (20) | Net revenues | 4,120 | 3,989 | +3%',
  'ASIA PACIFIC',   # 2026 부문 이름(2025 까지 CHINA AND INDIA & ASIA PACIFIC)
  '€ million, except as otherwise stated | Q3 2026 | Q3 2025 | Change',
  'Combined shipments (6) (000s) | 16 | 16 | -',
  'Consolidated shipments (6) (000s) | 15 | 16 | (1)',
  'NORTH AMERICA | ENLARGED EUROPE',
  '€ million, except as otherwise stated | YTD 2026 | YTD 2025 | Change | € million, except as otherwise stated | YTD 2026 | YTD 2025 | Change',
  'Shipments (000s) | 1,181 | 1,052 | +129 | Shipments (000s) | 1,987 | 1,825 | +162',
  'Chrysler Pacifica up 6% year-over-year. North America market share increased to 7.5%, up 10 bps year-over-year, '
  'driven by new product. EU30 market share was 14.8%, down 60 bps year-over-year or 15.6% including Leapmotor (7) , '
  'down 10 bps. Despite a market share decrease, Stellantis maintained its regional leadership with an 18.6% market share.',
])
# 스텔란티스 IR 팩트시트(2026-12-11 실물 · pymupdf 쪽 글자층 줄을 「~」로 이어 둔 것) — Q3 2026 판 2쪽(출하 표 + 재고 표 +
# 재작성 대조표 «As reported / Adjustments / As adjusted» — 같은 블록 이름이 한 번 더 나온다) · 가장 옛 판(H1 2024) 2쪽 ·
# 발표자료 Q3 2026 23쪽 「KEY COMMERCIAL METRICS」
STLA_FS_Q3_2026 = (
    "FY '22~H1 '23~H2 '23~FY '23~H1 '24~H2 '24~FY '24~as reported~FY '24~as adjusted(2)~Q1 '25~Q2 '25~H1 '25~Q3 "
    "'25~Q4 '25~H2 '25~FY '25~Q1 '26~Q2 '26~H1 '26~Q3 '26~Combined Shipments - incl. JVs  (000 units)(1)~6,003~3,32"
    '7~3,066~6,393~2,931~2,595~5,526~5,526~1,233~1,457~2,690~1,334~1,549~2,883~5,573~1,365~1,603~2,968~1,308~North '
    'America~1,861~1,023~880~1,903~838~594~1,432~1,436~325~323~648~404~422~826~1,474~379~445~824~357~Enlarged Europ'
    'e~2,626~1,478~1,336~2,814~1,387~1,189~2,576~2,580~568~723~1,291~534~667~1,201~2,492~637~762~1,399~588~Middle '
    'East & Africa~426~301~315~616~273~261~534~535~116~135~251~128~164~292~543~115~128~243~95~South '
    'America~859~420~459~879~394~518~912~912~211~260~471~252~277~529~1,000~219~253~472~251~Asia Pacific~205~90~64~1'
    '54~32~29~61~64~13~16~29~16~19~35~64~15~16~31~16~Maserati~25.9~15.3~11.3~26.6~6.5~4.8~11.3~0.0~0.0~0.0~0.0~0.0~'
    '0.0~0.0~0.0~0.0~0.0~0.0~0.0~Consolidated Shipments - excl. JVs (000 units)(1)~5,782~3,202~2,966~6,168~2,872~2,'
    '543~5,415~5,415~1,217~1,447~2,664~1,300~1,520~2,820~5,484~1,361~1,597~2,958~1,286~North '
    'America~1,861~1,023~880~1,903~838~594~1,432~1,436~325~323~648~404~422~826~1,474~379~445~824~357~Enlarged Europ'
    'e~2,626~1,478~1,336~2,814~1,387~1,189~2,576~2,580~568~723~1,291~534~667~1,201~2,492~637~762~1,399~588~Middle '
    'East & Africa~283~208~235~443~214~209~423~424~100~125~225~95~134~229~454~111~121~232~75~South '
    'America~859~420~459~879~394~518~912~912~211~260~471~252~277~529~1,000~219~253~472~251~China and India & Asia P'
    'acific~127~58~44~102~32~29~61~64~13~16~29~16~19~35~64~15~16~31~15~Maserati~25.9~15.3~11.3~26.6~6.5~4.8~11.3~0.'
    "0~0.0~0.0~0.0~0.0~0.0~0.0~0.0~0.0~0.0~0.0~0.0~March '25~June '25~Sept. '25~Dec. '25~March '26~June '26~Sept. "
    "'26~Total inventory - excl. JVs (000 units)~1,210~1,207~1,252~1,278~1,338~1,444~1,425~of which STLA property "
    '(incl. own dealers)~333~298~363~290~364~355~391~of which independent '
    'dealers~877~909~889~988~973~1,088~1,035~As reported~Adjustments(1)~As adjusted~As reported~Adjustments(2)~As '
    'adjusted~As reported~Adjustments(2)~As adjusted~As reported~Adjustments(2)~As adjusted~As '
    'reported~Adjustments(2)~As adjusted~As reported~Adjustments(2)~As adjusted~As reported~Adjustments(2)~As '
    'adjusted~As reported~Adjustments(2)~As adjusted~Combined Shipments - incl. JVs  (000 units)(1)~5,526~5,526~1,2'
    '33~1,233~1,457~1,457~2,690~2,690~1,334~1,334~1,549~1,549~2,883~2,883~5,573~5,573~North America~1,432~3.5~1,436'
    '~325~0.6~325~322~0.5~323~647~1.1~648~403~0.4~404~422~0.5~422~825~0.9~826~1,472~2.0~1,474~Enlarged Europe~2,576'
    '~4.2~2,580~567~0.6~568~722~1.1~723~1,289~1.7~1,291~534~0.6~534~667~0.8~667~1,201~1.4~1,201~2,490~3.1~2,492~Mid'
    'dle East & '
    'Africa~534~0.7~535~116~0.1~116~135~0.1~135~251~0.2~251~128~0.1~128~163~0.1~164~291~0.2~292~542~0.4~543~South '
    'America~912~—~912~211~211~260~260~471~471~252~252~277~277~529~529~1,000~—~1,000~China and India & Asia Pacific'
    '~61~2.9~64~12~0.4~13~16~0.7~16~28~1.1~29~15~0.7~16~18~0.6~19~33~1.3~35~61~2.4~64~Maserati~11.3~-11.3~—~1.7~-1.'
    '7~—~2.5~-2.5~—~4.2~-4.2~—~1.8~-1.8~—~1.9~-1.9~—~3.7~-3.7~—~7.9~-7.9~—~Consolidated Shipments - excl. JVs (000 '
    'units)(1)~5,415~5,415~1,217~1,217~1,447~1,447~2,664~2,664~1,300~1,300~1,520~1,520~2,820~2,820~5,484~5,484~Nort'
    'h America~1,432~3.5~1,436~325~0.6~325~322~0.5~323~647~1.1~648~403~0.4~404~422~0.5~422~825~0.9~826~1,472~2.0~1,'
    '474~Enlarged Europe~2,576~4.2~2,580~567~0.6~568~722~1.1~723~1,289~1.7~1,291~534~0.6~534~667~0.8~667~1,201~1.4~'
    '1,201~2,490~3.1~2,492~Middle East & '
    'Africa~423~0.7~424~100~0.1~100~125~0.1~125~225~0.2~225~94~0.1~95~134~0.1~134~228~0.2~229~453~0.4~454~South '
    'America~912~—~912~211~211~260~260~471~471~252~252~277~277~529~529~1,000~—~1,000~China and India & Asia Pacific'
    '~61~2.9~64~12~0.4~13~16~0.7~16~28~1.1~29~15~0.7~16~18~0.6~19~33~1.3~35~61~2.4~64~Maserati~11.3~-11.3~—~1.7~-1.'
    '7~—~2.5~-2.5~—~4.2~-4.2~—~1.8~-1.8~—~1.9~-1.9~—~3.7~-3.7~—~7.9~-7.9~—'
).replace('~', '\n')

STLA_FS_H1_2024 = (
    "Shipments and Inventory~H1 '22~H2 '22~FY '22~Q1 '23~Q2 '23~H1 '23~Q3 '23~Q4 '23~H2 '23~FY '23~Q1 '24~Q2 '24~H1"
    " '24~Combined shipments - excl. JVs (000 units) "
    '(1)~3033~2,970~6,003~1,538~1,789~3,327~1,478~1,588~3,066~6,393~1,371~1,560~2,931~North America (000 '
    'units)~959~902~1,861~509~514~1,023~470~410~880~1,903~407~431~838~Enlarged Europe (000 '
    'units)~1362~1,264~2,626~657~821~1,478~599~737~1,336~2,814~615~772~1,387~Middle East & Africa (000 '
    'units)~199~227~426~131~170~301~139~176~315~616~154~119~273~South America (000 '
    'units)~403~456~859~191~229~420~227~232~459~879~177~217~394~China & India & Asia Pacific (000 '
    'units)~100~105~205~42~48~90~37~27~64~154~15~17~32~Maserati (000 '
    'units)~10.2~15.7~25.9~8.4~6.9~15.3~5.3~6.0~11.3~26.6~3.3~3.2~6.5~Consolidated shipments - excl. JVs (000 '
    'units) (1)~2934~2,848~5,782~1,476~1,726~3,202~1,427~1,539~2,966~6,168~1,335~1,537~2,872~North America (000 '
    'units)~959~902~1,861~509~514~1,023~470~410~880~1,903~407~431~838~Enlarged Europe (000 '
    'units)~1362~1,264~2,626~657~821~1,478~599~737~1,336~2,814~615~772~1,387~Middle East & Africa (000 '
    'units)~138~145~283~83~125~208~105~130~235~443~118~96~214~South America (000 '
    'units)~403~456~859~191~229~420~227~232~459~879~177~217~394~China & India & Asia Pacific (000 '
    'units)~62~65~127~28~30~58~20~24~44~102~15~17~32~Maserati (000 '
    "units)~10.2~15.7~25.9~8.4~6.9~15.3~5.3~6.0~11.3~26.6~3.3~3.2~6.5~June '22~Dec. '22~March '23~June '23~Sept "
    "'23~Dec. '23~March '24~June '24~Total inventory - excl. JVs (000 "
    'units)~845~1,074~1,302~1,374~1,387~1,459~1,393~1,408~of which STLA property (incl. own '
    'dealers)~141~230~384~320~388~331~423~340~of which independent dealers~704~844~918~1054~999~1128~970~1068'
).replace('~', '\n')

STLA_PRES_Q3_2026_P23 = (
    'Q 3  2 0 2 6  K E Y  C O M M E R C I A L  M E T R I C S~1.~Market share information is derived from '
    'third-party industry sources (e.g. Agence Nationale des Titres Sécurisés (ANTS), Associação Nacional dos '
    'Fabricantes de Veículos~Automotores (ANFAVEA),~Ministry of Infrastructure and Sustainable Mobility (MIMS), '
    'Ward’s Automotive) and internal information.  Represents PC and LCVs, except as noted below:~• Enlarged Europe'
    ' excludes Russia and Belarus;~• Middle East & Africa exclude Iran and Sudan in all periods presented, and '
    'Syria in 2025 only;~• South America excludes Cuba; and~• Asia Pacific reflects aggregate for major markets '
    'where Stellantis competes including China (PC only) including licensed sales from Dongfeng Peugeot Citroën '
    'Automobiles,~and Japan (PC), India (PC), South Korea (PC + Pickups), Australia, New Zealand and South East '
    'Asia~Figures may not add due to rounding.  Prior period figures have been updated to reflect current '
    'information provided by third party industry sources.~23~STLA Combined Sales~STLA Market Share~STLA + LPM '
    "Combined Sales*~STLA + LPM Market Share*~Q3 '26~Q3 '25~Δ%~Q3 '26~Q3 '25~Δ~Q3 '26~Q3 '25~Δ%~Q3 '26~Q3 "
    "'25~Δ~North America~379~375~+1%~7.5%~7.4%~+10 bps~380~375~+1%~7.5%~7.4%~+10 bps~Enlarged "
    'Europe~564~566~0%~14.0%~14.4%~(40) bps~597~567~+5%~14.8%~14.6%~+20 bps~Middle East & '
    'Africa~102~131~(22)%~10.1%~11.6%~(150) bps~102~131~(22)%~10.2%~11.6%~(140) bps~South '
    'America~249~259~(4)%~18.6%~22.0%~(340) bps~253~259~(2)%~18.9%~22.0%~(310) bps~Asia '
    'Pacific~18~25~(27)%~0.2%~0.3%~(10) bps~20~26~(22)%~0.2%~0.3%~(10) bps~Total~1,313~1,348~(3)%~6.5%~6.4%~+10 '
    'bps~1,352~1,357~(0.4)%~6.7%~6.4%~+30 bps~000 units~•~Refer to Appendix for definitions and notes to the '
    'presentation'
).replace('~', '\n')

# 옛 판(2024~2025) 발표자료 「… KEY COMMERCIAL METRICS」 쪽 — 글자층이 열 순서로 뒤섞여 좌표(pymupdf words: x0,y0,x1,y1,낱말)로
# 읽는다. 실물 2026-12-12 에서 머리·범례·권역 이름·MARKET SHARE 줄 낱말만 추렸다(좌표 반올림). 마지막 짝 = 이름 없는 마세라티 로고 열.
STLA_OLD_FY2025_P39 = [
  (37, 30, 65, 44, 'FULL'), (67, 30, 97, 44, 'YEAR'), (100, 30, 121, 44, 'KEY'), (124, 30, 199, 44, 'COMMERCIAL'),
  (201, 30, 250, 44, 'METRICS'), (270, 239, 308, 248, 'ENLARGED'), (274, 248, 303, 256, 'EUROPE'),
  (334, 239, 361, 248, 'MIDDLE'), (363, 239, 381, 248, 'EAST'), (348, 248, 374, 256, 'AFRICA'),
  (202, 239, 227, 248, 'NORTH'), (198, 248, 231, 256, 'AMERICA'), (563, 243, 585, 252, 'CHINA'),
  (417, 239, 442, 248, 'SOUTH'), (413, 248, 446, 256, 'AMERICA'), (50, 193, 59, 203, 'FY'), (61, 193, 79, 203, '2024'),
  (50, 172, 59, 182, 'FY'), (61, 172, 78, 182, '2025'), (26, 273, 65, 284, 'MARKET'), (67, 273, 97, 284, 'SHARE'),
  (100, 273, 106, 280, '(1)'), (187, 273, 206, 283, '7.3%'), (218, 273, 238, 283, '7.8%'), (258, 273, 280, 283, '15.1%'),
  (288, 273, 312, 283, '16.3%'), (330, 273, 352, 283, '12.2%'), (360, 273, 384, 283, '12.4%'),
  (401, 273, 425, 283, '22.6%'), (432, 273, 456, 283, '22.9%'), (474, 273, 495, 283, '0.4%'), (506, 273, 526, 283, '0.5%'),
  (547, 273, 567, 283, '0.2%'), (578, 273, 598, 283, '0.2%'), (619, 273, 638, 283, '1.4%'), (650, 273, 669, 283, '1.6%'),
  (490, 239, 509, 248, 'INDIA'), (481, 248, 497, 256, 'ASIA'), (499, 248, 526, 256, 'PACIFIC'),
  (127, 243, 150, 252, 'TOTAL'),
]
STLA_OLD_FY2025_P39_TEXT = ('FULL YEAR KEY COMMERCIAL METRICS\nMARKET SHARE (1)\n7.3%\n7.8%\n15.1%\n16.3%\n12.2%\n12.4%\n'
                            '22.6%\n22.9%\n0.4%\n0.5%\n0.2%\n0.2%\n1.4%\n1.6%\nFY INDUSTRY (1) \n(2025 vs. 2024)')
_OLD_LABELS_Q3_2024 = [
  (262, 238, 303, 247, 'ENLARGED'), (267, 247, 298, 256, 'EUROPE'), (330, 238, 360, 247, 'MIDDLE'),
  (361, 238, 381, 247, 'EAST'), (345, 247, 373, 256, 'AFRICA'), (197, 238, 225, 247, 'NORTH'),
  (193, 247, 228, 256, 'AMERICA'), (559, 242, 584, 252, 'CHINA'), (414, 238, 440, 247, 'SOUTH'),
  (410, 247, 445, 256, 'AMERICA'), (485, 238, 507, 247, 'INDIA'), (475, 247, 493, 256, 'ASIA'),
  (495, 247, 524, 256, 'PACIFIC'), (126, 242, 151, 252, 'TOTAL'),
]
STLA_OLD_Q3_2024_P21 = [
  (37, 29, 52, 43, 'Q3'), (54, 29, 76, 43, 'KEY'), (79, 29, 154, 43, 'COMMERCIAL'), (156, 29, 205, 43, 'METRICS'),
  *_OLD_LABELS_Q3_2024,
  (50, 191, 60, 201, 'Q3'), (62, 191, 79, 201, '2023'), (50, 170, 60, 180, 'Q3'), (62, 170, 79, 180, '2024'),
  (21, 272, 59, 283, 'MARKET'), (62, 272, 92, 283, 'SHARE'), (95, 273, 101, 280, '(1)'), (186, 272, 207, 283, '7.4%'),
  (217, 272, 237, 283, '9.1%'), (256, 272, 280, 283, '15.2%'), (287, 272, 311, 283, '17.3%'),
  (328, 272, 353, 283, '10.3%'), (359, 272, 384, 283, '13.9%'), (399, 272, 426, 283, '24.0%'),
  (430, 272, 456, 283, '23.8%'), (473, 272, 495, 283, '0.4%'), (504, 272, 526, 283, '0.5%'), (545, 272, 567, 283, '0.2%'),
  (576, 272, 598, 283, '0.2%'), (618, 272, 638, 283, '1.2%'), (649, 272, 669, 283, '2.2%'),
]
STLA_OLD_Q3_2024_P22 = [
  (37, 29, 60, 43, 'YTD'), (62, 29, 84, 43, 'KEY'), (86, 29, 162, 43, 'COMMERCIAL'), (164, 29, 213, 43, 'METRICS'),
  *_OLD_LABELS_Q3_2024,
  (50, 191, 65, 201, 'YTD'), (67, 191, 84, 201, '2023'), (50, 170, 65, 180, 'YTD'), (67, 170, 85, 180, '2024'),
  (24, 269, 63, 280, 'MARKET'), (65, 269, 96, 280, 'SHARE'), (98, 270, 105, 277, '(1)'), (189, 270, 210, 280, '7.9%'),
  (220, 270, 241, 280, '9.7%'), (259, 270, 284, 280, '16.9%'), (289, 270, 316, 280, '18.0%'),
  (332, 270, 356, 280, '12.2%'), (362, 270, 387, 280, '14.6%'), (403, 270, 428, 280, '23.2%'),
  (433, 270, 460, 280, '23.8%'), (477, 270, 498, 280, '0.5%'), (507, 270, 530, 280, '0.6%'), (549, 270, 570, 280, '0.2%'),
  (580, 270, 601, 280, '0.3%'), (621, 270, 642, 280, '1.6%'), (652, 270, 673, 280, '2.5%'),
]
# 가장 옛 판(Q1 2024) — 글자층에서 짝 둘이 한 줄(「8.4% 10.0%」)
STLA_OLD_Q1_2024_P18_TEXT = ('Q1 KEY COMMERCIAL METRICS\nMARKET SHARE (1)\n8.4% 10.0%\n18.7% 18.7%\n14.5% 13.2%\n'
                             '23.4% 23.7%\n0.5%\n0.6%\n0.3%\n0.3%\n1.8%\n2.5%\nQ1 INDUSTRY (1) ')
STLA_OLD_Q1_2024_P18 = [
  (37, 29, 50, 43, 'Q1'), (53, 29, 74, 43, 'KEY'), (77, 29, 152, 43, 'COMMERCIAL'), (155, 29, 203, 43, 'METRICS'),
  (262, 230, 303, 239, 'ENLARGED'), (267, 239, 298, 248, 'EUROPE'), (330, 230, 360, 239, 'MIDDLE'),
  (361, 230, 381, 239, 'EAST'), (345, 239, 373, 248, 'AFRICA'), (197, 230, 225, 239, 'NORTH'),
  (193, 239, 228, 248, 'AMERICA'), (559, 234, 584, 244, 'CHINA'), (414, 230, 440, 239, 'SOUTH'),
  (410, 239, 445, 248, 'AMERICA'), (50, 183, 59, 193, 'Q1'), (61, 183, 78, 193, '2023'), (50, 162, 59, 172, 'Q1'),
  (61, 162, 78, 172, '2024'), (21, 264, 59, 275, 'MARKET'), (62, 264, 92, 275, 'SHARE'), (95, 264, 101, 272, '(1)'),
  (185, 264, 207, 275, '8.4%'), (214, 264, 240, 275, '10.0%'), (256, 264, 281, 275, '18.7%'),
  (287, 264, 312, 275, '18.7%'), (328, 264, 353, 275, '14.5%'), (359, 264, 383, 275, '13.2%'),
  (399, 264, 425, 275, '23.4%'), (431, 264, 456, 275, '23.7%'), (473, 264, 495, 275, '0.5%'), (504, 264, 526, 275, '0.6%'),
  (545, 264, 567, 275, '0.3%'), (576, 264, 598, 275, '0.3%'), (618, 264, 639, 275, '1.8%'), (649, 264, 669, 275, '2.5%'),
  (485, 230, 507, 239, 'INDIA'), (475, 239, 493, 248, 'ASIA'), (495, 239, 524, 248, 'PACIFIC'),
  (126, 234, 151, 244, 'TOTAL'),
]

PII_Q3 ='\n'.join([
  'Third quarter sales were $2,043 million, up 11 percent. North America sales of $1,815 million represented 89 percent '
  'of total Company sales and increased 14 percent from $1,586 million in the third quarter of 2025. International sales '
  'of $228 million represented 11 percent of total Company sales and decreased 11 percent versus the third quarter of 2025.',
  'Sales (in millions) | Gross Profit Margin',
  'Q3 2026 | Q3 2025 | Change | Q3 2026 | Q3 2025 | Change',
  'Polaris Powersports | $ | 1,822.1 | $ | 1,543.2 | 18 | % | 22.3 | % | 22.2 | % | +5 bps',
  'Marine | $ | 133.4 | $ | 103.4 | 29 | % | 11.9 | % | 11.4 | % | +43 bps',
  'Aixam & Goupil | $ | 68.0 | $ | 77.3 | (12) | % | 27.5 | % | 28.0 | % | -47 bps',
  'Corporate | $ | 19.1 | $ | 117.7 | NM',   # 부문이 아니다 — 건너뛴다
  'Investor Contact: J.C. Weigelt 763-542-0525 | Media Contact: Jess Rogers 763-513-3445 | Page 2',   # 표 끝
  'Polaris Powersports segment gross profit | $ | 405.8 | $ | 342.9 | $ | 1,131.6 | $ | 850.4',
])
# 4분기판(문서 10) — 전년 값이 「in 2024」로만 적혀 분기인지 모른다 → 전년 행을 내지 않는다
PII_Q4 = '\n'.join([
  'North America sales of $1,623 million represented 84 percent of total company sales and increased 10 percent from '
  '$1,481 million in 2024. International sales of $299 million represented 16 percent of total Company sales.',
  'Q4 2025 | Q4 2024 | Change | Q4 2025 | Q4 2024 | Change',
  'Off Road | $ | 1,596.4 | $ | 1,437.2 | 11 | % | 21.2 | % | 21.4 | % | -18 bps',   # 2025 까지의 부문 이름
  'On Road | $ | 187.2 | $ | 180.8 | 4 | % | 15.4 | % | 9.9 | % | +546 bps',
])

_HEAD_Q = ['Units', '', 'Q3 2026', '', 'Q2 2026', '', 'Q1 2026']
_HEAD_C = ['Units', '', 'Q1-Q3 2026', '', 'Q1-Q2 2026', '', 'Q1 2026']
PORSCHE_SHEETS = [
  ('01 - Group EBIT', []),
  ('03 - Sales_deliveries by Region', [
    _HEAD_Q,
    ['Vehicle sales', '', '55,573', '', '61,955', '', '58,553'],
    ['Deliveries to customers', '', '56,226', '', '61,315', '', '60,991'],
    ['Germany', '', '6,016', '', '7,160', '', '7,778'],
    ['North America (excluding Mexico)', '', '18,376', '', '19,368', '', '18,344'],
    ['China (including Hong Kong)', '', '6,992', '', '6,982', '', '7,519'],
    _HEAD_C,
    ['Germany', '', '20,954', '', '14,938', '', '7,778'],
  ]),
  ('04 - Sales_deliveries by Model', [
    _HEAD_Q,
    ['Deliveries to customers', '', '56,226', '', '61,315', '', '60,991'],
    ['911', '', '11,683', '', '16,645', '', '13,889'],
    ['Macan BEV', '', '7,409', '', '', '', ''],     # 빈 칸 = 그 분기 없음(건너뛴다)
    ['Mystery Model', '', '1', '', '2', '', '3'],   # 모르는 라벨 → unknown
  ]),
]


def _doc(**kw):
  d = {'id': 1, 'company_id': 'c', 'doc_type': 'earnings_release', 'form': '6-K', 'published_at': '2026-10-28'}
  d.update(kw)
  return d


def _edgar(text):
  return Content(text=text, tables=[], raw=b'')


def _txt(text):
  return Content(text=text, tables=[], raw=b'')


def _edgar(text):
  """실물 EDGAR Content 꼴 — 표 행(' | ' 가 있거나 전부 대문자인 줄)은 tables, 문장은 text."""
  rows, prose = [], []
  for ln in text.split('\n'):
    (rows if (' | ' in ln or ln.isupper()) else prose).append(ln)
  return Content(text='\n'.join(prose), tables=[[r.split(' | ') for r in rows]] if rows else [], raw=b'')


def _find(rows, **kw):
  return [r for r in rows if all(getattr(r, k) == v for k, v in kw.items())]


def _all_verified(test, rows, content):
  src = cb.SourcePages(content)
  for r in rows:
    ok, note = cb.verify(r, src)
    test.assertTrue(ok, (r.label_raw, r.metric, r.period, r.value, note))


class StellantisTest(unittest.TestCase):
  """2026-12-11 출처 교체(사용자 선택 S5·S6) — 출하 = IR 팩트시트 2쪽 시계열 · 점유율 = IR 발표자료 「KEY COMMERCIAL METRICS」 ·
  EDGAR 6-K 는 표식만(STAMP_ONLY). 표본은 쪽 글자층 줄 그대로라 인용 대조(verify)도 같은 글로 본다."""

  def test_factsheet_is_code_only(self):
    """팩트시트는 요약이 C 재료를 비워 둬도 코드가 읽는다 — 정기 API 요약이 c_materials 를 빠뜨리면 출하 분해가 조용히
    빠지던 구멍(Codex·오퍼스 검토 2026-12-11). 발표자료는 표 없는 판이 많아(매일 다시 받기) 넣지 않는다."""
    self.assertIn('fact_sheet', bd.CODE_ONLY_TYPES.get('STLA', ()))
    self.assertNotIn('presentation', bd.CODE_ONLY_TYPES.get('STLA', ()))

  def test_factsheet_shipments(self):
    rows, unknown = bd.parse_stla_factsheet([(2, STLA_FS_Q3_2026)])
    got = {(r.metric, r.label_raw, r.period): r.value for r in rows}
    self.assertEqual(got[('shipments', 'North America', '2026-Q3')], 357_000)
    self.assertEqual(got[('combined_shipments', 'Enlarged Europe', '2025-Q2')], 723_000)
    self.assertEqual(got[('shipments', 'North America', '2024')], 1_436_000)   # FY '24 as adjusted
    self.assertEqual(got[('combined_shipments', 'Asia Pacific', '2026-Q3')], 16_000)
    self.assertEqual(got[('shipments', 'China and India & Asia Pacific', '2026-Q3')], 15_000)
    self.assertEqual(got[('combined_shipments', 'Middle East & Africa', '2023-H1')], 301_000)
    self.assertEqual(got[('shipments', 'Maserati', '2022')], 25_900)
    self.assertEqual(unknown, [])
    self.assertTrue(all(r.page == 2 and r.unit == 'units' and r.extractor == 'code' for r in rows))
    # 재작성 대조표(같은 블록 이름이 다시 나온다)는 읽지 않는다 — 기간마다 한 행
    keys = [(r.metric, r.label_raw, r.period) for r in rows]
    self.assertEqual(len(keys), len(set(keys)))
    grains = {r.period: r.period_grain for r in rows}
    self.assertEqual((grains['2024'], grains['2025-H1'], grains['2026-Q3']), ('year', 'half', 'quarter'))
    _all_verified(self, rows, _txt(STLA_FS_Q3_2026))

  def test_factsheet_zero_maserati_skipped(self):
    rows, _ = bd.parse_stla_factsheet([(2, STLA_FS_Q3_2026)])
    mas = {r.period for r in _find(rows, label_raw='Maserati')}
    self.assertIn('2024-H2', mas)                                      # 4.8 (as reported 시절)
    self.assertFalse({p for p in mas if p >= '2025'} | ({'2024'} & mas))   # FY '24 as adjusted 이후 0.0 → 행 없음

  def test_factsheet_old_layout(self):
    """가장 옛 판(H1 2024) — 블록 이름 소문자 · 권역 뒤 「(000 units)」 · 'China & India & Asia Pacific' · 쉼표 없는 수."""
    rows, unknown = bd.parse_stla_factsheet([(2, STLA_FS_H1_2024)])
    self.assertEqual(unknown, [])
    got = {(r.metric, r.label_raw, r.period): r.value for r in rows}
    self.assertEqual(got[('combined_shipments', 'Enlarged Europe', '2022-H1')], 1_362_000)
    self.assertEqual(got[('shipments', 'China & India & Asia Pacific', '2024-Q2')], 17_000)
    self.assertEqual(got[('combined_shipments', 'Maserati', '2023-Q1')], 8_400)
    _all_verified(self, rows, _txt(STLA_FS_H1_2024))

  def test_factsheet_unknown_region_reported(self):
    text = STLA_FS_Q3_2026.replace('\nSouth America\n', '\nLATAM NEW\n')
    rows, unknown = bd.parse_stla_factsheet([(2, text)])
    self.assertIn('LATAM NEW', unknown)
    self.assertFalse(_find(rows, label_raw='LATAM NEW'))
    self.assertTrue(_find(rows, label_raw='North America'))   # 다른 권역은 그대로

  def test_factsheet_bad_sum_dropped(self):
    """한 권역 값을 바꾸면 그 블록의 그 기간 칸만 빠지고 이름을 알린다(조용히 틀린 칸보다 빈칸)."""
    lines = STLA_FS_Q3_2026.split('\n')
    i = lines.index('North America')   # 첫 블록(Combined)의 북미 행
    lines[i + 19] = '400'              # Q3 '26 칸 357 → 400
    rows, unknown = bd.parse_stla_factsheet([(2, '\n'.join(lines))])
    self.assertFalse(_find(rows, metric='combined_shipments', period='2026-Q3'))
    self.assertTrue(_find(rows, metric='combined_shipments', period='2026-Q2'))
    self.assertTrue(_find(rows, metric='shipments', period='2026-Q3'))
    self.assertTrue(any('2026-Q3' in u for u in unknown))

  def test_factsheet_short_row_skipped_not_table_end(self):
    """H1 2026 판 실물(2026-12-12) — 합산 블록 마세라티 줄에 빈 칸 하나가 글자층에서 빠져(17/18칸) 표 끝으로 읽고 연결 블록을
    통째로 버렸다. 칸이 모자란 줄은 어느 칸이 비었는지 몰라 행을 안 만들고 알리되, 표는 계속 읽는다."""
    lines = STLA_FS_Q3_2026.split('\n')
    i = lines.index('Maserati')        # 첫 블록(Combined)의 마세라티 행
    del lines[i + 10]                  # 0.0 칸 하나 빠짐
    rows, unknown = bd.parse_stla_factsheet([(2, '\n'.join(lines))])
    self.assertTrue(_find(rows, metric='shipments', label_raw='North America', period='2026-Q3'))   # 연결 블록 살아 있음
    self.assertTrue(any('Maserati' in u for u in unknown))
    # 마세라티가 합계에 안 들어간 칸(값이 0 이 아닌 2022~2024 H2)은 합산 블록에서 빠진다 · 0 인 칸은 그대로
    self.assertFalse(_find(rows, metric='combined_shipments', period='2022'))
    self.assertTrue(_find(rows, metric='combined_shipments', period='2026-Q3'))

  def test_factsheet_short_row_only_for_known_region(self):
    # 검토(Codex) — 칸 모자란 줄 건너뛰기가 권역 이름이 아닌 줄(재고 표 달 머리 등)까지 넘어 다른 표 숫자를 출하로 읽었다
    text = ("FY '24~FY '25~Combined Shipments - incl. JVs (000 units)(1)~10~20~North America~6~12~"
            "Enlarged Europe~4~8~March '25~300~South America~4~8").replace('~', '\n')
    rows, _ = bd.parse_stla_factsheet([(2, text)])
    self.assertFalse(_find(rows, label_raw='South America'))
    self.assertEqual(len(rows), 4)

  def test_commercial_share(self):
    rows, unknown = bd.parse_stla_commercial([(23, STLA_PRES_Q3_2026_P23)])
    self.assertEqual(unknown, [])
    got = {(r.label_raw, r.period): r.value for r in rows}
    self.assertEqual(got[('North America', '2026-Q3')], 7.5)
    self.assertEqual(got[('Enlarged Europe', '2026-Q3')], 14.0)
    self.assertEqual(got[('Middle East & Africa', '2026-Q3')], 10.1)
    self.assertEqual(got[('Asia Pacific', '2026-Q3')], 0.2)
    self.assertEqual(got[('South America', '2025-Q3')], 22.0)   # 전년 칸도 담는다(결정 C7)
    self.assertFalse(_find(rows, label_raw='Total'))
    self.assertTrue(all(r.kind == 'share' and r.unit == 'share_pct' and r.page == 23 for r in rows))
    self.assertEqual(len(rows), 10)   # 5 권역 × (이번·전년) — 리프모터 포함 칸(STLA + LPM)은 안 읽는다
    _all_verified(self, rows, _txt(STLA_PRES_Q3_2026_P23))

  def test_commercial_ytd_header(self):
    text = STLA_PRES_Q3_2026_P23.replace('Q 3  2 0 2 6  K E Y', 'S E P T  Y T D  2 0 2 6  K E Y') \
      .replace("Q3 '26", "YTD '26").replace("Q3 '25", "YTD '25")
    rows, _ = bd.parse_stla_commercial([(24, text)])
    self.assertEqual({(r.period_grain, r.period) for r in rows}, {('ytd', '2026-9M'), ('ytd', '2025-9M')})

  def test_commercial_zero_change_cell(self):
    # Q1 2026 판 실물(2026-12-12) — 중동·아프리카 증감 칸이 「-%」(변화 없음)라 거기서 표가 끝난 것으로 읽어 4행만 냈다
    text = STLA_PRES_Q3_2026_P23.replace('(22)%', '-%')   # 중동·아프리카 판매 증감 두 칸
    self.assertIn('-%', text)
    rows, unknown = bd.parse_stla_commercial([(23, text)])
    self.assertEqual(unknown, [])
    self.assertEqual(len(rows), 10)

  def test_commercial_old_layout_by_position(self):
    # 사용자 선택 2026-12-12 「좌표로 옛 판도 읽기」 — 짝의 왼쪽 = 범례 위 해(올해) · 오른쪽 = 전년(Q1 2025 판 왼쪽이 새 판 Q1 '25 와 같다)
    rows, unknown = bd.parse_stla_commercial_old([(39, STLA_OLD_FY2025_P39)])
    self.assertEqual(unknown, [])
    got = {(r.label_raw, r.period): r.value for r in rows}
    self.assertEqual(got[('North America', '2025')], 7.3)
    self.assertEqual(got[('North America', '2024')], 7.8)
    self.assertEqual(got[('Enlarged Europe', '2025')], 15.1)
    self.assertEqual(got[('Middle East & Africa', '2024')], 12.4)
    self.assertEqual(got[('South America', '2025')], 22.6)
    self.assertEqual(got[('India & Asia Pacific', '2025')], 0.4)
    self.assertEqual(got[('China', '2025')], 0.2)
    self.assertEqual(len(rows), 12)   # 6 권역 × 2해 — 이름 없는 마세라티 로고 열(1.4%·1.6%)은 버린다
    self.assertTrue(all(r.kind == 'share' and r.period_grain == 'year' and r.page == 39 for r in rows))
    self.assertEqual({r.label_ko for r in rows if r.label_raw == 'China'}, {'중국'})
    _all_verified(self, rows, _txt(STLA_OLD_FY2025_P39_TEXT))

  def test_commercial_old_pair_on_one_line(self):
    rows, _ = bd.parse_stla_commercial_old([(18, STLA_OLD_Q1_2024_P18)])
    got = {(r.label_raw, r.period): r.value for r in rows}
    self.assertEqual(got[('North America', '2024-Q1')], 8.4)
    self.assertEqual(got[('North America', '2023-Q1')], 10.0)
    self.assertEqual(got[('South America', '2023-Q1')], 23.7)
    _all_verified(self, rows, _txt(STLA_OLD_Q1_2024_P18_TEXT))

  def test_commercial_old_ytd_month_from_quarter_page(self):
    rows, unknown = bd.parse_stla_commercial_old([(21, STLA_OLD_Q3_2024_P21), (22, STLA_OLD_Q3_2024_P22)])
    self.assertEqual(unknown, [])
    pers = {(r.period_grain, r.period) for r in rows}
    self.assertEqual(pers, {('quarter', '2024-Q3'), ('quarter', '2023-Q3'), ('ytd', '2024-9M'), ('ytd', '2023-9M')})
    got = {(r.label_raw, r.period): r.value for r in rows}
    self.assertEqual(got[('Enlarged Europe', '2024-9M')], 16.9)
    # 같은 문서에 분기 쪽이 없으면 누계가 몇 월까지인지 모른다 → 싣지 않고 알린다
    rows2, unknown2 = bd.parse_stla_commercial_old([(22, STLA_OLD_Q3_2024_P22)])
    self.assertEqual(rows2, [])
    self.assertTrue(unknown2)

  def test_commercial_old_missing_cells_do_not_shift_pairs(self):
    # 검토(2026-12-12 오퍼스·Codex) — 북미 전년·확대 유럽 전년 두 칸이 빠지면 칸 수는 짝수인데 왼쪽부터 둘씩 묶으면
    # 북미 8.4·18.7 로 밀려 「북미 2023 Q1 = 18.7%」가 인용 대조까지 통과했다. 권역마다 정확히 두 칸일 때만 싣는다.
    words = [w for w in STLA_OLD_Q1_2024_P18 if w[4] not in ('10.0%',) and not (w[4] == '18.7%' and w[0] == 287)]
    rows, unknown = bd.parse_stla_commercial_old([(18, words)])
    got = {(r.label_raw, r.period): r.value for r in rows}
    self.assertNotIn(('North America', '2023-Q1'), got)
    self.assertNotIn(('Enlarged Europe', '2024-Q1'), got)
    self.assertEqual(got[('Middle East & Africa', '2024-Q1')], 14.5)   # 다른 권역은 그대로
    self.assertTrue(any('North America' in u for u in unknown))

  def test_commercial_old_logo_column_never_attributed(self):
    # 이름 없는 로고 열이 40pt 왼쪽(중국 이름 근처)으로 와도 그 값이 중국으로 실리지 않는다 — 전엔 1.4·1.6 이 중국으로 나갔다.
    # 중국 칸이 4개가 되니 중국은 알림과 함께 빠진다(틀린 값보다 빈칸)
    words = [(w[0] - 40, w[1], w[2] - 40, w[3], w[4]) if w[4] in ('1.4%', '1.6%') else w for w in STLA_OLD_FY2025_P39]
    rows, unknown = bd.parse_stla_commercial_old([(39, words)])
    self.assertFalse([r for r in rows if r.value in (1.4, 1.6)])
    self.assertTrue(any('China' in u for u in unknown))
    self.assertEqual(len(rows), 10)   # 나머지 5권역은 그대로

  def test_commercial_old_legend_needs_kind_word(self):
    # 범례는 「FY 2025」처럼 종류 낱말 + 연도 — 왼쪽 위에 연도만 있는 낱말은 범례가 아니다
    words = STLA_OLD_FY2025_P39 + [(61, 150, 78, 160, '2027')]
    rows, _ = bd.parse_stla_commercial_old([(39, words)])
    self.assertEqual({r.period for r in rows}, {'2025', '2024'})

  def test_commercial_old_ytd_month_from_same_year_quarter_page(self):
    # 표 없는 제목만의 Q2 쪽이 앞에 있어도 누계 달은 같은 해 범례를 가진 Q3 쪽에서(→ 9M · 6M 아님)
    q2 = [(37, 29, 52, 43, 'Q2'), (54, 29, 76, 43, 'KEY'), (79, 29, 154, 43, 'COMMERCIAL'), (156, 29, 205, 43, 'METRICS')]
    rows, _ = bd.parse_stla_commercial_old([(20, q2), (21, STLA_OLD_Q3_2024_P21), (22, STLA_OLD_Q3_2024_P22)])
    self.assertEqual({r.period for r in rows if r.period_grain == 'ytd'}, {'2024-9M', '2023-9M'})

  def test_commercial_new_empty_falls_back_to_old(self):
    # 새 판 머리는 알아봤는데 0행이면 옛 판 좌표 파서로 넘어간다(튜플 ([], []) 이 참이라 막히던 것)
    from unittest import mock
    with mock.patch.object(bd, 'parse_stla_commercial', return_value=([], [])), \
         mock.patch.object(bd, 'parse_stla_commercial_old', return_value=(['옛 판 행'], [])):
      out = bd.parse_stellantis({'doc_type': 'presentation'}, Content(text='', tables=[], raw=b''))
    self.assertEqual(out, (['옛 판 행'], []))
    # 둘 다 0행이면 새 판 결과(0행 — 수집기가 「꼴이 바뀜」 경고)를 그대로
    with mock.patch.object(bd, 'parse_stla_commercial', return_value=([], ['x'])), \
         mock.patch.object(bd, 'parse_stla_commercial_old', return_value=None):
      self.assertEqual(bd.parse_stellantis({'doc_type': 'presentation'}, Content(text='', tables=[], raw=b'')), ([], ['x']))

  def test_commercial_old_skips_new_layout(self):
    self.assertIsNone(bd.parse_stla_commercial_old([(5, [(37, 29, 60, 43, 'Outlook')])]))

  def test_commercial_absent(self):
    self.assertIsNone(bd.parse_stla_commercial([(5, 'Market share gains in North America')]))

  def test_dispatch(self):
    fs = Content(text=STLA_FS_Q3_2026, tables=[], raw=b'')
    rows, _ = bd.parse('STLA', _doc(doc_type='fact_sheet', form='fact-sheet'), fs)
    self.assertTrue(_find(rows, label_raw='North America', period='2026-Q3'))
    pres = Content(text=STLA_PRES_Q3_2026_P23, tables=[], raw=b'')
    rows, _ = bd.parse('STLA', _doc(doc_type='presentation', form='results-presentation'), pres)
    self.assertTrue(_find(rows, kind='share'))
    # 표가 없는 발표자료(2025 판 — 점유율이 문장뿐)는 표식만
    self.assertIs(bd.parse('STLA', _doc(doc_type='presentation'), _txt('no table')), bd.STAMP_ONLY)
    self.assertIs(bd.parse('STLA', _doc(doc_type='investor_day'), _txt('x')), bd.STAMP_ONLY)

  def test_edgar_stamp_only(self):
    self.assertIs(bd.parse('STLA', _doc(), _edgar(STLA_Q3)), bd.STAMP_ONLY)

  def test_factsheet_without_table_is_empty_not_stamp(self):
    """팩트시트인데 출하 표가 없으면 0행(꼴이 바뀜 → 수집기가 경고·표식 안 찍음) — 조용히 처리됨이 되지 않게."""
    self.assertEqual(bd.parse('STLA', _doc(doc_type='fact_sheet'), _txt('Net revenues 1,000')), ([], []))


class PolarisTest(unittest.TestCase):
  def test_q3(self):
    rows, unknown = bd.parse('PII', _doc(form='8-K'), _edgar(PII_Q3))
    self.assertEqual(unknown, [])
    reg = {(r.label_raw, r.metric, r.period): r.value for r in _find(rows, kind='region')}
    self.assertEqual(reg, {
      ('North America', 'sales', '2026-Q3'): 1_815_000_000, ('North America', 'sales_mix', '2026-Q3'): 89,
      ('North America', 'sales', '2025-Q3'): 1_586_000_000,
      ('International', 'sales', '2026-Q3'): 228_000_000, ('International', 'sales_mix', '2026-Q3'): 11})
    seg = {(r.label_raw, r.period): r.value for r in _find(rows, kind='model')}
    self.assertEqual(seg[('Polaris Powersports', '2026-Q3')], 1_822_100_000)
    self.assertEqual(seg[('Aixam & Goupil', '2025-Q3')], 77_300_000)
    self.assertEqual(len(seg), 6)   # 매출총이익 표의 같은 이름 행은 안 잡는다
    _all_verified(self, rows, _edgar(PII_Q3))

  def test_q4_prior_ambiguous(self):
    rows, _ = bd.parse('PII', _doc(form='8-K'), _edgar(PII_Q4))
    self.assertFalse(_find(rows, label_raw='North America', period='2024-Q4'))
    self.assertEqual(_find(rows, label_raw='North America', metric='sales', period='2025-Q4')[0].value, 1_623_000_000)
    self.assertEqual(_find(rows, kind='model', label_raw='On Road', period='2024-Q4')[0].value, 180_800_000)
    _all_verified(self, rows, _edgar(PII_Q4))

  def test_not_applicable(self):
    self.assertIsNone(bd.parse('PII', _doc(form='8-K'), _txt('Polaris announces dividend')))


class PorscheTest(unittest.TestCase):
  def test_fact_sheet(self):
    content = fs_content(PORSCHE_SHEETS)
    rows, unknown = bd.parse('P911.DE', _doc(doc_type='fact_sheet', form='fact-sheet-xlsx'), content)
    self.assertEqual(unknown, ['Mystery Model'])
    reg = {(r.label_raw, r.period): r.value for r in _find(rows, kind='region')}
    self.assertEqual(reg[('Germany', '2026-Q1')], 7778)
    self.assertEqual(reg[('North America (excluding Mexico)', '2026-Q3')], 18376)
    self.assertEqual(len(reg), 9)   # 3지역 × 3분기 · 누계 블록·합계·판매 행은 안 담는다
    mod = {(r.label_raw, r.period): r.value for r in _find(rows, kind='model')}
    self.assertEqual(mod, {('911', '2026-Q3'): 11683, ('911', '2026-Q2'): 16645, ('911', '2026-Q1'): 13889,
                           ('Macan BEV', '2026-Q3'): 7409})
    _all_verified(self, rows, content)

  def test_press_release_not_applicable(self):
    self.assertIsNone(bd.parse('P911.DE', _doc(doc_type='earnings_release', form='eqs'), _txt('Porsche AG Group')))


_VW_HEAD = ['Jul. - Sep. 2026', 'Jul. - Sep. 2025', 'Delta (%)', 'Jan. - Sep. 2026', 'Jan. - Sep. 2025', 'Delta (%)']
# 폭스바겐 9M 2026 인도 보도자료(문서 1508)에서 자른 표 — 전 동력원 표 뒤에 같은 머리의 BEV 표가 한 벌 더 온다.
VW_TABLES = [
  [['Deliveries to customers by market', *_VW_HEAD],
   ['Western Europe', '780,000', '802,900', '-2.8', '2,528,400', '2,501,500', '+1.1'],
   ['China', '405,800', '660,300', '-38.5', '1,378,800', '1,974,000', '-30.2'],
   ['Atlantis', '1', '1', '0', '1', '1', '0'],   # 모르는 라벨 → unknown
   ['World', '1,885,300', '2,198,900', '-14.3', '6,011,000', '6,604,300', '-9.0']],
  [['Deliveries to customers by brand', *_VW_HEAD],
   ['Brand Group Progressive', '319,200', '397,100', '-19.6', '1,056,100', '1,191,100', '-11.3'],
   ['Audi', '314,900', '392,200', '-19.7', '1,042,200', '1,175,800', '-11.4'],
   ['Volkswagen Group (total)', '1,885,300', '2,198,900', '-14.3', '6,011,000', '6,604,300', '-9.0']],
  [['Deliveries to customers by market', *_VW_HEAD],
   ['China', '18,000', '25,800', '-30.1', '48,900', '85,100', '-42.5'],
   ['World', '240,200', '252,100', '-4.7', '678,700', '717,700', '-5.4']],
  [['Deliveries to customers by brand', *_VW_HEAD],
   ['Brand Group Progressive', '48,700', '62,000', '-21.5', '143,700', '163,400', '-12.0'],
   ['Bentley', '-', '-', '-', '-', '-', '-'],
   ['Volkswagen Group (total)', '240,200', '252,100', '-4.7', '678,700', '717,700', '-5.4']],
]
# 1분기판은 분기 칸 셋뿐(누계 칸 없음)
VW_Q1 = [[['Deliveries to customers by market', 'Jan. - Mar. 2026', 'Jan. - Mar. 2025', 'Delta (%)'],
          ['North America', '209,700', '226,900', '-7.6'],
          ['World', '2,045,200', '2,134,000', '-4.2']]]


def _vw(tables):
  text = '\n'.join(' | '.join(r) for t in tables for r in t)
  return Content(text=text, tables=tables, raw=b'')


class VolkswagenTest(unittest.TestCase):
  def test_deliveries_release(self):
    content = _vw(VW_TABLES)
    rows, unknown = bd.parse('VOW3.DE', _doc(doc_type='sales_release', form='html'), content)
    self.assertEqual(unknown, ['Atlantis'])
    reg = {(r.label_raw, r.period_grain, r.period): r.value for r in _find(rows, kind='region')}
    # 전 동력원 표만(BEV 표 China 18,000 이 아니다) · World 는 합계라 뺀다 · 이번·전년 분기와 누계
    self.assertEqual(reg[('China', 'quarter', '2026-Q3')], 405_800)
    self.assertEqual(reg[('China', 'quarter', '2025-Q3')], 660_300)
    self.assertEqual(reg[('Western Europe', 'ytd', '2026-9M')], 2_528_400)
    self.assertEqual(reg[('Western Europe', 'ytd', '2025-9M')], 2_501_500)
    self.assertNotIn('World', {k[0] for k in reg})
    self.assertEqual(len(reg), 8)
    mod = {(r.metric, r.label_raw, r.period): r.value for r in _find(rows, kind='model')}
    self.assertEqual(mod[('deliveries_by_brand', 'Brand Group Progressive', '2026-Q3')], 319_200)
    self.assertEqual(mod[('deliveries_by_brand_detail', 'Audi', '2026-9M')], 1_042_200)   # 그룹 산하 = 세분
    self.assertNotIn('Bentley', {k[1] for k in mod})   # BEV 표의 '-' 행은 읽지 않는다
    self.assertEqual(_find(rows, label_raw='China')[0].label_ko, '중국')
    _all_verified(self, rows, content)

  def test_q1_quarter_only(self):
    content = _vw(VW_Q1)
    rows, _ = bd.parse('VOW3.DE', _doc(doc_type='sales_release'), content)
    self.assertEqual({(r.period_grain, r.period, r.value) for r in rows},
                     {('quarter', '2026-Q1', 209_700), ('quarter', '2025-Q1', 226_900)})
    _all_verified(self, rows, content)

  def test_no_table_not_applicable(self):
    self.assertIsNone(bd.parse('VOW3.DE', _doc(doc_type='sales_release'), _txt('Volkswagen delivers 4 million BEVs')))

  def test_short_row_not_shifted(self):
    # 빈 칸이 빠진 행 — 전년 분기 값이 누계 칸으로 밀려 실리면 안 된다
    t = [[VW_Q1[0][0] + ['Jan. - Mar. 2026'], ['North America', '209,700', '226,900', '-7.6'],
          ['China', '400,000', '410,000', '-2.4', '400,000'], ['World', '2,045,200', '2,134,000', '-4.2', '2,045,200']]]
    rows, unknown = bd.parse('VOW3.DE', _doc(doc_type='sales_release'), _vw(t))
    self.assertEqual({r.label_raw for r in rows}, {'China'})
    self.assertEqual(unknown, ['North America(칸 4/5)'])

  def test_title_without_table_warns(self):
    # 표 제목은 글에 있는데 표를 못 알아봄 → None(조용한 건너뜀)이 아니라 빈 결과(수집기가 경고)
    content = Content(text='Deliveries to customers by market\nWestern Europe 780,000', tables=[], raw=b'')
    self.assertEqual(bd.parse('VOW3.DE', _doc(doc_type='sales_release'), content), ([], []))

  def test_dash_cells_not_shifted(self):
    # 전 동력원 표 안의 '-' 칸은 건너뛰고 옆 칸을 당겨 쓰지 않는다
    # (값 옆 '-' 는 검증기가 증감률로 보고 떨어뜨리므로 — 보수적 — 여기선 파서가 만든 행만 본다)
    t = [[VW_TABLES[1][0], ['Lamborghini', '-', '2,000', '-', '-', '5,000', '-'], VW_TABLES[1][-1]]]
    rows, _ = bd.parse('VOW3.DE', _doc(doc_type='sales_release'), _vw(t))
    self.assertEqual({r.period: r.value for r in rows}, {'2025-Q3': 2_000, '2025-9M': 5_000})

  def test_unreadable_total_skips_table(self):
    # 전 동력원 표의 합계 칸이 '-' 면 BEV 표(합계 양수)가 골라져 중국 405,800 이 18,000 으로 바뀐다 → 싣지 않고 보고
    t = [[r if r[0] != 'World' else ['World', '-', *r[2:]] for r in VW_TABLES[0]], VW_TABLES[2]]
    rows, unknown = bd.parse('VOW3.DE', _doc(doc_type='sales_release'), _vw(t))
    self.assertEqual(rows, [])
    self.assertEqual(unknown, ['by market 합계(World) 칸 못 읽음'])

  def test_unknown_period_head_reported(self):
    t = [[['Deliveries to customers by market', 'Jan. - Mar. 2026', 'Previous year', 'Delta (%)'],
          *VW_Q1[0][1:]]]
    rows, unknown = bd.parse('VOW3.DE', _doc(doc_type='sales_release'), _vw(t))
    self.assertEqual({r.period for r in rows}, {'2026-Q1'})
    self.assertEqual(unknown, ['기간 머리 「Previous year」'])

  def test_head_case_insensitive(self):
    t = [[['Deliveries To Customers By Market', *VW_Q1[0][0][1:]], *VW_Q1[0][1:]]]
    rows, _ = bd.parse('VOW3.DE', _doc(doc_type='sales_release'), _vw(t))
    self.assertEqual(len(rows), 2)

  def test_other_doc_type_left_to_api(self):
    # 실적 발표 속 같은 표는 코드가 가로채지 않는다(API 가 점유율 등 다른 재료까지 함께 읽는다)
    self.assertIsNone(bd.parse('VOW3.DE', _doc(doc_type='earnings_release'), _vw(VW_TABLES)))


class DispatchTest(unittest.TestCase):
  def test_unknown_ticker(self):
    self.assertIsNone(bd.parse('GM', _doc(), _edgar(STLA_Q3)))


if __name__ == '__main__':
  unittest.main()
