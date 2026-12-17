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

## 쓰는 모델과 결과

| 단계 | 모델·방법 | 결과 (학습 전 → 후) |
| --- | --- | --- |
| 3D 복원 | MASt3R-SLAM | ScanNet++ 19장면 정확도 76.4 → 89.2점, 시연 공간 가로·세로 오차 3.2% |
| 구조 인식 | SpatialLM 1.1 (합성 상가 + ScanNet++ 파인튜닝) | 벽·문·창 F1 0.50 → 0.81 |
| 재질·설비 | Qwen3-VL-4B (QLoRA) | 천장 재질 33 → 89% (공개 사진 90장) |
| 배치 | C1 규칙 기반 | 까다로운 공간 17/19곳 통과, 자동 시험 116/116 |
| 말로 고치기 | A.X 4.0 Light (QLoRA, 4bit) | 의도 맞힘 62 → 98% (평가 500문항), 노트북에서 답 하나 약 1초 |
| 음향 | Eyring 공식 | 스피커 3대로 좌석 음량 차이 0.3 dB |
| 법령 검색 | KURE-v1 | 맞는 조문 5위 안 92.5% (질문 100개) |

> 수치 대부분은 합성·공개 데이터 기준이에요. 실제 매장 검증은 다음 과제예요.

## 팀

| 이름 | 담당 | 폴더 |
| --- | --- | --- |
| 조혁준 (팀장) | 공간: 복원, SpatialLM, 합성 상가, C1 배치, C5 3D, C6 도면 | `backend/space` `backend/layout` `backend/assets` `frontend/viewer` `training/space` `training/synth` `training/layout` |
| 정해찬 | VL·음향, 앱 | `frontend/app` `backend/server` `backend/vision` `backend/acoustic` `training/vision` |
| 김병수 | LLM: A.X, KURE, C3 점검, C4 스타일 | `backend/llm` |

사람별 작업 기록: [`docs/team/`](docs/team/)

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

## 앱 켜기

```powershell
pip install fastapi uvicorn httpx python-multipart numpy scipy shapely pillow matplotlib
python -m uvicorn app:app --app-dir backend/server --port 8000
```

`http://127.0.0.1:8000/` 을 열어요. 3D 보기는 모델·질감 폴더를 `CAFEPRESET_VIEWER_DATA` 로 알려 줘야 켜져요. 자세한 설정은 [`backend/server/README.md`](backend/server/README.md)에 있어요.

## 3D로 배치 보기 (혁준 시제품)

모델·질감 파일이 든 SSD(`D:\cafe-preset`)가 있어야 해요. PowerShell에서:

```powershell
backend/layout/start_demo.ps1
```

열리는 주소와 할 수 있는 일은 [`docs/team/hyukjun.md`](docs/team/hyukjun.md)에 있어요.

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
