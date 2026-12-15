"""스타일 정의표 4장 (배치, C1) 표를 spec.py 값에서 만듦 (12.09 혁준: 정의표와 C1이 어긋나지 않게).

쓰기:
  python style_table_c1.py            → 4장 표 markdown 출력
  python style_table_c1.py --check F  → 정의표 파일 F 의 4장 표가 지금 코드와 같은지 (다르면 종료 코드 1)
정의표 4장은 이 출력을 그대로 붙임. 값을 바꿀 때는 spec.py 를 고치고 다시 만듦 (문서 직접 수정 금지).
"""
import sys

import optimize as OPT
import rules as R
from layout import BENCH_SHARE as BENCH_SHARE_DEFAULT
from spec import (SHAPE, SMALL_AREA, SMALL_PATTERN, STYLE_LAYOUT, TINY_AREA, TINY_PATTERN,
                  seat_target)

STYLES = ["white_minimal", "vintage_industrial", "modern"]
NAME = {"white_minimal": "화이트 미니멀", "vintage_industrial": "빈티지 인더스트리얼", "modern": "모던"}
KIND = {"bench": "벽 벤치", "table_2": "2인", "table_2w": "벽 2인", "table_4": "4인", "bar": "창가 바",
        "communal": "긴 공용 테이블", "lounge": "라운지(암체어 2 + 낮은 탁자)", "sofa_set": "벽 소파 세트",
        "sofa": "소파", "armchair": "암체어"}
ROLE = {"bench_top": "벤치 앞 상판", "center": "가운데 2인", "group": "4인·공용", "low": "낮은 탁자"}
SH = {"round": "둥근", "square": "각진"}
BEGIN, END = "<!-- c1-table:begin -->", "<!-- c1-table:end -->"
COMMON_BEGIN, COMMON_END = '<!-- c1-common:begin -->', '<!-- c1-common:end -->'


def common_table():
    rows = list(R.TABLE)
    rows += [('객석 칸막이', 'MUST', f'{R.PARTITION_MAX_H} m 미만, 한 자리를 칸막이로 두 면 이상 막지 않음 (식품위생법 시행규칙 별표14 8.나.1)나))'),
             ('손 씻는 시설', 'MUST', '바 싱크와 따로 손 씻는 개수대, 뚜껑 있는 쓰레기통 (별표14 8.가.2)다))')]
    labels = {'MUST': '필수', 'GOAL': '목표', '-': '-'}
    return '\n'.join([COMMON_BEGIN, '| 규칙 | 종류 | 내용 |', '|---|---|---|'] +
                     [f'| {name} | {labels[kind]} | {text} |' for name, kind, text in rows] + [COMMON_END])


def order(p, cap=None):
    out = []
    for k in p:
        c = (cap or {}).get(k)
        out.append(KIND.get(k, k) + (f"({c}개까지)" if c else ""))
    return " → ".join(out)


def table():
    L = {s: STYLE_LAYOUT[s] for s in STYLES}
    rows = [
        ("가구 사이 기본 간격", [f"{L[s]['gap']} m" for s in STYLES]),
        ("좌석 배율", [f"{L[s]['density']}" for s in STYLES]),
        (f"놓는 순서 ({SMALL_AREA}㎡ 이상)", [order(L[s]["pattern"], L[s].get("cap")) for s in STYLES]),
        (f"소형 ({TINY_AREA}–{SMALL_AREA}㎡)", [order(SMALL_PATTERN[s]) for s in STYLES]),
        (f"아주 작은 ({TINY_AREA}㎡ 미만)", [order(TINY_PATTERN[s]) for s in STYLES]),
        ("벽 벤치 좌석 몫 (최대)", [f"{L[s].get('bench_share', BENCH_SHARE_DEFAULT):.0%}" for s in STYLES]),
        ("가운데 줄", ["반 칸 엇갈림 (곡선 느낌)" if L[s].get("stagger") else "격자 (직선 느낌)" for s in STYLES]),
    ]
    for r, nm in ROLE.items():
        rows.append((f"상판 모양: {nm}", [SH[SHAPE[s][r]] for s in STYLES]))
    out = ["| 항목 | " + " | ".join(NAME[s] for s in STYLES) + " |", "|---|---|---|---|"]
    out += [f"| {k} | " + " | ".join(v) + " |" for k, v in rows]
    # 평당 좌석 식 (해찬 #82 리뷰 2번)
    pts = [(p, seat_target(p * 3.3058)) for p in (5, 10, 15, 20, 30, 35, 50, 70)]
    out += ["", "입력 없을 때 목표 좌석 (스타일 배율 곱하기 전, 평 = ㎡ ÷ 3.3058). 사장님이 좌석 수를 정하면 그 수를 목표로 쓰고 스타일·테이크아웃 배율로 줄이지 않음:", "",
            "| 평 | 10 이하 | 10–20 | 20–35 | 35 넘음 |", "|---|---|---|---|---|",
            "| 좌석 | 평 × 0.6 | 평 × (0.6 + 0.04 × (평 − 10)) (0.6 → 1.0 으로 늘어남) | 평 × 1.0 | 35 + 0.7 × (평 − 35) (넘는 평마다 0.7석 더함) |",
            "", "예: " + ", ".join(f"{p}평 {n}석" for p, n in pts),
            "", "점수 가중치 (optimize.py `W`): " + ", ".join(f"{k} {v}" for k, v in sorted(OPT.W.items(), key=lambda x: -x[1]))]
    return "\n".join([BEGIN] + out + [END])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    common = '--common' in sys.argv or '--check-common' in sys.argv
    t = common_table() if common else table()
    begin, end = (COMMON_BEGIN, COMMON_END) if common else (BEGIN, END)
    if len(sys.argv) > 2 and sys.argv[1] in ("--check", '--check-common'):
        doc = open(sys.argv[2], encoding="utf-8").read()
        cur = doc[doc.index(begin):doc.index(end) + len(end)] if begin in doc else ""
        if cur.strip() != t.strip():
            print("정의표 4장 표가 코드와 다름 → python style_table_c1.py 출력으로 바꾸세요")
            sys.exit(1)
        print("정의표 4장 = 코드 같음")
    else:
        print(t)
