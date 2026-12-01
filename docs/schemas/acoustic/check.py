"""④⑤⑥ 파일이 형식에 맞는지 검사한다.

실행: python check.py <파일.json> [...]     (파일 이름이 vl_result, heatmap, acoustic_summary 로 시작)
      python check.py                       이 폴더의 예시 3개 검사
필요: jsonschema
"""
import json
import pathlib
import sys

from jsonschema import Draft202012Validator

HERE = pathlib.Path(__file__).resolve().parent
KINDS = ("vl_result", "heatmap", "acoustic_summary")


def extra_checks(kind, data):
    """형식 정의만으로는 확인할 수 없는 것"""
    problems = []
    if kind == "vl_result":
        surfaces = data["surfaces"]
        for key in ("floor", "ceiling"):
            if (surfaces[key] is None) != (surfaces[f"{key}_conf"] is None):
                problems.append(f"surfaces: {key} 와 {key}_conf 는 함께 null 이거나 함께 값이 있어야 함")
        for key in ("walls", "fixtures"):
            ids = [item["id"] for item in data[key]]
            problems += [f"{key}: id 가 겹침 {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
        for item in data["fixtures"]:
            if item["id"].rsplit("_", 1)[0] != item["type"]:
                problems.append(f"{item['id']}: id 와 type '{item['type']}' 이 다름")
            if item["views"] > item["visible"]:
                problems.append(f"{item['id']}: views 가 visible 보다 큼")
            elif item["visible"] == 0:
                if item["conf"] is not None:
                    problems.append(f"{item['id']}: visible 이 0 이면 conf 는 null")
            elif item["conf"] is None or abs(item["conf"] - item["views"] / item["visible"]) > 0.01:
                problems.append(f"{item['id']}: conf 가 views ÷ visible 과 다름")
    if kind == "heatmap":
        if len(data["values"]) != data["rows"]:
            problems.append("values 의 행 수가 rows 와 다름")
        if any(len(row) != data["cols"] for row in data["values"]):
            problems.append("values 의 열 수가 cols 와 다름")
        numbers = [v for row in data["values"] for v in row if v is not None]
        if data["min"] > data["max"] or (numbers and (min(numbers) < data["min"] or max(numbers) > data["max"])):
            problems.append("격자 값이 min ~ max 범위를 벗어남")
    if kind == "acoustic_summary" and "seats" in data:
        s = data["seats"]
        if not s["min"] <= s["mean"] <= s["max"]:
            problems.append("seats: min ≤ mean ≤ max 가 아님")
    if kind == "acoustic_summary":
        keys = [(w["code"], w.get("occupancy")) for w in data["warnings"]]
        if len(set(keys)) != len(keys):
            problems.append("warnings: 같은 경고가 겹침")
        for w in data["warnings"]:
            if w["value"] <= w["limit"]:
                problems.append(f"warnings {w['code']}: value 가 limit 보다 크지 않음")
            if w["code"] == "rt60_over":
                if w["value"] != data["rt60"][w["occupancy"]]["mid"] or w["limit"] != data["rt60_limit"]:
                    problems.append(f"warnings rt60_over {w['occupancy']}: rt60 의 mid·rt60_limit 과 다름")
            elif w["value"] != data.get("seats", {}).get("spread"):
                problems.append("warnings seat_spread_over: seats.spread 와 다름")
    return problems


def check(path):
    kind = next((k for k in KINDS if path.name.startswith(k)), None)
    if kind is None:
        return [f"파일 이름이 {', '.join(KINDS)} 로 시작해야 함"]
    schema = json.loads((HERE / f"{kind}.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        return [f"읽을 수 없음: {error}"]
    errors = [f"{'/'.join(map(str, e.absolute_path)) or '(전체)'}: {e.message[:200]}"
              for e in Draft202012Validator(schema).iter_errors(data)]
    return errors or extra_checks(kind, data)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    paths = [pathlib.Path(a) for a in argv] or sorted(HERE.glob("*.example.json"))
    failed = 0
    for path in paths:
        problems = check(path)
        failed += bool(problems)
        print(("통과  " if not problems else "실패  ") + path.name)
        for text in problems[:20]:
            print("   ", text)
    return 1 if failed or not paths else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
