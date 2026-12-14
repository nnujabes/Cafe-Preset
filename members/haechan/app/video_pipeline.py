"""올린 영상 → 실제 모델 → 매장 폴더. `CAFEPRESET_RECON=real` 일 때만 앱이 씀.

순서: WSL(MASt3R-SLAM 복원 → 정렬 → SpatialLM) → 혁준 vl2_space.py(공간 JSON) → VL(.venv-vl) → <keyframes>/<ID>/
합치기(VL 답 → 공간 JSON)는 pipeline.build_space 가 함.

환경변수: CAFEPRESET_DATA(필수), CAFEPRESET_WSL(배포판, 기본 Ubuntu-24.04),
CAFEPRESET_VL_PYTHON, CAFEPRESET_VL_ADAPTER
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

import pipeline

HERE = Path(__file__).resolve().parent
REPO_ROOT = pipeline.REPO_ROOT
_gpu = threading.Lock()  # GPU 8GB: 한 번에 한 영상


def enabled() -> bool:
    return os.environ.get("CAFEPRESET_RECON") == "real"


def work_root() -> Path:
    data = os.environ.get("CAFEPRESET_DATA")
    if not data:
        raise RuntimeError("CAFEPRESET_DATA 가 없어요")
    return Path(data) / "영상작업"


def _wsl_path(path: Path) -> str:
    p = path.resolve()
    return f"/mnt/{p.drive[0].lower()}{p.as_posix()[2:]}"


def new_store_id() -> str:
    """S901 부터 비어 있는 번호 (S1xx 는 미리 복원한 매장)."""
    used = set()
    for root in (pipeline.keyframes_root(), work_root()):
        if root and root.is_dir():
            used |= {d.name for d in root.iterdir()}
    return next(f"S{n}" for n in range(901, 1000) if f"S{n}" not in used)


def _run(cmd: list[str], log: Path, on_line: Callable[[str], None] | None = None) -> None:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "WSL_UTF8": "1"}
    tail: list[str] = []
    with open(log, "a", encoding="utf-8") as f:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                text=True, encoding="utf-8", errors="replace", env=env)
        for line in proc.stdout:
            f.write(line)
            f.flush()
            tail = (tail + [line.strip()])[-5:]
            if on_line:
                on_line(line.strip())
        if proc.wait() != 0:
            errors = [t for t in tail if t.startswith("ERROR ")]
            raise RuntimeError(errors[-1][6:] if errors else f"{Path(cmd[-1]).name}: {' / '.join(tail[-2:])}")


def _space_script(work: Path) -> Path:
    """혁준 vl2_space.py 는 저장소 위치가 혁준 PC 로 박혀 있어, 경로만 바꾼 사본을 만들어 씀 (원본은 안 고침)."""
    src = (REPO_ROOT / "members" / "hyukjun" / "recon" / "vl2_space.py").read_text(encoding="utf-8")
    for name, sub in (("REPO_C1", "members/hyukjun/c1"), ("REPO_VAL", "docs/schemas/space/tools")):
        src, n = re.subn(rf"(?m)^{name} = .*$", lambda _m: f"{name} = pathlib.Path({str(REPO_ROOT / sub)!r})", src)
        if n != 1:
            raise RuntimeError(f"vl2_space.py 에서 {name} 줄을 못 찾았어요")
    # 벽이 안 닫힌 영상에서 겹친 벽끼리 만든 넓이 0 고리를 방으로 잡아 죽음 (12.11 상가2) → 4㎡ 이하 고리는 버리고 바깥 사각형
    old = "if best is None or A > best[0]: best = (A, poly, set(used))"
    if old not in src:
        raise RuntimeError("vl2_space.py 에서 방 윤곽 줄을 못 찾았어요")
    src = src.replace(old, "if A > 4.0 and (best is None or A > best[0]): best = (A, poly, set(used))")
    # 고리가 없으면 모든 벽이 inner(방 안 칸막이)가 돼 출입구까지 막힌 것으로 계산됨 → 바깥 사각형에 붙은 벽은 외벽으로
    old = 'nb = "inner" if k not in ring else'
    if old not in src or "walls = []\n" not in src:
        raise RuntimeError("vl2_space.py 에서 벽 이웃 줄을 못 찾았어요")
    src = src.replace(old, 'nb = "inner" if (k not in ring if ring else not _on_edge(p1, p2)) else')
    src = src.replace("walls = []\n", (
        "def _on_edge(a, b):\n"
        "    from shapely.geometry import LineString, Point\n"
        "    return any(all(LineString([poly_s[i - 1], poly_s[i]]).distance(Point(q)) < 0.25 for q in (a, b)) for i in range(len(poly_s)))\n"
        "walls = []\n"), 1)
    out = work / "vl2_space_local.py"
    out.write_text(src, encoding="utf-8")
    return out


def run(video: Path, store_id: str, on_step: Callable[[str], None],
        on_progress: Callable[[int], None] = lambda pct: None,
        on_space: Callable[[dict], None] = lambda space: None) -> None:
    """영상 → <keyframes>/<store_id>/. 실패하면 RuntimeError (작업 폴더의 로그는 남김).

    on_progress: 지금 단계의 %(잴 수 있는 VL 만). on_space: 재질을 찾기 전 공간 JSON (3D 를 미리 보여 주려고).
    """
    data = Path(os.environ["CAFEPRESET_DATA"])
    keyframes = pipeline.keyframes_root()
    work = work_root() / store_id
    work.mkdir(parents=True, exist_ok=True)
    log = work / "run.log"
    distro = os.environ.get("CAFEPRESET_WSL", "Ubuntu-24.04")
    vl_python = os.environ.get("CAFEPRESET_VL_PYTHON") or str(data.parents[1] / ".venv-vl" / "Scripts" / "python.exe")
    adapter = os.environ.get("CAFEPRESET_VL_ADAPTER") or str(data / "학습" / "qwen3vl4b_qlora_v2a" / "adapter_final")

    on_step("quality")
    with _gpu:
        script = work / "recon_wsl.sh"
        script.write_bytes((HERE / "recon_wsl.sh").read_bytes().replace(b"\r\n", b"\n"))
        local_video = work / f"input{video.suffix.lower() or '.mp4'}"
        if video != local_video:
            shutil.copyfile(video, local_video)

        def steps(line: str) -> None:
            if line in ("STEP recon", "STEP detect"):
                on_step(line.split()[1])

        _run(["wsl.exe", "-d", distro, "--", "bash", _wsl_path(script), _wsl_path(local_video), store_id,
              _wsl_path(work)], log, steps)

        # 공간 JSON (VL 전). 끝까지 성공해야 매장 목록에 보이게, 작업 폴더에 만든 뒤 옮김
        built = work / "out" / store_id
        _run([sys.executable, str(_space_script(work)), str(work), store_id, str(work / "out")], log)
        if not (built / f"{store_id}_space.json").is_file():
            raise RuntimeError("공간 정리에 실패했어요 (run.log)")

        on_step("vl")
        on_space(json.loads((built / f"{store_id}_space.json").read_text(encoding="utf-8")))

        def answers(line: str) -> None:  # "7/22 S907_0003_m (31초)". 앞 20%는 모델 올리는 시간
            found = re.match(r"(\d+)/(\d+) S", line)
            if found:
                on_progress(20 + 80 * int(found[1]) // int(found[2]))

        _run([sys.executable, str(REPO_ROOT / "members" / "haechan" / "vl" / "스크립트" / "vl_to_space.py"),
              "requests", str(built), "--out", str(built / "requests.jsonl")], log)
        _run([vl_python, str(HERE / "vl_job.py"), str(built), adapter], log, answers)

    keyframes.mkdir(parents=True, exist_ok=True)
    shutil.move(str(built), str(keyframes / store_id))


if __name__ == "__main__":  # 앱 없이 시험: python video_pipeline.py <영상> [ID]
    sid = sys.argv[2] if len(sys.argv) > 2 else new_store_id()
    run(Path(sys.argv[1]), sid, lambda s: print("단계", s, flush=True))
    space, info = pipeline.build_space(sid)
    print(sid, "면적", space["room"]["area_m2"], "물체", len(space["objects"]), "부착물", len(space["fixtures"]),
          "바닥", space["surfaces"]["floor"], "천장", space["surfaces"]["ceiling"])
