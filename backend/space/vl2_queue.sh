#!/bin/bash
# VL 2단계 복원 대기열 (12.09 혁준): 복원(키프레임 점 지도) → align → SpatialLM
source ~/miniforge3/etc/profile.d/conda.sh
for ID in S105 S106 S101 S102 S103 S104; do  # vids/S10x.mp4 링크는 미리 만들어 둠
  D=~/work/real/vl2/$ID
  bash ~/work/tools/recon_kf.sh ~/work/real/vids/$ID.mp4 $D $ID > ~/work/real/vl2/$ID.run.log 2>&1
  conda activate mast3r-slam; cd $D && python ~/work/tools/vl2_prep.py . $ID ~/work/real/vids/$ID.mp4 > prep.log 2>&1
  conda activate spatiallm; cd ~/work/SpatialLM && python inference.py --point_cloud $D/${ID}_aligned.ply --output $D/${ID}_layout.txt --model_path ~/work/models/SpatialLM1.1-Qwen-0.5B --seed 0 > $D/spatiallm.log 2>&1
  echo "$ID $(date +%H:%M) $(cat $D/$ID.auto.json 2>/dev/null) layout $(wc -l < $D/${ID}_layout.txt 2>/dev/null)" >> ~/work/real/vl2/queue.log
done
echo VL2DONE >> ~/work/real/vl2/queue.log
