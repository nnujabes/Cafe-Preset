#!/bin/bash
# A100(80GB) 서버 준비: SpatialLM 학습 환경 + 모델 + 카페 묶음 (12.07 준비)
# 가정: Ubuntu, NVIDIA 드라이버 있음(nvidia-smi), /workspace 디스크 100GB 이상. 클라우드 PyTorch 이미지여도 conda 환경을 따로 만듦.
# 사용: bash setup_a100.sh   (묶음 cafe_pack.tar 는 /workspace 에 먼저 올려 두기)
set -euo pipefail
W=/workspace; cd $W
nvidia-smi --query-gpu=name,memory.total --format=csv
df -h $W | tail -1

# 1) conda (miniforge)
if [ ! -d $W/miniforge3 ]; then
  wget -q https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh -O mf.sh
  bash mf.sh -b -p $W/miniforge3 && rm mf.sh
fi
source $W/miniforge3/etc/profile.d/conda.sh
conda create -y -n spatiallm python=3.11 >/dev/null 2>&1 || true
conda activate spatiallm
conda install -y -c nvidia/label/cuda-12.4.0 cuda-toolkit conda-forge::sparsehash >/dev/null

# 2) SpatialLM (공식 README·FINETUNE.md 순서)
[ -d $W/SpatialLM ] || git clone https://github.com/manycore-research/SpatialLM.git $W/SpatialLM
cd $W/SpatialLM
pip install -q poetry && poetry config virtualenvs.create false --local
poetry install
poe install-sonata          # flash-attn·torch-scatter·spconv (SpatialLM1.1 점구름 인코더)
poe install-training        # datasets·accelerate 등 (wandb는 report_to: none 이라 안 씀)

# 3) 모델 미리 받기 (공개 모델)
python -c "from huggingface_hub import snapshot_download as d; print(d('manycore-research/SpatialLM1.1-Qwen-0.5B'))"

# 4) 카페 묶음 풀기
cd $W
if [ -f cafe_pack.tar ]; then
  mkdir -p cafe_pack && tar -xf cafe_pack.tar -C cafe_pack
  echo "pcd $(ls cafe_pack/pcd | wc -l) · layout $(ls cafe_pack/layout | wc -l)"
  python - <<'EOF'
import json; d=json.load(open("/workspace/cafe_pack/dataset_info.json")); print("dataset_info:", list(d))
for s in ("train","val"): print(s, len(json.load(open(f"/workspace/cafe_pack/cafe_{s}.json"))))
EOF
fi
echo "준비 끝 → 시험: cd $W/SpatialLM && python train.py $W/cafe_smoke.yaml"
