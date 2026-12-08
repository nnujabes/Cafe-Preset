# 카페프리셋 앱 (시험)

필요한 패키지: `fastapi`, `uvicorn`, `httpx`(시험), `python-multipart`(영상 올리기)
```bash
pip install fastapi uvicorn httpx python-multipart
```

실행 (저장소 루트에서):
```bash
python -m uvicorn app:app --app-dir members/haechan/app --port 8000
```
`http://localhost:8000/` → 주소 → 영상(`/upload`) → 매장 정보(`/details`) → 재질 확인(`/material`) → 점검(`/checkup`).

- 건축물대장: 환경변수 `JUSO_API_KEY`·`BLD_API_KEY`가 둘 다 있으면 실제 조회, 없으면 가짜 조회. `CAFEPRESET_LOOKUP=real|mock`으로 강제 (`real`인데 환경변수가 없으면 `building.py`가 저장소 루트 `.env`를 읽음)
- 영상 분석은 아직 가짜: `quality → recon → detect → vl → merge` 단계를 지나고 결과는 `docs/schemas/space/examples/space_S03.json` 복사본. 파일 이름에 "오류"가 있으면 `recon`에서 멈춤
- 재질 확인: VL 결과(지금은 예시)의 바닥·천장·벽 재질과 부착물을 보여 주고 틀린 것만 고침 (혁준 12.07). 선택지는 `docs/id_spec/cafepreset_id_spec.json` 그대로. 저장은 임시로 `PUT /stores/{s}/space/surfaces` (API 문서 "정할 것"). 사장님이 고쳤는지 표시는 혁준이 정한 v1.9 이름(`floor_source`·`ceiling_source`, `walls[].material_source`, `fixtures[].source`)을 `app.py` 상수에 모아 둠. v1.9 가 main 에 들어오면 `WRITE_SOURCE_TO_SPACE = True` 로 공간 JSON 에 씀
- 점검: 병수 `checkup.run()`에 예시 공간 JSON + 사장님 입력 + 건축물대장 값을 넣어 돌림
- 외부 CDN 없음 (글꼴은 시스템 글꼴)

시험: `python -m unittest discover -s members/haechan/app`
