# 합성 상가 생성기 (v0)

Blender로 가상 상가를 만들어 걷는 영상과 SpatialLM 정답을 만듭니다. 데이터는 저장소에 올리지 않습니다 (`SYNTH_ROOT`, 기본 `C:/Users/user/data/synth`).

```
seed → gen_spec.py (설계도 JSON) → build_scene.py (Blender 렌더, mp4) → export_labels.py (정답)
```

| 파일 | 하는 일 |
| --- | --- |
| `gen_spec.py` | seed로 방 크기·벽·유리 전면·문·창·기둥·카운터·가구·부착물·조명·카메라 경로를 정함 |
| `build_scene.py` | Blender 4.2 (EEVEE)에서 장면을 만들고 640×480, 15fps 영상으로 렌더. 재질은 절차적 |
| `export_labels.py` | `layout/<id>.txt` (SpatialLM 형식: Wall·Door·Window·Bbox), `cam/<id>.json` (프레임별 카메라) |
| `run_batch.py` | seed 범위를 차례로 실행. 이미 만든 장면은 건너뜀, 디스크 5GB 미만이면 멈춤, `timing.csv`에 시간·용량 기록 |
| `overnight.py` | 밤새 돌리기 (`run_batch.py 10 1000`) 뒤 `결과요약.txt` 작성 |

## 실행

```
python run_batch.py 0 1000 --out <데이터 폴더> --blender <blender.exe 경로>
blender -b --factory-startup -P build_scene.py -- <spec.json> <out.mp4> [--frames N]   # 한 장면만
```

## 정해 둔 것

- 좌표: y=0 = 도로 쪽 벽(`wall_0`, 유리 전면과 입구 문), +y 안쪽, z 위, 단위 m
- 방: 폭 4~10m (test 분할은 12m까지), 깊이 6~20m, 천장 2.7~4.0m, 가구 있는 매장 약 50%
- 라벨 이름: 유리 전면·창 → Window, 기둥 → column, 카운터 → counter, 쇼케이스 → refrigerator, 테이블 → dining table, 의자 → chair, 소파 → sofa, 수납장 → cabinet
- 정답에서 유리 전면은 입구 문 양옆 창으로 나눔 (문·창이 겹치지 않게, 0.3m 미만 조각은 뺌). 렌더 장면은 하나의 유리 전면
- seed 0~9999 train, 10000~19999 val, 20000~ test

## 결과 (RTX 4060 노트북, 12.02)

- 1,000장면 (seed 0~999), 실패 0, 장면당 평균 70초, 영상 합계 2.35GB
- 아직 없는 것: 실제 질감 이미지, VL용 고해상도 사진, ㄱ자 평면
