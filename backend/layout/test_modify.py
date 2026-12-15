"""수정 명령 실행 시험: 추천 3안 → 후보 하나에 명령을 여러 턴 적용 → 형식·규칙 검사 (validate_space.py)."""
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # 3D 보기 Python 도 같은 폴더
import layout  # noqa: E402
import modify  # noqa: E402
import synth_to_space  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
VALIDATE = HERE.parents[1] / "docs" / "schemas" / "space" / "tools" / "validate_space.py"
TURNS = [
    [{"op": "set_seats", "delta": "+"}],
    [{"op": "add", "type": "plant", "count": 2, "near": "window"}, {"op": "set_light", "level": "warmer"}],
    [{"op": "move", "target": "COUNTER", "dx": 0.3, "dy": 0}],
    [{"op": "remove", "target": "FIRST"}, {"op": "resize", "target": "TABLE", "scale": 1.5}, {"op": "resize", "target": "TABLE", "scale": 0.8}],
    [{"op": "move", "target": "TABLE", "dx": 0, "dy": 0.3}, {"op": "set_color", "target": "wall", "value": "sage_green"}],
    [{"op": "set_style", "value": "modern"}, {"op": "set_zone_target", "zone": "window_area", "level": "quieter"}],
    [{"op": "set_seats", "delta": -4}, {"op": "set_material", "target": "wall", "value": "wall_glass"}],
]


def fill(turn, cand):
    items = [f for f in cand["furniture"] if f["type"] not in ("counter", "showcase")]
    tables = [f for f in items if f["type"] in ("table_2", "table_4")]
    out = []
    for o in turn:
        o = dict(o)
        if o.get("target") == "COUNTER":
            o["target"] = next(f["id"] for f in cand["furniture"] if f["type"] == "counter")
        elif o.get("target") == "FIRST":
            o["target"] = items[0]["id"]
        elif o.get("target") == "TABLE":
            o["target"] = tables[-1]["id"] if tables else items[-1]["id"]
        out.append(o)
    return out


def main(sid):
    spec = json.loads((pathlib.Path("D:/cafe-preset/final/render/v2/spec") / f"{sid}.json").read_text(encoding="utf-8"))
    space, cands, notes = layout.make_candidates(synth_to_space.convert(spec), {"style": "recommend", "purpose": {}, "seats": None})
    for n in notes:
        print(" ", n)
    cand = cands[1]
    out = pathlib.Path("D:/cafe-preset/tmp/modify_test") / sid
    out.mkdir(parents=True, exist_ok=True)
    bad = 0
    for i, turn in enumerate(TURNS, 1):
        ops = fill(turn, cand)
        space, cand, res = modify.apply(space, cand, ops)
        (out / "space.json").write_text(json.dumps(space, ensure_ascii=False), encoding="utf-8")
        (out / "cand.json").write_text(json.dumps(cand, ensure_ascii=False), encoding="utf-8")
        (out / "res.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        v = subprocess.run([sys.executable, str(VALIDATE), str(out / "space.json"), str(out / "cand.json"), "--result", str(out / "res.json")],
                           capture_output=True, text=True, encoding="utf-8")
        ok = v.returncode == 0
        bad += not ok
        print(f"턴 {i}: {res['status']} rev {res['new_revision']} ver {res['new_version']} 좌석 {res['changed']['seats']} "
              f"적용 {[a['op'] for a in res['applied']]} 실패 {[(f['op'], f['reason']) for f in res['failed']]} "
              f"안내 {res['notices']} 검사 {'통과' if ok else 'X'}")
        if not ok:
            print((v.stdout + v.stderr)[-1500:])
    return bad


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(sum(main(s) for s in (sys.argv[1:] or ["synth_01092"])))
