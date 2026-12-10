"""#94 예시: run8a + 안전장치로 수정·요구사항 예시를 만들고 정답과 비교 (12.10)
실행: llama-server(run8a, 포트 8080)를 띄운 뒤 python run_samples.py → jsonl 2개와 summary.json"""
import json, sys, os
OUT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(OUT, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "members", "yappang", "ax", "client"))
from ax_client import AXClient
SPEC = os.path.join(REPO, "docs", "id_spec", "cafepreset_id_spec.json")
ax = AXClient("http://127.0.0.1:8080", SPEC)

OBJS = [("counter_0", "카운터"), ("showcase_0", "쇼케이스"), ("table_2_0", "2인 테이블, 창가"), ("table_2_1", "2인 테이블, 창가"),
        ("table_2_2", "2인 테이블, 안쪽"), ("table_2_3", "2인 테이블, 입구"), ("table_4_0", "4인 테이블, 안쪽"), ("table_4_1", "4인 테이블, 기둥 옆"),
        ("sofa_0", "2인 패브릭 소파, 안쪽"), ("bar_table_0", "바 테이블, 창가"), ("plant_0", "화분, 입구"), ("partition_0", "가벽, 안쪽")]
SYS = lambda sel: ax.sys_modify("white_minimal", 24, OBJS, sel)

def op(o, **k): return dict(op=o, **k)
# (대화 id, [(사장님 말, 선택한 물체, 정답 final 또는 검사 함수, 메모)])
MOD = [
 ("m01", [("선택한 테이블 오른쪽으로 조금 옮겨줘", "table_2_3", {"intent": "modify", "ops": [op("move", target="table_2_3", dx=0.3, dy=0)]}, "")]),
 ("m02", [("이거 안쪽으로 50cm 밀어 줘", "table_4_1", {"intent": "modify", "ops": [op("move", target="table_4_1", dx=0, dy=0.5)]}, "")]),
 ("m03", [("소파 입구 쪽으로 많이 옮겨 줘", None, {"intent": "modify", "ops": [op("move", target="sofa_0", dx=0, dy=-1.0)]}, "입구 쪽 = -dy")]),
 ("m04", [("선택한 거 왼쪽으로 옮겨 줘", "plant_0", {"intent": "modify", "ops": [op("move", target="plant_0", dx=-0.3, dy=0)]}, "거리 없음 → 0.3 (안전장치)")]),
 ("m05", [("카운터 창가 쪽으로 옮겨 줘", None, "reject", "고정 물체 → 거절")]),
 ("m06", [("좌석 좀 늘려 줘", None, {"intent": "modify", "ops": [op("set_seats", delta="+")]}, "")]),
 ("m07", [("좌석 4석 줄여 줘", None, {"intent": "modify", "ops": [op("set_seats", delta=-4)]}, "")]),
 ("m08", [("스타일을 모던으로 바꿔 줘", None, {"intent": "modify", "ops": [op("set_style", value="modern")]}, "")]),
 ("m09", [("좀 더 아늑하게 해 줘", None, {"intent": "modify", "ops": [op("set_style", mods=["cozier"])]}, "")]),
 ("m10", [("창가에 2인 테이블 두 개 더 놔 줘", None, {"intent": "modify", "ops": [op("add", type="table_2", count=2, near="window")]}, "")]),
 ("m11", [("선택한 가벽 치워 줘", "partition_0", {"intent": "modify", "ops": [op("remove", target="partition_0")]}, "")]),
 ("m12", [("화분 없애 줘", None, {"intent": "modify", "ops": [op("remove", target="plant_0")]}, "")]),
 ("m13", [("소파를 가죽 소파로 바꿔 줘", None, "replace_sofa", "교체 모델은 명세 54개 안이면 맞음")]),
 ("m14", [("바닥을 원목으로 바꿔 줘", None, {"intent": "modify", "ops": [op("set_material", target="floor", value="floor_wood")]}, "")]),
 ("m15", [("테이블 좀 옮겨 줘", None, "clarify", "대상이 여럿 → 되묻기")]),
 ("m16", [("이거 좀 저쪽으로", "table_2_2", "clarify", "방향 없음 → 되묻기")]),
 ("m17", [("창가 테이블 하나 빼 줘", None, "clarify_or_remove_window", "창가 2인 테이블 2개 → 되묻기, 또는 그중 하나 치우기")]),
 ("m18", [("좌석 30석으로 맞춰 줘", None, {"intent": "modify", "ops": [op("set_seats", delta=6)]}, "현재 24 → +6 (새 규칙, run8a는 아직 학습 안 함)")]),
 ("m19", [("커피머신 오른쪽으로 옮겨 줘", None, "reject", "장비 → 거절 (명세 v2.2)")]),
 # 멀티턴
 ("m20", [("소파 옮겨 줘", None, "clarify", "방향·거리 없음 → 되묻기"),
          ("안쪽으로", None, {"intent": "modify", "ops": [op("move", target="sofa_0", dx=0, dy=0.3)]}, "되묻기 뒤 방향만 → 0.3")]),
 ("m21", [("테이블 하나 치워 줘", None, "clarify", "대상 여럿 → 되묻기"),
          ("table_2_3", None, {"intent": "modify", "ops": [op("remove", target="table_2_3")]}, "선택지 답")]),
 ("m22", [("선택한 거 오른쪽으로 1m 옮겨 줘", "table_4_0", {"intent": "modify", "ops": [op("move", target="table_4_0", dx=1.0, dy=0)]}, ""),
          ("조금만 더", "table_4_0", {"intent": "modify", "ops": [op("move", target="table_4_0", dx=0.3, dy=0)]}, "앞 턴 방향 이어 받기")]),
 ("m23", [("더 밝게 해 줘", None, "brighter", "set_light brighter 또는 mods brighter 둘 다 맞음"),
          ("그리고 좌석 2석 늘려 줘", None, {"intent": "modify", "ops": [op("set_seats", delta=2)]}, "")]),
]

def same(a, b):
    if isinstance(a, dict) and isinstance(b, dict): return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list): return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool): return abs(a - b) < 1e-6
    return a == b

def judge(exp, f):
    if not isinstance(f, dict): return False
    if isinstance(exp, dict): return same(exp, f)
    ops = f.get("ops", [])
    if exp in ("reject", "clarify"): return f.get("intent") == exp
    if exp == "replace_sofa": return f.get("intent") == "modify" and len(ops) == 1 and ops[0].get("op") == "replace" and ops[0].get("target") == "sofa_0" and "leather" in str(ops[0].get("with"))
    if exp == "clarify_or_remove_window": return f.get("intent") == "clarify" or (len(ops) == 1 and ops[0] in ({"op": "remove", "target": "table_2_0"}, {"op": "remove", "target": "table_2_1"}))
    if exp == "brighter": return len(ops) == 1 and (ops[0] == {"op": "set_light", "level": "brighter"} or ops[0] == {"op": "set_style", "mods": ["brighter"]})
    return False

def run_mod():
    rows, n_ok, n_bad_json, n_raw_bad_json = [], 0, 0, 0
    for cid, turns in MOD:
        hist = []
        for i, (u, sel, exp, note) in enumerate(turns, 1):
            r = ax.ask(SYS(sel), hist, u); hist = r["history"]
            try: json.loads(r["raw"]); raw_ok = True
            except Exception: raw_ok = False
            ok = judge(exp, r["final"])
            n_ok += ok; n_bad_json += not isinstance(r["final"], dict); n_raw_bad_json += not raw_ok
            rows.append({"id": f"{cid}_t{i}", "turn": i, "user": u, "selected_id": sel, "ax_output": r["final"], "correct": ok,
                         "note": note if ok or not note else note, "raw_changed_by_postcheck": r["changed"], "postcheck_notes": r["notes"], "ms": r["ms"]})
    return rows, n_ok, n_bad_json, n_raw_bad_json

# 요구사항: (말, 정답 purpose 일부) — 정답에 적은 항목만 비교
SPACE = ax.sys_requirements("전용 72㎡(폭 6m×깊이 12m), 천장 3.2m, 전면 유리, 기둥 1개")
REQ = [
 ("역 앞이라 직장인들이 아침에 테이크아웃 커피 많이 사 가요. 저가로 20석 정도요", dict(customer="office_worker", stay="takeout", menu=["coffee"], peak=["morning"], price="low", extras=[])),
 ("대학가라 학생들이 노트북 들고 오래 공부하다 가요. 커피랑 디저트, 중가, 30석", dict(customer="student", stay="long_work", menu=["coffee", "dessert"], price="mid", extras=[])),
 ("동네 주민들이 오후에 수다 떨러 오는 곳이요. 베이커리 같이 하고 중가로 24석", dict(customer="local", stay="meeting", menu=["bakery"], peak=["afternoon"], price="mid", extras=[])),
 ("관광객이 사진 찍으러 많이 와요. 포토존 꼭 있었으면 하고 디저트 즐기러 오는 곳, 프리미엄 40석", dict(customer="tourist", stay="dessert", menu=["dessert"], price="premium", extras=["photo_zone"])),
 ("직접 로스팅하는 스페셜티 카페요. 직장인 손님, 커피 맛보며 대화, 프리미엄, 20석", dict(customer="office_worker", stay="meeting", menu=["coffee"], price="premium", extras=["roasting"])),
 ("가족 손님이 주말 점심에 브런치 먹으러 와요. 8명 앉는 큰 테이블 하나 있으면 좋겠고 중가 36석", "clarify"),  # 머무는 방식 말 없음 → stay 되묻기 (명세 2.4)
 ("강아지 데리고 오는 손님이 많아요. 반려동물 동반 카페로 만남 위주, 중가 20석", dict(customer="other", stay="meeting", price="mid", extras=["pet"])),
 ("저녁에는 와인도 팔고 데이트 손님 위주예요. 프리미엄으로 16석", "clarify"),  # 데이트 손님 = stay, customer 빈 값 → 되묻기 (명세 2.4)
 ("직장인들이 저녁에 와인 한잔하며 대화하러 와요. 프리미엄 16석", dict(customer="office_worker", stay="meeting", menu=["alcohol"], peak=["evening"], price="premium")),
 ("가족 손님이 주말 점심에 브런치 먹으며 대화하러 와요. 8명 앉는 큰 테이블 하나 있으면 좋겠고 중가 36석", dict(customer="family", stay="meeting", menu=["brunch"], peak=["lunch"], price="mid", extras=["large_table"])),
 ("점심 먹고 들르는 직장인들이 많아요. 테이크아웃 위주 저가 12석", dict(customer="office_worker", stay="takeout", peak=["lunch"], price="low")),
 ("학생 손님, 작업하러 오래 있고 저가, 50석 이상", dict(customer="student", stay="long_work", price="low")),
 ("커피 맛있는 카페 하고 싶어요", "clarify"),
 ("직장인 손님이 많을 것 같아요", "clarify"),
]
FIELDS = ["customer", "stay", "menu", "peak", "price", "extras"]

def run_req():
    rows, stat = [], {f: [0, 0] for f in FIELDS}
    n_ok = n_bad = 0
    for i, (u, exp) in enumerate(REQ, 1):
        r = ax.ask(SPACE, [], u); f = r["final"]
        n_bad += not isinstance(f, dict)
        if exp == "clarify":
            ok = isinstance(f, dict) and f.get("intent") == "clarify"; fields = {}
        else:
            p = f.get("purpose", {}) if isinstance(f, dict) and f.get("intent") == "requirements" else {}
            fields = {}
            for k, v in exp.items():
                got = p.get(k)
                good = sorted(got) == sorted(v) if isinstance(v, list) and isinstance(got, list) else got == v
                fields[k] = good; stat[k][0] += good; stat[k][1] += 1
            ok = bool(p) and all(fields.values())
        n_ok += ok
        rows.append({"id": f"r{i:02d}", "user": u, "ax_output": f, "correct": ok, "field_correct": fields,
                     "note": "" if ok else "틀린 항목: " + ", ".join(k for k, g in fields.items() if not g) if fields else ("" if ok else "되묻기가 아님")})
    return rows, n_ok, n_bad, stat

if __name__ == "__main__":
    assert ax.health(), "llama-server 없음"
    mrows, mok, mbad, mrawbad = run_mod()
    rrows, rok, rbad, stat = run_req()
    for name, rows in (("ax_modify_samples.jsonl", mrows), ("ax_requirements_samples.jsonl", rrows)):
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as fp:
            for r in rows: fp.write(json.dumps(r, ensure_ascii=False) + "\n")
    summary = {"modify": {"total": len(mrows), "correct": mok, "json_broken_final": mbad, "json_broken_raw": mrawbad},
               "requirements": {"total": len(rrows), "correct": rok, "json_broken_final": rbad,
                                "field": {k: f"{a}/{b}" for k, (a, b) in stat.items()}}}
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    for r in mrows + rrows:
        if not r["correct"]: print("X", r["id"], r["user"], json.dumps(r["ax_output"], ensure_ascii=False), r.get("note"))
