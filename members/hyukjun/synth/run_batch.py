"""seed 범위를 차례로: 설계도 → Blender 렌더(mp4) → 정답 파일. 시간·용량을 timing.csv에 기록
사용: python run_batch.py <시작 seed> <끝 seed(포함 안 함)> [--out C:/Users/user/data/synth] [--blender 경로]
실패한 장면은 건너뛰고 failed.txt에 남김
"""
import argparse
import csv
import json
import os
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).parent
ap = argparse.ArgumentParser()
ap.add_argument("start", type=int)
ap.add_argument("end", type=int)
ap.add_argument("--out", default=os.environ.get("SYNTH_ROOT", "C:/Users/user/data/synth"))
ap.add_argument("--blender", default=os.environ.get("BLENDER", "C:/Users/user/tools/blender-4.2.3-windows-x64/blender.exe"))
ap.add_argument("--tex-ratio", type=float, default=1.0, help="질감을 쓸 장면 비율 (0~1, --textures 와 함께)")
ap.add_argument("--real-mats", action="store_true", help="v1.2: 재질 비율을 실사 라벨 분포로")
ap.add_argument("--textures", help="v1.2: 실제 사진 질감 폴더 (예: D:/cafe-preset/assets/textures). 없으면 v1.1 절차적 재질")
ap.add_argument("--min-free-gb", type=float, default=5.0, help="남은 디스크가 이보다 작으면 멈춤")
ap.add_argument("--v2", action="store_true", help="v2 설계도 (ㄱ자·모서리 상가·창·벽 기둥)")
ap.add_argument("--partitions", action="store_true", help="v2.1: 방 안 가벽 1~2개 (--v2 와 함께)")
ap.add_argument("--timing", default="timing.csv", help="시간 기록 파일 이름 (두 개 동시에 돌릴 때 따로)")
a = ap.parse_args()
import shutil
if os.name == "nt":  # 이 프로그램이 도는 동안만 절전 막기 (윈도우 설정은 그대로)
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
root = pathlib.Path(a.out)
for d in ("spec", "video", "logs"):
    (root / d).mkdir(parents=True, exist_ok=True)
log_csv = root / a.timing
new = not log_csv.exists()
with open(log_csv, "a", newline="", encoding="utf-8") as fcsv:
    wr = csv.writer(fcsv)
    if new:
        wr.writerow(["store_id", "frames", "furnished", "objects", "w", "d", "h", "spec_s", "render_s", "label_s", "total_s", "video_mb", "ok"])
    for seed in range(a.start, a.end):
        free_gb = shutil.disk_usage(root).free / 2**30
        if free_gb < a.min_free_gb:
            print(f"[stop] 디스크 남은 공간 {free_gb:.1f}GB < {a.min_free_gb}GB, seed {seed}에서 멈춤", flush=True)
            open(root / "stopped.txt", "w", encoding="utf-8").write(f"disk {free_gb:.1f}GB at seed {seed}\n")
            break
        sid = f"synth_{seed:05d}"
        if (root / "video" / f"{sid}.mp4").exists() and (root / "layout" / f"{sid}.txt").exists():
            continue  # 이미 만든 장면은 건너뜀 (다시 시작해도 이어서)
        spec_p, vid_p = root / "spec" / f"{sid}.json", root / "video" / f"{sid}.mp4"
        t0 = time.time()
        subprocess.run([sys.executable, str(HERE / "gen_spec.py"), str(seed), str(spec_p)] + (["--v2"] if a.v2 else []) + (["--real-mats"] if a.real_mats else []) + (["--partitions"] if a.partitions else []), check=True)
        t1 = time.time()
        if a.partitions and not json.load(open(spec_p, encoding="utf-8")).get("inner_walls"):
            spec_p.unlink()  # 가벽 장면만 모을 때: 방이 좁아 가벽을 못 놓은 seed는 건너뜀
            print(f"{sid} 가벽 없음 → 건너뜀", flush=True)
            continue
        with open(root / "logs" / f"{sid}.log", "w", encoding="utf-8") as lf:
            r = subprocess.run([a.blender, "-b", "--factory-startup", "-P", str(HERE / "build_scene.py"), "--", str(spec_p), str(vid_p)] + (["--textures", a.textures, "--tex-ratio", str(a.tex_ratio)] if a.textures else []),
                               stdout=lf, stderr=subprocess.STDOUT)
        t2 = time.time()
        ok = r.returncode == 0 and vid_p.exists()
        if ok:
            subprocess.run([sys.executable, str(HERE / "export_labels.py"), str(spec_p), str(root)], check=True)
        else:
            open(root / "failed.txt", "a").write(sid + "\n")
        t3 = time.time()
        spec = json.load(open(spec_p, encoding="utf-8"))
        wr.writerow([sid, len(spec["camera"]["frames"]), spec["furnished"], len(spec["objects"]), spec["room"]["w"], spec["room"]["d"], spec["room"]["h"],
                     round(t1 - t0, 1), round(t2 - t1, 1), round(t3 - t2, 1), round(t3 - t0, 1),
                     round(vid_p.stat().st_size / 2**20, 2) if ok else 0, ok])
        fcsv.flush()
        print(f"{sid} render {t2 - t1:.0f}s ok={ok}", flush=True)
