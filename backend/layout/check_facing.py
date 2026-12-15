"""3D 장면 JSON의 모든 의자·스툴·암체어가 탁자(상판) 쪽을 보는지 검사 (12.09).
쓰기: python check_facing.py [장면 json ...]  (없으면 D:/cafe-preset/assets/c1view/*.json 전부)
정면 = rot_z 기준 (−sin, cos). 가장 가까운 상판 중심 쪽과의 각도가 45° 넘게 어긋나면 걸림."""
import glob
import json
import math
import sys

SEAT = {"chair", "armchair"}
TOP = {"table"}


def check(path):
    return check_objects(json.load(open(path, encoding="utf-8"))["objects"])


def check_objects(objs):
    tops = [o for o in objs if o["type"] in TOP]
    bad, n = [], 0
    for o in objs:
        if o["type"] not in SEAT:
            continue
        x, y = o["center"][:2]
        near = [t for t in tops if math.dist(t["center"][:2], (x, y)) <= 1.5]
        if not near:
            continue  # 소파 세트 등 탁자와 먼 것은 따로 (테이블 없는 자리 검사가 잡음)
        own = [t for t in near if o.get("of") and t.get("of") == o.get("of")]  # 같은 세트 상판이 있으면 그것 (12.09)
        t = min(own or near, key=lambda t: math.dist(t["center"][:2], (x, y)))
        n += 1
        r = math.radians(o["rot_z"] or 0)
        fx, fy = -math.sin(r), math.cos(r)
        # 상판 위 가장 가까운 점 쪽 (긴 공용 테이블 끝자리도 맞게)
        tr = math.radians(t["rot_z"] or 0)
        ux, uy = math.cos(tr), math.sin(tr)
        rx, ry = x - t["center"][0], y - t["center"][1]
        a = max(-t["size"][0] / 2, min(t["size"][0] / 2, rx * ux + ry * uy))
        b = max(-t["size"][1] / 2, min(t["size"][1] / 2, -rx * uy + ry * ux))
        px, py = t["center"][0] + a * ux - b * uy, t["center"][1] + a * uy + b * ux
        dx, dy = px - x, py - y
        L = math.hypot(dx, dy) or 1
        ang = math.degrees(math.acos(max(-1, min(1, (fx * dx + fy * dy) / L))))
        if ang > 45:
            bad.append((o["id"], o["model"], round(ang)))
    return n, bad


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    files = sys.argv[1:] or sorted(glob.glob("D:/cafe-preset/assets/c1view/*.json"))
    total = 0
    for p in files:
        n, bad = check(p)
        total += len(bad)
        print(f"{p.split('/')[-1].split(chr(92))[-1]}: 자리 {n}개, 어긋남 {len(bad)}" + (f" {bad[:4]}" if bad else ""))
    print("모두 통과" if total == 0 else f"어긋남 {total}개")
