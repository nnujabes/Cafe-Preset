"""공간 JSON·배치 후보·실행 결과 검사.
사용: python validate_space.py space.json [candidate.json ...] [--result exec_result.json]
1) JSON Schema 형식 검사  2) 숫자·연결 규칙 검사. 문제가 있으면 목록을 출력하고 종료 코드 1."""
import sys, json, math, pathlib
from collections import Counter
import jsonschema

ROOT = pathlib.Path(__file__).resolve().parent.parent / "schemas"
def schema(n): return json.loads((ROOT / n).read_text(encoding="utf-8"))
SEAT_RULE = {"table_2": 2, "table_4": 4, "seat_single": 1, "bar_stool": 1, "armchair": 1, "sofa": 2}
ZONE_ORDER = ["entrance", "counter", "column_side", "window", "inner"]
TOL = 1e-6
errs = []
def err(m): errs.append(m)

def shape_check(data, name, sch):
    v = jsonschema.Draft202012Validator(sch)
    for e in sorted(v.iter_errors(data), key=lambda e: list(e.path)):
        err(f"[{name}] 형식: {'/'.join(map(str, e.path)) or '(루트)'} — {e.message}")

def poly_area(p): return abs(sum(p[i][0]*p[(i+1) % len(p)][1] - p[(i+1) % len(p)][0]*p[i][1] for i in range(len(p)))) / 2
def in_poly(pt, p):
    x, y = pt; c = False
    for i in range(len(p)):
        (x1, y1), (x2, y2) = p[i], p[(i+1) % len(p)]
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1) + x1: c = not c
    on_edge = any(abs(math.dist(p[i], pt) + math.dist(pt, p[(i+1) % len(p)]) - math.dist(p[i], p[(i+1) % len(p)])) < 1e-6 for i in range(len(p)))
    return c or on_edge
def foot(f):
    """바닥 사각형 꼭짓점 4개. rot_z는 아무 각도나 (시계 반대 +, 12.09: 비스듬한 벽 따라 놓은 가구)."""
    x, y = f["center"][0], f["center"][1]; w, d = f["size"][0], f["size"][1]
    a = math.radians(f.get("rot_z") or 0); c, s = math.cos(a), math.sin(a)
    if abs(s) < 1e-9 or abs(c) < 1e-9:  # 0·90·180·270: 반올림 오차 없이
        if abs(c) < 1e-9: w, d = d, w
        return corners((x - w/2, y - d/2, x + w/2, y + d/2))
    return [(x + c*u - s*v, y + s*u + c*v) for u, v in ((-w/2, -d/2), (w/2, -d/2), (w/2, d/2), (-w/2, d/2))]
def corners(b): return b if isinstance(b, list) else [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]
def _clip(P, Q):
    """볼록 다각형 P를 볼록 다각형 Q(시계 반대)로 자름."""
    out = P
    for i in range(len(Q)):
        a, b = Q[i], Q[(i+1) % len(Q)]
        inside = lambda p: (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0]) >= -1e-12
        def cross(p, q):
            x1, y1, x2, y2 = p[0], p[1], q[0], q[1]
            A1, B1 = b[1]-a[1], a[0]-b[0]; C1 = A1*a[0] + B1*a[1]
            A2, B2 = y2-y1, x1-x2; C2 = A2*x1 + B2*y1
            D = A1*B2 - A2*B1
            return ((B2*C1 - B1*C2)/D, (A1*C2 - A2*C1)/D)
        src, out = out, []
        for j in range(len(src)):
            p, q = src[j], src[(j+1) % len(src)]
            if inside(q):
                if not inside(p): out.append(cross(p, q))
                out.append(q)
            elif inside(p): out.append(cross(p, q))
        if not out: return []
    return out
def _ccw(P): return P if sum(P[i][0]*P[(i+1) % len(P)][1] - P[(i+1) % len(P)][0]*P[i][1] for i in range(len(P))) > 0 else P[::-1]
def ov(a, b):
    """겹친 넓이 (사각형 또는 꼭짓점 목록)."""
    R = _clip(_ccw(corners(a)), _ccw(corners(b)))
    return poly_area(R) if len(R) >= 3 else 0.0
def near_box(f, pt, m):
    """점이 가구 박스(가장자리 m 만큼 넓힘) 안인지 (돌린 가구 포함)."""
    a = math.radians(f.get("rot_z") or 0); c, s = math.cos(a), math.sin(a)
    dx, dy = pt[0] - f["center"][0], pt[1] - f["center"][1]
    u, v = c*dx + s*dy, -s*dx + c*dy
    return abs(u) <= f["size"][0]/2 + m and abs(v) <= f["size"][1]/2 + m

def check_space(s, name):
    r = s["room"]; P = r["polygon"]
    if abs(poly_area(P) - r["area_m2"]) > 0.01 * r["area_m2"]: err(f"[{name}] room.area_m2 {r['area_m2']} ≠ 윤곽 넓이 {poly_area(P):.2f}")
    if abs(r["area_m2"] * r["ceiling_h"] - r["volume_m3"]) > 0.01 * r["volume_m3"]: err(f"[{name}] room.volume_m3 ≠ 면적 × 천장고")
    ids = [x["id"] for k in ("walls", "openings", "columns", "objects", "fixtures") for x in s[k]]
    for i, c in Counter(ids).items():
        if c > 1: err(f"[{name}] ID 중복: {i}")
    for o in s["objects"] + s["fixtures"]:
        if not o["id"].startswith(o["type"] + "_"): err(f"[{name}] ID가 종류로 시작하지 않음: {o['id']}")
    W = {w["id"]: w for w in s["walls"]}
    for w in s["walls"]:
        if not (in_poly(w["p1"], P) and in_poly(w["p2"], P)): err(f"[{name}] 벽 끝점이 방 윤곽 밖: {w['id']}")
    ent = [o for o in s["openings"] if o["type"] == "door" and o.get("is_entrance")]
    if len(ent) != 1: err(f"[{name}] 주 출입구(is_entrance=true)는 1개여야 함 (지금 {len(ent)}개)")
    glass_area = 0.0; door_area = 0.0
    for o in s["openings"]:
        if o["wall"] not in W: err(f"[{name}] {o['id']}: 없는 벽 {o['wall']}"); continue
        w = W[o["wall"]]; L = math.dist(w["p1"], w["p2"])
        if o["offset"] - o["w"]/2 < -TOL or o["offset"] + o["w"]/2 > L + TOL: err(f"[{name}] {o['id']}: 벽 길이 밖")
        if o["sill"] + o["h"] > w["h"] + TOL: err(f"[{name}] {o['id']}: 벽 높이 넘음")
        if o["type"] == "glass_front": glass_area += o["w"] * o["h"]
        elif o["type"] == "window": glass_area += o["w"] * o["h"]
        elif o["type"] == "door" and not o["glazed"]: door_area += o["w"] * o["h"]
    if ent:
        e = ent[0]; ew = W.get(e["wall"])
        if ew and not (abs(ew["p1"][1]) < TOL and abs(ew["p2"][1]) < TOL): err(f"[{name}] 주 출입구 벽이 y=0이 아님 (좌표 규칙)")
    # v1.9: 방 안 벽(neighbor = inner)은 양면이 다 보여 2배
    per = sum(math.dist(w["p1"], w["p2"]) * w["h"] * (2 if w["neighbor"] == "inner" else 1) for w in s["walls"])
    sa = r["surfaces_area"]
    if abs(sa["glass"] - glass_area) > 0.1: err(f"[{name}] surfaces_area.glass {sa['glass']} ≠ 계산 {glass_area:.1f}")
    if abs(sa["wall"] - (per - glass_area - door_area)) > 0.2: err(f"[{name}] surfaces_area.wall {sa['wall']} ≠ 계산 {per - glass_area - door_area:.1f}")
    for k in ("floor", "ceiling"):
        if abs(sa[k] - r["area_m2"]) > 0.01 * r["area_m2"]: err(f"[{name}] surfaces_area.{k} ≠ 바닥 면적")
    for c in s["columns"]:
        b = (c["center"][0]-c["size"][0]/2, c["center"][1]-c["size"][1]/2, c["center"][0]+c["size"][0]/2, c["center"][1]+c["size"][1]/2)
        if not all(in_poly(p, P) for p in corners(b)): err(f"[{name}] 기둥이 방 밖: {c['id']}")
    for o in s["objects"]:
        want_z = (r["ceiling_h"] - 0.6 - o["size"][2]/2) if o["type"] == "pendant_light" else o["size"][2]/2
        if abs(o["center"][2] - want_z) > 1e-3: err(f"[{name}] {o['id']}: center z는 {want_z:.2f}")
        if not all(in_poly(p, P) for p in corners(foot(o))): err(f"[{name}] 물체가 방 밖: {o['id']}")
    for f in s["fixtures"]:
        if f.get("source") == "user" and None in (f["pos"], f["views"], f["visible"]):  # v1.9: 사장님이 더함, 위치 모름
            if f["conf"] is not None: err(f"[{name}] {f['id']}: 위치를 모르면 conf는 null")
            continue
        if f["pos"][2] > r["ceiling_h"] + TOL: err(f"[{name}] {f['id']}: 천장보다 높음")
        if f["views"] > f["visible"]: err(f"[{name}] {f['id']}: views > visible")
        exp = None if f["visible"] == 0 else round(f["views"] / f["visible"], 2)
        if (exp is None) != (f["conf"] is None) or (exp is not None and abs(exp - f["conf"]) > 0.01):
            err(f"[{name}] {f['id']}: conf는 views ÷ visible = {exp}")
    for z in s["zones"]:
        if not all(in_poly(p, P) for p in z["polygon"]): err(f"[{name}] 구역이 방 밖: {z['id']}")
    zid = [z["id"] for z in s["zones"]]
    if s["columns"] and "column_side" not in zid: err(f"[{name}] 기둥이 있는데 column_side 구역이 없음")
    if not s["columns"] and "column_side" in zid: err(f"[{name}] 기둥이 없는데 column_side 구역이 있음")
    q = s["quality"]; reg = s["building"]["area_registered_m2"]
    sm = s["meta"]["scale_method"]
    if sm == "area" and reg is None: err(f"[{name}] scale_method=area인데 전용면적(area_registered_m2)이 없음")
    k = s["meta"].get("scale_k", 1.0)  # v1.7: area_m2 = 전용면적 × scale_k
    if sm == "area" and reg and abs(reg * k - r["area_m2"]) > 0.01 * reg * k:
        err(f"[{name}] scale_method=area인데 area_m2 ≠ area_registered_m2 × scale_k")
    if sm == "furniture" and reg and q["area_check_ratio"] is not None             and abs(q["area_check_ratio"] - r["area_m2"] / (reg * k)) > 0.01:  # v1.9: 크기는 가구로, 전용면적은 확인만
        err(f"[{name}] scale_method=furniture면 area_check_ratio = area_m2 ÷ (area_registered_m2 × scale_k) = {r['area_m2'] / (reg * k):.2f}")
    if sm == "furniture" and reg and q["area_check_ratio"] is None:
        err(f"[{name}] 전용면적이 있으면 area_check_ratio를 채움")
    if sm == "none":
        if reg is not None: err(f"[{name}] 전용면적이 있으면 scale_method는 area 또는 furniture")
        if q["area_check_ratio"] is not None or "area_mismatch" in q["warnings"]:
            err(f"[{name}] scale_method=none이면 area_check_ratio는 null, area_mismatch 없음")
    if q["area_check_ratio"] is not None:
        bad = not (0.7 <= q["area_check_ratio"] <= 1.3)
        if bad != ("area_mismatch" in q["warnings"]): err(f"[{name}] area_check_ratio와 area_mismatch 경고가 맞지 않음")
    if "area_unknown" in q["warnings"] and sm != "none":  # v1.7
        err(f"[{name}] area_unknown(전용면적 못 찾음)이면 scale_method는 none")

def zone_of(pt, s):  # 같은 id 구역이 여러 개일 수 있음 (기둥 2개 이상이면 column_side 여러 개) → 모두 봄 (v1.8 고침: 예전엔 dict로 덮어써 마지막 것만 봄)
    return next((z for z in ZONE_ORDER if any(x["id"] == z and in_poly(pt, x["polygon"]) for x in s["zones"])), None)

def check_candidate(c, s, name):
    if c["store_id"] != s["meta"]["store_id"]: err(f"[{name}] store_id가 공간 JSON과 다름")
    if c["base_version"] != s["meta"]["version"]: err(f"[{name}] base_version {c['base_version']} ≠ 공간 JSON version {s['meta']['version']}")
    P = s["room"]["polygon"]; F = c["furniture"]; fid = {f["id"]: f for f in F}
    for i, n in Counter([f["id"] for f in F]).items():
        if n > 1: err(f"[{name}] 가구 ID 중복: {i}")
    cols = [(k["center"][0]-k["size"][0]/2, k["center"][1]-k["size"][1]/2, k["center"][0]+k["size"][0]/2, k["center"][1]+k["size"][1]/2) for k in s["columns"]]
    for f in F:
        if not f["id"].startswith(f["type"] + "_"): err(f"[{name}] ID가 종류로 시작하지 않음: {f['id']}")
        want_z = (s["room"]["ceiling_h"] - 0.6 - f["size"][2]/2) if f["type"] == "pendant_light" else f["size"][2]/2
        if abs(f["center"][2] - want_z) > 1e-3: err(f"[{name}] {f['id']}: center z는 {want_z:.2f} (펜던트는 천장 − 0.6 − h/2, 나머지는 h/2)")
        b = foot(f)
        if not all(in_poly(p, P) for p in corners(b)): err(f"[{name}] 가구가 방 밖: {f['id']}")
        if f["type"] != "pendant_light" and any(ov(b, k) > TOL for k in cols): err(f"[{name}] 기둥과 겹침: {f['id']}")
        if f["type"] in SEAT_RULE and f["seats"] != SEAT_RULE[f["type"]]: err(f"[{name}] {f['id']}: 좌석 수는 {SEAT_RULE[f['type']]}")
        if f["type"] not in SEAT_RULE and f["seats"] != 0: err(f"[{name}] {f['id']}: 좌석 수는 0")
        if f["type"] not in ("table_2", "table_4", "bar_table") and (f.get("top_size") is not None or f.get("top_h") is not None):
            err(f"[{name}] {f['id']}: top_size·top_h는 테이블에만")
    LAYER = ("rug", "pendant_light")  # 바닥에 깔리거나 천장에 매달려 다른 가구와 겹쳐도 됨
    for i in range(len(F)):
        for j in range(i+1, len(F)):
            if F[i]["type"] in LAYER or F[j]["type"] in LAYER: continue
            if ov(foot(F[i]), foot(F[j])) > TOL: err(f"[{name}] 가구 겹침: {F[i]['id']} · {F[j]['id']}")
    for o in s["objects"]:
        if o["type"] in ("counter", "showcase") and o["id"] not in fid: err(f"[{name}] 고정 물체가 후보에 없음: {o['id']}")
    base_ids = {o["id"] for o in s["objects"]} | {f["id"] for f in s["fixtures"] if f["type"] == "speaker"}  # 기존 스피커도 지울 수 있음
    for r in c["removed_objects"]:
        if r not in base_ids: err(f"[{name}] removed_objects에 공간 JSON에 없는 ID: {r}")
        if r in fid: err(f"[{name}] 지운 물체가 furniture에 남아 있음: {r}")
    for o in s["objects"]:
        if o["id"] not in fid and o["id"] not in c["removed_objects"]: err(f"[{name}] 기존 물체가 furniture·removed_objects 어디에도 없음: {o['id']}")
    for x in c["changed_objects"]:
        if x not in fid and x not in {k['id'] for k in c['speakers']}: err(f"[{name}] changed_objects에 없는 ID: {x}")
    cnt = Counter(st["furniture"] for st in c["seats"])
    for f in F:
        if cnt.get(f["id"], 0) != f["seats"]: err(f"[{name}] {f['id']}: seats {f['seats']}인데 좌석 항목 {cnt.get(f['id'], 0)}개")
    if c["metrics"]["seats"] != len(c["seats"]): err(f"[{name}] metrics.seats ≠ 좌석 항목 수")
    for i, n in Counter([st["id"] for st in c["seats"]]).items():
        if n > 1: err(f"[{name}] 좌석 ID 중복: {i}")
    for st in c["seats"]:
        f = fid.get(st["furniture"])
        if f is None: err(f"[{name}] {st['id']}: 없는 가구 {st['furniture']}"); continue
        if st["seat_type"] != f["type"]: err(f"[{name}] {st['id']}: seat_type ≠ 가구 종류")
        if not near_box(f, st["pos"], TOL): err(f"[{name}] {st['id']}: 좌석이 가구 박스 밖")
        z = zone_of(st["pos"], s)
        if z != st["zone"]: err(f"[{name}] {st['id']}: zone은 우선순위상 {z}")
    exposed = s["surfaces"]["ceiling"] == "ceiling_exposed"; H = s["room"]["ceiling_h"]
    for sp in c["speakers"]:
        if sp["mount"] == "ceiling":
            want = H - 0.3 if exposed else H
            if abs(sp["pos"][2] - want) > 0.01: err(f"[{name}] {sp['id']}: 천장형 높이는 {want:.2f}m")
            if not sp["model"].endswith("c"): err(f"[{name}] {sp['id']}: 천장형 모델이 아님")
        else:
            if abs(sp["pos"][2] - min(2.5, H - 0.3)) > 0.01: err(f"[{name}] {sp['id']}: 벽걸이 높이 규칙")
            if not sp["model"].endswith("se"): err(f"[{name}] {sp['id']}: 벽걸이 모델이 아님")
        if not in_poly(sp["pos"][:2], P): err(f"[{name}] {sp['id']}: 방 밖")
        if abs(sp["gain_db"] / 3 - round(sp["gain_db"] / 3)) > TOL: err(f"[{name}] {sp['id']}: gain_db는 3dB 단위")
    check_partitions(c, s, name, F)
    fx_spk = {f["id"] for f in s["fixtures"] if f["type"] == "speaker"}
    sp_ids = {sp["id"] for sp in c["speakers"]}
    for f in F:
        if f["type"] == "speaker": err(f"[{name}] 스피커는 furniture가 아니라 speakers에: {f['id']}")
    for x in fx_spk:
        if x not in sp_ids and x not in c["removed_objects"]: err(f"[{name}] 기존 스피커가 speakers·removed_objects 어디에도 없음: {x}")
        if x in sp_ids and x in c["removed_objects"]: err(f"[{name}] 지운 스피커가 speakers에 남아 있음: {x}")

def check_partitions(c, s, name, F):
    """v1.9: C1이 제안하는 새 벽(주방 가벽). 방 안, 천장 이하, 문은 벽 안, 가구·좌석과 안 겹침."""
    P = s["room"]["polygon"]; H = s["room"]["ceiling_h"]
    ids = [w["id"] for w in c.get("partitions", [])]
    for i, n in Counter(ids).items():
        if n > 1: err(f"[{name}] 새 벽 ID 중복: {i}")
    for w in c.get("partitions", []):
        L = math.dist(w["p1"], w["p2"])
        if L < 0.3: err(f"[{name}] {w['id']}: 길이가 0.3m보다 짧음")
        if not (in_poly(w["p1"], P) and in_poly(w["p2"], P)): err(f"[{name}] {w['id']}: 끝점이 방 밖")
        if w["h"] > H + TOL: err(f"[{name}] {w['id']}: 천장보다 높음")
        d = w["door"]
        if d:
            if d["offset"] - d["w"]/2 < -TOL or d["offset"] + d["w"]/2 > L + TOL: err(f"[{name}] {w['id']}: 문이 벽 길이 밖")
            if d["h"] > w["h"] + TOL: err(f"[{name}] {w['id']}: 문이 벽보다 높음")
        if L < TOL: continue
        n = max(2, int(L / 0.05) + 1); half = w["thickness"] / 2
        pts = [(w["p1"][0] + (w["p2"][0] - w["p1"][0]) * t / (n - 1), w["p1"][1] + (w["p2"][1] - w["p1"][1]) * t / (n - 1)) for t in range(n)]
        for f in F:
            if f["type"] in ("rug", "pendant_light"): continue
            if any(near_box(f, (x, y), half - 1e-9) for x, y in pts):
                err(f"[{name}] {w['id']}: 가구와 겹침 {f['id']}")

def main(argv):
    res = None
    if "--result" in argv:
        k = argv.index("--result"); res = argv[k+1]; argv = argv[:k] + argv[k+2:]
    sp = argv[0]; s = json.loads(pathlib.Path(sp).read_text(encoding="utf-8"))
    shape_check(s, sp, schema("space.schema.json"))
    if not errs: check_space(s, sp)
    for cp in argv[1:]:
        c = json.loads(pathlib.Path(cp).read_text(encoding="utf-8"))
        n0 = len(errs); shape_check(c, cp, schema("candidate.schema.json"))
        if len(errs) == n0: check_candidate(c, s, cp)
    if res:
        r = json.loads(pathlib.Path(res).read_text(encoding="utf-8"))
        shape_check(r, res, schema("exec_result.schema.json"))
        if r["new_version"] < r["base_version"]: err(f"[{res}] new_version < base_version")
        # v1.6: 실행 결과의 new_revision = 그 후보(실행 뒤)의 revision
        for cp in argv[1:]:
            cj = json.loads(pathlib.Path(cp).read_text(encoding="utf-8-sig"))
            if cj.get("candidate_id") == r["candidate_id"] and "new_revision" in r and "revision" in cj \
                    and cj["revision"] != r["new_revision"]:
                err(f"[{res}] new_revision {r['new_revision']} ≠ 후보 {cj['candidate_id']} revision {cj['revision']}")
    if errs:
        print(f"문제 {len(errs)}개"); [print(" -", e) for e in errs]; return 1
    print("통과"); return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
