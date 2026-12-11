"""C1 세부 규칙표: 평수·모양 판정 (12.10 혁준, plans/20261210_C1_세부규칙표_초안.md).

세부표는 배치 후보를 제안한다. 모든 후보는 공통 규칙(rules.py)을 통과해야 하며, 충돌하면 좌석 수나 가구 구성을 조정한다.

판정
- 평수: S ≤ 10평, M > 10–20평, L > 20–35평, 35평 넘음 = XL(따로 설정, 지금은 L 값 + 알림). 반올림 전 값
- 모양(하나): 꺾인 → 좁고 긴 → 사각 → 기타. 둘러싼 사각형은 공간 JSON 좌표(입구 벽 = x축) 기준이라 도면을 돌려도 같음
- 기둥 많음: 벽에서 떨어진 기둥 2개 이상 (모양과 별도 표시)
숫자(5 m, 2.5배, 0.85)는 임시값 — 경계 시험: python test_strategy.py
"""
from shapely.geometry import Point, Polygon

PYEONG = 3.3058
SIZE_BANDS = ((10, "S"), (20, "M"), (35, "L"))   # 이하·초과 경계 (평)
BENT_FILL = 0.85     # 바닥 ÷ 둘러싼 사각형 이 아래면 꺾인 매장
NARROW_SHORT = 5.0   # 짧은 변 이 아래면 좁고 긴
NARROW_RATIO = 2.5   # 긴 변 ÷ 짧은 변 이 넘으면 좁고 긴
SLANT_MAX = 0.25     # 사선 벽 길이 비율이 이 넘으면 '기타' (사각이 아님)
COLUMN_FREE = 0.5    # 벽에서 이만큼 넘게 떨어진 기둥만 셈
COLUMN_MANY = 2


def size_band(space):
    """→ ("S"|"M"|"L"|"XL", 평). 전용면적(건축물대장) 먼저, 없으면 바닥 넓이."""
    area = (space.get("building") or {}).get("area_registered_m2") or space["room"]["area_m2"]
    py = area / PYEONG
    for hi, name in SIZE_BANDS:
        if py <= hi:
            return name, py
    return "XL", py


def _slant_share(poly):
    xs = list(poly.exterior.coords)
    tot = sl = 0.0
    for (x0, y0), (x1, y1) in zip(xs, xs[1:]):
        L = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        tot += L
        if abs(x1 - x0) > 0.05 and abs(y1 - y0) > 0.05:
            sl += L
    return sl / tot if tot else 0.0


def shape_of(space):
    """→ (모양, 값들). 모양 = "bent"(꺾인) | "narrow"(좁고 긴) | "rect"(사각) | "other"(기타)."""
    poly = Polygon(space["room"]["polygon"])
    x0, y0, x1, y1 = poly.bounds
    w, d = x1 - x0, y1 - y0
    short, long_ = min(w, d), max(w, d)
    fill = poly.area / (w * d)
    ratio = long_ / short
    slant = _slant_share(poly)
    info = {"fill": round(fill, 3), "short_m": round(short, 2), "ratio": round(ratio, 2), "slant": round(slant, 2)}
    if fill < BENT_FILL and slant <= SLANT_MAX:
        return "bent", info
    if short < NARROW_SHORT or ratio > NARROW_RATIO:
        return "narrow", info
    if slant <= SLANT_MAX:
        return "rect", info
    return "other", info


def many_columns(space):
    poly = Polygon(space["room"]["polygon"])
    free = [c for c in space.get("columns", []) if poly.exterior.distance(Point(c["center"][:2])) > COLUMN_FREE]
    return len(free) >= COLUMN_MANY, len(free)


NAME = {"S": "10평 이하", "M": "10–20평", "L": "20–35평", "XL": "35평 넘음", "bent": "꺾인", "narrow": "좁고 긴",
        "rect": "사각", "other": "기타"}


def classify(space):
    """→ {"size", "pyeong", "shape", "columns_many", ...값들, "note"}."""
    sz, py = size_band(space)
    sh, info = shape_of(space)
    cm, nc = many_columns(space)
    note = f"{NAME[sz]}({py:.1f}평)·{NAME[sh]}" + (f"·기둥 {nc}개" if cm else "")
    if sz == "XL":
        note += " — 35평 넘는 매장은 따로 설정 전이라 20–35평 값으로 배치"
    return {"size": sz, "pyeong": round(py, 2), "shape": sh, "columns_many": cm, "columns_free": nc, **info, "note": note}


def policy(space):
    """합의한 평수·모양 규칙을 배치기가 읽는 값으로 바꿈."""
    c = classify(space)
    size = 'L' if c['size'] == 'XL' else c['size']
    return {**c, 'counter_m': {'S': 1.8, 'M': 2.4, 'L': 3.0}[size],
            'table4_cap': {'S': 0, 'M': 2, 'L': None}[size],
            'table4_share': 0.30 if size == 'L' else 0.0,
            'wall_only': c['shape'] == 'narrow',
            'lead': ['bar', 'bench'] if size == 'S' or c['shape'] == 'narrow' else
                    ['sofa_set'] if c['shape'] == 'bent' else []}


def pattern_for(pattern, space, style=None):
    p = policy(space)
    # 평수·모양은 배치 전략이며, 모든 스타일에 같은 바·벤치를 강제로 넣는 명령이 아님.
    lead = [k for k in p['lead'] if style is None or k in pattern]
    order = list(dict.fromkeys(lead + list(pattern)))
    if p['wall_only']:
        order = [k for k in order if k not in ('communal', 'table_2', 'table_4', 'lounge')]
        if style == 'modern':
            order = ['sofa_set'] + [k for k in order if k != 'sofa_set']
        order.append('table_2w')
    elif p['table4_cap'] == 0:
        order = [k for k in order if k not in ('communal', 'table_4')]
    return list(dict.fromkeys(order))
