"""밤새 돌리기: 앞의 10장면(0~9)이 끝나길 기다린 뒤 10~999 렌더 → 끝나면 결과요약.txt
멈추는 조건: 1,000장면 완료 또는 디스크 남은 공간 5GB 미만 (run_batch.py가 확인)
사용: pythonw overnight.py   (창 없이 따로 실행)
"""
import csv
import os
import pathlib
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).parent
ROOT = pathlib.Path(os.environ.get("SYNTH_ROOT", "C:/Users/user/data/synth"))
t_start = time.time()
while True:
    rows = list(csv.DictReader(open(ROOT / "timing.csv", encoding="utf-8"))) if (ROOT / "timing.csv").exists() else []
    if any(r["store_id"] == "synth_00009" for r in rows):
        break
    time.sleep(30)
time.sleep(5)
with open(ROOT / "overnight.log", "w", encoding="utf-8") as lf:
    rc = subprocess.run([sys.executable.replace("pythonw", "python"), str(HERE / "run_batch.py"), "10", "1000"],
                        stdout=lf, stderr=subprocess.STDOUT).returncode

rows = list(csv.DictReader(open(ROOT / "timing.csv", encoding="utf-8")))
ok = [r for r in rows if r["ok"] == "True"]
fail = [r for r in rows if r["ok"] != "True"]
rs = [float(r["render_s"]) for r in ok] or [0]
mb = sum(float(r["video_mb"]) for r in ok)
size = sum(p.stat().st_size for p in ROOT.rglob("*") if p.is_file()) / 2**30
free = shutil.disk_usage(ROOT).free / 2**30
stopped = (ROOT / "stopped.txt").read_text(encoding="utf-8").strip() if (ROOT / "stopped.txt").exists() else "없음 (1,000장면까지 진행)"
furn = sum(r["furnished"] == "True" for r in ok)
report = f"""합성 상가 밤샘 렌더링 결과
- 완료: {len(ok)}장면 / 실패: {len(fail)}장면 (failed.txt)
- 가구 있는 장면: {furn} / 빈 매장: {len(ok) - furn}
- 장면당 렌더 시간: 평균 {sum(rs) / len(rs):.0f}초 (최소 {min(rs):.0f}, 최대 {max(rs):.0f})
- 영상 합계: {mb / 1024:.2f}GB, 데이터 폴더 전체: {size:.2f}GB
- 디스크 남은 공간: {free:.1f}GB
- 중간에 멈춤: {stopped}
- 걸린 시간(밤샘 부분): {(time.time() - t_start) / 3600:.1f}시간, run_batch 종료 코드 {rc}
- 위치: {ROOT} (video, spec, layout, cam, logs, timing.csv)
"""
(ROOT / "결과요약.txt").write_text(report, encoding="utf-8")
