# Claude Code 팀 규칙 (Cafe-Preset)

- 답과 문서는 쉬운 한국어로 짧게
- 고치기 전에 그 파일의 기준인 사람을 확인 (`docs/interface.md`). 내 담당이 아닌 `docs/` 파일은 고치지 말고 요청할 내용만 정리
- 기준 문서를 고치면 `docs/interface.md`의 버전과 변경 기록도 같이 고침
- 공간 스키마를 고치면 `docs/schemas/space/tools/gen_schemas.py`를 고치고 실행해 `schemas/`를 다시 만듦 (schemas/*.json 직접 수정 금지)
- 커밋 전 검사: `validate_space.py`(공간), `check.py`(음향)
- 좌표: y=0 = 주 출입구 벽, +y 안쪽, +x 입구에서 본 오른쪽, z 위, 단위 m
- `.env`, 데이터, 모델 가중치는 올리지 않음
- main에 직접 push하지 않음. 브랜치 → PR
- 리뷰·머지: 해찬(`Miita212`)·병수(`yappang`)의 PR은 혁준(`nnujabes`)이 리뷰·머지. 혁준의 PR은 해찬을 리뷰어로 지정 (`gh pr create --reviewer Miita212`), **해찬이 리뷰하고 머지**
- 자기 PR은 자기가 머지하지 않음 (혁준 PR은 해찬, 나머지는 혁준이 머지)
