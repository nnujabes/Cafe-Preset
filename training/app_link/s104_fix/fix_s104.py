"""S104 입구 문 고치기 (12.14 혁준). 12.14에 받은 S104 폴더를 읽어 고친 폴더를 새로 만듦 (받은 폴더는 안 바꿈).
뒤쪽 창 벽에 잘못 잡힌 문을 빼고, 왼쪽 벽의 진짜 뒷문을 입구로 함. 입구 벽이 바뀌어 좌표가 90° 돌아가므로 점 지도도 같이 돌림.
사용: python fix_s104.py <받은 S104 폴더> <새 상위 폴더>   → <새 상위 폴더>/S104
사진과 사진별 벽 번호는 그대로라 VL 답(answers)은 다시 쓸 수 있음."""
import json, pathlib, shutil, sys
import numpy as np

SHIFT = 10.6  # 새 x = 10.6 – 옛 y, 새 y = 옛 x (m)
here = pathlib.Path(__file__).resolve().parent


def main(src, out):
    src, dst = pathlib.Path(src), pathlib.Path(out) / "S104"
    old = json.loads((src / "S104_space.json").read_text(encoding="utf-8"))
    ent = [(o["wall"], o["offset"]) for o in old["openings"] if o.get("is_entrance")]
    if ent == [("wall_6", 9.713)]: sys.exit("이미 고친 S104예요. 할 일이 없어요.")
    if ent != [("wall_2", 0.675)]: sys.exit(f"12.14에 보낸 S104가 아니에요 (입구 {ent}). 멈춰요.")
    if dst.exists(): sys.exit(f"{dst} 가 이미 있어요. 다른 폴더를 주세요.")
    maps = [f for f in sorted(src.glob("S104_*.npy")) if not f.stem.endswith("_conf")]
    if len(maps) != 28: sys.exit(f"점 지도가 28개여야 하는데 {len(maps)}개예요. 멈춰요.")
    shutil.copytree(src, dst)
    for f in maps:
        p = np.load(f).astype(np.float32); q = p.copy()
        q[..., 0], q[..., 1] = SHIFT - p[..., 1], p[..., 0]
        np.save(dst / f.name, q.astype(np.float16))
    for name in ("S104_space.json", "S104_plan.png"): shutil.copyfile(here / name, dst / name)
    t = json.loads((dst / "transforms.json").read_text(encoding="utf-8"))
    t["note"] = t.get("note", "") + " / 12.14 입구 문 고침 (사람이 확인)"
    (dst / "transforms.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"완료: {dst} · 점 지도 {len(maps)}개, 입구 wall_6 (뒷문)")


if __name__ == "__main__":
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(*sys.argv[1:])
