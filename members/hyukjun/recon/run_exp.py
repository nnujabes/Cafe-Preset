"""MASt3R-SLAM 경량화 비교용 실행기. main.py는 그대로 두고 불러오기 전에 바꿔 끼운다.

환경 변수
  PREC  fp32 | fp16 | bf16     인코더·디코더를 autocast로 (헤드는 원래 코드가 fp32로 고정)
  RES   512 | 224              입력 해상도 (224는 원래 코드대로 짧은 변 224 후 정사각 중앙 자르기)
  INT8  0 | 1                  인코더·디코더 Linear를 bitsandbytes 8비트로 (fp16 autocast와 함께)
  STATS 결과 json 경로          torch 메모리 최대값을 기록
사용: python run_variant.py --dataset ... --config ... --save-as ... --no-viz
"""
import atexit, json, os, runpy, sys, time
# 12.05: expandable_segments + 뒷단 스레드 → 'device not ready', '!handles_.at(i) INTERNAL ASSERT'(CUDACachingAllocator) 오류
# (2d2e873aa0, 3864514494, 48573f4c95). 기본은 끔, EXPSEG=1이면 예전처럼 켬. torch 불러오기 전에 정해야 함.
# 14:5x 되돌림: 끄면 큰 장면이 3.5배 느려짐(PC2 보고, GPU 꽉 참). 오류의 진짜 원인은 쌓인 고아 프로세스였음 → 기본은 켬, EXPSEG=0일 때만 끔
if os.environ.get("EXPSEG", "1") == "0":
    _ac = [p for p in os.environ.get("PYTORCH_CUDA_ALLOC_CONF", "").split(",") if p and not p.startswith("expandable_segments")]
    if _ac: os.environ["PYTORCH_CUDA_ALLOC_CONF"] = ",".join(_ac)
    else: os.environ.pop("PYTORCH_CUDA_ALLOC_CONF", None)
import torch
# 12.05: os._exit·kill로 끝나면 multiprocessing 자식(Manager 등, 개당 RAM 0.7GB)이 고아로 남아 쌓임(PC1 23개 ≈ 16GB)
# → 끝날 때 자식 프로세스를 직접 정리. SIGTERM(timeout·kill)도 같은 길로.
import signal as _sig
def _kill_children():
    try:
        import multiprocessing as _mp
        for p in _mp.active_children():
            try: p.kill()
            except Exception: pass
    except Exception: pass
    try:
        me = str(os.getpid())
        for d in os.listdir("/proc"):
            if d.isdigit():
                try:
                    with open(f"/proc/{d}/stat") as fh: ppid = fh.read().rsplit(")", 1)[1].split()[1]
                    if ppid == me: os.kill(int(d), 9)
                except Exception: pass
    except Exception: pass
def _on_term(signum, frame):
    print(f"[exp] 신호 {signum} 받음 → 자식 정리 후 종료", flush=True)
    _kill_children(); os._exit(143)
_sig.signal(_sig.SIGTERM, _on_term)
PREC = os.environ.get("PREC", "fp32")
RES = int(os.environ.get("RES", "512"))
INT8 = os.environ.get("INT8", "0") == "1"
BUF = int(os.environ.get("BUF", "0"))      # 키프레임 버퍼 장수 (0 = 원래 512)
HALF = os.environ.get("HALF", "0") == "1"  # 인코더·디코더 가중치를 fp16으로 (헤드는 fp32 유지)
STATS = os.environ.get("STATS")

import mast3r_slam.mast3r_utils as mu
import mast3r_slam.dataloader as dl
import mast3r_slam.frame as fr

# ---- 키프레임 버퍼
if BUF:
    _orig_kf_init = fr.SharedKeyframes.__init__
    def _kf_init(self, manager, h, w, buffer=512, *a, **k):
        _orig_kf_init(self, manager, h, w, BUF, *a, **k)
    fr.SharedKeyframes.__init__ = _kf_init
    _orig_append = fr.SharedKeyframes.append
    def _append(self, frame):
        if len(self) >= self.buffer:
            raise RuntimeError(f"키프레임이 버퍼 {self.buffer}장을 넘음 → BUF를 늘리세요")
        return _orig_append(self, frame)
    fr.SharedKeyframes.append = _append

# ---- torchcodec은 휴대폰 영상의 회전 태그를 무시함 → 태그대로 돌려 줌 (cv2와 같은 방향)
if getattr(dl, "HAS_TORCHCODEC", False):
    import subprocess
    import numpy as np
    _orig_mp4_init = dl.MP4Dataset.__init__
    def _mp4_init(self, dataset_path):
        _orig_mp4_init(self, dataset_path)
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream_side_data=rotation", "-of", "json", str(dataset_path)],
                             capture_output=True, text=True).stdout
        rot = 0
        for s in json.loads(out or "{}").get("streams", []):
            for sd in s.get("side_data_list", []):
                rot = int(sd.get("rotation", 0))
        self._rot_k = (rot // 90) % 4  # -90 → 3 (= rot90 k=-1)
        print(f"[variant] torchcodec, 회전 태그 {rot} → rot90 k={self._rot_k}", flush=True)
    dl.MP4Dataset.__init__ = _mp4_init
    _orig_read = dl.MP4Dataset.read_img
    def _read(self, idx):
        img = _orig_read(self, idx)
        return np.ascontiguousarray(np.rot90(img, self._rot_k)) if self._rot_k else img
    dl.MP4Dataset.read_img = _read

# ---- 빠른 읽기: uint8 상태로 회전·축소(cv2) 뒤 float 변환 (FASTLOAD=1), 다음 프레임 미리 읽기 (PREFETCH=N)
FASTLOAD = os.environ.get("FASTLOAD", "0") == "1"
PREFETCH = int(os.environ.get("PREFETCH", "0"))
if FASTLOAD and getattr(dl, "HAS_TORCHCODEC", False):
    import cv2
    from concurrent.futures import ThreadPoolExecutor

    def _prep(self, idx):
        x = self.decoder[idx * self.stride].permute(1, 2, 0).numpy()  # uint8 h,w,c
        if self._rot_k:
            x = np.rot90(x, self._rot_k)
        H, W = x.shape[:2]
        S = max(H, W)
        if S > self.img_size and self.img_size == 512:  # 원래 _resize_pil_image와 같은 크기
            nw, nh = int(round(W * 512 / S)), int(round(H * 512 / S))
            x = cv2.resize(np.ascontiguousarray(x), (nw, nh), interpolation=getattr(cv2, os.environ.get("RESIZE_INTERP", "INTER_LANCZOS4")))
        return x.astype(np.float32) / 255.0

    def _get_image(self, idx):
        if not hasattr(self, "_pool") and PREFETCH:
            self._pool, self._fut = ThreadPoolExecutor(1), {}
        if PREFETCH:
            f = self._fut.pop(idx, None)
            img = f.result() if f else _prep(self, idx)
            for j in range(idx + 1, min(idx + 1 + PREFETCH, len(self))):
                if j not in self._fut:
                    self._fut[j] = self._pool.submit(_prep, self, j)
        else:
            img = _prep(self, idx)
        self.timestamps.append(idx / self.fps)
        return img
    dl.MP4Dataset.get_image = _get_image

# ---- 해상도
_orig_load_dataset = dl.load_dataset
def load_dataset(path):
    ds = _orig_load_dataset(path)
    ds.img_size = RES
    return ds
dl.load_dataset = load_dataset

# ---- 정밀도 / 8비트
DTYPE = {"fp16": torch.float16, "bf16": torch.bfloat16}.get(PREC)
if INT8 and DTYPE is None:
    DTYPE = torch.float16

def _wrap(fn, dtype):
    def inner(*a, **k):
        with torch.autocast("cuda", dtype=dtype):
            return fn(*a, **k)
    return inner

def _to_int8(module):
    import bitsandbytes as bnb
    n = 0
    for name, child in list(module.named_children()):
        if isinstance(child, torch.nn.Linear):
            q = bnb.nn.Linear8bitLt(child.in_features, child.out_features, bias=child.bias is not None,
                                    has_fp16_weights=False, threshold=6.0)
            q.weight = bnb.nn.Int8Params(child.weight.data.cpu().half(), requires_grad=False, has_fp16_weights=False)
            if child.bias is not None:
                q.bias = torch.nn.Parameter(child.bias.data.cpu().half(), requires_grad=False)
            setattr(module, name, q)
            n += 1
        else:
            n += _to_int8(child)
    return n

_orig_load_mast3r = mu.load_mast3r
def load_mast3r(path=None, device="cuda"):
    if INT8:
        model = _orig_load_mast3r(path, device="cpu")
        n = 0
        for part in ("enc_blocks", "dec_blocks", "dec_blocks2"):
            if hasattr(model, part):
                n += _to_int8(getattr(model, part))
        model = model.to(device)  # Int8Params는 cuda로 옮길 때 양자화됨
        print(f"[variant] int8 Linear {n}개", flush=True)
    else:
        model = _orig_load_mast3r(path, device=device)
    if HALF:
        model.half()
        for name in ("downstream_head1", "downstream_head2"):  # 원래 코드가 헤드를 fp32로 부름
            if hasattr(model, name):
                getattr(model, name).float()
    dtype = DTYPE or (torch.float16 if HALF else None)
    if dtype is not None:
        enc = _wrap(model._encode_image, dtype)
        def enc_fp32(*a, **k):  # 키프레임 버퍼·검색 모델은 fp32라 특징을 fp32로 돌려줌
            feat, pos, x = enc(*a, **k)
            return feat.float(), pos, x
        model._encode_image = enc_fp32
        model._decoder = _wrap(model._decoder, dtype)
    print(f"[variant] PREC={PREC} RES={RES} INT8={INT8} BUF={BUF or 512} HALF={HALF}", flush=True)
    return model
mu.load_mast3r = load_mast3r

T0 = time.time()
@atexit.register
def _stats():
    if STATS and torch.cuda.is_available():
        json.dump({"torch_max_allocated_mib": round(torch.cuda.max_memory_allocated() / 2**20),
                   "torch_max_reserved_mib": round(torch.cuda.max_memory_reserved() / 2**20),
                   "wall_s": round(time.time() - T0, 1)}, open(STATS, "w"))

# ==== 실험용 추가 (run_exp.py) ====
# SAVE_CONF=1 : 신뢰도 기준 없이 모든 점을 저장하고 점마다 conf(평균 신뢰도)를 같이 저장 → 기준은 나중에 거름
# N_CONSEC=k  : 새 키프레임을 앞 k개 키프레임과 연결 (원래 1)
import numpy as np
import mast3r_slam.evaluate as ev
from plyfile import PlyData, PlyElement
from mast3r_slam.config import config as _cfg
if os.environ.get("SAVE_CONF", "0") == "1":
    from mast3r_slam.geometry import constrain_points_to_ray
    def save_reconstruction(savedir, filename, keyframes, c_conf_threshold):
        import pathlib
        savedir = pathlib.Path(savedir); savedir.mkdir(exist_ok=True, parents=True)
        P, Cc, Q = [], [], []
        for i in range(len(keyframes)):
            kf = keyframes[i]
            if _cfg["use_calib"]:
                kf.X_canon = constrain_points_to_ray(kf.img_shape.flatten()[:2], kf.X_canon[None], kf.K).squeeze(0)
            P.append(kf.T_WC.act(kf.X_canon).cpu().numpy().reshape(-1, 3))
            Cc.append((kf.uimg.cpu().numpy() * 255).astype(np.uint8).reshape(-1, 3))
            Q.append(kf.get_average_conf().cpu().numpy().astype(np.float32).reshape(-1))
        if os.environ.get("SAVE_KF", "0") == "1":  # 12.09 혁준: VL 2단계용 키프레임마다 점 지도·신뢰도·사진 (txt 줄 순서와 같음)
            kd = savedir / (pathlib.Path(filename).stem + "_kf"); kd.mkdir(exist_ok=True)
            for i in range(len(keyframes)):
                kf = keyframes[i]; im = (kf.uimg.cpu().numpy() * 255).astype(np.uint8); h, w = im.shape[:2]
                np.savez_compressed(kd / f"{i:04d}.npz", pts=P[i].reshape(h, w, 3).astype(np.float32), conf=Q[i].reshape(h, w), img=im, frame_id=int(kf.frame_id))
            print(f"[exp] 키프레임 {len(keyframes)}장 점 지도 저장 → {kd}", flush=True)
        P, Cc, Q = np.concatenate(P), np.concatenate(Cc), np.concatenate(Q)
        a = np.empty(len(P), dtype=[("x", "f4"), ("y", "f4"), ("z", "f4"), ("red", "u1"), ("green", "u1"), ("blue", "u1"), ("conf", "f4")])
        a["x"], a["y"], a["z"] = P.T; a["red"], a["green"], a["blue"] = Cc.T; a["conf"] = Q
        PlyData([PlyElement.describe(a, "vertex")], text=False).write(str(savedir / filename))
        print(f"[exp] 점 {len(P)}개 저장 (conf 포함, 기준 없음)", flush=True)
    ev.save_reconstruction = save_reconstruction
# 12.05: 07ff1c45bb에서 점 저장 뒤 save_keyframes 단계에서 멈춤(두 번) → 키프레임 사진은 안 씀, 건너뜀
def _skip_kf_and_exit(*a, **k):
    # 12.05: 저장 뒤 backend.join()에서도 멈춤(07ff 반복 시험 30분) → 저장이 끝나는 이 지점에서 기록 남기고 바로 종료
    print("[exp] save_keyframes 건너뜀, 바로 종료", flush=True)
    try:
        g = globals()
        if "_stats" in g: g["_stats"]()
        if g.get("ADAPT") and "_adapt_stats" in g: g["_adapt_stats"]()
    finally:
        sys.stdout.flush(); sys.stderr.flush(); _kill_children(); os._exit(0)
ev.save_keyframes = _skip_kf_and_exit
import threading as _th
def _thread_fail(a):
    # 12.05: 뒷단 스레드가 CUDA 오류로 죽으면 앞단이 영원히 기다림(48573f4c95, 25분 멈춤) → 바로 실패로 끝냄
    import traceback; traceback.print_exception(a.exc_type, a.exc_value, a.exc_traceback)
    print(f"[exp] 스레드 {a.thread.name} 오류로 종료", flush=True)
    sys.stdout.flush(); sys.stderr.flush(); _kill_children(); os._exit(3)
_th.excepthook = _thread_fail
# 12.05: 뒷단 스레드에서 'CUDA driver error: device not ready'가 가끔 남(WSL, 스레드 간 오류 상태가 섞이는 것으로 보임)
# → 그 오류일 때만 동기화 후 같은 계산을 다시 시도 (최대 5번). 다른 오류는 그대로 올림.
import mast3r_slam.global_opt as _go
def _retry_nr(fn):
    def w(*a, **k):
        for i in range(5):
            try:
                return fn(*a, **k)
            except RuntimeError as e:
                if "not ready" not in str(e) or i == 4: raise
                print(f"[exp] {fn.__name__}: device not ready → 다시 시도 {i+1}", flush=True)
                time.sleep(0.05); torch.cuda.synchronize()
    return w
for _n in ("solve_GN_rays", "solve_GN_calib", "add_factors"):
    if hasattr(_go.FactorGraph, _n): setattr(_go.FactorGraph, _n, _retry_nr(getattr(_go.FactorGraph, _n)))
N_CONSEC = os.environ.get("N_CONSEC")
# ---- 모델 한 번만 불러 쓰기 (렌즈 추정 + 복원)
_MODEL = {}
_load_once_inner = mu.load_mast3r
def _load_once(path=None, device="cuda"):
    if "m" not in _MODEL:
        _MODEL["m"] = _load_once_inner(path, device=device)
    return _MODEL["m"]
mu.load_mast3r = _load_once

# ---- AUTO_CALIB=1 : 영상에서 초점거리 추정 → --calib 으로 복원 (사장님 폰 렌즈를 몰라도 됨)
def auto_calib(argv, n=10):
    import argparse, yaml, lietorch
    from mast3r_slam.config import load_config
    from mast3r_slam.frame import create_frame
    from mast3r_slam.mast3r_utils import mast3r_inference_mono, resize_img
    from dust3r.post_process import estimate_focal_knowing_depth
    ap = argparse.ArgumentParser(); ap.add_argument("--dataset"); ap.add_argument("--config"); ap.add_argument("--save-as")
    a, _ = ap.parse_known_args(argv)
    load_config(a.config)
    ds = dl.load_dataset(a.dataset)
    model = mu.load_mast3r(device="cuda")
    fs = []
    with torch.no_grad():
        for i in np.linspace(0, len(ds) - 1, n).astype(int):
            img = ds.get_image(int(i))  # MP4 는 시간 목록을 읽으면서 채워서 ds[i] 를 못 씀
            H, W = img.shape[:2]
            fr = create_frame(int(i), img, lietorch.Sim3.Identity(1, device="cuda"), img_size=ds.img_size, device="cuda")
            X, C = mast3r_inference_mono(model, fr)
            h, w = [int(v) for v in fr.img_shape.flatten()[:2]]
            pts = X.float().reshape(1, h, w, 3)
            pp = torch.tensor([[w / 2, h / 2]], device=pts.device, dtype=pts.dtype)
            fs.append(float(estimate_focal_knowing_depth(pts, pp, focal_mode="weiszfeld")))
    f = float(np.median(fs))
    _, (sw, sh, _, _) = resize_img(np.zeros((H, W, 3)), ds.img_size, return_transformation=True)
    F = f * sw  # 원본 픽셀 단위
    hfov = math.degrees(2 * math.atan(W / 2 / F))
    path = f"/tmp/calib_{a.save_as}.yaml"
    yaml.safe_dump({"width": int(W), "height": int(H), "calibration": [F, F, W / 2, H / 2]}, open(path, "w"))
    print(f"[exp] AUTO_CALIB 초점 {F:.1f}px (원본 {W}x{H}, 가로 화각 {hfov:.1f}°), 장별 {[round(x * sw) for x in fs]}", flush=True)
    if STATS:
        json.dump({"focal_px": F, "W": W, "H": H, "hfov_deg": hfov, "votes": [x * sw for x in fs]}, open(STATS + ".calib.json", "w"))
    return path

# ---- ADAPT=2 : 적응형 프레임 (서비스용 기본 후보). config subsample 1 로 모든 프레임을 받되
#   평소에는 ADAPT 장마다 1장만 추적(= sub2 속도), 화면이 크게 움직인 프레임(빠른 회전)은 건너뛰지 않고 추적.
#   움직임 = 마지막으로 추적한 프레임과의 화면 이동량(cv2.phaseCorrelate, 128px 흑백, 가로 대비 비율).
#   추적 실패·재위치 뒤에는 ADAPT_HOLD 장 동안 모든 프레임을 추적. 점수는 stride 1 로.
ADAPT = int(os.environ.get("ADAPT", "0"))
if ADAPT:
    import cv2
    import mast3r_slam.tracker as _trk
    _A_SHIFT = float(os.environ.get("ADAPT_SHIFT", "0.04"))  # 가로의 4% 넘게 움직이면 건너뛰지 않음
    _A_HOLD = int(os.environ.get("ADAPT_HOLD", "10"))
    _ast = {"proc": 0, "skip": 0, "dense": 0, "hold": 0, "last": None, "last_g": None}
    def _gray(fr):
        u = fr.uimg.numpy() if hasattr(fr.uimg, "numpy") else np.asarray(fr.uimg)
        g = cv2.cvtColor((u * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
        h, w = g.shape
        return cv2.resize(g, (128, max(8, round(128 * h / w))), interpolation=cv2.INTER_AREA).astype(np.float32)
    _orig_track = _trk.FrameTracker.track
    def _track(self, frame):
        last = _ast["last"]
        g = _gray(frame)
        if last is not None and _ast["hold"] <= 0:
            gap = frame.frame_id - last.frame_id
            if gap < ADAPT:
                if _ast.get("win") is None:
                    _ast["win"] = cv2.createHanningWindow((g.shape[1], g.shape[0]), cv2.CV_32F)
                (dx, dy), _ = cv2.phaseCorrelate(_ast["last_g"], g, _ast["win"])
                if (dx * dx + dy * dy) ** 0.5 < _A_SHIFT * g.shape[1]:
                    _ast["skip"] += 1   # 건너뜀: 상태 프레임은 마지막 추적 프레임 값으로 채움
                    frame.T_WC = last.T_WC; frame.X_canon = last.X_canon; frame.C = last.C
                    frame.feat = last.feat; frame.pos = last.pos
                    return False, [], False
                _ast["dense"] += 1
        if _ast["hold"] > 0:
            _ast["hold"] -= 1
        out = _orig_track(self, frame)
        _ast["proc"] += 1
        if out[2]:
            _ast["hold"] = _A_HOLD; _ast["last"] = None   # 놓침 → 재위치 뒤 촘촘히
        else:
            _ast["last"] = frame; _ast["last_g"] = g
        return out
    _trk.FrameTracker.track = _track
    @atexit.register
    def _adapt_stats():
        print(f"[adapt] 추적 {_ast['proc']} / 건너뜀 {_ast['skip']} / 움직임 커서 추가 추적 {_ast['dense']}", flush=True)
        if STATS:  # 기본 STATS 는 다른 atexit 가 나중에 덮어써서 따로 저장
            json.dump({"adapt_proc": _ast["proc"], "adapt_skip": _ast["skip"], "adapt_dense": _ast["dense"]}, open(STATS + ".adapt.json", "w"))

MAIN = "main.py"
if N_CONSEC and int(N_CONSEC) != 1:
    src = open("main.py", encoding="utf-8").read()
    assert "n_consec = 1" in src
    MAIN = f"main_nc{int(N_CONSEC)}.py"  # main.py는 그대로, 고친 사본을 runpy로 (spawn 자식이 다시 실행하지 않게)
    open(MAIN, "w", encoding="utf-8").write(src.replace("n_consec = 1", f"n_consec = {int(N_CONSEC)}"))
print(f"[exp] SAVE_CONF={os.environ.get('SAVE_CONF','0')} N_CONSEC={N_CONSEC or 1} main={MAIN}", flush=True)
import math
extra = []
if os.environ.get("AUTO_CALIB", "0") == "1":
    extra = ["--calib", auto_calib(sys.argv[1:])]
sys.argv = [MAIN] + sys.argv[1:] + extra
runpy.run_path(MAIN, run_name="__main__")
# 12.05: 저장까지 끝났는데 종료 단계에서 멈추는 경우가 있음(07ff1c45bb, 25분 멈춤) → 기록 남기고 바로 끝냄
try:
    _stats()
    if ADAPT: _adapt_stats()
finally:
    sys.stdout.flush(); sys.stderr.flush(); _kill_children(); os._exit(0)
