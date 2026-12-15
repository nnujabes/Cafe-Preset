#!/bin/bash
# WSL 대기열(vl2_queue.sh)이 매장 하나를 끝낼 때마다 D:로 복사 → vl2_space.py (12.09 혁준)
declare -A NOTE=([S105]="우리 팀 상가1 영상 1/2, 라이다 정답 없음, 도면 사진 있음" [S106]="우리 팀 상가1 영상 2/2, 라이다 정답 없음" [S101]="복원 좋음" [S102]="유리 전면 밖 점이 섞임" [S103]="같은 벽을 다시 지나 벽이 두 줄로 겹침 (벽 배정 주의)" [S104]="복원 좋음")
for ID in ${IDS:-S105 S106 S101 S102 S103 S104}; do
  [ -n "$SKIPWAIT" ] || until wsl -e bash -lc "grep -q '^$ID ' ~/work/real/vl2/queue.log"; do sleep 20; done
  wsl -e bash -lc "mkdir -p /mnt/d/cafe-preset/data/vl2_work/$ID && cd ~/work/real/vl2/$ID && cp ${ID}_layout.txt ${ID}_align.json $ID.txt /mnt/d/cafe-preset/data/vl2_work/$ID/ && rm -rf /mnt/d/cafe-preset/data/vl2_work/$ID/kf && cp -r kf /mnt/d/cafe-preset/data/vl2_work/$ID/"
  python -X utf8 /d/cafe-preset/recon_tools/vl2_space.py "D:/cafe-preset/data/vl2_work/$ID" $ID "D:/cafe-preset/data/vl_keyframes_20261209" --note "${NOTE[$ID]}" 2>&1 | sed "s/^/[$ID] /" | grep -vE "^\[$ID\] +- " | head -6
done
echo AFTERDONE
