# 공간 앞단: 영상 → 점구름 → SpatialLM 입력 (혁준)

서비스 앞단과 학습 데이터 변환이 **같은 코드**를 씁니다 (12.04 결정: 학습용 코드 = 서비스 코드).
지금까지 PC1 `D:\cafe-preset\recon_tools`·WSL `~/work/tools`에만 있던 것을 옮겨 둡니다. 실행 환경은 WSL(Ubuntu) + MASt3R-SLAM·SpatialLM conda 환경.

## 서비스 흐름

```
영상.mp4 → recon_auto.sh (k20 → k25 → base, 덮은 비율로 다시 찍기 판단)
        → filter_conf.py (신뢰도 3 초과만)
        → align_for_spatiallm.py (z 위·벽 축·바닥 0, 천장 안전장치)
        → SpatialLM (inference.py) → 벽·문·창·가구
```

| 파일 | 하는 일 |
| --- | --- |
| `recon_auto.sh` | 자동 복원. `single_thread` + 키프레임 기준 0.2(k20) → 0.25(k25) → 기본. 영상 80% 못 덮으면 `retake: 1` |
| `run_exp.py` | MASt3R-SLAM 실행 감싸기: 메모리 절약(HALF·BUF), 점마다 신뢰도 저장(`SAVE_CONF=1`), 멈춤·오류 대비, **`SAVE_KF=1`이면 키프레임마다 점 지도·신뢰도·사진 저장 (12.09)** |
| `exp_cfg/*.yaml` | 복원 설정 3개 + 이들이 상속하는 `sub2.yaml` (12.14 추가). `sub2.yaml`은 MASt3R-SLAM `config/`에 복사해서 씀 |
| `main_wsl_thread.patch` | MASt3R-SLAM `main.py` 변경 (12.14 추가). WSL은 CUDA IPC가 없어 backend를 프로세스 대신 스레드로. MASt3R-SLAM 폴더에서 `git apply` |
| `filter_conf.py` | 신뢰도 기준으로 점 거르기 (서비스 3) |
| `align_for_spatiallm.py` | SpatialLM 입력 좌표 맞추기. `align()` 함수를 학습 변환도 씀 |
| `to_spatiallm_svc.py` | 합성·ScanNet++ 복원 → 학습 장면 (서비스와 같은 align) |
| `pack_train.py` | 학습 묶음 (train/val, ScanNet++ train ×3 반복) |

## VL 2단계 파일 (공간 스키마 v1.9 6장, 12.09, 해찬 요청)

실제 매장 영상 → 키프레임 점 지도(공간 JSON 좌표) + 보이는 벽 ID + VL 전 공간 JSON.

| 파일 | 하는 일 |
| --- | --- |
| `recon_kf.sh` | `recon_auto.sh`와 같고 `SAVE_KF=1`로 키프레임 점 지도까지 남김 |
| `vl2_prep.py` | 서비스 align을 점구름·키프레임 점 지도에 같이 적용, 원본 프레임 짝 찾기 |
| `vl2_queue.sh` | 여러 매장 차례로 (복원 → prep → SpatialLM) |
| `vl2_space.py` | SpatialLM 결과 → 공간 JSON(주 출입구 벽 y = 0으로 돌림) + 점 지도 변환 + 키프레임별 보이는 벽 + `validate_space.py` 검사 |
| `vl2_after.sh` | 대기열이 끝난 매장부터 `vl2_space.py` |

- 신뢰도 지도 값은 0–1이 아니라 1 이상(MASt3R 평균 신뢰도). 3 이하는 점 지도에서 `NaN`.
- SpatialLM이 문을 못 찾으면 첫 카메라 위치에서 가장 가까운 바깥 벽에 추정 문(`conf` 0.1) + `entrance_uncertain`.
- 7매장(S101–S107) 모두 검사 통과 (12.09).
- 12.14: 바깥 벽을 안쪽이 p1→p2의 왼쪽이 되게 맞춤(`offset`도 같이). 전에는 SpatialLM 방향 그대로라 C1이 안팎을 반대로 보고 입구·창가 구역이 빠졌음. 4㎡ 이하 고리는 방으로 보지 않고, 고리가 안 닫히면 바깥 사각형 변에 붙은 벽을 바깥 벽으로 봄 (해찬 #107 우회와 같은 기준).
- 12.14: 파인튜닝 SpatialLM은 벽을 1–2° 기울여 내서 윤곽이 안 닫히고 출입구 벽이 y = 0에서 벗어났음 → 6° 안으로 기운 벽은 축에 맞추고, 짝 없는 벽 끝은 0.4 m 안이면 모서리로 이음. 기본 모델 결과(12.09)는 이 단계로 바뀌지 않음.
- 12.14: 방 안 벽(`inner`)은 카메라가 뚫고 지나갔고 1.5 m 위에 점이 있는 길이가 20% 아래일 때만 가짜로 보고 뺌 (S103 `wall_1`, S104 `wall_5`).

## 전용면적 확인 (12.14)

`area_check.apply(space, building)`: 건축물대장 전용면적을 공간 JSON에 넣고 영상으로 잰 넓이와 비교. `building`은 병수 `building.lookup(...)["building"]`, 없으면 `None`.

- C1이 27㎡ 최소 면적을 전용면적으로 판단하게 됨. 넓이가 전용면적 × 0.9의 0.7–1.3배를 벗어나면 `area_mismatch`
- **크기는 바꾸지 않음.** 일부만 찍힌 영상을 전용면적에 맞춰 늘리면 방 모양이 틀어짐
- 0.9는 처음 정한 값이고 실제 전용면적으로 확인하지 않음
- 부르는 때: 영상 분석이 끝난 뒤와 주소 조회가 끝난 뒤(순서가 바뀔 수 있음). 여러 번 불러도 됨
- 시험: `python -m unittest test_area_check`
