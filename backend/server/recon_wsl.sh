#!/bin/bash
# 영상 → MASt3R-SLAM 복원 → 정렬 → SpatialLM (WSL 안에서 실행). video_pipeline.py 가 부름.
# 사용: bash recon_wsl.sh <영상(/mnt/..)> <매장 ID> <결과를 둘 폴더(/mnt/..)>
# 필요: ~/work/{MASt3R-SLAM,SpatialLM,tools(혁준 recon 사본),models/cafe_sft}, conda 환경 mast3r-slam·spatiallm
SRC=$1; ID=$2; OUT=$3; D=$HOME/work/real/$ID; MODEL=${SPATIALLM_MODEL:-$HOME/work/models/cafe_sft}
rm -rf "$D"; mkdir -p "$D" "$OUT"; V=$D/$ID.mp4; cp "$SRC" "$V" || exit 1
source "$HOME/miniconda3/etc/profile.d/conda.sh"

echo "STEP recon"
bash "$HOME/work/tools/recon_kf.sh" "$V" "$D" "$ID" < /dev/null > "$D/recon.log" 2>&1
cp "$D/$ID.auto.log" "$D/$ID.auto.json" "$OUT/" 2>/dev/null
[ -f "$D/$ID.ply" ] || { cp "$D"/*.log "$OUT/"; echo "ERROR 3D 복원에 실패했어요. 천천히 한 바퀴 돌며 다시 찍어 주세요"; exit 2; }

echo "STEP align"
conda activate mast3r-slam
(cd "$D" && python "$HOME/work/tools/vl2_prep.py" . "$ID" "$V" < /dev/null > prep.log 2>&1) || { cp "$D/prep.log" "$OUT/"; echo "ERROR 좌표 맞추기 실패 (prep.log)"; exit 3; }

echo "STEP detect"
conda activate spatiallm
(cd "$HOME/work/SpatialLM" && python inference.py -p "$D/${ID}_aligned.ply" -o "$D/${ID}_layout.txt" -m "$MODEL" --seed 0 < /dev/null > "$D/spatiallm.log" 2>&1)
[ -s "$D/${ID}_layout.txt" ] || { cp "$D/spatiallm.log" "$OUT/"; echo "ERROR 벽·가구 인식 실패 (spatiallm.log)"; exit 4; }

cp "$D/${ID}_layout.txt" "$D/${ID}_align.json" "$D/$ID.txt" "$D/prep.log" "$D/spatiallm.log" "$OUT/"
rm -rf "$OUT/kf"; cp -r "$D/kf" "$OUT/"
rm -rf "$D"
echo "STEP done"
