# 카페프리셋 통합 ID 명세 v2.3

- 팀 기준 문서 7종 중 1번 · 기준: 병수 (LLM·점검) · 작성 2026-11-30
- 기준: 이 문서(md). 프로그램용 `cafepreset_id_spec.json`은 이 문서에서 만듦. 통합 ID 시트(`cafepreset_id_integrated.xlsx`)는 더 고치지 않음 (v1.7까지의 기록, 이슈 #55)
- 참조 문서: `space_json_v1.9 (12.08)` (공간 스키마), 가구 사양표 v1.2 (12.08), `음향VL_schema v4.4 (12.08)` (음향 스키마), 점검 결과 형식 v0.5 (12.08), 스타일 정의표 `style_table_v1.2 (12.09)`, 앱 API 문서 v0.3 (12.08)
- 이 문서가 정하는 것: 이름 목록, A.X 입출력, 사장님께 보이는 문구. 구조·기본값·범위는 각 스키마가 기준입니다 (K29).

## 0. 원칙

| 바뀌는 것 | 고치는 문서 |
| --- | --- |
| 이름, A.X 입출력, 문구 | 이 문서 |
| 공간 JSON·배치 후보·실행 결과 구조·기본값 | 공간 스키마 (`space_json_v1.7 (12.04)`) |
| 음향 기본값, 흡음률, 스피커 사양 | 음향 스키마 (`음향VL_schema v4.1 (12.01)`) |
| 모델별 크기·좌석 수·상판 | 가구 사양표 (공간) |
| 점검 결과 JSON | 점검 결과 형식 (v0.3) |
| 스타일별 기본값, mods 규칙, `set_style` 실행 규칙 | 스타일 정의표 (혁준, `docs/schemas/style/`, v1.0) |

### 0.1 ID 작성 규칙

1. 영어 소문자, 숫자, 밑줄(_)만 씁니다.
2. 물체 하나는 종류 ID 뒤에 0부터 번호를 붙입니다. 예: `sofa_0`
3. 가구 모델 ID는 종류 ID로 시작합니다. 예: `sofa_fabric_n`. 예외: 스피커 제품 모델(`dm5c` 등)
4. 한 ID는 한 뜻으로만 씁니다. 필드가 다르면 같은 이름을 쓸 수 있고, 그 경우 아래에 명시합니다.
   - `window`: 위치(`near`)·`zones[].id`는 "창가", 창 물체는 `openings[].type`. 구역 유형은 `window_area`
   - `counter`: 위치(`near`)는 "카운터 앞", 고정 물체 종류(`type`)는 "카운터"
   - `peak`: `purpose.peak`는 붐비는 시간대. 음향 손님 상태는 `occ_peak`

## 1. 이름 목록

### 1.1 가구·물체 종류 (14)

| ID | 이름 | 좌석 수 (학습 데이터 기준) | 크기 조절 |
| --- | --- | --- | --- |
| `seat_single` | 1인 의자 | 1 | 불가 (not_resizable) |
| `table_2` | 2인 테이블 | 2 | 가능 |
| `table_4` | 4인 테이블 | 4 | 가능 |
| `sofa` | 소파 | 2 | 불가 (not_resizable) |
| `armchair` | 암체어 | 1 | 불가 (not_resizable) |
| `bar_stool` | 바 스툴 | 1 | 불가 (not_resizable) |
| `bar_table` | 바 테이블 | 0 | 가능 |
| `plant` | 화분 | — | 가능 |
| `shelf` | 선반 | — | 가능 |
| `partition` | 가벽 | — | 가능 |
| `rug` | 러그 | — | 가능 |
| `curtain` | 커튼 | — | 가능 |
| `pendant_light` | 펜던트 조명 | — | 불가 (not_resizable) |
| `speaker` | 스피커 | — | 불가 (not_resizable) |

- 좌석 수: 가구 사양표 참조. `table_2`·`table_4`는 의자를 포함한 세트, `seat_single`은 따로 놓인 의자, `bar_table`은 0석(바 스툴을 따로 셈). 학습 데이터도 가구 사양표와 같아야 합니다.
- 크기 조절: 테이블(`table_2`·`table_4`)은 0.8배·1.2배만 됩니다. 0.5배·1.5배는 실패 `out_of_range`.
- 인스턴스 번호와 고정 물체는 공간이 붙입니다.

### 1.2 고정 물체 (명령 대상 아님)

| ID | 이름 | A.X 물체 목록 | 명령이 오면 |
| --- | --- | --- | --- |
| `counter` | 카운터 | 넣음 | 거절 `fixed_object` |
| `showcase` | 냉장 쇼케이스 | 넣음 | 거절 `fixed_object` |
| `column` | 기둥 | 넣지 않음 (위치 "기둥 옆"으로만 씀) | 거절 `fixed_object` |

### 1.3 가구 모델 ID (54)

형식: `{종류}_{재질}_{스타일 글자}`. 스타일 글자 `w` 화이트 미니멀, `i` 빈티지 인더스트리얼, `m` 모던 (v2.0).

| 종류 | 접두어 | 화이트 미니멀 (w) | 빈티지 인더스트리얼 (i) | 모던 (m) | 개수 |
| --- | --- | --- | --- | --- | --- |
| 1인 의자 | `seat_single_` | wood, fabric | bentwood, metal | leather, walnut | 6 |
| 암체어 | `armchair_` | fabric, linen | leather, fabric | leather, velvet | 6 |
| 소파 | `sofa_` | linen, fabric | leather, fabric | leather, velvet | 6 |
| 2인 테이블 | `table_2_` | marble, oak | wood, steel | walnut, marble | 6 |
| 4인 테이블 | `table_4_` | oak, birch | wood, steel | walnut, concrete | 6 |
| 바 스툴 | `bar_stool_` | wood, fabric | metal, wood | leather, metal | 6 |
| 바 테이블 | `bar_table_` | oak, marble | wood, steel | walnut, steel | 6 |
| 선반 | `shelf_` | oak, birch | metal, wood | walnut, metal | 6 |
| 펜던트 조명 | `pendant_light_` | glass, rattan | metal, glass | metal, brass | 6 |

- 합계 54개 (v2.0: 스타일이 바뀌며 56 → 54, 혁준 `style_presets.json` v0.2 `model_materials`). 1인 의자 접두어는 v1.4에서 `chair_` → `seat_single_`로 바뀌었습니다 (K12).
- 옛 모델 ID(`…_n`, `…_v`, 옛 `…_i`)는 1.16 대응표대로 읽습니다.
- 재질 한국어 이름: `fabric` 패브릭, `leather` 가죽, `linen` 린넨, `velvet` 벨벳, `wood` 원목, `metal` 메탈, `bentwood` 벤트우드, `oak` 오크, `birch` 자작나무, `steel` 스틸, `concrete` 콘크리트, `walnut` 월넛, `marble` 대리석, `glass` 유리, `rattan` 라탄, `brass` 황동

### 1.4 마감 재질 (14 + other)

| 면 | ID와 이름 |
| --- | --- |
| 바닥 | `floor_tile` 타일, `floor_decotile` 데코타일, `floor_wood` 나무, `floor_concrete` 콘크리트 |
| 벽 | `wall_paint` 페인트, `wall_gypsum` 석고, `wall_brick` 벽돌, `wall_tile` 타일, `wall_glass` 유리, `wall_wood` 목재 |
| 천장 | `ceiling_exposed` 노출, `ceiling_tex` 텍스, `ceiling_gypsum` 석고, `ceiling_wood` 목재 |

- `other`: VL이 목록 밖 재질을 볼 때만 씀. A.X는 출력하지 않습니다.
- 에폭시는 v1.10에서 콘크리트로 합쳤습니다 (12.07 혁준 결정, 이슈 #43). 사진으로 구분하기 어렵고 매장 바닥으로 하는 역할이 같습니다. 3D 화면은 콘크리트를 거친 모습과 매끈한(광택) 모습 두 가지로 보여 줍니다.
- 옛 값: `floor_epoxy` → `floor_concrete`. 받는 쪽(3D, 음향, 점검, 연결 모듈)은 옛 값이 들어와도 깨지지 않게 `floor_concrete`로 읽습니다. 사장님이 "에폭시"라고 말해도 A.X는 `floor_concrete`를 냅니다.
- 벽 일괄 변경(`set_material` 대상 `wall`)에는 `wall_glass`를 쓰지 않습니다 (실패 `material_not_allowed`).

### 1.5 색 (13)

`white` 화이트, `light_beige` 연베이지, `oak` 오크, `walnut` 월넛, `cement_gray` 시멘트 그레이, `black` 블랙, `sage_green` 세이지 그린, `olive` 올리브, `terracotta` 테라코타, `burgundy` 버건디, `mustard` 머스터드, `navy` 네이비, `cognac` 코냑

- `cognac`은 v2.0에서 추가 (혁준 요청, 모던 스타일 가죽 색).
- 바닥·벽·천장 색은 공간 JSON(후보 공통), 가구 색은 배치 후보 `furniture[].color`(후보마다 다름)에 저장됩니다 (K28).

### 1.6 위치 (5)

| ID | 이름 |
| --- | --- |
| `window` | 창가 |
| `entrance` | 입구 |
| `counter` | 카운터 앞 |
| `inner` | 안쪽 |
| `column_side` | 기둥 옆 |

- 목록에 없는 곳(예: "쇼케이스 옆")은 가장 가까운 위치로 바꿉니다. 겹칠 때 순서는 `space_json_v1.7 (12.04)` 참조.

### 1.7 구역 유형 (5)

| ID | 이름 |
| --- | --- |
| `work` | 작업 구역 |
| `window_area` | 창가 구역 |
| `group` | 단체 구역 |
| `quiet` | 조용한 구역 |
| `takeout` | 테이크아웃 구역 |

- `window` → `window_area`는 `area_types`, `set_zone_target.zone`, `seats[].area_type`에만 적용 (K13). 학습 데이터는 V1.3에서 바뀝니다.

### 1.8 스타일과 분위기 조정

- 스타일: `white_minimal` 화이트 미니멀, `vintage_industrial` 빈티지 인더스트리얼, `modern` 모던, `recommend` (스타일을 말하지 않음)
- v2.0 (12.07 팀 합의, 이슈 #57): 옛 `nordic`·`industrial`·`vintage`를 바꿈. 각 스타일 모습: 화이트 미니멀은 흰색·크림 벽과 밝은 원목 얇은 가구, 빈티지 인더스트리얼은 붉은 벽돌·노출 천장·나무와 철·가죽 소파, 모던은 어두운 톤의 짙은 원목·검정 금속·코냑 가죽. `recommend`이면 후보 a·b·c = white_minimal·vintage_industrial·modern
- 분위기 조정 `mods` (7): `brighter` 밝게, `cozier` 아늑하게, `premium` 고급스럽게, `minimal` 깔끔하게, `natural` 자연스럽게, `quieter` 조용하게, `livelier` 활기차게
- 스타일별 기본 모델·재질·색·조명과 `mods` 규칙은 스타일 정의표가 기준입니다.

### 1.9 부착물과 스피커

- 부착물 (6): `sprinkler` 스프링클러, `detector` 감지기, `extinguisher` 소화기, `exit_sign` 비상구 표지, `aircon` 에어컨, `vent` 환기구. A.X는 보지 않습니다.
- 스피커: 물체 종류 `speaker`, 인스턴스 `speaker_{n}`(인식한 것과 새로 놓는 것 같은 ID). 제품 모델 `dm5c`, `dm8c`, `dm3se`, `dm5se`는 음향 스키마 참조.
- VL 결과 `fixtures`는 부착물 6종 + `speaker`, 모두 7종입니다.

### 1.10 수정 명령 (11)

| op | 이름 | 필드 |
| --- | --- | --- |
| `set_style` | 스타일 변경 | `value`(스타일 ID) 또는 `mods`(배열) |
| `replace` | 모델 교체 | `target`, `with`(모델 ID) |
| `set_seats` | 좌석 수 변경 | `delta`: 정수 또는 "+" / "-" |
| `move` | 이동 | `target`, `dx`, `dy` (m) |
| `set_color` | 색 변경 | `target`(floor·wall·ceiling 또는 물체 ID), `value`(색 ID) |
| `add` | 추가 | `type`(종류 ID), `count`, `near`(위치 ID) |
| `remove` | 치우기 | `target` |
| `set_light` | 조명 변경 | `level`: brighter / dimmer / warmer / cooler |
| `resize` | 크기 조절 | `target`, `scale` |
| `set_material` | 재질 변경 | `target`(floor·wall·ceiling), `value`(재질 ID) |
| `set_zone_target` | 구역 음악 크기 | `zone`(구역 유형 ID), `level`: quieter / louder |

- C1이 11종 모두 처리합니다 (K30). 실행 결과 구조는 `space_json_v1.7 (12.04)` 참조.

### 1.11 실패 사유 (14)

| 코드 | 사장님께 보이는 문구 (`failed[].message`) |
| --- | --- |
| `aisle_too_narrow` | 지나다닐 길이 너무 좁아져서 놓지 않았어요. |
| `entrance_blocked` | 입구 앞은 지나다닐 수 있게 비워 두었어요. |
| `overlap_wall` | 벽에 닿아서 더 옮길 수 없어요. |
| `overlap_object` | 다른 가구와 겹쳐서 옮기지 않았어요. |
| `blocked_by_column` | 기둥이 있어서 그 자리에 둘 수 없어요. |
| `no_space` | 놓을 빈자리가 없어요. |
| `out_of_zone` | 말씀하신 곳에는 놓을 자리가 없어요. |
| `fixed_object` | 카운터와 쇼케이스, 기둥은 옮기지 않아요. |
| `not_resizable` | 이 물건은 크기를 바꿀 수 없어요. |
| `material_not_allowed` | 벽 전체를 유리로 바꾸는 배치는 다루지 않아요. |
| `same_model` | (모델) 이미 같은 모델이에요. (스타일) 이미 같은 스타일이에요. |
| `out_of_range` | (조명) 조명을 더 밝게 할 수 없어요. / 조명을 더 어둡게 할 수 없어요. / 조명을 더 따뜻한 색으로 바꿀 수 없어요. / 조명을 더 하얀 색으로 바꿀 수 없어요. (구역 음악) 그 구역 음악을 더 줄일 수 없어요. / 그 구역 음악을 더 키울 수 없어요. (테이블 크기) 테이블은 조금만 줄이거나 키울 수 있어요. |
| `no_zone_seats` | 그 구역에 자리가 없어서 바꾸지 않았어요. |
| `no_speaker` | 매장에 스피커가 없어요. |

- 좌석 증감이 모자라면 실패가 아니라 부분 성공: "자리가 부족해서 ○석만 늘렸어요."
- 구역 음악 `out_of_range` 문구 2개는 공간·음향이 확인했습니다.

### 1.12 경고 코드 (공간 7 + 음향 2)

| 코드 | 문구 (앱이 표시) |
| --- | --- |
| `glass_sparse` | 유리 부분이 잘 찍히지 않았어요. 유리 쪽을 한 번 더 촬영해 주세요. |
| `ceiling_uncertain` | 천장 높이를 정확히 재지 못했어요. 천장이 보이게 한 번 더 찍어 주세요. |
| `area_mismatch` | 복원한 면적이 건축물대장 면적과 차이가 커요. 주소(동·호수)가 맞는지 확인해 주세요. |
| `occluded_wall` | 가구에 가려 보이지 않는 벽이 있어요. 가려진 쪽을 더 찍어 주시면 정확해져요. |
| `low_coverage` | 덜 찍힌 곳이 있어요. 표시된 부분을 조금 더 촬영해 주세요. |
| `entrance_uncertain` | 출입구를 확실히 찾지 못했어요. 이 문이 출입구가 맞나요? |
| `area_unknown` | 주소로 면적을 찾지 못했어요. 동·호수를 확인해 주세요. 지금은 영상 크기 그대로 보여 드려요. |

- 위 7개는 공간 `quality.warnings`의 코드입니다 (`space_json_v1.7 (12.04)`). 입력이 영상 + 주소로 바뀌어 면적은 건축물대장 전용면적 기준이고, 높이 직접 입력은 없습니다 (v1.8).

음향 요약 `warnings` (`음향VL_schema v4.1 (12.01)`, 코드와 숫자로 옴). 앱이 `{ }` 자리에 값을 넣어 표시합니다.

| 코드 | 함께 오는 값 | 문구 (앱이 표시) |
| --- | --- | --- |
| `rt60_over` | `occupancy`, `value`(초), `limit`(초) | {손님 상태} 울림 시간이 {value}초로 목표 {limit}초보다 길어요. 흡음재를 더하면 소리가 덜 울려요. |
| `seat_spread_over` | `value`(dB), `limit`(dB) | 자리마다 음악 크기가 {value}dB까지 차이 나요. 스피커 위치를 바꿔 보세요. |

- {손님 상태}: `occ_empty` 빈 매장, `occ_weekday` 평일, `occ_peak` 주말 피크

### 1.13 점검 항목 (8)

| ID | 이름 | 근거 |
| --- | --- | --- |
| `toilet` | 화장실 설치 | [식품위생법 시행규칙 별표14] |
| `kitchen_partition` | 조리장 구획 | [식품위생법 시행규칙 별표14] |
| `water_supply` | 급수 시설 | [식품위생법 시행규칙 별표14] |
| `business_report` | 영업 신고 | [식품위생법 제37조제4항] |
| `building_use` | 건축물 용도 | [건축법 시행령 별표1] |
| `parking` | 부설주차장 | [주차장법 시행령 별표1] |
| `signage` | 간판 표시 | [옥외광고물법 제3조] |
| `accessibility` | 장애인 편의시설 | [장애인등편의법 시행령 별표2] |

- 화면에만 보이는 추가 항목 4개와 점검 결과 구조는 점검 결과 형식 v0.3 참조.
- A.X에 넘기는 점검 상태는 "확인됨" / "확인 필요" 두 값입니다. risk는 화면 강조에만 씁니다.
- 화면에만 보이는 추가 항목 4개는 이번 버전에 A.X가 설명하지 않습니다.

### 1.14 요구사항 값

- purpose.customer 주 손님: `office_worker` 직장인, `student` 학생, `local` 동네 주민, `tourist` 관광객, `family` 가족 손님, `other` 기타
- purpose.stay 머무는 방식: `long_work` 오래 앉아 작업, `takeout` 테이크아웃, `meeting` 만남·대화, `date` 데이트, `dessert` 디저트 즐기기
- purpose.menu 메뉴 (배열): `coffee` 커피, `dessert` 디저트류(케이크·쿠키 등), `bakery` 베이커리, `brunch` 브런치, `alcohol` 주류
- purpose.peak 붐비는 시간대 (배열): `morning` 아침, `lunch` 점심, `afternoon` 오후, `evening` 저녁
- purpose.price 가격대: `low` 저가, `mid` 중가, `premium` 프리미엄
- purpose.extras 추가 요소 (배열): `roasting` 로스팅, `photo_zone` 포토존, `large_table` 큰 테이블, `pet` 반려동물 동반
- music_importance 음악 중요도: `low` 낮음, `mid` 보통, `high` 높음
- `stay`가 `dessert`(디저트 즐기기)이면 `menu`에도 `dessert`를 넣습니다 (v1.8).
- 5개 밖 손님과 "기타"는 `customer`=`other` (원래 말은 저장하지 않음). 반려인 손님은 `other` + `extras`에 `pet`, 유학생은 `student` (v1.9).
- 머무는 방식 단서 규칙은 2.5 (v1.9). 붐비는 때 규칙은 2.8 (v2.3).
- `extras`의 `photo_zone`은 A.X가 그대로 냅니다. 배치에는 반영하지 않고 앱이 3.9 안내 문장을 보여 줍니다 (v2.3, 이슈 #97 혁준 결정).

### 1.15 거절 종류

- `demolish` 벽 철거, `extension` 증축, `compare` 다른 매장 비교, `permit` 허가 대행, `quote` 견적, `fixed_object` 고정 물체 이동 (V1.3에서 추가)
- A.X 출력에는 종류가 아니라 `reason` 문장만 나옵니다 (3.3).

### 1.16 옛 ID 대응 (v2.0)

옛 값이 들어와도 깨지지 않게, 받는 쪽(3D, C1, 음향, 점검, 연결 모듈)은 아래처럼 새 ID로 읽습니다. json `legacy_ids`.

- 옛 값 (스타일): `nordic` → `white_minimal`, `industrial` → `vintage_industrial`, `vintage` → `modern`
- 옛 모델 ID: 스타일 글자를 `n` → `w`, `i` → `i`, `v` → `m`으로 바꾸고, 같은 재질이 새 목록에 있으면 그 모델, 없으면 그 스타일의 같은 종류 기본 모델 (스타일 정의표 `default_model`)

| 옛 모델 ID | 새 모델 ID | 이유 |
| --- | --- | --- |
| `seat_single_wood_n` | `seat_single_wood_w` | 같은 재질 |
| `seat_single_fabric_n` | `seat_single_fabric_w` | 같은 재질 |
| `seat_single_metal_i` | `seat_single_metal_i` | 같은 재질 |
| `seat_single_wood_i` | `seat_single_bentwood_i` | 기본 모델 |
| `seat_single_bentwood_v` | `seat_single_leather_m` | 기본 모델 |
| `seat_single_wood_v` | `seat_single_leather_m` | 기본 모델 |
| `armchair_fabric_n` | `armchair_fabric_w` | 같은 재질 |
| `armchair_wood_n` | `armchair_fabric_w` | 기본 모델 |
| `armchair_leather_i` | `armchair_leather_i` | 같은 재질 |
| `armchair_metal_i` | `armchair_leather_i` | 기본 모델 |
| `armchair_velvet_v` | `armchair_velvet_m` | 같은 재질 |
| `armchair_leather_v` | `armchair_leather_m` | 같은 재질 |
| `sofa_fabric_n` | `sofa_fabric_w` | 같은 재질 |
| `sofa_leather_n` | `sofa_linen_w` | 기본 모델 |
| `sofa_linen_n` | `sofa_linen_w` | 같은 재질 |
| `sofa_leather_i` | `sofa_leather_i` | 같은 재질 |
| `sofa_fabric_i` | `sofa_fabric_i` | 같은 재질 |
| `sofa_velvet_v` | `sofa_velvet_m` | 같은 재질 |
| `sofa_leather_v` | `sofa_leather_m` | 같은 재질 |
| `sofa_fabric_v` | `sofa_leather_m` | 기본 모델 |
| `table_2_oak_n` | `table_2_oak_w` | 같은 재질 |
| `table_2_birch_n` | `table_2_marble_w` | 기본 모델 |
| `table_2_steel_i` | `table_2_steel_i` | 같은 재질 |
| `table_2_concrete_i` | `table_2_wood_i` | 기본 모델 |
| `table_2_walnut_v` | `table_2_walnut_m` | 같은 재질 |
| `table_2_marble_v` | `table_2_marble_m` | 같은 재질 |
| `table_4_oak_n` | `table_4_oak_w` | 같은 재질 |
| `table_4_birch_n` | `table_4_birch_w` | 같은 재질 |
| `table_4_steel_i` | `table_4_steel_i` | 같은 재질 |
| `table_4_concrete_i` | `table_4_wood_i` | 기본 모델 |
| `table_4_walnut_v` | `table_4_walnut_m` | 같은 재질 |
| `table_4_marble_v` | `table_4_walnut_m` | 기본 모델 |
| `bar_stool_wood_n` | `bar_stool_wood_w` | 같은 재질 |
| `bar_stool_fabric_n` | `bar_stool_fabric_w` | 같은 재질 |
| `bar_stool_metal_i` | `bar_stool_metal_i` | 같은 재질 |
| `bar_stool_leather_i` | `bar_stool_metal_i` | 기본 모델 |
| `bar_stool_wood_v` | `bar_stool_leather_m` | 기본 모델 |
| `bar_stool_velvet_v` | `bar_stool_leather_m` | 기본 모델 |
| `bar_table_oak_n` | `bar_table_oak_w` | 같은 재질 |
| `bar_table_birch_n` | `bar_table_oak_w` | 기본 모델 |
| `bar_table_steel_i` | `bar_table_steel_i` | 같은 재질 |
| `bar_table_concrete_i` | `bar_table_wood_i` | 기본 모델 |
| `bar_table_walnut_v` | `bar_table_walnut_m` | 같은 재질 |
| `bar_table_marble_v` | `bar_table_walnut_m` | 기본 모델 |
| `shelf_oak_n` | `shelf_oak_w` | 같은 재질 |
| `shelf_birch_n` | `shelf_birch_w` | 같은 재질 |
| `shelf_metal_i` | `shelf_metal_i` | 같은 재질 |
| `shelf_wood_i` | `shelf_wood_i` | 같은 재질 |
| `shelf_walnut_v` | `shelf_walnut_m` | 같은 재질 |
| `shelf_brass_v` | `shelf_metal_m` | 기본 모델 |
| `pendant_light_glass_n` | `pendant_light_glass_w` | 같은 재질 |
| `pendant_light_rattan_n` | `pendant_light_rattan_w` | 같은 재질 |
| `pendant_light_metal_i` | `pendant_light_metal_i` | 같은 재질 |
| `pendant_light_glass_i` | `pendant_light_glass_i` | 같은 재질 |
| `pendant_light_brass_v` | `pendant_light_brass_m` | 같은 재질 |
| `pendant_light_glass_v` | `pendant_light_metal_m` | 기본 모델 |

## 2. A.X 입출력

### 2.1 A.X 입력 (학습 데이터와 같은 모양)

| 유형 | 입력 줄 | 만드는 곳 |
| --- | --- | --- |
| 요구사항 (`requirements`) | `공간: 전용 140㎡(폭 9m×깊이 15.5m), 천장 3.6m(노출), 전면 유리, 기둥 2개`. 되묻기를 하는 동안에도 `TASK=requirements` 그대로 (2.4) | 공간 요약 함수 |
| 수정·되묻기 (`modify`, `clarify`) | `현재: style=white_minimal, seats=27` | 앱 |
| | `물체: counter_0(카운터), table_2_0(2인 테이블, 창가), sofa_0(소파, 안쪽), …` | 공간 물체 목록 함수 |
| | `선택한 물체: table_2_4` 또는 `없음` | 앱 |
| | `방향 기준: 입구에서 매장 안을 바라본 방향` (고정) | 앱 |
| 점검 설명 (`explain`) | `확인 항목` / `상태` / `근거` / `매물` 네 줄. 문장은 2.7 틀로 앱(연결 모듈)이 만들고 A.X를 부르지 않음 (v1.9) | 점검 (점검 결과 형식 v0.3) |
| 후보 설명 (`explain_style`) | `후보` / `스타일` / `목적 적합도` / `근거` / `다른 후보` | 미정 (아래 4장). 후보 이름 "A안"/"B안"/"C안" = `candidate_id` `a`/`b`/`c` |

- 물체 목록 설명: `model`이 정해진 물체만 재질 포함(예: `sofa_0(2인 패브릭 소파, 입구)`), 아니면 종류 이름만 (K05). 고정 물체·스피커 포함, 기둥 제외. 카운터는 위치 없이 `counter_0(카운터)`.
- 매물 요약: `전용 N㎡, N층 | 지하 N층, 전면 유리 | 일반 벽면`. 벽면은 유리 전면 유무로 정합니다. 지하층에는 "전면 유리"를 쓰지 않습니다 (K27).
- "현재"는 대화 첫 턴 시점의 스타일·좌석 수입니다. 대화 중 새로 추가한 물체는 앱이 실행 결과 `new_ids`를 다음 턴 물체 목록에 넣습니다.

### 2.2 A.X 출력

```json
{"intent":"requirements","purpose":{"customer":null,"stay":"long_work","menu":["coffee"],"peak":["morning"],"price":"low","extras":[]},
 "style":"recommend","mods":[],"seats":54,"roasting":null,"area_types":[],"music_importance":null,"budget_krw":null,"missing":["customer"]}
```
```json
{"intent":"modify","ops":[{"op":"set_seats","delta":"-"},{"op":"set_material","target":"floor","value":"floor_wood"}]}
```
```json
{"intent":"clarify","target":null,"field":"customer","question":"주로 어떤 손님이 오실까요?","options":["직장인","학생","동네 주민","관광객","가족 손님"]}
```
```json
{"intent":"clarify","target":"sofa_0","field":"direction","question":"어느 방향으로 얼마나 옮길까요?","options":["안쪽으로","오른쪽으로","입구 쪽으로"]}
```
```json
{"intent":"reject","reason":"다른 가게와 견주는 기능은 제공하지 않아요."}
```
```json
{"intent":"answer","topic":"roasting","text":"로스팅은 생두를 매장에서 직접 볶는 거예요. 직접 볶으시면 로스터기 자리를 배치에 반영해요."}
```

- `clarify.field`: `customer`, `stay`, `price`, `seats`, `style`, `mods`, `target`, `direction`, `value`. 요구사항 단계의 `customer`·`stay`·`price`·`seats`·`style` 되묻기는 2.4 (v1.9 `seats`, v2.3 `style` 추가)
- `intent` `answer`: 요구사항 단계에서 용어·진행을 물을 때의 답 (2.6, v1.9)
- 점검 설명·후보 설명은 JSON이 아니라 존댓말 문장입니다.

### 2.3 A.X가 내는 값의 규칙

| 값 | 규칙 |
| --- | --- |
| `move.dx`, `move.dy` | m. "조금" 0.3, "많이" 1.0 (v1.7). 입구에서 안을 본 방향 기준, 오른쪽 +dx, 안쪽 +dy (공간 좌표와 같음, K14) |
| `move` 숫자 거리 (`move_numeric`, v1.9) | 숫자로 말한 거리는 m로 바꿔 소수 첫째 자리 (50cm→0.5, 1m 20cm→1.2, 반 미터→0.5). 범위 제한 없음(막히면 C1 실패 사유). 조금 0.3·많이 1.0은 그대로 |
| `move` 거리 없음 (`move_default` 0.3, v1.9) | 방향만 말하고 거리를 말하지 않은 이동(예: "안쪽으로 옮겨 줘")은 조금(0.3m). 거리 말: 조금·약간·살짝·조금만·많이·꽤·크게·훨씬·숫자(cm·m). 대상 되묻기 뒤 선택지로 답하면 그 앞 말까지 봄 (12.05 병수 결정, 연결 모듈 안전장치에서 적용, 학습 데이터 반영은 다음 판) |
| `resize.scale` | 0.5 / 0.8 / 1.2 / 1.5. A.X는 말한 대로 내고, 테이블 0.5·1.5는 C1이 `out_of_range` |
| `set_seats.delta` | 정수 또는 "+" / "-". "+" / "-"는 2석 (병수 확정, C1이 적용). 목표 좌석 수("24석으로")는 2.9 (v2.3) |
| `seats` | 1 이상 정수 또는 null |
| `budget_krw` | 원 단위 정수 또는 null |
| `set_light.level`, `set_zone_target.level` | 한 번에 한 단계 |
| `add.count` | 1 이상 정수 |

### 2.4 요구사항 단계 되묻기 (v1.9)

목적 3개와 좌석 수 중 사장님이 말하지 않은 것이 있으면, A.X는 요구사항 JSON 대신 되묻기를 냅니다 (12.01 병수 결정, `seats` 12.04 추가).

| 순서 | field | 질문 (고정) | 선택지 (고정, 이 순서) |
| --- | --- | --- | --- |
| 1 | `customer` | 주로 어떤 손님이 오실까요? | 직장인, 학생, 동네 주민, 관광객, 가족 손님, 기타 |
| 2 | `stay` | 손님들이 주로 어떻게 머물다 가실까요? | 오래 앉아 작업, 테이크아웃, 만남·대화, 데이트, 디저트 즐기기 |
| 3 | `price` | 가격대는 어느 정도로 생각하세요? | 저가, 중가, 프리미엄 |
| 4 | `seats` | 좌석은 몇 석 정도 생각하세요? | 10석, 20석, 30석, 40석, 50석 이상 |

- 되묻기 규칙: 빠진 항목을 customer→stay→price→seats 순서로 하나씩 물음. customer·stay·price는 "모름"이면 null로 두고 다음으로, seats는 사장님 답을 꼭 받음(12.04 결정). 5개 밖 손님·"기타"는 customer=other(원래 말은 저장 안 함). 반려인 손님은 other + extras pet, 유학생은 student (12.04)
- `seats` 다시 묻기 (`question_retry`): 좌석 수가 있어야 배치를 만들 수 있어요. 대략적인 숫자라도 알려 주세요.
- `seats` 답 규칙: 숫자 답은 그대로(스무 석→20), 범위는 가운데 값(20~30석→25), "50석 이상"→50, "모름"이면 question_retry로 다시 물음(같은 선택지). 첫 말에 좌석이 있으면 묻지 않음
- 한 번에 하나만 묻고, 이미 말한 항목은 묻지 않습니다.
- 한 답에 두 항목이 오면(예: "직장인들이 작업하러 와요") 둘 다 채우고 남은 항목만 묻습니다.
- "데이트 손님", "미팅 손님"은 머무는 방식(`stay`)으로 봅니다. 손님(`customer`)은 빈 값이라 묻습니다 (12.03 병수 결정).
- 빠진 항목을 모두 물으면 앞 대화 내용을 합쳐 요구사항 JSON을 냅니다. `menu`, `peak`는 묻지 않고 `missing`에만 적습니다. 요구사항 JSON의 `seats`는 null이 아닙니다.
- 앱: 질문과 선택지 버튼을 보여 주고, 사장님 답(버튼 글자 또는 직접 입력)을 다음 user 턴으로 넣습니다. 이전 턴(사장님 말, A.X 되묻기)도 함께 넣습니다.

스타일 되묻기 (v2.3, 12.09 병수 결정). 위 순서(`order`)에는 넣지 않습니다.

| field | 질문 (고정) | 선택지 (고정, 이 순서) |
| --- | --- | --- |
| `style` | 스타일은 화이트 미니멀, 빈티지 인더스트리얼, 모던 세 가지예요. 어떤 걸로 할까요? 정하기 어려우시면 추천해 드릴게요. | 화이트 미니멀, 빈티지 인더스트리얼, 모던, 추천해 주세요 |

- `style` 되묻기 규칙: 사장님이 스타일을 물을 때만 냄("스타일은 뭐가 있어요?"). 답이 스타일 이름이면 그 스타일 ID, "추천해 주세요"·모름이면 `recommend`. 다른 되묻기 중에 물었으면 고른 뒤 그 되묻기를 다시 냄. 스타일을 말하지 않고 넘어가면 지금처럼 `recommend`
- A.X 반영: 재학습 모델(run10 이후 데이터)부터. 지금 쓰는 run8a는 스타일을 물으면 2.6 `style` 설명 답을 냅니다.

### 2.5 머무는 방식 단서 (v1.9)

| 말 | `stay` |
| --- | --- |
| 수다 (단서 없음) | `meeting` |

- 단서 규칙: 단서는 stay 답(그 말) 안에 있는 말만 봄 (12.03 가 안). 그 말에 디저트 단서가 있으면 dessert, 연인·데이트 단서가 있으면 date. 첫 말의 메뉴에 디저트가 있어도 단서로 보지 않음

### 2.6 용어 설명 답 (v1.9)

- 답 규칙: 요구사항 단계에서 용어·진행을 물으면 {"intent":"answer","topic":…,"text":…}. text는 아래 고정 문장(next는 {missing}에 빠진 항목 한글 이름을 "·"로 이어 씀 (예: 메뉴·붐비는 때)). 설명 뒤에는 앱이 직전 되묻기를 다시 보여 주고, 사장님 답으로 흐름을 이어 감. 요구사항 단계만 (12.04 결정) 방금 물은 질문의 뜻을 물으면("그게 무슨 뜻이에요?") 직전 되묻기 항목을 주제로 씀 (12.04 검토 반영)

| topic | 문장 (고정) |
| --- | --- |
| `area_types` | 구역은 매장 안에서 쓰임새를 나눈 공간이에요. 작업, 창가, 단체, 조용한, 테이크아웃 구역 중에서 필요한 것을 고르시면 배치에 반영해요. |
| `roasting` | 로스팅은 생두를 매장에서 직접 볶는 거예요. 직접 볶으시면 로스터기 자리를 배치에 반영해요. |
| `music_importance` | 음악 중요도는 매장 음악을 얼마나 신경 쓰시는지예요. 높음, 보통, 낮음 중에 고르시면 스피커 위치를 정할 때 반영해요. |
| `style` | 스타일은 화이트 미니멀, 빈티지 인더스트리얼, 모던 세 가지예요. 정하기 어려우시면 추천으로 두셔도 돼요. |
| `mods` | 분위기는 밝게, 아늑하게, 고급스럽게, 깔끔하게, 자연스럽게, 조용하게, 활기차게처럼 말씀해 주시면 돼요. |
| `stay` | 손님들이 매장에서 주로 어떻게 시간을 보내는지예요. 오래 앉아 작업, 테이크아웃, 만남·대화, 데이트, 디저트 즐기기 중에 골라 주세요. |
| `price` | 가격대는 주변 카페와 비교한 메뉴 가격 수준이에요. 저가, 중가, 프리미엄 중에 골라 주세요. |
| `peak` | 손님이 가장 많은 시간대예요. 아침, 점심, 오후, 저녁 중에 말씀해 주세요. |
| `seats` | 좌석은 매장에 둘 자리 수예요. 대략적인 숫자로 알려 주시면 배치에 반영해요. |
| `extras` | 로스팅, 포토존, 큰 테이블, 반려동물 동반을 더 넣을 수 있어요. 필요한 것을 말씀해 주세요. |
| `next` | 필요한 내용은 정리됐어요. {missing} 정보를 알려 주시면 더 잘 맞출 수 있고, 이대로 배치를 만들어도 돼요. |
| `next_complete` | 필요한 내용은 모두 정리됐어요. 이대로 배치를 만들어도 돼요. |
| `out_of_scope` | 그 부분은 여기서 안내하기 어려워요. 매장 배치와 관련된 내용을 말씀해 주세요. |
| `customer` | 주로 어떤 손님이 오는지예요. 직장인, 학생, 동네 주민, 관광객, 가족 손님 중에 고르시고, 해당이 없으면 기타를 골라 주세요. |

- `style` 문장 (v2.3): 스타일 목록을 묻는 말은 v2.3부터 2.4 `style` 되묻기입니다. 이 문장은 run8a용으로 남깁니다.

`missing` 한글 이름 (`{missing}` 자리)

| 항목 | 이름 |
| --- | --- |
| `customer` | 손님 |
| `stay` | 머무는 방식 |
| `menu` | 메뉴 |
| `peak` | 붐비는 때 |
| `price` | 가격대 |
| `seats` | 좌석 |

### 2.7 점검 설명 문장 틀 (v1.9, 조문 문장 v2.1)

- 틀 규칙: 점검 설명(영업 신고 제외)은 상태 문장 없이 이 틀로 씀 (12.04 결정, 상태는 앱 화면에만). "문제 없음으로 판단" 같은 판정 표현 금지
- `{parking}` 자리: 부설주차장 항목일 때만 앞에 빈칸 한 칸을 두고 넣음. 문장은 3.2 "부설주차장 안내"
- `{clause}` 자리: 점검 결과의 `items[].clause`가 있을 때만 앞에 빈칸 한 칸을 두고 넣음. 없으면 비움. `{summary}`는 `items[].clause.summary` (점검 결과 형식 v0.5)
- 조문 문장: `관련 조문에는 "{summary}"는 취지의 내용이 있어요.`

| 상태 | 문장 틀 |
| --- | --- |
| 확인됨 | {statute} 기준으로 {listing} 매물 정보를 살펴본 결과, 걸리는 점을 찾지 못했어요.{clause}{parking} 이 결과는 허가 판단이 아닌 사전 점검이에요. |
| 확인 필요 | {statute} 기준으로 {listing} 매물 정보를 살펴보니, 직접 확인이 더 필요해요.{clause} {guide}{parking} 이 결과는 허가 판단이 아닌 사전 점검이에요. |
| 영업 신고 (상태 무관) | [식품위생법 제37조제4항]에 따라 카페는 영업 신고를 해야 하는 업종이에요. 신고는 사장님이 관할 구청에 직접 하시면 돼요. 이 결과는 허가 판단이 아닌 사전 점검이에요. |

`{guide}` 자리 (확인 필요일 때, 항목별)

| 항목 | 안내 |
| --- | --- |
| 화장실 설치 | 화장실이 매장 안이나 건물 공용으로 있는지, 위생 기준에 맞는지 관할 구청 위생 담당에 확인해 보세요. |
| 조리장 구획 | 조리하는 공간을 손님 공간과 나눠야 하는지 관할 구청 위생 담당에 확인해 보세요. |
| 급수 시설 | 상수도를 쓰는지, 다른 물을 쓴다면 수질 검사가 필요한지 관할 구청 위생 담당에 확인해 보세요. |
| 건축물 용도 | 건축물대장의 용도가 카페를 열 수 있는 용도인지 관할 구청 건축 담당에 확인해 보세요. |
| 부설주차장 | 면적과 층에 따라 주차 공간이 필요할 수 있어 관할 구청 주차 담당에 확인해 보세요. |
| 간판 표시 | 간판 크기와 다는 위치가 기준에 맞는지 관할 구청 옥외광고 담당에 확인해 보세요. |
| 장애인 편의시설 | 출입구 문턱·계단과 매장 면적에 따라 편의시설이 필요할 수 있어 관할 구청에 확인해 보세요. |

### 2.8 붐비는 때 규칙 (v2.3)

12.09 병수 결정 (이슈 없음, 학습 데이터 v2.3·v2.4에 반영).

| 경우 | 규칙 |
| --- | --- |
| `lunch_after` | "점심 먹고 들르는" 손님 → `lunch` (오후가 아님) |
| `visit_time` | 바쁘다·몰린다는 말이나 손님이 오는 때를 말하면 `peak` (퇴근길에 들러요 → `evening`, 출근 전에 사 가요 → `morning`). 여러 때를 말하면 모두 넣음 |
| `not_peak` | 시간 말이 메뉴·영업시간을 꾸미면 `peak`에 넣지 않음 (점심 메뉴로 샌드위치, 아침 8시에 열어요) |

### 2.9 목표 좌석 수 (v2.3)

- 목표 좌석 규칙: 배치 수정 단계에서 목표 좌석 수를 말하면("24석으로", "15석으로 줄여") `set_seats.delta` = 목표 − 현재. 현재는 "현재" 줄의 `seats`에 앞 턴 좌석 변경(정수 `delta`)을 더한 값. 늘릴 양("4석 늘려")은 그대로 `delta`, "좀 늘려"는 "+"
- 예: 현재 19석, "좌석 24석으로 해 줘" → `{"op":"set_seats","delta":5}`
- 계산하는 곳: **연결 모듈 안전장치**(`postcheck.py`, PR #98). A.X가 `delta`를 틀려도 안전장치가 목표 − 현재로 맞춥니다 (12.10 병수 결정, 학습으로 고쳐지지 않음). `set_seats`에 `value` 같은 명세 밖 필드는 남기지 않습니다 (#94).

### 2.10 되돌리기와 값 되묻기 (v2.3)

| 경우 | 규칙 |
| --- | --- |
| `style_first` | "처음 스타일로" → 첫 턴 "현재" 줄의 `style` |
| `known_value` | 앞 턴에서 고른 색·재질로 돌리기("아까 그 색") → 대화에 나온 그 값 |
| `unknown_value` | 바꾸기 전 원래 색·재질("벽은 처음으로")은 입력에 없어 모름 → `clarify` `field` `value`, 그 명령의 명세 선택지(색이면 1.5 색 이름 13개) |
| `light` | "아까 바꾼 조명 되돌려" → 앞 턴 `set_light`의 반대 한 단계 (brighter↔dimmer, warmer↔cooler) |
| `seats_first` | "좌석 처음대로" → `clarify` `field` `seats`, 2.4 `seats` 질문·선택지. 답은 2.9로 계산 |
| `unknown_color` | 명세 13색에 없는 색(보라색, 분홍색, 하늘색, 금색 등) → 값 되묻기. 질문 "어떤 색으로 바꿀까요?", 선택지는 1.5 색 이름 13개. `target`은 물체면 그 물체 ID, 바닥·벽·천장이면 `null` (12.10 병수 결정). 비슷한 색이 있는 말(남색 → `navy`, 겨자색 → `mustard`, 와인색 → `burgundy`, 벽돌색 → `terracotta`)은 그 색 |

- 12.09·12.10 병수 결정. A.X 반영은 재학습 모델부터 (run8a는 아직). 명세 밖 값을 그대로 낸 답은 안전장치가 3.8 `bad_value` 되묻기로 바꿉니다.

## 3. 문구

### 3.1 금지 표현

A.X 출력, 실패·경고·확인 문구 모두: 가능합니다, 불가능합니다, 허가됩니다, 문제없습니다, 위법입니다, 영업이 어렵습니다

### 3.2 고정 문장

| 쓰는 곳 | 문장 |
| --- | --- |
| 점검 설명 마지막 문장 | 이 결과는 허가 판단이 아닌 사전 점검이에요. |
| 영업 신고 답 | [식품위생법 제37조제4항]에 따라 카페는 영업 신고를 해야 하는 업종이에요. 신고는 사장님이 관할 구청에 직접 하시면 돼요. |
| 부설주차장 안내 | 주차 기준은 지역 조례마다 달라질 수 있어요. |
| 구역 음악 안내 (`notices[]`, 항상 표시) | 다른 자리 음악도 함께 작아져요. (키울 때 "커져요") |
| 고정 물체 거절 | 카운터는 전기 또는 배관 공사가 함께 필요해서 이 화면에서는 옮기거나 바꾸지 않아요. 바꾸시려면 시공 업체와 먼저 상의해 주세요. / 쇼케이스는 전기 공사가 함께 필요해서 이 화면에서는 옮기거나 바꾸지 않아요. 바꾸시려면 시공 업체와 먼저 상의해 주세요. / 기둥은 건물 구조물이라 이 화면에서는 옮기거나 바꾸지 않아요. / 주방·바 장비는 전기나 배관 공사가 함께 필요해서 이 화면에서는 옮기거나 바꾸지 않아요. 바꾸시려면 시공 업체와 먼저 상의해 주세요. |

### 3.3 거절 문장 (`reject.reason`)

- 벽 철거 (`demolish`): 벽 철거는 배치 시뮬레이션 범위 밖이라 여기서는 다룰 수 없어요. 구조가 걸린 부분은 건축사나 시공 업체, 건물 관리 주체에 확인해 보세요. / 벽을 허무는 공사는 이 서비스가 계산하는 범위가 아니에요. 시공 업체나 건축사에게 도면과 함께 문의해 주세요. / 구조 변경은 시뮬레이션 밖의 일이라 제가 판단하지 않아요. 건물 관리사무소나 건축사에 먼저 확인해 보세요.
- 증축 (`extension`): 증축은 배치 시뮬레이션 범위 밖이에요. 면적을 늘리는 계획은 건축사나 관할 구청 건축 담당 부서에 확인해 보세요. / 공간을 넓히는 증축은 이 서비스가 다루지 않아요. 건축사 또는 시공 업체에 문의해 주세요. / 증축 계획은 여기서 계산할 수 없는 내용이에요. 관할 구청 건축과나 건축사에게 확인해 보세요.
- 다른 매장 비교 (`compare`): 다른 가게와 견주는 기능은 제공하지 않아요.
- 허가 대행 (`permit`): 인허가 신청을 대신 처리하는 일은 이 서비스 범위 밖이에요. 신고나 허가 절차는 관할 구청 위생과나 행정사에게 문의해 주세요. / 서류 접수나 신청 대행은 하지 않아요. 영업 신고 절차는 관할 구청 담당 부서에 확인해 보세요. / 허가 관련 대행은 여기서 다루지 않아요. 관할 구청이나 행정사 사무소에 문의해 주세요.
- 견적 확정 (`quote`): 공사 견적을 확정하는 일은 이 서비스 범위 밖이에요. 정확한 금액은 시공 업체에 현장 확인을 받아 견적서로 받아 보세요. / 비용을 확정해 드리는 기능은 없어요. 시공 업체에 견적을 요청해서 비교해 보세요. / 견적 확정은 현장을 보고 업체가 내는 거라 여기서는 다루지 않아요. 시공 업체에 문의해 주세요.

- 고정 물체 이동 (`fixed_object`)은 물체별 한 문장입니다 (v1.9, 아래 표).

| 물체 | 문장 |
| --- | --- |
| `counter` | 카운터는 전기 또는 배관 공사가 함께 필요해서 이 화면에서는 옮기거나 바꾸지 않아요. 바꾸시려면 시공 업체와 먼저 상의해 주세요. |
| `showcase` | 쇼케이스는 전기 공사가 함께 필요해서 이 화면에서는 옮기거나 바꾸지 않아요. 바꾸시려면 시공 업체와 먼저 상의해 주세요. |
| `column` | 기둥은 건물 구조물이라 이 화면에서는 옮기거나 바꾸지 않아요. |
| `equipment` | 주방·바 장비는 전기나 배관 공사가 함께 필요해서 이 화면에서는 옮기거나 바꾸지 않아요. 바꾸시려면 시공 업체와 먼저 상의해 주세요. |

- `equipment` (v2.2, 이슈 #81): 카운터 장비(에스프레소 머신·그라인더·포스 등)와 바·주방 장비(제빙기·냉장고·싱크 등). 명세 ID가 없는 3D 이름이라 물체 목록에 없고, 사장님이 옮기거나 바꾸라고 하면 이 문장으로 거절합니다. 안전장치 적용은 다음 판입니다.

### 3.4 확인 질문

- 기준: `conf` 0.5 미만 또는 `views` 3장 미만 (views = 인식된 사진 수, K01·K21). 출입구가 애매하면 `entrance_uncertain`.
- 문구 형식 (앱 고정 문구, 병수 관리): "{위치}에 {이름}이(가) 있는 것 같은데, 맞나요?" 예: "천장에 감지기가 있는 것 같은데, 맞나요?"
- A.X는 확인 질문을 만들지 않습니다 (2장 18번 A안).

### 3.5 실행 결과 표시

- 이번 버전은 A.X가 실행 결과를 설명하지 않습니다. 앱이 `failed[].message`와 `notices[]` 문장을 그대로 보여 줍니다 (K31).
- `same_model`은 `replace`이면 (모델), `set_style`이면 (스타일) 문장을 씁니다 (v2.2, 스타일 정의표 v1.0 6장).

### 3.6 오류 문장 (v2.2)

앱이 `error.code`(`not_ready`는 `error.reason`까지)로 고릅니다 (앱 API 문서 v0.3 5.4, 이슈 #79).

| 코드 | 경우 | 문장 |
| --- | --- | --- |
| `not_found` | 없는 매장·후보·작업 | 찾을 수 없어요. 처음 화면에서 다시 열어 주세요. |
| `bad_input` | 빈 주소, 목록 밖 값, 영상 아닌 파일 | 입력을 확인해 주세요. 빈 칸이나 형식이 맞지 않는 곳이 있어요. |
| `stale` | 보던 후보가 이미 바뀜 | 그사이 배치가 바뀌었어요. 새로 불러온 화면에서 다시 해 주세요. |
| `busy` | GPU 작업 중 | 다른 작업을 하는 중이에요. 잠시 뒤 다시 해 주세요. |
| `not_ready.order` | 매장 분석 전에 대화·후보·점검을 부름 | 아직 매장 분석이 끝나지 않았어요. 분석이 끝난 뒤 다시 해 주세요. |
| `not_ready.warming` | 법령 검색 등 모듈이 켜지는 중 | 준비 중이에요. 잠시 뒤 다시 해 주세요. |
| `read_only` | 저장된 결과를 바꾸려 함 | 저장된 결과는 바꿀 수 없어요. 새 매장으로 열어서 바꿔 주세요. |
| `module_failed` | 모듈 오류 | 처리 중에 문제가 생겼어요. 다시 해 보시고, 계속되면 알려 주세요. |

### 3.7 진행 문장 (v2.2)

작업 진행 막대에 `step`별로 보입니다 (앱 API 문서 v0.3 5장, 이슈 #79).

| `step` | 문장 |
| --- | --- |
| `building` | 건축물대장을 찾고 있어요. |
| `quality` | 영상으로 매장을 3D로 만들고 있어요. |
| `recon` | 영상으로 매장을 3D로 만들고 있어요. |
| `detect` | 영상으로 매장을 3D로 만들고 있어요. |
| `vl` | 바닥·벽 재질과 부착물을 찾고 있어요. |
| `merge` | 찾은 내용을 공간으로 정리하고 있어요. |
| `llm` | 말씀하신 내용을 정리하고 있어요. |
| `layout` | 가구 배치를 만들고 있어요. |
| `acoustic` | 소리 울림을 계산하고 있어요. |
| `checkup` | 점검 항목을 확인하고 있어요. |
| `capture` | 3D 화면을 찍고 있어요. |
| `mood_image` | 분위기 참고 이미지를 그리고 있어요. (1장에 3분쯤 걸려요) |

### 3.8 안전장치 되묻기 문장 (v2.3)

A.X 답이 명세에 맞지 않으면 연결 모듈 안전장치(`postcheck.py`)가 그 답 대신 되묻기를 냅니다. 학습 정답에는 쓰지 않습니다 (12.09 병수 결정).

| 이유 | 문장 |
| --- | --- |
| `unknown_op` | 어떻게 바꿀지 조금 더 자세히 말씀해 주시겠어요? |
| `bad_value` | 어떤 걸로 할지 조금 더 알려 주시겠어요? |
| `unknown_target` | 어떤 걸 말씀하시는 건가요? |
| `bad_format` | 조금 더 자세히 말씀해 주시겠어요? |

### 3.9 안내 문장 (v2.3)

앱이 화면에 보여 주는 문장입니다. A.X는 이 문장을 내지 않습니다.

| 경우 | 문장 |
| --- | --- |
| `photo_zone` | 포토존은 아직 배치에 반영하지 않아요. |

- `photo_zone`: 요구사항 `extras`에 `photo_zone`이 있으면 보여 줍니다 (이슈 #97 혁준 결정: 이번 범위에서 포토존은 배치하지 않음). 보여 주는 화면·때는 앱(해찬)이 정합니다.

## 4. 정할 것 (v1.6 이후)

| # | 내용 | 누가 |
| --- | --- | --- |
| 1 | 후보 설명(`explain_style`) 입력: "목적 적합도" 점수를 만드는 모듈 | 전체 |
| 2 | ~~스타일 정의표: `set_style` 때 바닥·벽·천장 마감과 조명을 바꿀지~~ → 정함: 스타일 정의표 v1.0 6장 (마감·조명도 새 스타일 값, 사장님이 고친 마감은 유지) | 혁준 |
| 3 | **v2.3 미반영** 장비 종류 표와 `hand_sink`(손 씻는 개수대): 점검이 `equipment[]`에서 `hand_sink`를 찾음 (이슈 #97 3번). 종류 이름을 공간 스키마 `equipment[]`와 맞추려면 혁준 님 종류 이름 목록이 필요. 받으면 v2.4 | 혁준 → 병수 |
| 4 | **v2.3 미반영** "창가 쪽으로" 이동: 앱이 A.X 입력에 창 벽 줄(`창: 앞 벽(입구 벽)` 등 5가지 제안)을 넣고 안전장치가 `dx`/`dy`로 바꿈 (이슈 #97 6번). 줄 형식이 정해지면 2.1 입력 표에 넣음 | 해찬 → 병수 |
| 5 | **v2.3 미반영** 법령 숫자 3개(주 통로·장애인 출입 통로·다중이용업소 피난 통로, 이슈 #97 2번): 조문 원문 확보 뒤 | 병수 |

## 5. 변경 이력

| 버전 | 날짜 | 내용 |
| --- | --- | --- |
| v1.2 | 2026-11 | ID 명세 첫 공유 (모델 ID, 점검 항목, 영업 신고 고정 답) |
| v1.3 초안 | 2026-11-30 | 세 영역 의견 통합, 2장 검토·결정 현황 |
| v1.4 | 2026-11-30 | 통합 시트 v1.4 반영: 1인 의자 접두어 seat_single_, window_area, 고정 물체 거절, 실패 사유 14개, 경고 문구 6개, 점검 항목 ID 8개, 가구 색 위치, 담당(앱 정해찬, 건축물대장·좌석 증감·확인 질문 문구 병수), 시트·스키마 역할 분담 |
| v1.5 | 2026-11-30 | 참조 버전 갱신 (`space_json_v1.5`, `음향VL_schema v3`, 점검 결과 형식 v0.2), 음향 값 행은 음향 스키마 참조, 좌석 수는 가구 사양표 참조, 좌석 증감 2석은 C1이 적용, 테이블 크기 조절 `out_of_range` 문구, 후보 이름 A안~C안 = `candidate_id` a~c, 2장 14~16번 확정 반영 |
| v1.6 | 2026-12-01 | 음향 경고 코드 2개(`rt60_over`, `seat_spread_over`)와 문구, 참조 버전 갱신 (`space_json_v1.6`, `음향VL_schema v4`, 점검 결과 형식 v0.3), 프로그램용 `cafepreset_id_spec.json` 추가. 정정(12.01): 참조 가구 사양표 v1.0, json `seats` 0·`fixtures` 7종(`speaker` 포함), 시트 변경이력 v1.5 기록 원래대로 |
| v1.7 | 2026-12-03 | 요구사항 단계 되묻기 규칙(2.4, 고정 질문·선택지), 이동 거리 "조금" 0.3·"많이" 1.0, 영업 신고 답에 조문 포함(상태 문장은 넣지 않음, 12.03 병수 결정), 참조 버전 갱신 (`음향VL_schema v4.1`, 점검 결과 형식 v0.3), json `purpose_clarify`·`move_offsets_m` 추가 |
| v1.8 | 2026-12-05 | 앱·공간 문구: 공간 경고 `area_mismatch`·`ceiling_uncertain` 문구 수정(주소·건축물대장 기준, 높이 입력 없음), `area_unknown` 추가(공간 7개), 부착물·스피커 `fixtures` 7종 문장 정리, 메뉴 `dessert` 이름 "디저트류(케이크·쿠키 등)"와 `stay`=`dessert`이면 `menu`에도 `dessert`, 참조 `space_json_v1.7 (12.04)` |
| v1.9 | 2026-12-05 | A.X: 되묻기에 `seats` 추가(고정 질문·선택지·다시 묻기), 손님 `other` 기타, 머무는 방식 `meeting` 이름 "만남·대화", 반려인·유학생 규칙, 머무는 방식 단서(2.5), 용어 설명 답 `intent` `answer`(2.6), 점검 설명 문장 틀(2.7, 상태 문장 없음), 고정 물체 거절 물체별 문장, 이동 숫자 거리·거리 없을 때 0.3m. json `purpose_clarify`(seats·rules)·`stay_rules`·`answer_topics`·`missing_ko`·`explain_templates`·`move_numeric`·`move_default`·`reject_sentences.fixed_object` |
| v1.10 | 2026-12-07 | 바닥 재질 `floor_epoxy`(에폭시)를 `floor_concrete`(콘크리트)로 합침 (12.07 혁준 결정, 이슈 #43). 마감 재질 15 + other → 14 + other, 옛 값 `floor_epoxy`는 `floor_concrete`로 읽음. json `surface_materials.floor` 4종, `legacy_ids` 추가 |
| v2.0 | 2026-12-07 | **스타일 ID 변경** (12.07 팀 합의, 이슈 #57): `nordic`·`industrial`·`vintage` → `white_minimal` 화이트 미니멀·`vintage_industrial` 빈티지 인더스트리얼·`modern` 모던, 모델 스타일 글자 n·i·v → w·i·m, 가구 모델 56 → 54 (혁준 `style_presets.json` v0.2), 색 `cognac` 코냑 추가(13색), 옛 ID 대응 1.16 (`legacy_ids`), 용어 설명 `style` 문장. 기존 JSON이 깨지므로 v2.0 |
| v2.1 | 2026-12-08 | 점검 설명 문장 틀(2.7)에 조문 문장 `{clause}` 추가: 항목·답변별로 정한 조문 요지를 넣음. json `explain_templates.clause` 추가. 참조 점검 결과 형식 v0.5. `clause`가 없으면 문장은 v2.0과 같음 |
| v2.2 | 2026-12-09 | 스타일 정의표 기준 병수 → 혁준(이슈 #81, 0장·4장 2번 정함), 고정 물체 거절에 `equipment`(주방·바 장비) 문장 추가(#81), `same_model` 스타일 문장(#82), 오류 문장 3.6·진행 문장 3.7 추가(#79, 앱 API 문서 v0.3). json `reject_sentences.fixed_object.equipment`·`error_sentences`·`step_sentences`. 기존 JSON은 그대로 통과 |
| v2.3 | 2026-12-10 | 기존 JSON 통과, 추가만 (12.09·12.10 병수 결정, 이슈 #97). 요구사항 `style` 되묻기(2.4, `order` 밖), 붐비는 때 규칙(2.8), 목표 좌석 수 = 목표 − 현재(2.9, 안전장치 계산), 되돌리기·명세 밖 색 값 되묻기(2.10), 안전장치 되묻기 4문장(3.8), `photo_zone` 안내 문장(3.9). 미반영은 4장 3~5번(`hand_sink`, 창 벽 줄, 법령 숫자). 참조 문서 버전 갱신. json `purpose_clarify.fields.style`·`peak_rules`·`seats_target`·`revert_rules`·`postcheck_clarify`·`notice_sentences` |
