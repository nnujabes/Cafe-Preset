# 카페프리셋 앱 (시험)

실행 (저장소 루트에서):
```bash
python -m uvicorn app:app --app-dir members/haechan/app --port 8000
```
`http://localhost:8000/` → 주소 → 영상(`/upload`) → 매장 정보(`/details`) → 점검(`/checkup`).
재질 선택(`/material`)은 혁준 답을 기다리는 중이라 흐름에서 뺌 (docs/api.md 8장 10번).

- 건축물대장: 환경변수 `JUSO_API_KEY`·`BLD_API_KEY`가 둘 다 있으면 실제 조회, 없으면 가짜 조회. `CAFEPRESET_LOOKUP=real|mock`으로 강제 (`real`인데 환경변수가 없으면 `building.py`가 저장소 루트 `.env`를 읽음)
- 영상 분석은 아직 가짜: `quality → recon → detect → vl → merge` 단계를 지나고 결과는 `docs/schemas/space/examples/space_S03.json` 복사본. 파일 이름에 "오류"가 있으면 `recon`에서 멈춤
- 점검: 병수 `checkup.run()`에 예시 공간 JSON + 사장님 입력 + 건축물대장 값을 넣어 돌림
- 외부 CDN 없음 (글꼴은 시스템 글꼴)

시험: `python -m unittest discover -s members/haechan/app`
