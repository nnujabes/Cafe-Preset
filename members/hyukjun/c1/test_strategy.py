"""strategy.classify 경계 시험 (12.10). python test_strategy.py → 모두 통과면 종료 코드 0."""
import sys

import strategy as S

P = S.PYEONG


def sp(poly, area=None, cols=()):
    from shapely.geometry import Polygon
    a = Polygon(poly).area
    return {"room": {"polygon": poly, "area_m2": a}, "building": {"area_registered_m2": area} if area else {},
            "columns": [{"center": [x, y, 0]} for x, y in cols]}


def rect(w, d):
    return [[0, 0], [w, 0], [w, d], [0, d]]


def ell(W, D, cw, cd):  # ㄱ자: 오른쪽 위 cw×cd 잘림
    return [[0, 0], [W, 0], [W, D - cd], [W - cw, D - cd], [W - cw, D], [0, D]]


CASES = [
    # (이름, 공간, 기대 size, 기대 shape)
    ("10.0평 딱", sp(rect(6, 6), area=10 * P), "S", None),
    ("10.01평", sp(rect(6, 6), area=10.01 * P), "M", None),
    ("20.0평 딱", sp(rect(8, 8), area=20 * P), "M", None),
    ("20.01평", sp(rect(8, 8), area=20.01 * P), "L", None),
    ("35.0평 딱", sp(rect(10, 12), area=35 * P), "L", None),
    ("35.01평", sp(rect(10, 12), area=35.01 * P), "XL", None),
    ("대장 없으면 바닥 넓이", sp(rect(6, 5.5)), "S", None),
    ("2.2배 직사각형 6×13.2", sp(rect(6, 13.2)), None, "rect"),
    ("2.6배 6×15.6", sp(rect(6, 15.6)), None, "narrow"),
    ("폭 4.9 m", sp(rect(4.9, 8)), None, "narrow"),
    ("폭 5.1 m", sp(rect(5.1, 8)), None, "rect"),
    ("꺾임 0.84", sp(ell(10, 10, 4, 4)), None, "bent"),       # 1 − 16/100 = 0.84
    ("꺾임 0.86", sp(ell(10, 10, 2, 7)), None, "rect"),       # 1 − 14/100 = 0.86
    ("좁고 긴 ㄱ자는 꺾인 먼저", sp(ell(4, 14, 2, 6)), None, "bent"),
    ("돌린 도면도 같음 (13.2×6)", sp(rect(13.2, 6)), None, "rect"),
    ("사선 벽 많음 = 기타", sp([[0, 0], [8, 0], [10, 4], [8, 8], [0, 8], [-2, 4]]), None, "other"),
]


def main():
    bad = 0
    for name, s, want_sz, want_sh in CASES:
        c = S.classify(s)
        ok = (want_sz is None or c["size"] == want_sz) and (want_sh is None or c["shape"] == want_sh)
        bad += not ok
        print(("통과" if ok else "실패"), name, "→", c["size"], c["shape"], c["fill"], c["ratio"], c["note"])
    s = sp(rect(8, 10), cols=[(4, 3), (4, 7), (0.2, 5)])
    c = S.classify(s)
    ok = c["columns_many"] and c["columns_free"] == 2
    bad += not ok
    print(("통과" if ok else "실패"), "기둥 2개(벽 붙은 1개 뺌) →", c["columns_free"])
    policies = [
        ('S 4인 없음', sp(rect(5, 6)), lambda p: p['table4_cap'] == 0 and p['counter_m'] == 1.8),
        ('M 4인 2개까지', sp(rect(7, 8)), lambda p: p['table4_cap'] == 2 and p['counter_m'] == 2.4),
        ('L 30%는 목표, 상한 아님', sp(rect(10, 10)), lambda p: p['table4_cap'] is None and p['table4_share'] == .3),
        ('좁은 매장 벽 배치', sp(rect(4, 15)), lambda p: p['wall_only']),
    ]
    for name, s, expect in policies:
        ok = expect(S.policy(s))
        bad += not ok
        print(('통과' if ok else '실패'), name)
    narrow = S.pattern_for(['communal', 'table_4', 'table_2', 'sofa_set'], sp(rect(4, 15)))
    ok = not any(k in narrow for k in ('communal', 'table_4', 'table_2')) and 'table_2w' in narrow
    bad += not ok
    print(('통과' if ok else '실패'), '좁은 매장 가운데 섬 대신 벽 2인')
    print("실패", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
