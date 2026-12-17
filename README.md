<p align="center">
  <img src="docs/readme/hero.svg" alt="CafePreset: 빈 상가를 찍으면, 카페가 보입니다" width="100%">
</p>

# Cafe-Preset

카페 사전 점검 서비스 · 다이브 1기 NLP/LLM 팀 프로젝트 · **1팀 B&W** (발표 12.17)

매장 영상을 찍으면 공간을 복원하고, 배치·음향·스타일 후보를 만들고, 개업 전 점검 항목을 알려 주는 서비스예요.

사장님 입력은 **매장 영상과 주소**예요. 3스타일(화이트 미니멀·빈티지 인더스트리얼·모던) 배치안과 빈 상가를 3D로 보여 주고, 고른 안은 말로 고칠 수 있어요 ("좌석 4개 늘려줘", "바닥을 원목으로").

## 시연

<p align="center">
  <img src="docs/readme/demo.gif" alt="앱 시연: 영상 올리기 → 3D 복원 → 배치 3안 → 말로 고치기 → 음향 → 법령 점검" width="760">
  <br><sub>실제 앱 화면 (2배속 요약). 영상 올리기 → 3D 복원 → 배치 3안 → 말로 고치기 → 음향 → 법령 점검</sub>
</p>

<p align="center">
  <img src="docs/readme/styles.gif" alt="같은 공간, 세 가지 스타일" width="520">
  <br><sub>같은 공간을 세 스타일로: 화이트 미니멀 · 빈티지 인더스트리얼 · 모던</sub>
</p>

## 서비스 흐름

| 단계 | 하는 일 | 모델·방법 | 코드 |
| --- | --- | --- | --- |
| 1. 공간 복원 | 매장 영상 → 점구름·카메라 위치 | MASt3R-SLAM (학습 안 함) | `backend/space/` |
| 2. 구조 인식 | 점구름 → 벽·문·창·기둥·카운터·가구 | SpatialLM 1.1 파인튜닝 | `backend/space/`, `training/space/sft/` |
| 3. 재질·설비 | 키프레임 사진 → 바닥·벽·천장 재질, 소방 설비 위치 | Qwen3-VL-4B QLoRA | `backend/vision/` |
| 4. 공간 JSON | 1–3 결과 + 건축물대장 전용면적 → 빈 상가 설계도 | 규칙 코드 | `backend/space/vl2_space.py`, `area_check.py` |
| 5. 배치 3안 | 주방·카운터 → 좌석 → 통로 검사, 3스타일 | 규칙 기반 (C1) | `backend/layout/` |
| 6. 말로 고치기 | 사장님 말 → 수정 명령(`ops`) → C1 실행 | A.X 4.0 Light QLoRA (GGUF) | `backend/llm/ax/`, `backend/layout/ax_bridge.py` |
| 7. 음향 | 울림 시간, 좌석 음량 히트맵, 스피커 자리 | Eyring 공식 | `backend/acoustic/` |
| 8. 점검·법령 | 개업 전 점검 항목, 근거 조문 찾기 | 규칙 + KURE-v1 검색 | `backend/llm/checkup/`, `backend/llm/lawsearch/` |
| 9. 3D·도면 | 3D 보기, A3 평면도 내려받기 | three.js, matplotlib | `frontend/viewer/`, `backend/layout/` |

화면과 각 단계를 잇는 앱 서버는 `backend/server/`, 화면은 `frontend/app/`이에요.

## 모델

| 모델 | 원본 | 학습 | 장비 | 결과 | 담당 |
| --- | --- | --- | --- | --- | --- |
| 공간 복원 | MASt3R-SLAM | 학습 안 함. `single_thread`로 매번 같은 결과 | RTX 4090 (WSL) | ScanNet++ 19장면 정확도 76.4 → 89.2점, 시연 공간 가로·세로 오차 3.2% | 혁준 |
| 구조 인식 | SpatialLM 1.1-Qwen-0.5B | 전체 파인튜닝 10에폭, 학습 1,982장면 (합성 + ScanNet++) | A100 80GB | 벽·문·창 F1 0.50 → 0.81 (검증 93장면) | 혁준 |
| 재질·설비 | Qwen3-VL-4B-Instruct | 4bit QLoRA (r16, alpha 32, lr 1e-4, 2에폭), 학습 사진 2,444장 | RTX 4060 노트북 8GB | 천장 재질 33 → 89%, 바닥 72 → 84% (공개 사진 90장) | 해찬 |
| 말로 고치기 | A.X 4.0 Light | 4bit QLoRA, GGUF Q4_K_M로 양자화 | RTX 4090 | 의도 맞힘 62 → 98% (평가 500문항), 노트북 CPU에서 답 하나 약 1초 | 병수 |
| 법령 검색 | KURE-v1 | 학습 안 함 | CPU | 맞는 조문 5위 안 92.5% (질문 100개) | 병수 |

### 어떤 모델을 어떻게 썼나

- **공간 복원:** MASt3R-SLAM 원본을 학습 없이 그대로 썼어요. 한 줄로 돌게(`single_thread`) 설정만 바꿨어요.
- **구조 인식:** SpatialLM 1.1-Qwen-0.5B를 직접 만든 합성 상가 영상과 ScanNet++ 실내 장면으로 전체 파인튜닝했어요. 서비스에는 이 파인튜닝 모델을 써요.
- **재질·설비:** Qwen3-VL-4B-Instruct를 공개 재질 사진(DMS), 소방 설비 사진, LVIS의 에어컨·환기구 사진으로 4bit QLoRA 학습했어요. 서비스에는 원본 4bit 모델에 학습한 LoRA(v2a)를 얹어 써요.
- **말로 고치기:** A.X 4.0 Light를 직접 만든 카페 대화 데이터로 4bit QLoRA 학습했어요. 서비스에는 학습한 모델을 GGUF(Q4_K_M)로 양자화해 llama-server로 노트북 CPU에서 돌려요.
- **법령 검색:** KURE-v1 원본을 학습 없이 썼어요. 법령 조문 95개를 미리 나눠 두고 질문과 뜻이 가까운 조문을 찾아요.

- 수치 대부분은 합성·공개 데이터 기준이에요. 실제 매장 검증은 다음 과제예요.
- 모델 가중치·LoRA 어댑터는 용량과 학습 데이터 라이선스(ScanNet++, DMS 비상업) 때문에 저장소에 올리지 않았어요.
- 보강 필요: A.X 학습 설정 (학습 문장 수, LoRA r·alpha, 에폭, 최종 모델 이름 run8a / run12a 중 무엇인지)

## 폴더

```
frontend/            사장님이 보는 화면 (브라우저)
  app/                 앱 화면: home·upload·plan.html, theme.css, messages.js, build3d.js, view3d.js, 아이콘
  viewer/              3D 보기: index.html, main.js, style3d.js, decor.js, equip3d.js … (+ 화면 시험 test-*.mjs)
backend/             서버와 기능 모듈 (Python)
  server/              FastAPI 앱 서버: app.py, pipeline.py, video_pipeline.py, viewer3d.py … 경로는 paths.py 한 곳
  space/               영상 → 공간 복원 (MASt3R-SLAM·SpatialLM 연결, 면적 확인)
  layout/              가구 배치·말로 고치기·도면 (C1) + 3D 장면 만들기(c1_view)·시제품 서버(serve.py)
  assets/              3D 모델·질감 목록, 스타일 프리셋 (파일 자체는 저장소 밖)
  vision/              재질·부착물 인식 VL (추론·평가·학습 스크립트)
  acoustic/            음향: 울림 시간, 좌석 음량, 스피커 자리
  llm/                 A.X 연결, 법령 검색, 개업 점검, 건축물대장
training/            학습·실험 기록 (앱이 부르지 않음)
  vision/              VL 학습 계획·평가 결과·학습 기록, 소방 설비 데이터 만들기
  space/sft/           SpatialLM 파인튜닝 설정
  synth/               합성 상가 만들기
  layout/              배치 검토 결과(reports, reviews)
  app_link/            앱 연결 옛 전달본
docs/                팀 기준 문서 7종 (목차: docs/interface.md)
  id_spec/             1 통합 ID 명세 (병수)
  schemas/space/       2 공간 스키마, 3 가구 사양표 (혁준)
  schemas/acoustic/    4 음향 스키마 (해찬)
  schemas/llm/         5 점검 결과 형식 (병수)
  schemas/style/       6 스타일 정의표 (혁준)
  api.md               7 앱 API (해찬)
  team/                사람별 작업 기록
data/sample/         작은 예시만
```

## 실행

필요한 것: Python 3, Windows PowerShell(시연 스크립트), 3D 보기용 모델·질감 폴더(SSD `D:\cafe-preset`). 복원·구조 인식을 직접 돌리려면 WSL(Ubuntu) + NVIDIA GPU가 더 필요해요.

### 1. 앱 켜기 (가짜 데이터로 화면만)

```powershell
pip install fastapi uvicorn httpx python-multipart numpy scipy shapely pillow matplotlib
python -m uvicorn app:app --app-dir backend/server --port 8000
```

`http://127.0.0.1:8000/` 을 열어요. 첫 화면 → 매장 정보(주소·영상) → 추천(`/plan`) 순서예요. 영상 분석은 예시 공간(`docs/schemas/space/examples/space_S03.json`)으로 대신해요.

### 2. 실제 모듈을 연결해서 켜기

| 무엇 | 켜는 법 | 없으면 |
| --- | --- | --- |
| 미리 복원해 둔 매장 | `$env:CAFEPRESET_DATA = "<데이터/비전음향 폴더>"` | 예시 공간만 보임 |
| 3D 보기 | `$env:CAFEPRESET_VIEWER_DATA = "D:/cafe-preset"` (모델·질감 폴더) | 3D 칸이 꺼짐 |
| A.X (말로 고치기) | llama-server를 `127.0.0.1:8080`에 켬 (아래 3번) | 가짜 답(`plan_mock`) |
| 건축물대장 | 저장소 맨 위 `.env`에 `JUSO_API_KEY`, `BLD_API_KEY` | 가짜 조회 |
| 법령 검색 | `data/M5/chunks.jsonl`, `data/M5/models/KURE-v1`, `pip install sentence-transformers` (`CAFEPRESET_LAWSEARCH=real`로 강제) | 가짜 검색 |

- 시연과 같은 좌석 수를 보려면 `numpy 2.3.5`, `scipy 1.18.1` 을 써요. 버전이 다르면 좌석 수가 조금 달라질 수 있어요.
- 환경변수 전체와 화면 설명은 [`backend/server/README.md`](backend/server/README.md)에 있어요.

### 3. A.X 서버

```powershell
llama-server.exe -m ax-run8a-Q4_K_M.gguf -ngl 0 -c 4096 --port 8080
```

GPU가 있으면 `-ngl 99`. 연결은 `backend/llm/ax/client/`가 하고, 앱은 `GET /ax`로 진짜·가짜 중 어느 쪽인지 알려 줘요.

### 4. 3D 배치 시제품 (혁준)

SSD(`D:\cafe-preset`)에 A.X 모델과 3D 파일이 있으면 한 번에 켜져요.

```powershell
backend/layout/start_demo.ps1
```

`http://127.0.0.1:8765/viewer/?scene=c1:demo_start_a&style=white_minimal` 을 열어요.

### 5. 모듈 따로 돌리기

| 모듈 | 명령 | 자세히 |
| --- | --- | --- |
| 공간 복원 (WSL) | `bash backend/space/recon_auto.sh <영상.mp4> <결과 폴더>` → `filter_conf.py` → `align_for_spatiallm.py` → SpatialLM | [`backend/space/README.md`](backend/space/README.md) |
| 배치 C1 | `cd backend/layout && python run_c1.py <공간.json> <요구사항.json> --out out` | [`backend/layout/README.md`](backend/layout/README.md) |
| 음향 | `cd backend/acoustic && python -I acoustics.py 예시/space_example.json 예시/candidate_a.json --out 결과 --place` | [`backend/acoustic/README.md`](backend/acoustic/README.md) |
| VL 추론 | `vl_run.py --model Qwen/Qwen3-VL-4B-Instruct --quant 4bit --adapter <어댑터>` | [`training/vision/README.md`](training/vision/README.md) |
| 법령 검색 | `import law_search as LAW; LAW.search("가게 문 앞에 턱이 있으면?")` | [`backend/llm/lawsearch/README.md`](backend/llm/lawsearch/README.md) |
| 합성 상가 | `python run_batch.py 0 1000 --out <폴더> --blender <blender.exe>` | [`training/synth/README.md`](training/synth/README.md) |

- 보강 필요: 공간 복원·SpatialLM 환경 설치 순서 (MASt3R-SLAM·SpatialLM conda 환경, `main_wsl_thread.patch` 적용)

## 시험

```bash
python -m unittest discover -s backend/server      # 앱 서버
cd backend/layout && python -m unittest             # 배치 C1 (SSD 모델 파일 필요)
cd backend/acoustic && python -I test_acoustics.py  # 음향
cd backend/llm/checkup && python -m unittest test_checkup
```

12.15 main 기준 C1 자동 시험 116/116, 3D 화면 시험 36/36 통과.

## 팀원별 작업

| 팀원 | 담당 | 주요 결과물 | 서비스에 쓰인 곳 |
| --- | --- | --- | --- |
| 조혁준 (팀장) | 공간 복원, 구조 인식, 합성 상가, 배치, 스타일, 3D·도면 | MASt3R-SLAM 자동 복원, SpatialLM 파인튜닝, 합성 상가, C1 배치, 공간 스키마, 가구 사양표, 스타일 정의표, 3D 뷰어 | `backend/space` `backend/layout` `backend/assets` `frontend/viewer` `docs/schemas/space` `docs/schemas/style` |
| 정해찬 | 재질·설비 VL, 음향, 앱 | Qwen3-VL-4B QLoRA, 음향 엔진, 앱 서버·화면 | `backend/vision` `backend/acoustic` `backend/server` `frontend/app` |
| 김병수 | A.X 대화, 법령 검색, 점검 | A.X QLoRA·안전장치, KURE 법령 검색, 점검 로직, 건축물대장 조회 | `backend/llm` |

사람별 일정·주고받은 것: [`docs/team/`](docs/team/)

### 조혁준 — 공간과 배치

- **합성 상가** (`training/synth/`)
  - Blender로 가상 상가를 만들고 걷는 영상과 정답을 같이 뽑았어요.
  - v1.1 직사각형 1,000장면, v2는 구조를 다양하게 (설계 500개 중 ㄱ자 34%, 모서리 상가 28%, 벽 기둥 41%, 막 찍기 카메라 30%).
  - 처음엔 흰 벽을 정면으로 보고 빨리 돌아 복원이 끊겼어요 → 카메라 회전을 초당 25°로 자르고 벽 장식을 넣었어요.
- **공간 복원** (`backend/space/`)
  - MASt3R-SLAM을 학습 없이 써요. 두 작업이 같이 돌아 점수가 매번 달라서(47–97점) `single_thread`로 고정했어요.
  - 자동 복원 `recon_auto.sh`: 키프레임 기준을 바꿔 가며 다시 하고, 영상 80%를 못 덮으면 다시 찍기를 알려요.
  - 결과: ScanNet++ 19장면 76.4 → 89.2점, 시연 공간 가로·세로 오차 3.2%.
- **구조 인식** (`training/space/sft/`)
  - SpatialLM 1.1 전체 파인튜닝 (학습 1,982 · 검증 93장면, A100 80GB, 약 60GB 필요).
  - 검증 F1: 벽 .75 → .89, 문 .31 → .75, 창 .43 → .79, 기둥 0 → .88, 카운터 0 → .89.
  - 파인튜닝 모델이 벽을 1–2° 기울여 내는 문제는 6° 안이면 축에 맞추고 벽 끝을 이어 고쳤어요.
- **공간 JSON** (`backend/space/vl2_space.py`, `area_check.py`): 복원·인식·VL 결과와 건축물대장 전용면적을 합쳐 빈 상가 설계도를 만들고 `validate_space.py`로 검사해요.
- **배치 C1** (`backend/layout/`)
  - 순서: 주방·카운터 → 좌석 → 안전 재조정 → 좌석 채우기 → 독립 점검. 3스타일을 같이 만들어요.
  - 통로 규칙: 주 통로 1.2 m, 좌석·직원 통로 0.9 m, 쇼케이스 앞 0.9 m, 의자 빼는 여유 0.3 m. 어기는 수정은 반영하지 않고 이유를 알려요.
  - 수정 명령 11종(옮기기·돌리기·추가·없애기·크기·재질·좌석 수·되돌리기 등)을 A.X 출력에서 받아 실행해요 (`ax_bridge.py`, `modify.py`).
  - 결과: 자동 시험 116/116, 말로 연속 수정 150/150 반영, 까다로운 공간 19곳 중 17곳 통과 (남은 2곳은 너무 작거나 좁아 일부러 거절).
- **공간 스키마** (`docs/schemas/space/`, `space_json_v1.19`)
  - 팀 모듈이 주고받는 JSON 세 가지를 정했어요: 공간 JSON(벽·문·창·기둥·재질·설비), 배치 후보 JSON(가구·좌석·스피커), 실행 결과 JSON(수정 명령 성공·실패 이유).
  - VL에 넘기는 키프레임 파일 형식, A.X에 넘기는 물체 목록 문장도 여기서 정해요.
  - `gen_schemas.py`로 JSON Schema를 만들고 `validate_space.py`로 검사해요. 예시는 `examples/`의 S03.
- **가구 사양표** (`docs/schemas/space/가구사양표.md`, v1.2)
  - 가구 종류마다 기본 크기, 좌석 수, 상판 크기·높이, 크기 조절 범위를 정했어요. C1 배치·음향·3D·A.X 학습 데이터가 같은 값을 써요.
  - 모델 ID 54개의 크기·3D 모양 기준이에요.
- **스타일 정의표** (`docs/schemas/style/`, 값은 `backend/assets/style_presets.json`)
  - 3스타일(화이트 미니멀 · 빈티지 인더스트리얼 · 모던)마다 기본 가구 모델, 가구 색, 바닥·벽·천장 마감, 카운터, 색온도·조명, 칸막이를 정했어요.
  - 스타일별 배치 값(간격·밀도·가구 순서)은 C1 코드에서 표를 만들어 문서와 코드가 같게 맞춰요 (`style_table_c1.py --check`).
  - 스타일을 바꿀 때 마감·조명도 같이 바꾸고, 사장님이 직접 고친 마감은 남기는 규칙(`set_style`)도 여기서 정해요.
- **3D·도면** (`frontend/viewer/`, `backend/assets/`)
  - three.js 뷰어: 스타일별 장면, 가구 눌러 고르기, 방향 버튼, 말로 바꾼 재질·조명 반영.
  - 가구 모델 21개(`check_models.py` 21/21), 재질 16종. 출처·라이선스는 `ASSETS.csv`.
  - A3 평면도 PDF·PNG·SVG·DXF 내려받기.

### 정해찬 — 재질·설비, 음향, 앱

- **재질·설비 데이터** (`backend/vision/make_m3_dms.py`, `make_m3_fixtures.py`, `training/vision/m3_fixtures_lvis/`)
  - 카페 재질 데이터가 없어 공개 데이터를 모아 학습 묶음으로 바꿨어요: 재질 14종 816장(Apple DMS 라벨 + Open Images 사진), 소방 설비 4종 1,500장(Fire-ART · FireNet · UMD), 에어컨·환기구 128장(LVIS + 웹 CC 사진).
  - 재질 라벨 948장을 직접 눈으로 확인해 615장만 남기고 169장은 뺐어요. 이름이 제각각인 라벨은 14종으로 맞췄어요.
  - 평가 사진(공개 90장, 실제 매장 7곳 42장)은 학습에 넣지 않고 따로 뒀어요.
- **재질·설비 VL** (`backend/vision/`, `training/vision/`)
  - 사진 한 장 → 바닥·벽·천장 재질(14종 + 기타)과 소방 설비 박스를 JSON으로 답해요.
  - Qwen3-VL-4B 4bit QLoRA (r 16, alpha 32, lr 1e-4, 2에폭). v1(4080 SUPER, 1,932장, 52분) → v2a(4060 노트북, 2,444장, 2시간 12분).
  - 원본 모델은 천장을 거의 다 '텍스'로 답했어요 → 목록 밖 재질은 `other`로 답하게 하고, 에폭시를 콘크리트에 합치고, 설비 사진을 1,000 → 1,500장으로 늘렸어요 (v2a).
  - 평가 90장: 바닥 71.9 → 84.4%, 벽 87.2 → 84.6%, 천장 33.3 → 88.9%, 설비 정밀도 73.7 → 88.1%.
  - 실제 매장 7곳 42장: 바닥 13.9 → 52.8%, 천장 38.1 → 73.8%. 소화기·비상구 표시는 모두 찾았어요.
  - 남은 약점: 흰 칠한 벽돌 → 페인트, 감지기 ↔ 스프링클러. 그래서 앱에서는 "확인 필요"로 보여 주고 사장님이 있음·없음을 골라요.
- **VL → 공간 JSON** (`backend/vision/vl_to_space.py`)
  - 여러 키프레임의 답을 점 지도로 3D 위치에 옮기고, 2장 이상에서 본 설비만 남기고, 바닥·벽·천장 재질은 투표로 정해요.
  - 바닥·천장을 본 사진이 없으면(어두운 노출 천장) 전체 답으로 투표하고 신뢰도를 낮춰요. 매장 7곳에서 1장짜리 환기구 31개 중 28개가 헛잡음이라 환기구는 2장 이상만 남겨요.
  - 시험 25개: 가상 방에 카메라 7대를 두고 위치·투표·`validate_space.py` 통과를 확인해요.
- **음향** (`backend/acoustic/`)
  - 실측 정답 데이터가 없어 학습 모델 대신 공식으로 계산해요. 재질을 바꾸면 0.02초 만에 다시 계산하고, 어떤 재질이 울림을 늘렸는지 숫자로 보여요.
  - 울림 시간: 재질 + 가구 + 손님의 흡음량으로 Eyring 식. 1.0초를 넘으면 천장 흡음재 넓이를 제안해요.
  - 좌석 음량 히트맵: 0.25 m 칸마다 귀 높이(1.2 m) 소리 크기. 멀수록 작게, 가구·가벽에 가리면 줄여요.
  - 스피커 자동 배치(`--place`): 천장 0.5 m 격자, 벽에서 0.6 m, 스피커끼리 1.5 m 이상, 주방 제외. 좌석 차이가 줄도록 한 대씩 옮기고 1·2·3대를 비교해요.
  - 가구 모델 54개마다 흡음값을 따로 두었어요 (`values/`, 흡음률은 pyroomacoustics 재질표, MIT).
  - 시연 공간: 3대면 좌석 음량 차이 0.3 dB, 천장 흡음재 24㎡로 울림 1.60 → 0.99초. 실측 검증은 하지 않았어요.
  - 시험 55개 (`test_acoustics.py`).
- **음향·VL 스키마** (`docs/schemas/acoustic/`, 음향VL_schema v4.4)
  - 팀 기준 문서 4번. VL 결과(④), 히트맵(⑤), 음향 요약(⑥) 세 파일의 형식과 값 표(`values.md`)를 정했어요.
  - 경고는 문장 대신 코드와 숫자(`rt60_over`, `seat_spread_over`)로 넘기고, 사장님께 보이는 문구는 ID 명세에서 정해요. `check.py`로 예시를 검사해요.
- **앱** (`backend/server/`, `frontend/app/`, API 문서 `docs/api.md`)
  - FastAPI 서버 하나에 모든 모듈을 이었어요: 주소·영상 받기 → 분석 단계 표시 → 배치 3안 → 대화 수정 → 음향·점검·법령 검색 → 도면 내려받기.
  - 먼저 예시 공간 JSON과 가짜 응답(`*_mock.py`)으로 화면 전체를 잇고, 실제 모듈 결과로 하나씩 바꿨어요 (12.11 통합, 12.14 검증).
  - 오래 걸리는 분석은 `job_id`를 바로 돌려주고 화면이 1초마다 진행 단계를 물어봐요. 8GB 노트북이라 GPU 모델은 한 번에 하나만 올려요.
  - 뜻이 분명한 가구 말(옮기기·돌리기·추가·없애기)은 A.X 없이 바로 실행하고, 못 하는 말은 가능한 것을 안내해요 (`guide.py`, `moves.py`).
  - 화살표 버튼(10 cm·30 cm·1 m), 제품 골라 추가·바꾸기, 도면 내려받기.
  - API 41개, 시험 79개 (`test_app.py`).
- **시연 영상**
  - 실제 앱 화면을 녹화해 4분 06초 시연 영상(자막·더빙)과 42초 숏폼을 만들었어요. 맨 위 "시연" GIF가 그 요약이에요.
  - 매장 원본 영상에는 사람이 나와 저장소에 올리지 않았어요.

### 김병수 — A.X 대화, 법령, 점검

- **A.X 대화** (`backend/llm/ax/`)
  - A.X 4.0 Light를 4bit QLoRA로 학습해 요구사항 정리, 수정 명령(`ops`), 되묻기, 후보·점검 설명을 맡겨요.
  - GGUF Q4_K_M로 양자화해 llama-server로 띄우고, 노트북 CPU에서 답 하나 약 1초.
  - 평가 500문항 의도 맞힘 62 → 98%.
  - 안전장치(`postcheck.py`): 고정 물체·주방 장비 이동은 거절, 명세 밖 명령은 되묻기, "창가 쪽으로"는 창 벽 방향으로 고침.
  - 시험 화면(`playground/`)으로 직접 대화해 볼 수 있어요.
  - 보강 필요: 학습 데이터 규모, QLoRA 설정, 원본·Qwen·최종 모델 비교표, 양자화 전후 용량·속도·정확도
- **법령 검색** (`backend/llm/lawsearch/`)
  - KURE-v1로 질문과 뜻이 가까운 조문을 최대 5개 찾아요. 답을 지어내지 않고 허가 판단도 하지 않아요.
  - 조문 95개 (식품위생, 건축물 용도, 주차장, 간판, 장애인 편의시설, 다중이용업소 안전).
  - 평가 100문항 Recall@5 92.5%.
  - 보강 필요: 법령 원문을 모은 방법
- **개업 점검** (`backend/llm/checkup/`): 공간 JSON·사장님 입력·건축물대장 → 항목별 상태와 이유, 3D 위치. 모르는 항목은 "직접 확인할 것"으로 보여요.
- **건축물대장** (`backend/llm/bld/`): 주소로 주용도·층·전용면적을 조회해요.

## 규칙

| 규칙 | 내용 |
| --- | --- |
| 맡은 폴더만 | 위 팀 표의 내 폴더만 고침 |
| 기준 문서 | `docs/`는 그 문서의 기준인 사람만 고치고, 그 문서만 바꾼 PR을 따로 열어 세 명 모두 확인. `docs/interface.md` 버전·변경 기록도 같이 |
| main | 직접 push 금지. 브랜치 → PR → 리뷰 → Squash 머지 |
| 팀장 | 혁준. 저장소·공용 파일 관리 |
| 리뷰·머지 | 해찬·병수의 PR → **혁준이 리뷰하고 머지**. 혁준의 PR → **해찬이 리뷰하고 머지** |
| 올리지 않는 것 | `.env`, API 키, 영상·점구름·합성 데이터, 모델 가중치 |
| 검사 | `docs/`를 바꾼 PR은 GitHub Actions가 스키마 예시를 자동 검사 |

## 검사를 내 컴퓨터에서

```bash
pip install jsonschema
cd docs/schemas/space/tools && python validate_space.py ../examples/space_S03.json ../examples/candidate_S03_a.json --result ../examples/exec_result_S03_a.json
cd docs/schemas/acoustic && python check.py
```

Windows에서 한글이 깨지면 `PYTHONIOENCODING=utf-8`을 먼저 설정하세요.
