# Cafe-Preset

카페 사전 점검 서비스 · 다이브 1기 NLP/LLM 팀 프로젝트 (발표 12.17)

매장 영상을 찍으면 공간을 복원하고, 배치·음향·스타일 후보를 만들고, 개업 전 점검 항목을 알려 주는 서비스예요.

## 팀

| 이름 | 담당 | 폴더 |
| --- | --- | --- |
| 조혁준 (팀장) | 공간: 복원, SpatialLM, 합성 상가, C1 배치, C5 3D, C6 도면 | `members/hyukjun/` |
| 정해찬 | VL·음향, 앱 | `members/haechan/` |
| 김병수 | LLM: A.X, KURE, C3 점검, C4 스타일 | `members/yappang/` |

## 폴더

```
docs/            팀 기준 문서 7종 (목차: docs/interface.md)
  id_spec/         1 통합 ID 명세 (병수)
  schemas/space/   2 공간 스키마, 3 가구 사양표 (혁준)
  schemas/acoustic/4 음향 스키마 (해찬)
  schemas/llm/     5 점검 결과 형식, 6 스타일 정의표 (병수)
  api.md           7 앱 API (해찬)
data/sample/     작은 예시만
members/         각자 작업 폴더 (12.11에 src/로 합침)
```

`docs/`를 고칠 때 서로 작업하는 방법은 [docs/작업방법.md](docs/작업방법.md)에 있어요.

## 규칙

| 규칙 | 내용 |
| --- | --- |
| 내 폴더만 | `members/내이름/`만 고침 |
| 기준 문서 | `docs/`는 그 문서의 기준인 사람만 고치고, 그 문서만 바꾼 PR을 따로 열어 세 명 모두 확인. `docs/interface.md` 버전·변경 기록도 같이 |
| main | 직접 push 금지. 브랜치 → PR → 리뷰 → Squash 머지 |
| 팀장 | 혁준. 저장소·공용 파일 관리 |
| 리뷰·머지 | 해찬·병수의 PR → **혁준이 리뷰하고 머지**. 혁준의 PR → **해찬이 리뷰**, 승인 후 혁준이 머지 |
| 올리지 않는 것 | `.env`, API 키, 영상·점구름·합성 데이터, 모델 가중치 |
| 검사 | `docs/`를 바꾼 PR은 GitHub Actions가 스키마 예시를 자동 검사 |

## 검사를 내 컴퓨터에서

```bash
pip install jsonschema
cd docs/schemas/space/tools && python validate_space.py ../examples/space_S03.json ../examples/candidate_S03_a.json --result ../examples/exec_result_S03_a.json
cd docs/schemas/acoustic && python check.py
```

Windows에서 한글이 깨지면 `PYTHONIOENCODING=utf-8`을 먼저 설정하세요.
