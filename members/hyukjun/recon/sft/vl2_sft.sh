#!/bin/bash
# 파인튜닝 SpatialLM 으로 7매장 다시 (12.14 혁준). 점구름은 그대로, 벽·가구 인식만. 기존 결과(~/work/real/vl2)는 안 고침
source ~/miniforge3/etc/profile.d/conda.sh; conda activate spatiallm
M=~/work/models/spatiallm_cafe_sft_20261209
if [ ! -f $M/model.safetensors ]; then mkdir -p $M && cp /mnt/d/cafe-preset/models/spatiallm_cafe_sft_20261209/model/* $M/; fi
sha256sum $M/model.safetensors | cut -c1-16
O=~/work/real/vl2_sft; mkdir -p $O; cd ~/work/SpatialLM
for ID in ${IDS:-S107 S105 S106 S101 S102 S103 S104}; do t0=$(date +%s)
  python inference.py --point_cloud ~/work/real/vl2/$ID/${ID}_aligned.ply --output $O/${ID}_layout.txt --model_path $M --seed ${SEED:-0} < /dev/null > $O/$ID.log 2>&1
  echo "$ID rc=$? $(( $(date +%s)-t0 ))s lines $(wc -l < $O/${ID}_layout.txt 2>/dev/null) counter $(grep -c 'Bbox(counter' $O/${ID}_layout.txt)"
done
mkdir -p /mnt/d/cafe-preset/data/vl2_sft_layout && cp $O/*_layout.txt /mnt/d/cafe-preset/data/vl2_sft_layout/; echo SFTDONE
