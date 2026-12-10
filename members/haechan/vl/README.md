# M3 VL: 학습·평가 코드와 결과 (정해찬)

사진 한 장 → 바닥·벽·천장 재질(15종 + `other`)과 부착물 박스(스프링클러·감지기·소화기·비상구 표시 등)를 JSON 으로 답하는 모델.
모델: Qwen3-VL-4B-Instruct 4bit + QLoRA (r=16, alpha 32, lr 1e-4, 16장마다 갱신, 2바퀴, 언어 모델 q/k/v/o/gate/up/down).

## 지금 기준 모델: v2a (12.07)

평가 90장, 같은 채점(v2 질문, `other` 정답 칸 포함, 에폭시 = 콘크리트).

| | 원본 4B | v1 (12.04) | **v2a (12.07)** |
| --- | --- | --- | --- |
| 바닥 (32) | 71.9% | 78.1% | **84.4%** |
| 벽 (39) | 87.2% | 84.6% | **84.6%** |
| 천장 (27) | 33.3% | 85.2% | **88.9%** |
| 부착물 놓침 (IoU 0.5) | 13.8% | 10.8% | **9.2%** |
| 부착물 정밀도 | 73.7% | 85.3% | **88.1%** |

- 평가 사진은 공개 데이터(DMS·소방 데이터)라 실제 매장 성능이 아님. 사진 1장 = 3~4%p.
- 남은 약점: 흰 칠한 벽돌 → 페인트, 천장 감지기 ↔ 스프링클러. 자세한 것은 `평가/오류분석_lora_v2a.md`.

| 학습 | 장비 | 학습 사진 | 시간 | v1 과 다른 점 |
| --- | --- | --- | --- | --- |
| v1 | 4080 SUPER | 1,932 | 52분 | – |
| v2a | 4060 노트북 8GB | 2,444 | 2시간 12분 | 부착물 1,000 → 1,500장 + LVIS 에어컨·환기구, `other` 답 포함, 에폭시 → 콘크리트, 검증 손실 기록 |

## 폴더

| 경로 | 내용 |
| --- | --- |
| `스크립트/vl_eval.py` | 분류표·질문 문장, 평가 정답 만들기, 채점 (`score`, `--no-other`) |
| `스크립트/vl_run.py` | 평가 사진에 모델 답 받기 (`--adapter` 로 LoRA 얹기) |
| `스크립트/vl_train.py` | LoRA / QLoRA 학습, 검증 손실 기록 |
| `스크립트/vl_to_space.py` | VL 답 → 공간 JSON: 박스를 점 지도로 3D 위치로 옮기고 여러 장에서 합침(2장 이상만), 바닥·천장·벽 재질 투표, VL 결과(④)와 `*_source: vl` 공간 JSON 출력 (GPU 안 씀). `requests` 로 키프레임 폴더의 질문 파일도 만듦 |
| `스크립트/test_vl_to_space.py` | 위 코드 시험 24개: 가상 방에 카메라 7대를 두고 점 지도를 계산해 위치·투표·`validate_space.py` 통과 확인. #89 형식(원본 기준 박스 + scale·crop, 신뢰도 ≤ 3 버림)도 시험 |
| `스크립트/make_m3_dms.py` | 사람이 확인한 재질 라벨 → 학습 묶음 |
| `스크립트/make_m3_fixtures.py` | 소방 부착물 데이터 → 학습 묶음 |
| `학습기록/<이름>/run.json` | 학습 설정 (v2a 는 `log.jsonl` 에 학습·검증 손실도 있음. v1 손실 기록은 4080 PC 에만 있음) |
| `평가/점수_*.md` | 모델별 점수. `..._v1-adapter_final.md` 는 `other` 칸을 뺀 옛 채점, 비교는 `..._other포함.md` 로 |
| `평가/오류분석_lora_v1.md`, `오류분석_lora_v2a.md` | 틀린 사진 분석 |
| `평가/정정기록.md` | 평가 정답을 고친 기록 |
| `VL_재학습_계획_안.md` | v2 계획 |
| LVIS 에어컨·환기구 | `../m3_fixtures_lvis/` |

## 올리지 않은 것

- 사진, 학습 묶음, 평가 정답(`eval.jsonl`)·모델 답: 용량 + 라이선스 (DMS 라벨 CC BY-NC 4.0, LVIS 일부 NC, 웹 CC 출처 표기 필요)
- LoRA 어댑터: 비상업 라이선스 데이터로 학습해서 공유 방법은 팀 결정 뒤. 필요하면 해찬에게 요청

## 다시 돌리기

스크립트는 `데이터/비전음향/` 폴더 구조(`변환/`, `평가/baseline_v1/`, `학습/`)를 가정한다. 데이터는 해찬 PC 에 있음.

```
python -I -X utf8 스크립트/vl_train.py --quant 4bit --name qwen3vl4b_qlora_v2a
python -I -X utf8 스크립트/vl_run.py --model Qwen/Qwen3-VL-4B-Instruct --quant 4bit --adapter 학습/qwen3vl4b_qlora_v2a/adapter_final
python -I 스크립트/vl_eval.py score 평가/baseline_v1/답_<이름>.jsonl --name <이름>
```

### VL 2단계: 매장 키프레임 → 공간 JSON (#89 형식)

혁준 `members/hyukjun/recon/vl2_space.py` 가 만드는 폴더를 그대로 씀. 매장 사진·키프레임·점 지도는 저장소에 넣지 않음.

| 파일 | 내용 |
| --- | --- |
| `<ID>_0000.jpg` / `_orig.jpg` | 키프레임 / 원본 프레임. 원본을 `scale` 로 줄이고 `(crop_x, crop_y)` 에서 `width×height` 를 자른 것이 키프레임 |
| `<ID>_0000.npy` | 점 지도 (키프레임 크기, float16, 공간 JSON 좌표 m) |
| `<ID>_0000_conf.npy` | 신뢰도 (1 이상). `conf_threshold`(없으면 3.0) 이하 화소는 버림 |
| `transforms.json` | `conf_threshold`, `keyframes[]` (image, original, orig_width/height, width/height, scale, crop_x/y, walls, valid_ratio …) |
| `<ID>_space.json` | VL 전 공간 JSON |

VL 질문은 원본 프레임으로 보냄 → 박스(0~1000)는 원본 기준 → `원본 화소 × scale − crop` 으로 키프레임 화소로 바꾼 뒤 점 지도를 읽음 (키프레임 밖은 잘라 내고, 다 나가면 버림).

실행 순서 (GPU 는 2번만):

1. `python -I 스크립트/vl_to_space.py requests <폴더> --out requests.jsonl`
2. `vl_run.py` 로 답 받기 (v2a 어댑터)
3. `python 스크립트/vl_to_space.py merge <폴더> <답.jsonl> --vl vl_result.json --space-out space.json` (`--space` 를 안 주면 `<폴더>/<ID>_space.json`)
4. `python docs/schemas/space/tools/validate_space.py space.json`

보완 (12.09): 바닥·천장을 본 키프레임이 0장이면(점 지도에 없음, 예: 어두운 노출 천장) 그 면에 대한 VL 답 전체로 투표하고 conf를 × 0.5로 낮춤 (merge 출력 `warnings` 에 `surface_no_points`). 1장에서만 본 부착물도 `views` = 1, conf ≤ 0.5 로 남김 (스키마가 `conf = views ÷ visible` 이라 `visible` 을 최소 2로 셈). **기본 켜짐** (해찬 결정 12.09), 끄려면 `merge --no-keep-single` — 앱은 conf·views 로 걸러서 보여 줄 수 있음. 단 **환기구(vent)는 1장짜리를 남기지 않음** (12.10 결정, 매장 7곳에서 1장 환기구 31개 중 28개가 헛잡음).
