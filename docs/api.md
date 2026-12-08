# 앱 API 문서

- 팀 기준 문서 7종 중 7번 · 기준: 해찬 · **v0.3 초안 (12.08), 팀 확인 전**
- 참조: 통합 ID 명세 v2.1 (12.08), `space_json_v1.9 (12.08)`, `음향VL_schema v4.4 (12.08)`, 점검 결과 형식 v0.5 (12.08)
- 정하는 것: 앱 주소(엔드포인트), 호출 순서, 작업 상태·단계 이름, 오류 코드, 모델 올리고 내리는 순서
- 정하지 않는 것: JSON 구조(각 스키마), 이름·사장님께 보이는 문구(ID 명세), 화면 모양
- 표시: **만듦** = 코드 있음(`members/haechan/app/`, #49) · **제안** = 이 초안에서 처음 정함 · **정할 것** = 8장

## 1. 기본

| 항목 | 내용 |
| --- | --- |
| 서버 | FastAPI 하나. 시연 4060 노트북(8GB)에서 로컬 실행, 사용자 1명 |
| 형식 | JSON. 공간 JSON·배치 후보·실행 결과·음향·점검은 **각 스키마 그대로** 주고받음 (앱이 필드를 바꾸지 않음) |
| 오래 걸리는 일 | 바로 `job_id`를 돌려주고, 화면이 `GET /jobs/{id}`를 **1초마다** 물어봄 (만듦) |
| GPU | 모델은 **한 번에 하나** (5장) |
| 모든 결과 화면 | "허가 판단이 아닌 사전 점검이에요" 표시 (ID 명세 3.2), M6 이미지는 "분위기 참고 이미지" |

## 2. 화면 흐름

| 순서 | 화면 | 부르는 주소 | 안에서 도는 것 |
| --- | --- | --- | --- |
| 1 | 주소 입력 (도로명 + 동·호수 한 칸) | `POST /stores` → `PUT /stores/{s}/input` | 건축물대장 조회 (병수) |
| 2 | 영상 올리기 | `POST /stores/{s}/video` | — |
| 3 | 분석 진행 | `POST /stores/{s}/analyze` → `GET /jobs/{id}` | 품질 검사 → M1 복원 → M2 인식 → M3 VL → 공간 JSON 합치기 |
| 4 | 사장님 입력 (분석 중에도 가능) | `PUT /stores/{s}/input` (`user_input` 5키) | 저장만 |
| 4.5 | 재질·부착물 확인 (분석 뒤) | `GET`·`PUT /stores/{s}/space/surfaces` | 고친 값과 고친 표시 `source`를 공간 JSON에 적음 (3.2) |
| 5 | 확인 질문 | `GET /stores/{s}/questions` → `POST …/{object_id}` | — |
| 6 | 원하는 카페 말하기 → 후보 3개 | `POST /stores/{s}/chat` | M4 A.X → C4 → C1 후보 a·b·c → C2 음향 → C3 점검 |
| 7 | 후보 보기: 3D·히트맵·점검 목록 | `GET …/candidates/{c}`, `…/acoustic`, `…/checkup` | — |
| 8 | 말로 수정 (반복) | `POST /stores/{s}/chat` | M4 → C1 → C2 → C3 (4.2) |
| 9 | 조문 설명, 관련 법령 찾기, 분위기 이미지, 도면 | `…/explain`, `…/law/search`, `…/mood-image`, `…/drawings` | 문장 틀(A.X 안 부름), M5 뜻 검색(답을 만들지 않음), M6, C6 |

- `user_input` 5키: `toilet`, `kitchen_partition`, `water_supply`, `entrance_step`, `district` (점검 형식 2.3). `unknown` = "모름", `null` = 아직 안 받음
- 크기 보정 (공간 v1.9 `scale_method` `furniture`, 혁준 12.07 "A+B"): 크기는 인식한 가구 크기로 맞추고, 전용면적은 확인만 함. 전용면적이 없을 때는 3.2
- 주소를 분석 뒤에 바꾸면 `area_check_ratio`만 다시 계산하는지 → 8장 1번

## 3. 주소 (엔드포인트)

`{s}` 매장 ID, `{c}` 후보 `a`·`b`·`c`. "만드는 값"은 응답 안 JSON을 누가 만드는지.

| 방법·주소 | 보내는 것 | 받는 것 | 만드는 값 | 상태 |
| --- | --- | --- | --- | --- |
| `GET /health` | — | 서버 상태, 지금 GPU에 올라간 모델 | 앱 | 제안 |
| `GET /stores` | — | 매장 목록 `store_id`, `state`, `saved` | 앱 | 제안 |
| `POST /stores` | `{"name"}` | `{"store_id"}` | 앱 | **만듦** |
| `GET /stores/{s}` | — | `state`, 진행 중 `job_id`, `meta.version`, 후보별 `revision` | 앱 | 제안 |
| `PUT /stores/{s}/input` | `{"address", "user_input"}` | `{"address", "job_id"}` → 작업 결과 `building`, `candidates`, `notes` | 건축물대장(병수) | **만듦** (가짜 조회) |
| `POST /stores/{s}/video` | 파일 (multipart `file`) | `{"job_id"?, "size"}` | 앱 | 시험 중 (8장 3번) |
| `POST /stores/{s}/analyze` | — | `{"job_id"}` | 공간(혁준)·VL(해찬) | 제안 |
| `GET /jobs/{job_id}` | — | `{"status", "step", "result", "error"}` | 앱 | **만듦** |
| `GET /stores/{s}/space` | — | 공간 JSON (v1.9, 3.2) + 경고 문구 | 공간 | **만듦** (예시 JSON) |
| `GET /stores/{s}/space/surfaces` | — | 바닥·천장·벽 재질, 부착물, 각각 `conf`·`source`, 선택지(ID 명세 json) | 앱 (공간 JSON에서 꺼냄) | **만듦** (#62) |
| `PUT /stores/{s}/space/surfaces` | 틀린 것만 `{floor, ceiling, walls: {id: 재질}, fixtures: {remove, add}}` | 위와 같음 | 앱 → 공간 JSON 같은 칸 | **만듦** (주소는 임시, 8장 10번) |
| `GET /stores/{s}/questions` | — | 확인 질문 `object_id`, 문장 | 공간·앱 | 제안 |
| `POST /stores/{s}/questions/{object_id}` | `{"answer": "yes"/"no"}` | 반영 결과 | 공간 | 제안 (8장 2번) |
| `POST /stores/{s}/chat` | 4.1 | 4.1 | LLM(병수)·공간·음향·점검 | 제안 |
| `GET /stores/{s}/candidates` | — | 후보 요약 3개 | 공간 | 제안 |
| `GET /stores/{s}/candidates/{c}` | — | 배치 후보 JSON | 공간 | 제안 |
| `GET /stores/{s}/candidates/{c}/acoustic` | `?occupancy=` | 음향 요약, 히트맵, `stale` | 음향(해찬) | 제안 |
| `GET /stores/{s}/checkup?candidate_id={c}` | — | 점검 결과 JSON, `stale` | 점검(병수) | 제안 |
| `POST /stores/{s}/law/search` | `{"query"}` | `{found, best, results: [{chunk_id, law, where, summary, text}]}` 최대 5개 | 법령 검색 M5(병수) | **만듦** (#66, 파일 없으면 가짜 검색) |
| `POST /stores/{s}/checkup/{item_id}/explain` | — | 점검 설명 문장 | 연결 모듈(ID 명세 2.7 문장 틀) | 제안 |
| `POST /stores/{s}/candidates/{c}/captures` | 3D 캡처 PNG | 저장 확인 | 공간(C5) | 제안 |
| `POST /stores/{s}/candidates/{c}/mood-image` | — | `{"job_id"}` | M6(해찬) | 제안 |
| `GET /stores/{s}/candidates/{c}/mood-image` | — | 이미지, `stale` | M6 | 제안 |
| `GET /stores/{s}/candidates/{c}/drawings` | — | 도면 ZIP | 공간(C6) | 제안 |

- `occupancy`: `occ_empty`, `occ_weekday`(기본), `occ_peak` (음향 v4.3)
- 공간 경고 7개는 `cafepreset_id_spec.json`의 `warnings_space` 문구를 그대로 씀 (앱에 직접 적지 않음)

### 3.1 건축물대장 작업 결과 (지금 가짜 조회 모양)

| 경우 | `result` |
| --- | --- |
| 찾음 | `building` {`address`, `use`, `floor`, `area_registered_m2`, `violation`}, `notes: []` |
| 일반건축물 | 위와 같고 `notes`에 "층 전체 면적" 안내 |
| 호실 여럿 | `building: null`, `candidates.units: ["101호", …]` |
| 못 찾음 | `building: null`, `notes` |
| 실패 | 작업 `failed`, `error` |

- 앱은 실제 함수 모양 그대로 씀 (#62): `candidates`는 `{addresses, dongs, units}`, `units` 항목은 `{dongNm, hoNm, floor}` · `violation`은 항상 `null` (점검 2.4) · `detail` 키가 있음 · 실패해도 `building`은 객체이고 안의 값만 `null` (공간 JSON과 맞추기는 8장 4번)
- `notes`는 개발용이라 화면에 안 보이고 로그에만 남김. 사장님께는 정해진 문장 두 개만 (병수 #62 리뷰)
- 법령 검색: `query`가 비면 422 `bad_input`, 준비 전이면 409 `not_ready`·`reason: warming`(먼저 `ready()` 확인), 못 찾으면 `found: false`·`results: []`. 화면에는 `best`(유사도)를 보이지 않음 (병수 #64)

### 3.2 공간 JSON v1.9에서 앱이 쓰는 것 (구조는 공간 스키마가 기준)

| 항목 | 공간 JSON | 앱에서 |
| --- | --- | --- |
| 크기 보정 | `meta.scale_method` `furniture`(기본): 크기는 가구로. `quality.area_check_ratio` = `area_m2` ÷ (`building.area_registered_m2` × `meta.scale_k`) | 1에 가까우면 일치, 0.7–1.3 밖이면 경고 `area_mismatch` (혁준 #70). 전용면적이 없으면 `null`, 경고 `area_unknown` |
| 고친 표시 | `surfaces.floor_source`·`ceiling_source`, `walls[].material_source`, `fixtures[].source` = `vl`·`user` | 재질 확인에서 저장하면 모든 면에 적음: 고친 것 `user`, VL 그대로 `vl` |
| 사장님이 더한 부착물 | `source: user`면 `pos`·`views`·`visible`·`conf`가 `null`이어도 됨 | 위치를 모르니 `null`로 넣음 |
| 벽 재질 선택지 | `walls[].material`에 `wall_glass` 포함 (ID 명세 json 그대로) | 선택지에 그대로 둠 |
| 방 안 기존 벽 | `walls[].neighbor` `inner` (넓이 양면) | 재질 확인 화면에 다른 벽과 같이 보임 |
| 주방 가벽 | 배치 후보 `partitions[]` (C1이 **제안**하는 새 벽, a·b·c 같은 값, 문 포함) | 3D·도면에 새 벽으로 보임. 음향은 반사면, 스피커 배치는 장애물 |
| 스타일 ID | ID 명세 v2.0: `white_minimal`·`vintage_industrial`·`modern`, 모델 글자 `w`·`i`·`m` | 옛 값(`nordic` 등)은 `legacy_ids`로 읽음. 재질 화면은 재질로 가는 옛 ID만 씀 |

## 4. 대화 `POST /stores/{s}/chat`

### 4.1 보내는 것·받는 것

```json
{"message": "소파는 치우고 창가에 의자 두 개 놓아 줘",
 "candidate_id": "a", "revision": 1, "base_version": 1,
 "selected_object": "sofa_0"}
```

- 후보가 없으면 `candidate_id`, `revision`, `base_version`은 `null`
- A.X는 연결 모듈 `ask(system, history, user)`를 앱이 **같은 PC에서 직접** 부름. `user`는 사장님 말 그대로, `history`에 이전 턴 (ID 명세 2.4)

| `intent` | 앱이 하는 일 | 받는 것 |
| --- | --- | --- |
| `requirements` | C4 → C1 후보 3개 → C2 → C3 | `requirements`, `missing`, `candidates` |
| `modify` | 4.2 순서 | `exec_result`, `changed_candidates` |
| `clarify` | 계산 안 함. 질문·선택지 버튼 | `question`, `options`, `field`, `target` |
| `answer` | 계산 안 함. 설명 아래 직전 되묻기를 다시 보임 | `topic`, `text` |
| `reject` | 계산 안 함 | `reason` |

- 되묻기 순서: `customer` → `stay` → `price` → `seats` (ID 명세 2.4). 선택지 이름은 json에서 읽음

### 4.2 `modify` 순서

1. 보낸 `revision`·`base_version`이 지금과 다르면 `409 stale` (A.X 안 부름)
2. A.X → `ops`
3. C1에 `ops`와 지금 보는 `candidate_id` → 실행 결과, `new_revision`·`new_version`
4. 바뀐 후보마다 C2 다시 계산. `set_material`처럼 공간 JSON이 바뀌면 **모든 후보**
5. C3 후보별 항목 다시. `meta.version`이 올랐으면 매장 항목도
6. 응답. `failed[].message`, `notices[]`는 그대로 표시

- 모두 실패면 `revision` 그대로 → 4·5 건너뜀. 4가 실패해도 3은 남기고 음향·점검은 `stale`

### 4.3 낡은 결과 (`stale`)

| 결과 | 낡은 때 |
| --- | --- |
| 히트맵, 음향 요약 | (`candidate_id`, `candidate_revision`, `base_version`)이 지금 후보와 다름 |
| 점검 후보별 항목 | (`candidate_id`, `candidate_revision`)이 다름 |
| 점검 매장 항목 | `base_version` ≠ 공간 JSON `meta.version` |
| 분위기 이미지, 도면 | 만들 때 (`candidate_revision`, `base_version`)이 지금과 다름 |

## 5. 작업 상태·단계·오류

### 5.1 작업 `GET /jobs/{job_id}`

| `status` | 뜻 |
| --- | --- |
| `queued` | 줄 서 있음 (GPU 차례 기다림) |
| `running` | 하는 중, `step`이 지금 단계 |
| `done` | 끝, `result`에 결과 |
| `failed` | 멈춤, `step`은 멈춘 단계, `error`에 이유 (개발용) |

### 5.2 단계 `step` (제안)

| 작업 | `step` 순서 | 모듈·담당 |
| --- | --- | --- |
| 주소 조회 | `building` | 병수 (만듦) |
| 영상 분석 | `quality` → `recon` → `detect` → `vl` → `merge` | 품질 검사·M1·M2 혁준, M3 해찬, 합치기 혁준 |
| 후보 만들기·수정 | `llm` → `layout` → `acoustic` → `checkup` | M4 병수, C4 혁준, C1 혁준, C2 해찬, C3 병수 |
| 분위기 이미지 | `capture` → `mood_image` | C5 혁준, M6 해찬 |

- 화면 진행 막대는 `step`을 화면 이름으로 바꿔 보임: `quality`·`recon`·`detect` = "3D 복원", `vl` = "재질·부착물 찾기", `merge` = "공간 정리"
- 지금 시험 코드는 `vision` → `reconstruct` → `acoustic` (가짜). 이 표가 정해지면 맞춤

### 5.3 매장 `state` (제안)

| 값 | 뜻 | 다음 |
| --- | --- | --- |
| `created` | 매장만 있음 | 주소, 영상 |
| `uploaded` | 영상 있음 | 분석 |
| `analyzing` | 분석 중 | 기다림 (입력 가능) |
| `space_ready` | 공간 JSON 있음 | 확인 질문, 대화 |
| `planned` | 후보 있음 | 보기, 수정 |
| `failed` | 분석 실패 | 다시 올리기, 저장된 결과로 보기 |

### 5.4 오류 `{"error": {"code", "reason", "detail"}}`

| HTTP | `code` | 뜻 | 상태 |
| --- | --- | --- | --- |
| 404 | `not_found` | 없는 매장·후보·작업 | **만듦** |
| 422 | `bad_input` | 형식·값 오류 (빈 주소, 목록 밖 값, 영상 아닌 파일) | **만듦** |
| 409 | `stale` | 보던 후보가 이미 바뀜 → 새로 읽기 | 제안 |
| 409 | `busy` | GPU 작업 중이라 처리 못 함 | 제안 |
| 409 | `not_ready` | `reason: order` 순서가 맞지 않음 (공간 JSON 전에 대화 등) / `reason: warming` 모듈이 켜지는 중 (법령 검색 등) | 제안 (#79) |
| 409 | `read_only` | 저장된 결과는 못 바꿈 | 제안 |
| 500 | `module_failed` | 모듈 오류, `detail`에 모듈 이름 | 제안 |

- `reason`: 같은 `code`에 경우가 둘 이상일 때만 넣음. 지금은 `not_ready`의 `order`·`warming`뿐, 나머지는 `null` (#79)
- `detail`은 개발용. 사장님께 보일 문장은 앱이 `code`(`not_ready`는 `reason`까지)로 고름. 문장 초안은 이슈 #79 (ID 명세 v2.2 예정, 8장 6번)

## 6. 모델 올리고 내리기 (시연 4060 노트북, 8GB)

| 모델 | 언제 | GPU 메모리 | 근거 |
| --- | --- | --- | --- |
| M1 MASt3R (복원) | 분석 | torch 최대 3.5GB (nvidia-smi 4.8GB), 18.7초 영상에 71초 | 시연 설정 실측 (이슈 #25) |
| M2 SpatialLM (인식) | 분석 | 최대 3.0GB, 31초 | 실측 (이슈 #25) |
| M3 VL 4bit | 분석 | 추론 최대 3.1GB | 원본 4bit 추론 최대 3.1GB 실측 (잰 장비 확인 필요, LoRA 학습 뒤 값은 아직 안 잼) |
| M4 A.X 4bit | 대화 | 4.4GB, 답 하나 약 1초 | 병수 12.04 실측 |
| M5 KURE | 조문 검색 | GPU 안 씀 (CPU, 모델 약 2.2GB) | 병수 #64. 서버 켤 때 `warmup()` 15~40초 |
| M6 SD + ControlNet | 분위기 이미지 | 최대 8.0GB, 1장 약 111~114초 (768px, 20단계) | 12.07 4060 노트북(8GB) 실측. 메모리를 다 써서 빠듯함 |

**순서 (제안)**

1. GPU 작업은 줄 하나로 차례대로. 줄을 기다리는 동안 작업은 `queued`
2. 분석: M1 → 내림 → M2 → 내림 → M3 → 내림 (셋 다 4.8GB 이하라 하나씩이면 8GB 안에 듦. 18.7초 영상 기준 M1·M2만 약 100초)
3. 대화: 분석 뒤 A.X를 올려 두고 계속 씀. KURE는 CPU
4. 분위기 이미지: **사전 계산이 기본** (4060에서 GPU 8.0GB를 다 쓰고 1장 약 111~114초, 목표 30초보다 김). 시연 매장 이미지는 미리 만들어 저장. 4060 실시간 생성은 시도해 보고 되면 씀: A.X 내림 → M6 → 내림 → A.X 다시 올림
5. 모델마다 별도 프로세스 (끝내면 메모리가 확실히 비움)

## 7. 저장과 "저장된 결과로 보기" (추진안 7.2)

```
DATA_ROOT/stores/{store_id}/
├─ state.json                상태, 작업
├─ input.json                주소, user_input
├─ space/v{N}.json           공간 JSON (버전마다)
├─ candidates/{c}/r{M}.json  배치 후보 (revision마다)
├─ acoustic/  checkup/       결과
├─ chat.jsonl                대화, 실행 결과
└─ images/  drawings/        M6 이미지(사전 계산), 도면
```

| 항목 | 내용 |
| --- | --- |
| 사전 계산 | 시연 매장 2곳은 분석·후보·음향·점검·M6 이미지를 미리 만들어 저장, `saved: true` |
| 스위치 | 화면 위 "저장된 결과로 보기". 켜면 같은 주소로 저장 파일을 읽음 (모델 안 올림) |
| 바꾸는 요청 | 저장된 매장에는 `409 read_only`. 대화 수정까지 보이려면 "복사해서 새 매장으로 열기" (여유 시) |
| 영상 | 분석 뒤 지우고 얼굴은 흐리게 (8장 7번) |

## 8. 정할 것

| 번호 | 내용 | 누구와 |
| --- | --- | --- |
| 1 | ~~크기 보정~~ → 공간 v1.9 `furniture` 반영 (2장, 3.2). 남은 것: 분석 뒤 주소를 바꾸면 `area_check_ratio`만 다시 계산하는지 | 혁준 |
| 2 | 확인 질문 답을 공간 JSON 어디에 적는지 | 혁준·병수 |
| 3 | 영상 올리기 응답: 올리면 바로 분석을 시작하는지(`job_id` 돌려줌), `analyze`를 따로 부르는지. 영상 크기·길이 제한 | 혁준 |
| 4 | 건축물대장 실제 결과 모양으로 앱·공간 JSON 맞추기: 실패해도 `building` 객체 유지(안의 값만 `null`)인데, 공간 스키마는 "조회 실패면 `building` `null`" | 병수·혁준 |
| 5 | 단계 이름 5.2 확정 | 혁준·병수 |
| 6 | 앱 오류·진행 안내 문장 (ID 명세에 추가): 초안 이슈 #79, ID 명세 v2.2 예정. 남은 것: 분위기 이미지 단계 `capture`·`mood_image` 문장 | 병수 |
| 7 | 얼굴 흐림 담당, 영상 지우는 때 | 혁준 |
| 8 | ~~M1·M2 메모리·시간~~ → 실측 반영 (6장, 이슈 #25). 남은 것: 긴 영상(1분)에서 시간 | 혁준 |
| 9 | `DATA_ROOT` 경로, 저장 매장 2곳 고르기 | 팀 |
| 10 | ~~재질·부착물 화면~~ → 정해짐 (혁준 12.07): VL 결과를 보여 주고 틀린 것만 고치는 화면, 고친 값은 공간 JSON 같은 칸을 덮어씀. 고친 표시는 공간 v1.9 `*_source`·`source`로 정해짐 (3.2). 남은 것: 저장 주소(시험판 `PUT /stores/{s}/space/surfaces`) | 혁준·해찬 |

## 9. 변경 기록

| 날짜 | 버전 | 바뀐 점 |
| --- | --- | --- |
| 12.07 | v0.1 | 첫 초안. 12.01 로컬 초안을 바탕으로 참조 버전 갱신, #49에서 만든 주소 표시, 단계 이름·사전 계산 추가 |
| 12.08 | v0.1 | 참조 ID 명세 v2.0 (#61), M1·M2 실측 (이슈 #25), M6 4060 실측, 8장 10번 정해짐 |
| 12.08 | v0.2 | 공간 스키마 v1.9 반영 (#70): 크기 보정 `furniture`·`area_check_ratio`, 고친 표시 `source`, 사장님이 더한 부착물 `null`, `wall_glass` 선택지 유지, `neighbor` `inner`, 후보 `partitions[]`, 스타일 ID v2.0 (3.2). 재질 확인 주소 `GET`·`PUT …/space/surfaces`, 법령 검색 `POST …/law/search`(#66) 추가. 참조 ID 명세 v2.1·공간 v1.9·음향 v4.3·점검 v0.5. 8장 1번·10번 정해짐 |
| 12.08 | v0.3 | 오류에 `reason` 추가: `not_ready`를 `order`(순서)·`warming`(켜지는 중)으로 나눔 (병수 #79). 단계 담당 C4 병수 → 혁준 (이슈 #81). 참조 음향 v4.4 |
