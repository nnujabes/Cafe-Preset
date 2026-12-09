"""GPT 이미지(D:/cafe-preset/gen/img65) 65개를 보고 짠 가구 (12.09). 모델 ID → 만드는 함수.
크기는 가구 사양표 v1.2: 1인 의자 0.45×0.50×0.80, 암체어 0.75×0.75×0.80, 소파 1.50×0.80×0.80, 바 스툴 좌판 0.75,
2인 상판 0.70, 4인 상판 1.20×0.80, 상판 높이 0.72, 바 테이블 1.20×0.50×1.05, 선반 1.00×0.35×1.80, 펜던트 0.35×0.40,
벤치 한 칸 1.20×0.55×0.85, 공용 테이블 2.40×0.80. 앞 = -y."""
import math

from parts import arc, box, cushion, cyl, lathe, ring, rod, sphere, tube

M = {}


def reg(*names):
    def d(f):
        for n in names:
            M[n] = f
        return f
    return d


def mirror_x(f):
    for s in (-1, 1):
        f(s)


# ================= 1인 의자 =================
@reg("seat_single_wood_w")
def wishbone():
    W, SH = "oak", 0.44
    for s in (-1, 1):
        rod((s * 0.2, -0.2, 0), (s * 0.19, -0.18, SH), 0.017, W, 0.015)          # 앞다리
        tube([(s * 0.19, 0.2, 0), (s * 0.19, 0.19, SH), (s * 0.21, 0.2, 0.62), (s * 0.23, 0.17, 0.70)], 0.015, W)  # 뒷다리
        rod((s * 0.2, -0.19, 0.16), (s * 0.19, 0.2, 0.16), 0.009, W)              # 옆 가로대
    rod((-0.2, -0.2, 0.2), (0.2, -0.2, 0.2), 0.009, W)
    tube([(-0.25, 0.10, 0.70), (-0.17, 0.22, 0.72), (0, 0.26, 0.73), (0.17, 0.22, 0.72), (0.25, 0.10, 0.70)], 0.016, W)  # 위 곡선 팔
    tube([(0, 0.2, SH), (0, 0.215, 0.55), (0.06, 0.235, 0.66), (0.1, 0.24, 0.72)], 0.012, W)  # Y 등판
    tube([(0, 0.215, 0.55), (-0.06, 0.235, 0.66), (-0.1, 0.24, 0.72)], 0.012, W)
    box((0, 0, SH), (0.42, 0.40, 0.035), "paper_cord", 0.01)                          # 페이퍼 코드 좌판
    for y in (-0.2, 0.2):
        box((0, y, SH - 0.005), (0.42, 0.025, 0.03), W, 0.006)


@reg("seat_single_fabric_w")
def chair_boucle_w():
    W, F, SH = "oak", "boucle", 0.46
    for s in (-1, 1):
        rod((s * 0.21, -0.21, 0), (s * 0.19, -0.18, SH - 0.04), 0.016, W, 0.014)
        rod((s * 0.21, 0.21, 0), (s * 0.18, 0.18, SH - 0.04), 0.016, W, 0.014)
        rod((s * 0.17, 0.17, SH), (s * 0.18, 0.21, 0.66), 0.012, W)
    box((0, 0, SH - 0.05), (0.40, 0.38, 0.04), W, 0.005)
    cushion((0, -0.01, SH), (0.46, 0.43, 0.08), F, 0.035)
    arc((0, -0.12, 0), 0.34, 0.07, 0.55, 0.22, F, 50, 130, bev=0.03)


@reg("seat_single_bentwood_i")
def thonet():
    W, SH = "espresso", 0.45
    for s in (-1, 1):
        rod((s * 0.21, -0.2, 0), (s * 0.17, -0.14, SH - 0.02), 0.014, W, 0.017)
        tube([(s * 0.21, 0.22, 0), (s * 0.18, 0.17, SH - 0.02), (s * 0.18, 0.2, 0.6), (s * 0.15, 0.25, 0.8)], 0.016, W)
    tube([(-0.15, 0.25, 0.8), (-0.07, 0.27, 0.86), (0, 0.275, 0.87), (0.07, 0.27, 0.86), (0.15, 0.25, 0.8)], 0.016, W)
    tube([(-0.12, 0.2, SH + 0.03), (-0.13, 0.23, 0.66), (0, 0.255, 0.75), (0.13, 0.23, 0.66), (0.12, 0.2, SH + 0.03)], 0.01, W)
    ring((0, 0, SH), 0.2, 0.016, W)
    cyl((0, 0, SH - 0.006), 0.195, 0.012, "cane", seg=40)
    ring((0, 0.0, 0.2), 0.17, 0.01, W)


@reg("seat_single_metal_i")
def tolix():
    G, SH = "galvanized", 0.45
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod((sx * 0.22, sy * 0.21, 0), (sx * 0.18, sy * 0.17, SH), 0.016, G, 0.018)
    box((0, 0, SH), (0.40, 0.40, 0.035), G, 0.012)
    arc((0, -0.10, 0), 0.30, 0.02, SH, 0.38, G, 55, 125, bev=0.006)
    for s in (-1, 1):
        rod((s * 0.17, 0.18, SH), (s * 0.17, 0.2, SH + 0.36), 0.012, G)
    rod((-0.21, -0.2, 0.17), (0.21, -0.2, 0.17), 0.006, G)


@reg("seat_single_leather_m")
def chair_leather_m():
    B, L, SH = "black_steel", "cognac", 0.46
    for s in (-1, 1):
        rod((s * 0.2, -0.2, 0), (s * 0.19, -0.18, SH - 0.04), 0.011, B)
        rod((s * 0.2, 0.2, 0), (s * 0.19, 0.17, SH - 0.04), 0.011, B)
        rod((s * 0.18, 0.18, SH), (s * 0.19, 0.22, 0.62), 0.009, B)
    box((0, 0, SH - 0.05), (0.40, 0.38, 0.03), B, 0.003)
    cushion((0, -0.01, SH), (0.47, 0.45, 0.08), L, 0.03)
    arc((0, -0.10, 0), 0.33, 0.06, 0.58, 0.25, L, 52, 128, bev=0.025)


@reg("seat_single_walnut_m")
def chair_walnut_m():
    W, SH = "walnut", 0.45
    for s in (-1, 1):
        rod((s * 0.2, -0.2, 0), (s * 0.19, -0.18, SH - 0.02), 0.017, W, 0.015)
        tube([(s * 0.2, 0.21, 0), (s * 0.19, 0.18, SH), (s * 0.19, 0.21, 0.66), (s * 0.18, 0.23, 0.78)], 0.016, W)
        rod((s * 0.19, -0.18, 0.16), (s * 0.19, 0.18, 0.16), 0.007, "black_steel")
    box((0, 0, SH - 0.03), (0.42, 0.40, 0.04), W, 0.006)
    cushion((0, -0.01, SH + 0.02), (0.44, 0.42, 0.06), "leather_black", 0.025)
    arc((0, -0.12, 0), 0.355, 0.025, 0.62, 0.17, W, 55, 125, bev=0.008)


# ================= 바 스툴 (좌판 0.75) =================
@reg("bar_stool_wood_w")
def stool_wood_w():
    W, SH = "oak", 0.75
    for a in (45, 135, 225, 315):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        rod((0.21 * ca, 0.21 * sa, 0), (0.13 * ca, 0.13 * sa, SH - 0.03), 0.017, W, 0.015)
    cyl((0, 0, SH - 0.035), 0.18, 0.035, W, bev=0.008)
    ring((0, 0, 0.27), 0.19, 0.009, "white_steel")


@reg("bar_stool_fabric_w")
def stool_fabric_w():
    W, SH = "oak", 0.75
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod((sx * 0.18, sy * 0.18, 0), (sx * 0.15, sy * 0.15, SH - 0.05), 0.016, W, 0.014)
    for y in (-0.17, 0.17):
        rod((-0.17, y, 0.26), (0.17, y, 0.26), 0.008, "white_steel")
    box((0, 0, SH - 0.05), (0.33, 0.33, 0.03), W, 0.004)
    cushion((0, -0.01, SH), (0.40, 0.38, 0.08), "boucle", 0.035)
    arc((0, -0.08, 0), 0.25, 0.06, SH + 0.05, 0.22, "boucle", 40, 140, bev=0.025)
    for s in (-1, 1):
        rod((s * 0.15, 0.15, SH - 0.02), (s * 0.15, 0.16, SH + 0.1), 0.012, W)


@reg("bar_stool_metal_i")
def stool_metal_i():
    I, SH = "iron", 0.75
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod((sx * 0.19, sy * 0.19, 0), (sx * 0.14, sy * 0.14, SH - 0.03), 0.014, I, sq=True)
    for k in range(4):
        a = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        p, q = a[k], a[(k + 1) % 4]
        rod((p[0] * 0.175, p[1] * 0.175, 0.25), (q[0] * 0.175, q[1] * 0.175, 0.25), 0.01, I, sq=True)
    cyl((0, 0, SH - 0.04), 0.17, 0.04, I, bev=0.006)


@reg("bar_stool_wood_i")
def stool_bentwood_i():
    W, SH = "espresso", 0.75
    for a in (45, 135, 225, 315):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        tube([(0.22 * ca, 0.22 * sa, 0), (0.17 * ca, 0.17 * sa, 0.35), (0.13 * ca, 0.13 * sa, SH - 0.03)], 0.014, W)
    ring((0, 0, 0.27), 0.19, 0.01, W)
    ring((0, 0, SH - 0.06), 0.13, 0.012, W)
    cyl((0, 0, SH - 0.035), 0.18, 0.035, W, bev=0.01)
    tube([(-0.12, 0.13, SH), (-0.14, 0.16, 0.9), (-0.1, 0.18, 1.0), (0, 0.19, 1.03), (0.1, 0.18, 1.0), (0.14, 0.16, 0.9), (0.12, 0.13, SH)], 0.013, W)
    tube([(-0.07, 0.15, SH + 0.02), (-0.08, 0.17, 0.9), (0, 0.18, 0.95), (0.08, 0.17, 0.9), (0.07, 0.15, SH + 0.02)], 0.008, W)


@reg("bar_stool_leather_m")
def stool_leather_m():
    B, SH = "black_steel", 0.75
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod((sx * 0.18, sy * 0.18, 0), (sx * 0.15, sy * 0.15, SH - 0.06), 0.013, B)
    for k, (p, q) in enumerate((((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1)))):
        rod((p[0] * 0.17, p[1] * 0.17, 0.26), (q[0] * 0.17, q[1] * 0.17, 0.26), 0.009, B)
    cyl((0, 0, SH - 0.08), 0.19, 0.08, "cognac", bev=0.03)
    arc((0, -0.05, 0), 0.22, 0.05, SH + 0.04, 0.17, "cognac", 45, 135, bev=0.02)
    for s in (-1, 1):
        rod((s * 0.13, 0.15, SH - 0.06), (s * 0.13, 0.16, SH + 0.06), 0.01, B)


@reg("bar_stool_metal_m")
def stool_metal_m():
    B, SH = "black_steel", 0.75
    for a in (45, 135, 225, 315):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        rod((0.2 * ca, 0.2 * sa, 0), (0.14 * ca, 0.14 * sa, SH - 0.04), 0.012, B)
    ring((0, 0, 0.27), 0.18, 0.009, B)
    cyl((0, 0, SH - 0.04), 0.175, 0.04, B, bev=0.01)


# ================= 암체어 0.75 =================
def lounge(F, frame, wood, cush, w=0.75, seats=1, d=0.75, h=0.8):
    """프레임 소파·암체어 공통. frame: wood_slat / metal_tube / iron_rod."""
    hw, hd = w / 2, d / 2
    ax = hw - 0.05
    if frame == "wood_slat":     # 화이트: 오크 다리 + 넓은 팔걸이
        for sx in (-1, 1):
            for sy in (-1, 1):
                box((sx * ax, sy * (hd - 0.05), 0.29), (0.05, 0.05, 0.58), wood, 0.008)
            box((sx * ax, 0, 0.6), (0.10, d - 0.02, 0.03), wood, 0.01)
            box((sx * ax, 0, 0.22), (0.04, d - 0.1, 0.06), wood, 0.006)
        box((0, -hd + 0.05, 0.22), (w - 0.1, 0.04, 0.07), wood, 0.006)
        box((0, hd - 0.05, 0.4), (w - 0.1, 0.04, 0.5), wood, 0.006)
        box((0, 0, 0.24), (w - 0.14, d - 0.12, 0.03), wood, 0.004)
    elif frame == "metal_tube":  # 모던: 검정 각관 + 월넛 팔걸이
        B = "black_steel"
        for sx in (-1, 1):
            for sy in (-1, 1):
                rod((sx * ax, sy * (hd - 0.04), 0), (sx * ax, sy * (hd - 0.04), 0.58), 0.012, B, sq=True)
            rod((sx * ax, -hd + 0.04, 0.2), (sx * ax, hd - 0.04, 0.2), 0.012, B, sq=True)
            box((sx * ax, 0, 0.6), (0.06, d - 0.04, 0.03), wood, 0.008)
        rod((-ax, -hd + 0.04, 0.2), (ax, -hd + 0.04, 0.2), 0.012, B, sq=True)
        rod((-ax, hd - 0.04, 0.2), (ax, hd - 0.04, 0.2), 0.012, B, sq=True)
        box((0, 0.01, 0.22), (w - 0.1, d - 0.1, 0.04), wood, 0.006)
        box((0, hd - 0.04, 0.42), (w - 0.1, 0.03, 0.42), B, 0.004)
    else:                        # 빈티지: 짙은 나무 + 철 가로대
        for sx in (-1, 1):
            for sy in (-1, 1):
                box((sx * ax, sy * (hd - 0.05), 0.29), (0.06, 0.06, 0.58), wood, 0.012)
            box((sx * ax, 0, 0.6), (0.09, d, 0.04), wood, 0.018)
            rod((sx * ax, -hd + 0.05, 0.12), (sx * ax, hd - 0.05, 0.12), 0.01, "iron")
        rod((-ax, 0, 0.12), (ax, 0, 0.12), 0.01, "iron")
        box((0, -hd + 0.05, 0.26), (w - 0.1, 0.05, 0.08), wood, 0.008)
        box((0, hd - 0.05, 0.42), (w - 0.1, 0.04, 0.5), wood, 0.008)
        box((0, 0, 0.27), (w - 0.14, d - 0.12, 0.03), wood, 0.004)
    iw = (w - 0.2) / seats
    for k in range(seats):
        x = -hw + 0.1 + iw * (k + 0.5)
        cushion((x, -0.03, 0.36), (iw - 0.01, d - 0.16, 0.14), cush, 0.05)
        cushion((x, hd - 0.13, 0.6), (iw - 0.02, 0.14, 0.36), cush, 0.05)


@reg("armchair_fabric_w")
def armchair_fabric_w():
    lounge("w", "wood_slat", "oak", "boucle")


@reg("armchair_fabric_i")
def armchair_fabric_i():
    lounge("i", "iron_rod", "reclaimed", "olive_wool")


@reg("armchair_leather_m")
def armchair_leather_m():
    lounge("m", "metal_tube", "walnut", "cognac")


@reg("sofa_linen_w")
def sofa_linen_w():
    lounge("w", "wood_slat", "oak", "linen", w=1.5, seats=2, d=0.8)


@reg("sofa_fabric_i")
def sofa_fabric_i():
    lounge("i", "iron_rod", "espresso", "green_cord", w=1.5, seats=2, d=0.8)


@reg("sofa_leather_i")
def sofa_leather_i():
    lounge("i", "iron_rod", "espresso", "leather_old", w=1.5, seats=2, d=0.8)


def tub(F, legs, c0=0.75, h=0.8):
    """둥근 통 의자 (화이트 린넨, 모던 벨벳)."""
    R = 0.33
    arc((0, 0.02, 0.24), R, 0.1, 0.24, 0.5, F, -25, 205, hfun=lambda a: 0.30 + 0.26 * max(0, math.sin(math.radians(a))) ** 0.7, bev=0.045)
    cyl((0, 0.0, 0.22), R - 0.02, 0.1, F, bev=0.04)
    cyl((0, -0.03, 0.31), R - 0.06, 0.12, F, bev=0.05)
    legs()


@reg("armchair_linen_w")
def armchair_linen_w():
    def legs():
        for a in (45, 135, 225, 315):
            ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
            rod((0.32 * ca, 0.32 * sa, 0), (0.22 * ca, 0.22 * sa, 0.23), 0.019, "oak", 0.015)
    tub("linen", legs)


@reg("armchair_velvet_m")
def armchair_velvet_m():
    def legs():
        cyl((0, 0, 0.05), 0.035, 0.18, "black_steel")
        for a in (45, 135, 225, 315):
            ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
            rod((0, 0, 0.06), (0.33 * ca, 0.33 * sa, 0.015), 0.016, "black_steel", sq=True)
    tub("olive_velvet", legs)
    arc((0, 0.02, 0.24), 0.385, 0.012, 0.24, 0.3, "walnut", 0, 180, hfun=lambda a: 0.06 + 0.4 * max(0, math.sin(math.radians(a))) ** 0.7, bev=0.004)


@reg("armchair_leather_i")
def club_chair():
    L, W = "leather_old", "espresso"
    for sx in (-1, 1):
        for sy in (-1, 1):
            box((sx * 0.32, sy * 0.32, 0.04), (0.06, 0.06, 0.08), W, 0.01)
        cushion((sx * 0.30, 0.0, 0.36), (0.16, 0.74, 0.46), L, 0.05)
        rod((sx * 0.30, -0.36, 0.6), (sx * 0.30, 0.36, 0.6), 0.085, L)
        box((sx * 0.30, -0.375, 0.35), (0.12, 0.012, 0.4), "iron", 0.003)
    cushion((0, 0.02, 0.27), (0.48, 0.72, 0.30), L, 0.04)
    cushion((0, -0.03, 0.47), (0.46, 0.6, 0.13), L, 0.05)
    cushion((0, 0.29, 0.58), (0.52, 0.18, 0.46), L, 0.07)
    box((0, 0, 0.1), (0.74, 0.74, 0.04), "iron", 0.004)


@reg("sofa_fabric_w")
def sofa_boucle_w():
    F = "boucle"
    box((0, 0, 0.03), (1.42, 0.72, 0.06), "oak", 0.01)
    cushion((0, 0.02, 0.2), (1.5, 0.78, 0.3), F, 0.1)
    for sx in (-1, 1):
        cushion((sx * 0.64, 0.0, 0.42), (0.22, 0.78, 0.2), F, 0.1)
    for sx in (-1, 1):
        cushion((sx * 0.27, -0.06, 0.42), (0.54, 0.58, 0.14), F, 0.06)
        cushion((sx * 0.27, 0.27, 0.6), (0.54, 0.2, 0.36), F, 0.09)


@reg("sofa_leather_m")
def sofa_leather_m():
    L, W, B = "cognac", "walnut", "black_steel"
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod((sx * 0.7, sy * 0.33, 0), (sx * 0.7, sy * 0.33, 0.1), 0.012, B)
        box((sx * 0.68, 0, 0.36), (0.14, 0.8, 0.5), L, 0.03)
        box((sx * 0.752, 0, 0.36), (0.012, 0.8, 0.52), W, 0.004)
    box((0, 0, 0.17), (1.36, 0.8, 0.14), L, 0.02)
    box((0, 0.36, 0.45), (1.36, 0.1, 0.62), L, 0.03)
    box((0, 0, 0.11), (1.52, 0.82, 0.025), W, 0.004)
    for sx in (-1, 1):
        cushion((sx * 0.31, -0.06, 0.3), (0.61, 0.6, 0.13), L, 0.045)
        cushion((sx * 0.31, 0.25, 0.53), (0.6, 0.15, 0.34), L, 0.06)


@reg("sofa_velvet_m")
def sofa_velvet_m():
    V = "char_velvet"
    box((0, 0, 0.04), (1.38, 0.7, 0.08), "plinth_black", 0.004)
    for sx in (-1, 1):
        cushion((sx * 0.67, 0, 0.36), (0.16, 0.8, 0.56), V, 0.035)
    cushion((0, 0, 0.2), (1.2, 0.8, 0.24), V, 0.03)
    cushion((0, 0.34, 0.5), (1.2, 0.12, 0.6), V, 0.04)
    for sx in (-1, 1):
        cushion((sx * 0.3, -0.06, 0.37), (0.59, 0.62, 0.12), V, 0.045)
        cushion((sx * 0.3, 0.22, 0.58), (0.58, 0.16, 0.32), V, 0.06)


# ================= 벽 벤치 한 칸 (1.20×0.55×0.85) =================
@reg("bench_w")
def bench_w():
    box((0, 0.0, 0.2), (1.2, 0.52, 0.4), "oak", 0.006)
    box((0, 0.255, 0.43), (1.2, 0.04, 0.86), "oak", 0.006)
    for sx in (-1, 1):
        box((sx * 0.585, 0, 0.43), (0.03, 0.55, 0.86), "oak", 0.006)
    cushion((0, -0.04, 0.45), (1.13, 0.46, 0.1), "boucle", 0.04)
    cushion((0, 0.18, 0.67), (1.13, 0.1, 0.32), "boucle", 0.04)


@reg("bench_i")
def bench_i():
    L, W = "leather_old", "reclaimed"
    box((0, 0, 0.2), (1.2, 0.54, 0.4), W, 0.01)
    box((0, 0.24, 0.62), (1.2, 0.08, 0.5), L, 0.02)
    for k in range(9):
        for j in range(3):
            from parts import sphere as _sp
            _sp((-0.52 + k * 0.13 + (0.065 if j % 2 else 0), 0.198, 0.5 + j * 0.12), 0.009, "espresso")
    cushion((0, -0.03, 0.45), (1.18, 0.5, 0.11), L, 0.04)
    for sx in (-1, 1):
        rod((sx * 0.58, 0.27, 0.4), (sx * 0.58, 0.27, 0.9), 0.012, "iron")
    rod((-0.58, 0.27, 0.9), (0.58, 0.27, 0.9), 0.014, "iron")


@reg("bench_m")
def bench_m():
    L = "cognac"
    box((0, 0.03, 0.06), (1.16, 0.46, 0.12), "plinth_black", 0.003)
    box((0, 0, 0.27), (1.2, 0.54, 0.3), L, 0.02)
    cushion((0, -0.03, 0.46), (1.2, 0.5, 0.1), L, 0.035)
    box((0, 0.26, 0.6), (1.2, 0.05, 0.5), "walnut", 0.004)
    n = 10
    for k in range(n):
        cushion((-0.6 + (k + 0.5) * 1.2 / n, 0.21, 0.7), (1.2 / n - 0.004, 0.07, 0.36), L, 0.03)


# ================= 테이블 (상판만) =================
def round_top(r, t, m, h=0.72):
    cyl((0, 0, h - t), r, t, m, seg=64, bev=0.004)


def sq_top(w, d, t, m, h=0.72, bev=0.004):
    box((0, 0, h - t / 2), (w, d, t), m, bev, 3)


def legs4(w, d, inset, m, h, r=0.018, r1=None, splay=0.0, sq=False):
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - inset), sy * (d / 2 - inset)
            rod((x + sx * splay, y + sy * splay, 0), (x, y, h), r, m, r1, sq=sq)


def apron(w, d, inset, m, z, t=0.035, hh=0.05):
    for sy in (-1, 1):
        box((0, sy * (d / 2 - inset), z), (w - 2 * inset, t * 0.6, hh), m, 0.002)
    for sx in (-1, 1):
        box((sx * (w / 2 - inset), 0, z), (t * 0.6, d - 2 * inset, hh), m, 0.002)


@reg("table_2_marble_w")
def tulip():
    round_top(0.35, 0.02, "marble")
    lathe([(0, 0), (0.25, 0), (0.25, 0.012), (0.18, 0.04), (0.08, 0.12), (0.045, 0.25), (0.04, 0.5), (0.06, 0.64), (0.16, 0.7), (0, 0.7)], "white_lacquer")


@reg("table_2_oak_w")
def table_2_oak_w():
    sq_top(0.7, 0.7, 0.03, "oak", bev=0.035)
    legs4(0.7, 0.7, 0.07, "oak", 0.69, 0.02, 0.016, splay=0.01)
    for sx in (-1, 1):
        for sy in (-1, 1):
            cyl((sx * 0.28, sy * 0.28, 0.6), 0.024, 0.09, "white_lacquer")
    apron(0.7, 0.7, 0.07, "white_lacquer", 0.66, hh=0.05)


def cast_base(m, h=0.69, feet=0.29):
    lathe([(0, 0.06), (0.07, 0.06), (0.06, 0.1), (0.035, 0.16), (0.03, 0.4), (0.04, 0.45), (0.03, 0.5), (0.028, 0.62), (0.08, 0.66), (0.08, h), (0, h)], m, seg=24)
    for a in (45, 135, 225, 315):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        tube([(0.03 * ca, 0.03 * sa, 0.11), (0.15 * ca, 0.15 * sa, 0.07), (feet * ca, feet * sa, 0.03)], 0.02, m, res=6)
        cyl((feet * ca, feet * sa, 0), 0.03, 0.025, m, seg=16)


@reg("table_2_wood_i")
def table_2_wood_i():
    sq_top(0.7, 0.7, 0.045, "reclaimed", bev=0.008)
    cast_base("iron")


@reg("table_2_steel_i")
def table_2_steel_i():
    round_top(0.35, 0.025, "galvanized")
    ring((0, 0, 0.71), 0.35, 0.012, "galvanized")
    cast_base("iron")


@reg("table_2_walnut_m")
def table_2_walnut_m():
    round_top(0.35, 0.03, "walnut")
    cyl((0, 0, 0.015), 0.035, 0.68, "black_steel")
    cyl((0, 0, 0), 0.22, 0.018, "black_steel", bev=0.004)


@reg("table_2_marble_m")
def table_2_marble_m():
    round_top(0.35, 0.025, "marble_black")
    lathe([(0, 0), (0.22, 0), (0.22, 0.02), (0.07, 0.03), (0.06, 0.66), (0.09, 0.695), (0, 0.695)], "brass", seg=48)


@reg("table_4_oak_w")
def table_4_oak_w():
    sq_top(1.2, 0.8, 0.035, "oak", bev=0.012)
    legs4(1.2, 0.8, 0.09, "oak", 0.685, 0.022, 0.016, splay=0.025)
    apron(1.2, 0.8, 0.09, "oak", 0.655, hh=0.06)


@reg("table_4_birch_w")
def table_4_birch_w():
    sq_top(1.2, 0.8, 0.025, "birch", bev=0.003)
    legs4(1.2, 0.8, 0.05, "white_steel", 0.695, 0.017, sq=True)
    apron(1.2, 0.8, 0.05, "white_steel", 0.67, hh=0.05)


@reg("table_4_wood_i")
def table_4_wood_i():
    sq_top(1.2, 0.8, 0.05, "reclaimed", bev=0.008)
    legs4(1.2, 0.8, 0.06, "iron", 0.67, 0.022, sq=True)
    apron(1.2, 0.8, 0.06, "iron", 0.64, hh=0.05)
    for sx in (-1, 1):
        rod((sx * 0.54, -0.34, 0.15), (sx * 0.54, 0.34, 0.15), 0.016, "iron", sq=True)
    rod((-0.54, 0, 0.15), (0.54, 0, 0.15), 0.016, "iron", sq=True)


@reg("table_4_steel_i")
def table_4_steel_i():
    sq_top(1.2, 0.8, 0.04, "reclaimed", bev=0.004)
    for sy in (-1, 1):
        box((0, sy * 0.4, 0.70), (1.21, 0.008, 0.045), "iron", 0.002)
    for sx in (-1, 1):
        box((sx * 0.6, 0, 0.70), (0.008, 0.81, 0.045), "iron", 0.002)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * 0.5, sy * 0.3
            tube([(x - 0.04 * sx, y, 0.68), (x, y + 0.01 * sy, 0.005), (x + 0.04 * sx, y, 0.68)], 0.006, "black_steel", smooth=False)


@reg("table_4_walnut_m")
def table_4_walnut_m():
    sq_top(1.2, 0.8, 0.03, "walnut", bev=0.004)
    legs4(1.2, 0.8, 0.05, "black_steel", 0.69, 0.016, sq=True)
    apron(1.2, 0.8, 0.05, "black_steel", 0.665, hh=0.05)


@reg("table_4_concrete_m")
def table_4_concrete_m():
    sq_top(1.2, 0.8, 0.045, "concrete", bev=0.006)
    legs4(1.2, 0.8, 0.05, "black_steel", 0.675, 0.014, sq=True)
    apron(1.2, 0.8, 0.05, "black_steel", 0.655, hh=0.04)


# ================= 바 테이블 (1.20×0.50×1.05) =================
BH = 1.05


@reg("bar_table_oak_w")
def bar_table_oak_w():
    sq_top(1.2, 0.5, 0.035, "oak", h=BH, bev=0.008)
    for sx in (-1, 1):
        rod((sx * 0.55, -0.2, 0), (sx * 0.55, -0.2, BH - 0.035), 0.017, "white_steel")
        box((sx * 0.5, 0.22, BH - 0.1), (0.025, 0.04, 0.13), "white_steel", 0.002)
        rod((sx * 0.5, 0.235, BH - 0.17), (sx * 0.5, 0.05, BH - 0.04), 0.008, "white_steel", sq=True)


def bar_frame(m, sq=True, r=0.018):
    legs4(1.2, 0.5, 0.04, m, BH - 0.03, r, sq=sq)
    apron(1.2, 0.5, 0.04, m, BH - 0.06, hh=0.05)
    for sx in (-1, 1):
        rod((sx * 0.56, -0.21, 0.2), (sx * 0.56, 0.21, 0.2), r * 0.7, m, sq=sq)
    rod((-0.56, 0, 0.2), (0.56, 0, 0.2), r * 0.7, m, sq=sq)


@reg("bar_table_marble_w")
def bar_table_marble_w():
    sq_top(1.2, 0.5, 0.025, "marble", h=BH, bev=0.003)
    box((0, 0, BH - 0.035), (1.16, 0.46, 0.02), "oak", 0.002)
    bar_frame("white_steel", r=0.014)


@reg("bar_table_wood_i")
def bar_table_wood_i():
    sq_top(1.2, 0.5, 0.05, "reclaimed", h=BH, bev=0.008)
    P = "iron"
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * 0.52, sy * 0.17
            rod((x, y, 0), (x, y, BH - 0.05), 0.018, P)
            cyl((x, y, 0), 0.045, 0.012, P)
            cyl((x, y, BH - 0.062), 0.045, 0.012, P)
            cyl((x, y, 0.22), 0.025, 0.05, P)
        rod((sx * 0.52, -0.17, 0.245), (sx * 0.52, 0.17, 0.245), 0.014, P)
    rod((-0.52, 0, 0.245), (0.52, 0, 0.245), 0.014, P)


@reg("bar_table_steel_i")
def bar_table_steel_i():
    sq_top(1.2, 0.5, 0.05, "reclaimed", h=BH, bev=0.008)
    bar_frame("iron", r=0.02)


@reg("bar_table_walnut_m")
def bar_table_walnut_m():
    sq_top(1.2, 0.5, 0.035, "walnut", h=BH, bev=0.004)
    bar_frame("black_steel", r=0.016)


@reg("bar_table_steel_m")
def bar_table_steel_m():
    sq_top(1.2, 0.5, 0.03, "steel", h=BH, bev=0.003)
    bar_frame("steel", r=0.018)


# ================= 공용 테이블 (2.40×0.80) =================
@reg("communal_w")
def communal_w():
    sq_top(2.4, 0.8, 0.04, "oak", bev=0.01)
    legs4(2.4, 0.8, 0.1, "oak", 0.68, 0.024, 0.017, splay=0.03)
    apron(2.4, 0.8, 0.1, "oak", 0.65, hh=0.06)


@reg("communal_i")
def communal_i():
    sq_top(2.4, 0.8, 0.06, "reclaimed", bev=0.01)
    for sx in (-1, 1):
        x = sx * 0.95
        for sy in (-1, 1):
            rod((x, sy * 0.33, 0), (x, sy * 0.08, 0.66), 0.022, "iron", sq=True)
        rod((x, -0.33, 0.02), (x, 0.33, 0.02), 0.02, "iron", sq=True)
        rod((x, -0.32, 0.64), (x, 0.32, 0.64), 0.02, "iron", sq=True)
    rod((-0.95, 0, 0.3), (0.95, 0, 0.3), 0.02, "iron", sq=True)


@reg("communal_m")
def communal_m():
    sq_top(2.4, 0.8, 0.04, "walnut", bev=0.004)
    for sx in (-1, 1):
        x = sx * 1.0
        tube([(x, -0.34, 0.68), (x, -0.34, 0.012), (x, 0.34, 0.012), (x, 0.34, 0.68)], 0.018, "black_steel", smooth=False)
        rod((x, -0.34, 0.68), (x, 0.34, 0.68), 0.018, "black_steel", sq=True)


# ================= 선반 (1.00×0.35×1.80) =================
def shelf_boards(m, n, t=0.025, z0=0.08, z1=1.78, w=0.96, d=0.33, bev=0.003):
    for k in range(n):
        z = z0 + (z1 - z0) * k / (n - 1)
        box((0, 0, z), (w, d, t), m, bev)


@reg("shelf_oak_w")
def shelf_oak_w():
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod((sx * 0.49, sy * 0.165, 0), (sx * 0.49, sy * 0.165, 1.8), 0.011, "white_steel", sq=True)
    shelf_boards("oak", 5, w=0.98, d=0.34)
    for k in range(5):
        z = 0.08 + 1.7 * k / 4
        for sx in (-1, 1):
            rod((sx * 0.49, -0.165, z - 0.02), (sx * 0.49, 0.165, z - 0.02), 0.007, "white_steel", sq=True)


@reg("shelf_birch_w")
def shelf_birch_w():
    B = "birch"
    for sx in (-1, 1):
        box((sx * 0.485, 0, 0.92), (0.03, 0.35, 1.72), B, 0.002)
    for k in range(6):
        box((0, 0, 0.07 + k * 1.7 / 5), (0.94, 0.35, 0.025), B, 0.002)
    box((0, 0.17, 0.92), (0.94, 0.01, 1.72), "white_lacquer", 0.001)
    for k in range(5):
        x = 0.12 if k % 2 else -0.12
        box((x, 0, 0.07 + (k + 0.5) * 1.7 / 5), (0.025, 0.34, 1.7 / 5 - 0.025), B, 0.002)
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod((sx * 0.46, sy * 0.15, 0), (sx * 0.46, sy * 0.15, 0.07), 0.008, "white_steel")


@reg("shelf_metal_i")
def shelf_metal_i():
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * 0.46, sy * 0.15
            rod((x, y, 0), (x, y, 1.82), 0.016, "iron")
            for k in range(5):
                cyl((x, y, 0.06 + k * 0.42 - 0.03), 0.022, 0.03, "iron", seg=12)
    shelf_boards("reclaimed", 5, t=0.035, z0=0.1, z1=1.78, w=1.0, d=0.35, bev=0.006)


@reg("shelf_wood_i")
def shelf_wood_i():
    W = "reclaimed"
    for sx in (-1, 1):
        box((sx * 0.48, 0, 0.9), (0.04, 0.35, 1.8), W, 0.006)
    box((0, 0, 1.78), (1.0, 0.36, 0.04), W, 0.006)
    box((0, 0.165, 0.9), (0.94, 0.015, 1.78), W, 0.002)
    for k in range(6):
        box((0, 0, 0.06 + k * 0.33), (0.94, 0.33, 0.03), W, 0.004)
    for sx in (-1, 1):
        for z in (0.02, 1.76):
            box((sx * 0.49, -0.17, z), (0.06, 0.01, 0.06), "iron", 0.002)


@reg("shelf_metal_m")
def shelf_metal_m():
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod((sx * 0.49, sy * 0.165, 0), (sx * 0.49, sy * 0.165, 1.8), 0.012, "black_steel", sq=True)
        box((sx * 0.49, 0, 0.92), (0.008, 0.31, 1.66), "cognac", 0.002)
    shelf_boards("walnut", 5, w=0.98, d=0.34)


@reg("shelf_walnut_m")
def shelf_walnut_m():
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod((sx * 0.49, sy * 0.165, 0), (sx * 0.49, sy * 0.165, 1.8), 0.012, "black_steel", sq=True)
    for z in (0.92, 1.35, 1.78):
        box((0, 0, z), (0.98, 0.34, 0.025), "walnut", 0.003)
    box((0, 0, 0.47), (0.96, 0.33, 0.8), "walnut", 0.004)
    for sx in (-1, 1):
        box((sx * 0.235, -0.168, 0.47), (0.465, 0.01, 0.76), "cognac", 0.003)
    box((0, 0, 0.88), (0.98, 0.34, 0.025), "walnut", 0.003)


# ================= 펜던트 (갓만, 줄은 3D 보기가 그림) =================
def bulb(z, r=0.03):
    lathe([(0, z - r * 1.6), (r * 0.7, z - r * 1.4), (r, z - r * 0.7), (r * 0.8, z), (r * 0.4, z + r * 0.5), (r * 0.4, z + r), (0, z + r)], "bulb", seg=20)


@reg("pendant_light_glass_w")
def pendant_glass_w():
    cyl((0, 0, 0.3), 0.045, 0.07, "oak", bev=0.004)
    lathe([(0.17, 0.0), (0.168, 0.06), (0.15, 0.14), (0.11, 0.22), (0.05, 0.28), (0.04, 0.3), (0.035, 0.3), (0.045, 0.28),
           (0.1, 0.22), (0.14, 0.14), (0.158, 0.06), (0.16, 0.0)], "glass_opal")
    bulb(0.18)


@reg("pendant_light_rattan_w")
def pendant_rattan_w():
    cyl((0, 0, 0.31), 0.035, 0.06, "oak", bev=0.004)
    lathe([(0.17, 0.0), (0.16, 0.08), (0.13, 0.18), (0.08, 0.27), (0.03, 0.31), (0.025, 0.31), (0.075, 0.27), (0.12, 0.18),
           (0.15, 0.08), (0.16, 0.0)], "rattan")
    bulb(0.06)


@reg("pendant_light_glass_i")
def pendant_cage_i():
    cyl((0, 0, 0.3), 0.025, 0.07, "iron")
    for a in range(0, 360, 45):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        tube([(0.03 * ca, 0.03 * sa, 0.3), (0.075 * ca, 0.075 * sa, 0.22), (0.08 * ca, 0.08 * sa, 0.08), (0.03 * ca, 0.03 * sa, 0.0)], 0.0025, "iron", res=6)
    for z in (0.08, 0.2):
        ring((0, 0, z), 0.079, 0.003, "iron")
    bulb(0.13, 0.04)


@reg("pendant_light_metal_i")
def pendant_enamel_i():
    cyl((0, 0, 0.24), 0.045, 0.1, "iron", bev=0.005)
    cyl((0, 0, 0.13), 0.03, 0.11, "iron")
    for s in (-1, 1):
        tube([(s * 0.045, 0, 0.27), (s * 0.07, 0, 0.25), (s * 0.06, 0, 0.2)], 0.006, "iron", res=6)
    lathe([(0.185, 0.0), (0.18, 0.03), (0.155, 0.075), (0.1, 0.115), (0.045, 0.135), (0.03, 0.14), (0, 0.14)], "iron")
    lathe([(0.18, 0.002), (0.175, 0.03), (0.15, 0.072), (0.095, 0.11), (0, 0.128)], "white_enamel")
    bulb(0.04, 0.035)


@reg("pendant_light_brass_m")
def pendant_brass_m():
    cyl((0, 0, 0.2), 0.02, 0.05, "brass")
    lathe([(0.175, 0.0), (0.17, 0.05), (0.14, 0.12), (0.08, 0.18), (0, 0.2)], "brass")
    lathe([(0.17, 0.002), (0.165, 0.05), (0.135, 0.12), (0, 0.17)], "white_enamel")
    bulb(0.09, 0.03)


@reg("pendant_light_metal_m")
def pendant_cyl_m():
    cyl((0, 0, 0.01), 0.06, 0.3, "black_steel", bev=0.003)
    cyl((0, 0, 0.004), 0.05, 0.008, "glass_opal")


# ================= 카운터 장비 =================
@reg("espresso_machine")
def espresso():
    S = "steel"
    box((0, 0.04, 0.24), (0.8, 0.44, 0.34), S, 0.02)
    box((0, -0.15, 0.27), (0.76, 0.03, 0.22), "chrome", 0.01)
    box((0, 0.04, 0.425), (0.8, 0.44, 0.03), S, 0.006)
    for k in range(12):
        box((-0.36 + k * 0.065, 0.04, 0.445), (0.012, 0.4, 0.012), "chrome", 0.002)
    box((0, -0.16, 0.035), (0.76, 0.2, 0.05), S, 0.006)
    for k in range(14):
        box((-0.35 + k * 0.054, -0.16, 0.062), (0.01, 0.18, 0.006), "iron", 0.001)
    for sx in (-1, 1):
        x = sx * 0.16
        cyl((x, -0.19, 0.2), 0.045, 0.06, "chrome", bev=0.006)
        rod((x, -0.19, 0.18), (x, -0.37, 0.14), 0.013, "plinth_black")
        cyl((x, -0.19, 0.17), 0.04, 0.03, "chrome")
        cyl((sx * 0.3, -0.165, 0.33), 0.03, 0.006, "white_enamel").rotation_euler = (math.radians(90), 0, 0)
        tube([(sx * 0.36, -0.16, 0.3), (sx * 0.38, -0.22, 0.28), (sx * 0.39, -0.25, 0.14)], 0.006, "chrome", res=6)
    for sx in (-1, 1):
        for sy in (-1, 1):
            cyl((sx * 0.36, sy * 0.2 + 0.03, 0), 0.02, 0.012, "rubber")


@reg("grinder")
def grinder():
    box((0, 0.02, 0.2), (0.18, 0.26, 0.38), "black_steel", 0.02)
    box((0.0, 0.02, 0.2), (0.185, 0.2, 0.3), "steel", 0.01)
    box((0, -0.02, 0.01), (0.22, 0.34, 0.02), "black_steel", 0.005)
    box((0, -0.12, 0.25), (0.06, 0.06, 0.06), "black_steel", 0.01)
    lathe([(0.04, 0.39), (0.07, 0.42), (0.1, 0.52), (0.11, 0.6), (0.104, 0.6), (0.094, 0.52), (0.064, 0.42), (0.034, 0.39)], "glass", c=(0, 0.02, 0))
    lathe([(0, 0.4), (0.06, 0.42), (0.09, 0.5), (0, 0.5)], "beans", c=(0, 0.02, 0))


@reg("pos")
def pos():
    box((0, 0.02, 0.05), (0.34, 0.26, 0.1), "cream", 0.01)
    box((0, 0.02, 0.105), (0.34, 0.26, 0.012), "oak", 0.003)
    rod((0, 0.06, 0.11), (0, 0.08, 0.2), 0.02, "cream")
    box((0, 0.06, 0.27), (0.32, 0.015, 0.2), "screen", 0.006, rot=(math.radians(-18), 0, 0))
    box((0, 0.068, 0.27), (0.33, 0.012, 0.21), "cream", 0.006, rot=(math.radians(-18), 0, 0))
    box((0.11, -0.06, 0.135), (0.08, 0.1, 0.04), "white_lacquer", 0.008)


@reg("cake_showcase")
def cake_showcase():
    S = "steel"
    for sx in (-1, 1):
        for sy in (-1, 1):
            cyl((sx * 0.53, sy * 0.28, 0), 0.025, 0.1, S)
    box((0, 0, 0.32), (1.2, 0.7, 0.44), S, 0.008)
    for k in range(10):
        box((-0.4 + k * 0.09, -0.352, 0.25), (0.05, 0.006, 0.012), "plinth_black", 0.001)
    G = "glass"
    box((0, -0.34, 0.86), (1.18, 0.012, 0.64), G, 0.001)
    box((0, 0.34, 0.86), (1.18, 0.012, 0.64), G, 0.001)
    for sx in (-1, 1):
        box((sx * 0.59, 0, 0.86), (0.012, 0.68, 0.64), G, 0.001)
    box((0, 0, 1.18), (1.2, 0.7, 0.012), G, 0.001)
    for z in (0.75, 0.98):
        box((0, 0, z), (1.14, 0.62, 0.01), G, 0.001)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box((sx * 0.595, sy * 0.345, 0.86), (0.02, 0.02, 0.66), S, 0.002)
    box((0, 0, 1.19), (1.2, 0.7, 0.02), S, 0.003)
    box((0, 0, 0.545), (1.2, 0.7, 0.01), S, 0.002)


@reg("drink_fridge")
def drink_fridge():
    B = "plinth_black"
    box((0, 0.02, 0.95), (0.6, 0.61, 1.9), B, 0.01)
    box((0, -0.29, 1.03), (0.56, 0.01, 1.62), "glass", 0.001)
    for sx in (-1, 1):
        box((sx * 0.275, -0.295, 1.03), (0.05, 0.03, 1.68), B, 0.004)
    for z in (0.2, 1.865):
        box((0, -0.295, z), (0.6, 0.03, 0.06), B, 0.004)
    box((0, 0.3, 1.03), (0.5, 0.01, 1.6), "fridge_light", 0.001)
    for k in range(5):
        box((0, 0.0, 0.32 + k * 0.32), (0.52, 0.5, 0.008), "steel", 0.001)
    rod((-0.24, -0.31, 0.8), (-0.24, -0.31, 1.3), 0.008, "steel")
    for k in range(6):
        box((0, -0.3, 0.06 + k * 0.022), (0.5, 0.012, 0.008), "steel", 0.001)


# ================= 낮은 탁자 (소파·암체어 앞, 높이 0.45, 12.09 라운지·소파 세트) =================
# 지름 0.6 둥근 상판 기준. 소파 세트(0.9 × 0.5)는 뷰어가 늘려서 타원으로 씀
@reg("coffee_table_oak_w")
def coffee_table_oak_w():
    round_top(0.3, 0.03, "oak", h=0.45)
    lathe([(0, 0), (0.2, 0), (0.2, 0.012), (0.07, 0.03), (0.05, 0.4), (0.12, 0.42), (0, 0.42)], "white_lacquer", seg=48)


@reg("coffee_table_iron_i")
def coffee_table_iron_i():
    round_top(0.3, 0.035, "reclaimed", h=0.45)
    ring((0, 0, 0.43), 0.3, 0.012, "iron")
    for a in (0, 120, 240):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        rod((0.27 * ca, 0.27 * sa, 0), (0.24 * ca, 0.24 * sa, 0.415), 0.014, "iron")
    ring((0, 0, 0.12), 0.25, 0.008, "iron")


@reg("coffee_table_marble_m")
def coffee_table_marble_m():
    round_top(0.3, 0.025, "marble_black", h=0.45)
    lathe([(0, 0), (0.22, 0), (0.22, 0.015), (0.07, 0.03), (0.05, 0.4), (0.12, 0.425), (0, 0.425)], "brass", seg=64)


# ================= 모던 각진 2인 (벽 벤치 상판·각진 자리, spec.SHAPE) =================
@reg("table_2_walnut_sq_m")
def table_2_walnut_sq_m():
    sq_top(0.7, 0.7, 0.03, "walnut", bev=0.004)
    legs4(0.7, 0.7, 0.05, "black_steel", 0.69, 0.015, sq=True)
    apron(0.7, 0.7, 0.05, "black_steel", 0.665, hh=0.045)
