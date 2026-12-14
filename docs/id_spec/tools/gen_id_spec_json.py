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
    for col, letter in ((2, "w"), (3, "i"), (4, "m")):  # v2.0: n·i·v → w·i·m
        for mat in [x.strip() for x in r[col].split(",")]: models.append(f"{pre}{mat}_{letter}")
J["models"] = models
J["material_ko"] = pairs(re.search(r"재질 한국어 이름: (.*)", s13).group(1))
J["style_letter"] = {"w": "white_minimal", "i": "vintage_industrial", "m": "modern"}  # v2.0
J["surface_materials"] = {}
for r in tables(section("1.4 "))[0][1:]:
    J["surface_materials"][{"바닥": "floor", "벽": "wall", "천장": "ceiling"}[r[0]]] = pairs(r[1])
J["legacy_ids"] = dict(re.findall(r"`([a-z_0-9]+)` → `([a-z_0-9]+)`", "\n".join(l for l in md.splitlines() if l.startswith("- 옛 값"))))  # v1.10: 옛 ID → 새 ID (받는 쪽이 바꿔 읽음). v2.0: 문서 전체의 "- 옛 값" 줄
J["legacy_ids"].update({code(r[0])[0]: code(r[1])[0] for r in tables(section("1.16 "))[0][1:]})  # v2.0 옛 모델 ID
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
# v1.7: 요구사항 단계 되묻기 고정 질문·선택지 (2.4), 이동 거리 (2.3). v1.9: seats·다시 묻기·규칙
s24 = section("2.4 ")
line = lambda s, label: re.search(r"^- " + re.escape(label) + r": (.*)$", s, re.M).group(1).strip()
J["purpose_clarify"] = {"order": [], "fields": {}}
for r in tables(s24)[0][1:]:
    f = code(r[1])[0]; J["purpose_clarify"]["order"].append(f)
    J["purpose_clarify"]["fields"][f] = {"question": r[2], "options": [x.strip() for x in r[3].split(",")]}
J["purpose_clarify"]["fields"]["seats"]["question_retry"] = line(s24, "`seats` 다시 묻기 (`question_retry`)")
J["purpose_clarify"]["fields"]["seats"]["rules"] = line(s24, "`seats` 답 규칙")
J["purpose_clarify"]["rules"] = line(s24, "되묻기 규칙")
if len(tables(s24)) > 1:  # v2.3: 스타일 되묻기 (order 밖)
    r = tables(s24)[1][1]
    J["purpose_clarify"]["fields"][code(r[0])[0]] = {"question": r[1], "options": [x.strip() for x in r[2].split(",")], "rules": line(s24, "`style` 되묻기 규칙")}
s23 = section("2.3 ")
mv = re.search(r'"조금" ([\d.]+), "많이" ([\d.]+)', s23)
J["move_offsets_m"] = {"조금": float(mv.group(1)), "많이": float(mv.group(2))}
rows23 = {r[0]: r[1] for r in tables(s23)[0][1:]}
k = next(x for x in rows23 if "`move_numeric`" in x)
J["move_numeric"] = {"unit": "m", "step": 0.1, "rule": rows23[k]}
k = next(x for x in rows23 if "`move_default`" in x)
J["move_default"] = {"value": float(re.search(r"`move_default` ([\d.]+)", k).group(1)), "rule": rows23[k]}
# v1.9: 머무는 방식 단서 (2.5), 용어 설명 답 (2.6), 점검 설명 문장 틀 (2.7)
s25 = section("2.5 ")
J["stay_rules"] = {r[0]: code(r[1])[0] for r in tables(s25)[0][1:]}
J["stay_rules"]["note"] = line(s25, "단서 규칙")
s26 = section("2.6 "); t26 = tables(s26)
J["answer_topics"] = {"_rule": line(s26, "답 규칙")}
J["answer_topics"].update({code(r[0])[0]: r[1] for r in t26[0][1:]})
J["missing_ko"] = {code(r[0])[0]: r[1] for r in t26[1][1:]}
if re.search(r"^### 2\.8 ", md, re.M):  # v2.3: 붐비는 때·목표 좌석·되돌리기
    J["peak_rules"] = {code(r[0])[0]: r[1] for r in tables(section("2.8 "))[0][1:]}
    s29 = section("2.9 ")
    J["seats_target"] = {"rule": line(s29, "목표 좌석 규칙"), "computed_by": "postcheck",
                         "example": {"현재": 19, "말": "좌석 24석으로 해 줘", "ops": [{"op": "set_seats", "delta": 5}]}}
    J["revert_rules"] = {code(r[0])[0]: r[1] for r in tables(section("2.10 "))[0][1:]}
s31 = section("3.1 "); J["forbidden"] = [x.strip() for x in s31.strip().splitlines()[0].split(":", 1)[1].split(",")]
J["fixed_sentences"] = {r[0]: r[1] for r in tables(section("3.2 "))[0][1:]}
s27 = section("2.7 "); t27 = tables(s27); fs = J["fixed_sentences"]
et = {"_rule": line(s27, "틀 규칙")}
for r in t27[0][1:]:
    et[{"영업 신고 (상태 무관)": "영업 신고"}.get(r[0], r[0])] = r[1]
et["parking"] = " " + fs["부설주차장 안내"]
et["clause"] = " " + re.search(r"조문 문장: `([^`]+)`", s27).group(1)  # v2.1
et["guide"] = {r[0]: r[1] for r in t27[1][1:]}
J["explain_templates"] = {k: et[k] for k in ("_rule", "확인됨", "확인 필요", "clause", "parking", "guide", "영업 신고")}
rs = {}
for ln in section("3.3 ").splitlines():
    m = re.match(r"- .*\(`([a-z_]+)`\): (.*)", ln)
    if m: rs[m.group(1)] = [x.strip() for x in m.group(2).split(" / ")]
t33 = tables(section("3.3 "))
if t33: rs["fixed_object"] = {code(r[0])[0]: r[1] for r in t33[0][1:]}  # v1.9 물체별 한 문장
J["reject_sentences"] = rs
if re.search(r"^### 3\.6 ", md, re.M):  # v2.2
    J["error_sentences"] = {code(r[0])[0]: r[2] for r in tables(section("3.6 "))[0][1:]}
    J["step_sentences"] = {code(r[0])[0]: r[1] for r in tables(section("3.7 "))[0][1:]}
if re.search(r"^### 3\.8 ", md, re.M):  # v2.3
    J["postcheck_clarify"] = {code(r[0])[0]: r[1] for r in tables(section("3.8 "))[0][1:]}
    J["notice_sentences"] = {code(r[0])[0]: r[1] for r in tables(section("3.9 "))[0][1:]}
s34 = section("3.4 ")
J["confirm_question"] = {"format": re.search(r'"(\{위치\}[^"]+)"', s34).group(1), "conf_below": 0.5, "views_below": 3}
assert len(J["models"]) == 54, len(J["models"])  # v2.0
assert all(v in J["models"] or v in J["styles"] or v in sum((list(x) for x in J["surface_materials"].values()), []) for v in J["legacy_ids"].values()), "legacy_ids 새 ID가 목록에 없음"
json.dump(J, open(dst, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
print({k: (len(v) if isinstance(v, (dict, list)) else v) for k, v in J.items()})
