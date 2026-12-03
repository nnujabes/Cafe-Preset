#!/usr/bin/env python3
"""통합 ID 명세 md -> cafepreset_id_spec.json (프로그램이 읽는 이름 목록·문구).
사용: python gen_id_spec_json.py <cafepreset_id_spec.md> <cafepreset_id_spec.json>
md가 기준입니다. json은 손으로 고치지 않고 이 스크립트로 다시 만듭니다."""
import json, re, sys
src, dst = sys.argv[1], sys.argv[2]
md = open(src, encoding="utf-8").read()

def section(title_prefix):
    m = re.search(r"^#{2,3} " + re.escape(title_prefix) + r".*?$", md, re.M)
    if not m: raise SystemExit(f"절 없음: {title_prefix}")
    rest = md[m.end():]
    n = re.search(r"^#{2,3} ", rest, re.M)
    return rest[: n.start()] if n else rest

def tables(text):
    out, cur = [], []
    for line in text.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r"-+", c) for c in cells): continue
            cur.append(cells)
        elif cur: out.append(cur); cur = []
    if cur: out.append(cur)
    return out

code = lambda s: re.findall(r"`([^`]+)`", s)
pairs = lambda s: dict(re.findall(r"`([a-z_0-9]+)` ([^,`|]+?)(?=,|$)", s.strip()))
ver = re.search(r"^# .*?(v[\d.]+)", md, re.M).group(1)
J = {"version": ver, "source": "docs/id_spec/cafepreset_id_spec.md", "_note": "md가 기준. 이 파일은 tools/gen_id_spec_json.py로 만듦"}

t = tables(section("1.1 "))[0]
J["furniture_types"] = {code(r[0])[0]: {"name": r[1], "seats": (int(r[2]) if r[2].isdigit() else 0), "resizable": r[3].startswith("가능")} for r in t[1:]}
J["resize"] = {"scales": [0.5, 0.8, 1.2, 1.5], "table_scales": [0.8, 1.2]}
t = tables(section("1.2 "))[0]
J["fixed_objects"] = {code(r[0])[0]: {"name": r[1], "in_object_list": not r[2].startswith("넣지")} for r in t[1:]}
s13 = section("1.3 "); t = tables(s13)[0]; models = []
for r in t[1:]:
    pre = code(r[1])[0]
    for col, letter in ((2, "n"), (3, "i"), (4, "v")):
        for mat in [x.strip() for x in r[col].split(",")]: models.append(f"{pre}{mat}_{letter}")
J["models"] = models
J["material_ko"] = pairs(re.search(r"재질 한국어 이름: (.*)", s13).group(1))
J["style_letter"] = {"n": "nordic", "i": "industrial", "v": "vintage"}
J["surface_materials"] = {}
for r in tables(section("1.4 "))[0][1:]:
    J["surface_materials"][{"바닥": "floor", "벽": "wall", "천장": "ceiling"}[r[0]]] = pairs(r[1])
J["colors"] = pairs(section("1.5 ").strip().splitlines()[0])
J["near"] = {code(r[0])[0]: r[1] for r in tables(section("1.6 "))[0][1:]}
J["area_types"] = {code(r[0])[0]: r[1] for r in tables(section("1.7 "))[0][1:]}
s18 = section("1.8 ")
J["styles"] = pairs(re.search(r"스타일: (.*)", s18).group(1).replace("`recommend` (스타일을 말하지 않음)", "`recommend` 추천"))
J["mods"] = pairs(re.search(r"\(7\): (.*)", s18).group(1))
s19 = section("1.9 ")
J["fixtures"] = pairs(re.search(r"부착물 \(6\): (.*?)\. A\.X", s19).group(1))
J["fixtures"]["speaker"] = "스피커"  # VL 결과 fixtures는 speaker 포함 7종 (1.9)
J["ops"] = {code(r[0])[0]: {"name": r[1], "fields": r[2]} for r in tables(section("1.10 "))[0][1:]}
fr = {}
for r in tables(section("1.11 "))[0][1:]:
    c = code(r[0])[0]; msg = r[1]
    if c == "out_of_range":
        groups = re.findall(r"\(([^)]+)\) ([^()]+)", msg)
        fr[c] = {g: [x.strip() for x in m.split(" / ")] for g, m in groups}
    else: fr[c] = msg
J["failure_reasons"] = fr
s112 = section("1.12 "); tt = tables(s112)
J["warnings_space"] = {code(r[0])[0]: r[1] for r in tt[0][1:]}
J["warnings_acoustic"] = {code(r[0])[0]: {"fields": code(r[1]), "message": r[2]} for r in tt[1][1:]}
J["occupancy_ko"] = pairs(re.search(r"\{손님 상태\}: (.*)", s112).group(1))
J["check_items"] = {code(r[0])[0]: {"name": r[1], "statute": r[2]} for r in tables(section("1.13 "))[0][1:]}
s114 = section("1.14 "); rv = {}
for line in s114.splitlines():
    m = re.match(r"- ([a-z_.]+) [^:]+: (.*)", line)
    if m: rv[m.group(1)] = pairs(m.group(2))
J["requirement_values"] = rv
J["reject_kinds"] = pairs(re.search(r"^- (`demolish`.*)$", section("1.15 "), re.M).group(1).replace(" (V1.3에서 추가)", ""))
# v1.7: 요구사항 단계 되묻기 고정 질문·선택지 (2.4), 이동 거리 (2.3)
J["purpose_clarify"] = {"order": [], "fields": {}}
for r in tables(section("2.4 "))[0][1:]:
    f = code(r[1])[0]; J["purpose_clarify"]["order"].append(f)
    J["purpose_clarify"]["fields"][f] = {"question": r[2], "options": [x.strip() for x in r[3].split(",")]}
mv = re.search(r'"조금" ([\d.]+), "많이" ([\d.]+)', section("2.3 "))
J["move_offsets_m"] = {"조금": float(mv.group(1)), "많이": float(mv.group(2))}
s31 = section("3.1 "); J["forbidden"] = [x.strip() for x in s31.strip().splitlines()[0].split(":", 1)[1].split(",")]
J["fixed_sentences"] = {r[0]: r[1] for r in tables(section("3.2 "))[0][1:]}
rs = {}
for line in section("3.3 ").splitlines():
    m = re.match(r"- .*\(`([a-z_]+)`\): (.*)", line)
    if m: rs[m.group(1)] = [x.strip() for x in m.group(2).split(" / ")]
J["reject_sentences"] = rs
s34 = section("3.4 ")
J["confirm_question"] = {"format": re.search(r'"(\{위치\}[^"]+)"', s34).group(1), "conf_below": 0.5, "views_below": 3}
assert len(J["models"]) == 56, len(J["models"])
json.dump(J, open(dst, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
print({k: (len(v) if isinstance(v, (dict, list)) else v) for k, v in J.items()})
