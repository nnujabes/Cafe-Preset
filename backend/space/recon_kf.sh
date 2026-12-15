#!/bin/bash
# 서비스용 자동 복원 흐름 (12.05). 정답 없이 실패를 알아채고 다른 설정으로 다시 돌림.
#  1) single_thread + 키프레임 기준 0.2  (빠름·메모리 적음·결과 늘 같음)
#  2) 키프레임이 영상의 COV(기본 0.8)까지 못 가면 → 기준 0.25
#  3) 메모리 부족·오류 → 기본 방식(동시에 돌림)
#  다 안 되면 가장 많이 덮은 결과를 남기고 retake=1 (다시 찍어 달라고 안내)
# 사용: bash recon_auto.sh <영상.mp4> <결과 폴더> [이름]
V=$1; OUT=$2; ID=${3:-$(basename $V .mp4)}; COV=${COV:-0.8}
source ~/miniforge3/etc/profile.d/conda.sh; conda activate mast3r-slam
cd ~/work/MASt3R-SLAM; T=~/work/tools; mkdir -p $OUT
# 결과 txt의 시각은 subsample 2 기준(실제 초의 1/2) → 영상 길이도 2로 나눠 비교 (12.05)
DUR=$(python -c "import cv2,sys;c=cv2.VideoCapture(sys.argv[1]);print(c.get(cv2.CAP_PROP_FRAME_COUNT)/max(c.get(cv2.CAP_PROP_FPS),1)/2)" $V)
LOG=$OUT/$ID.auto.log; : > $LOG; best=""; bestcov=0; T00=$(date +%s)
for step in "k20 exp_s2_st_k20 192" "k25 exp_s2_st_k25 256" "base exp_s2 256"; do
  set -- $step; tag=$1; cfg=$2; buf=$3; N=auto_${ID}_$tag; rm -rf logs/$N; t0=$(date +%s)
  # expandable_segments 켜면 빠르지만 가끔 'device not ready'·'!handles_ INTERNAL ASSERT'(1a3100752b는 세 방식 모두) → 그 오류면 같은 단계를 끄고 한 번 더
  for es in 1 0; do
    env PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True EXPSEG=$es SAVE_CONF=1 SAVE_KF=1 BUF=$buf HALF=1 STATS=$OUT/$ID.$tag.stats.json \
      timeout 1800 python $T/run_exp.py --dataset $V --config $T/exp_cfg/$cfg.yaml --save-as $N --no-viz > $OUT/$ID.$tag.log 2>&1
    rc=$?
    { [ -f logs/$N/$ID.ply ] || ! grep -qE 'device not ready|INTERNAL ASSERT' $OUT/$ID.$tag.log; } && break
    echo "$tag 할당 오류 → expandable_segments 끄고 다시" >> $LOG; rm -rf logs/$N
  done
  sec=$(( $(date +%s)-t0 ))
  if [ -f logs/$N/$ID.ply ] && [ -s logs/$N/$ID.txt ]; then
    end=$(tail -1 logs/$N/$ID.txt | cut -d' ' -f1); cov=$(python -c "print(round(min(1,$end/$DUR),3))")
    echo "$tag rc=$rc ${sec}s 키프레임 $(wc -l < logs/$N/$ID.txt)장 영상 ${end}/${DUR%.*}초 덮음 $cov" >> $LOG
    if python -c "import sys;sys.exit(0 if $cov>$bestcov else 1)"; then
      [ -n "$best" ] && rm -rf logs/$best; best=$N; bestcov=$cov; besttag=$tag
    else rm -rf logs/$N; fi
    python -c "import sys;sys.exit(0 if $cov>=$COV else 1)" && break
  else
    why=$(grep -oE 'out of memory|버퍼 [0-9]+장을 넘음|오류로 종료|device not ready' $OUT/$ID.$tag.log | head -1)
    echo "$tag rc=$rc ${sec}s 실패 (${why:-원인 불명})" >> $LOG; rm -rf logs/$N
  fi
done
if [ -n "$best" ]; then
  python $T/filter_conf.py logs/$best/$ID.ply $OUT/$ID.ply 3 > /dev/null; cp logs/$best/$ID.txt $OUT/; rm -rf $OUT/${ID}_kf; cp -r logs/$best/${ID}_kf $OUT/; rm -rf logs/$best
fi
retake=$(python -c "print(1 if $bestcov < $COV else 0)")
echo "{\"scene\": \"$ID\", \"used\": \"${besttag:-none}\", \"coverage\": $bestcov, \"retake\": $retake, \"total_sec\": $(( $(date +%s)-T00 ))}" > $OUT/$ID.auto.json
cat $OUT/$ID.auto.json >> $LOG
