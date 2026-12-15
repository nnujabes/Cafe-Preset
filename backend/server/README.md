# 카페프리셋 앱 서버

화면 파일은 `frontend/app/`, 3D 보기는 `frontend/viewer/`. 저장소 안 경로는 `paths.py` 한 곳에 모았어요.

필요한 패키지: `fastapi`, `uvicorn`, `httpx`(시험), `python-multipart`(영상 올리기)
```bash
pip install fastapi uvicorn httpx python-multipart
```

실행 (저장소 루트에서):
```bash
python -m uvicorn app:app --app-dir backend/server --port 8000
```
`http://localhost:8000/`(첫 화면) → 매장 정보(`/address` 주소+영상, `/upload` 영상만) → 추천(`/plan`).

- 건축물대장: 환경변수 `JUSO_API_KEY`·`BLD_API_KEY`가 둘 다 있으면 실제 조회, 없으면 가짜 조회. `CAFEPRESET_LOOKUP=real|mock`으로 강제 (`real`인데 환경변수가 없으면 `building.py`가 저장소 루트 `.env`를 읽음)
- 영상 분석은 아직 가짜: `quality → recon → detect → vl → merge` 단계를 지나고 결과는 `docs/schemas/space/examples/space_S03.json` 복사본. 파일 이름에 "오류"가 있으면 `recon`에서 멈춤
- 재질 인식 결과: 추천 화면 오른쪽 아래 "영상에서 찾은 재질"에 바닥·벽·천장 한 줄씩만 보임. 못 찾은 칸은 숨김 (벽은 길이의 절반 넘게 찾았을 때만). 부착물은 화면에 안 보임. `PUT /stores/{s}/space/surfaces` 는 남아 있지만 화면에서 안 씀
- 점검: 병수 `checkup.run()` 결과를 추천 화면의 작은 박스에 보임. 매장 정보를 묻지 않아 `user_input` 은 null → 화장실·조리장 구획·급수·출입구 문턱은 판정 대신 "직접 확인할 것"으로 보임
- 외부 CDN 없음 (글꼴은 시스템 글꼴)

## 미리 복원해 둔 매장 (실제 모듈 연결)

매장 데이터가 있는 PC에서 환경변수를 주고 켜면 영상 화면에 "미리 복원해 둔 매장으로 보기"가 나옴. 추가 패키지: `numpy`, `scipy`, `shapely`, `pillow`. 버전이 다르면 추천 좌석 수가 달라질 수 있음 (S108: `numpy 2.3.5`·`scipy 1.18.1` 은 18/18/18석, `1.26.4`·`1.13.1` 은 16/16/18석). 시연은 앞의 버전으로

```powershell
$env:CAFEPRESET_DATA = "<데이터/비전음향 폴더>"
```
```powershell
python -m uvicorn app:app --app-dir backend/server --port 8000
```

| 단계 | 상태 |
| --- | --- |
| 키프레임·점 지도·3D 복원 | 미리 계산 (`VL2단계_1209/<ID>`) |
| VL 답 | 미리 추론 (`평가/매장_1209_VL2/답_*.jsonl`) |
| VL 답 → 공간 JSON | 실제 (`backend/vision/vl_to_space.py`) |
| 배치 3안 | 실제 (혁준 C1) + 스피커 자동 배치 |
| 음향 히트맵·점검 | 실제 (`backend/acoustic/`, 병수 `checkup.run()`) |
| 말 알아듣기(A.X)·대화 수정·법령 검색·3D 보기 | 가짜 또는 연결 전 |

데이터에는 사람 얼굴이 있을 수 있어 저장소에 넣지 않음.

시험: `python -m unittest discover -s backend/server`

### 시연 추천 문장 (3D 에서 눈에 띄게 바뀌는 것, S107 12.10 확인)

| 스타일 | 처음 마감 | 추천 문장 |
|---|---|---|
| 화이트 미니멀 | 밝은 콘크리트 바닥, 흰 페인트 벽 | 벽을 벽돌로 바꿔 줘 |
| 빈티지 인더스트리얼 | 낡은 콘크리트 바닥, 벽돌 벽 | 벽을 페인트로 바꿔 줘 → 바닥을 타일로 바꿔 줘 |
| 모던 | 월넛 바닥·벽 | 바닥을 타일로 바꿔 줘 → 벽을 페인트로 바꿔 줘 |

바닥·벽은 매장 값이라 세 안에 모두 적용돼요. 의자 교체("다른 의자로 바꿔 줘")는 같은 종류의 1인 의자를 모두 바꾸고, 테이블에 딸린 의자는 못 바꿔요.

### 시험 공간 (T2)

혁준 시험 묶음(`<CAFEPRESET_VIEWER_DATA>/demo_1211/demo_1211/T2/`, 다른 곳이면 `CAFEPRESET_DEMO`)이 있으면 목록에 `T2` 가 같이 나와요. 실제 매장이 아닌 합성 공간이고, 말 없이 추천하면 같이 온 검증 3안을 그대로 써요. 데이터는 저장소에 넣지 않아요.

## 대화에 A.X(M4) 연결

llama-server 가 http://127.0.0.1:8080 에 켜져 있으면 말 알아듣기를 실제 A.X 로 하고, 꺼져 있으면 가짜(`plan_mock`)로 해요. 병수 연결 모듈 `backend/llm/ax/client` 를 import 만 해요.

| 환경변수 | 기본 | 뜻 |
| --- | --- | --- |
| `CAFEPRESET_AX` | `auto` | `auto` / `real`(서버가 꺼져 있으면 오류) / `mock` |
| `CAFEPRESET_AX_URL` | `http://127.0.0.1:8080` | llama-server 주소 |
| `CAFEPRESET_AX_SPEC` | `docs/id_spec/cafepreset_id_spec.json` | 안전장치가 읽는 ID 명세 |

- 지금 어느 쪽인지: `GET /ax` → `{"source": "real" | "mock"}`
- 미리 복원해 둔 매장에서는 A.X 의 `ops` 를 C1 `ax_bridge.apply`(→ `modify.apply`) 로 실행하고 음향을 다시 계산해요. 예시 매장(영상 올리기)은 배치가 가짜라 수정도 가짜예요.
- 대화 기록은 요구사항 단계와 후보별 수정 단계를 따로 두고, 서버를 끄면 사라져요.

## 배치 화면(`/plan`)

| 자리 | 내용 |
| --- | --- |
| 왼쪽 위 | 보기 선택 4개: 빈 공실, 화이트 미니멀, 빈티지 인더스트리얼, 모던 |
| 왼쪽 가운데 | 대화. 스타일을 고르면 그 안을 말로 이어서 고침 (대화는 스타일마다 따로) |
| 왼쪽 아래 | 2D 도면(`도면` / `음향` 전환), 법령 찾기·사전 점검 |
| 오른쪽 | 3D 보기(혁준 viewer), 울림 시간·경고 |

- 화면에 들어오면 `POST /stores/{s}/recommend` 로 묻지 않고 바로 3안을 만듦 (좌석·손님은 C1 기본값). 실패하면 대화로 만들 수 있음
- 도면에서 가구를 누르거나 목록에서 고르면 `selected_object` 로 보냄. 이름·위치 말은 `GET /stores/{s}/candidates/{c}/objects` (A.X 물체 목록 = 혁준 `c1/ax_context.py` 의 이름·위치 말에 번호를 붙임. 러그·펜던트·스피커는 목록에 없음. 2·4인 테이블은 "테이블 세트", 같이 움직이는 묶음은 C1 기준). 다른 가구를 새로 고르면 그 스타일의 A.X 대화 기록을 새로 시작함(되묻는 중은 유지)
- 가구 옮기기 (미리 복원해 둔 매장, `moves.py`): 방향 기준은 입구에서 안을 본 방향(도면 위 = 안쪽)이고 도면에 표시함
  - "벽에 붙여": 고른 가구(묶음)를 말한 방향의 벽까지, 방향이 없으면 가장 가까운 벽까지. 틈 5cm, 실제로 겹치지 않는 가장 먼 곳 (통로가 좁아지면 알림)
  - 말에 방향이 분명하면 A.X 의 방향 대신 그 방향을 씀(거리는 A.X 값). "북쪽·위" = 안쪽, "남쪽·아래·입구 쪽" = 앞
  - 3D 에서 가구를 고르면 위에 단추(↻ 90도·＋ 하나 더·없애기)가 뜸. viewer 가 `window.__toolOp(op)` 로 앱에 넘기고, 앱은 `/rotate`·`/edit` 을 부름. 단추 위 가구 이름은 `window.__toolName(id)` (`plan.html` 의 `toolIn3d`)
  - 화살표 버튼(10cm·30cm·1m)은 A.X 없이 `POST /stores/{s}/candidates/{c}/move` `{target, dx, dy, revision, base_version}`
  - 옮긴 결과는 `move_texts` 문장으로 보이고, 옮기기 전 자리를 점선으로 8초 남김
- 음향은 추천 뒤 후보에만 보임 (`GET /stores/{s}/empty/acoustic` 은 남아 있지만 화면에서 안 씀)

## 범위 밖 말 (`guide.py`)

A.X 의 ops 형식은 그대로 두고, 실행하기 전에 앱이 거름. 못 하는 것은 "지금은 준비된 것이 아니에요. (가능: …)" 과 눌러 말하는 예시로 답하고, 그 말은 A.X 대화 기록에서 지움.

가구 옮기기·돌리기·추가·없애기·전체 배치·되돌리기처럼 뜻이 분명한 말은 A.X 를 거치지 않고 바로 실행 (`pipeline.furniture_words` → 혁준 `c1/say.py`, 응답의 `ax` 는 `"direct"`). A.X 가 꺼져 있어도 이 말들은 됨.

- 직접 고친 것은 통로가 좁아져도 반영하고 알림만, 실제로 겹치면 거절
- "전체 배치를 바꿔 줘"와 "다른 배치 보기"는 통로·문 앞 규칙을 지키는 다른 안만 (`c1/relayout.py`). 없으면 그대로 둠
- 제품 골라 추가: `GET /products` → 종류마다 실제 가진 제품(세 스타일). 왼쪽 목록에서 고르면 `/edit` 의 `model` 로 보냄. 그림은 viewer 의 `__viewer.thumb(file)` 이 모델에서 바로 그림. 화분 제품은 `backend/assets/plant_models.json`
- 바꾸기: 3D 단추 "바꾸기" → 왼쪽 목록에서 제품을 누르면 `/edit` `{op: "replace", target, type, model}`. 같은 종류면 모양만, 다른 종류면 빼고 그 자리에 놓음 (안 들어가면 그대로 두고 안내)
- 좌석 줄이기·늘리기·다른 배치 보기는 대화창의 예시 단추 (A.X 없이 바로)
- "도면 내려받기": `GET /stores/{s}/candidates/{c}/drawings` → A3 평면도 묶음(PDF·PNG·SVG·DXF). `matplotlib` 필요

되는 것의 목록은 혁준 `backend/layout/capabilities_1210.json`.

| 거르는 것 | 안내 |
| --- | --- |
| 벽 전체 유리, 목록에 없는 재질 | 그 면의 가능한 재질·색 |
| 의자·소파·암체어 크기 | 테이블 0.8·1.2배, 바 테이블·화분·선반 등 0.5~1.5배 |
| 다른 종류·벽 벤치 모델 교체, 이 PC 에 없는 모델 | 가능한 범위 |
| 창문 등 없는 것, 펜던트·스피커 놓기 | 가능한 것 |
| 창이 없는 매장의 "창가에" | 입구·카운터 앞·안쪽 |
| 이미 그 재질·색 | "이미 …예요" |

"다른 의자로" 처럼 A.X 가 되물으면 그 종류에 실제로 있는 모델 재질을 선택지로 보임. A.X 가 물체 ID 대신 다른 이름을 내면 고른 가구로 바꿈.

다른 말을 했는데 앞과 같은 ops 가 나오면 대화 기록 없이 한 번 더 묻고, 같은 되묻기가 두 번이면 가능한 것을 안내함.

## 3D 보기

혁준 viewer(`frontend/viewer`)를 고치지 않고 앱이 내줘서 틀(iframe) 안에 띄워요. 장면은 파일로 쓰지 않고 요청받을 때 만들어요.

| 항목 | 내용 |
| --- | --- |
| 모델·질감 | `CAFEPRESET_VIEWER_DATA`(기본 `D:/cafe-preset`)의 `assets/models`·`materials`·`textures` 만 내줌. 비우면 3D 끔 |
| 장면 | `GET /assets/c1view/app_<매장>_<empty|a|b|c>_<표시>.json` |
| 3D 에서 옮기기 | 혁준 viewer 의 고르기·끌기·버튼(0.3m)을 그대로 씀. `POST /api/c1/move` `{scene, target, dx, dy}` 를 앱이 받아 그 매장 후보를 C1 으로 고치고, 도면·카드도 같이 바뀜. viewer 패널은 이 칸만 보임. 9739054 의 끌기는 `pickRay.pickRay` 오류가 있어 `plan.html` 의 `fix3dDrag` 로 우회(고쳐지면 지움) |
| 인터넷 | viewer 가 three.js 를 CDN 에서 받아서 필요함 |
| 말로 바꾼 마감·조명 | 혁준 `c1_view.view_of` 가 C1 의 `*_source: "user"` 표시를 `finish_overrides` 로 바꾸고 `c1_lighting` 과 함께 담음 |
| 가구 | 화분·러그·커튼, 말로 바꾼 가구 모델·색도 보임 (viewer 380bfd8) |
