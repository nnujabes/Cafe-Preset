# 공간 JSON 스키마

- 현재 버전: **v1.19** (`space_json_v1.19 (12.14)`) · 버전은 아래 변경 기록과 `meta.schema`에만 적음

### v1.19 가구 돌리기, 직접 수정은 통로를 막아도 됨

- 명령 `rotate` 추가: `target`, `deg`(위에서 봐 반시계 +). 벽·옆 가구에 닿으면 0.6 m 안에서 비켜서 돌리고 `notices`에 알림
- `move`·`rotate`·`add`·`resize`: 사장님이 직접 조정하는 것이라 통로·문 앞·의자 여유가 부족해져도 반영하고 `notices`로 알림. 벽·기둥·다른 가구·주방과 실제로 겹칠 때만 `failed`
- `add`의 `near`에 가구 ID도 됨 (그 가구 바로 옆). 자리를 C1이 고를 때는 통로를 지키는 자리를 먼저 찾고, 문 앞에는 두지 않음
- `set_seats`·`set_style`의 `mods`·전체 배치(새 추천)는 C1이 자리를 정하므로 통로 규칙을 그대로 지킴
- 기존 JSON은 그대로 통과. A.X 출력(통합 ID 명세)은 아직 11종 그대로

### v1.18 유리문 냉장고, 카운터 높이 가벽

`kitchen.profile`에 `coffee_large`를 더했다. 20평 넘는 매장의 별도 주방(`equipment_side=rear`)에
키 큰 유리문 냉장고(`drink_fridge`, 0.75 × 0.65 × 1.9 m)가 하나 더 있다는 뜻이다.
못 넣으면 `coffee_basic`으로 두고 C1 메모에 이유를 남긴다. 20평 이하는 그대로다.
새 제안의 `screens` 높이는 1.3 m 대신 기준 카운터 상판 높이다. 두께·위치·출입구는 같다.
3D는 이 가벽을 카운터와 같은 앞판·상판으로 이어 그린다. 기존 JSON은 그대로 통과한다.

### v1.17 벽 방향 (문장만, 형식 그대로)

바깥 벽 `walls[]`은 `p1` → `p2`로 갈 때 **왼쪽이 방 안쪽**이다 (`room.polygon`과 같은 시계 반대 방향).
`openings[].offset`은 그 `p1`에서 잰다. 방 안 벽(`inner`)은 방향 규칙이 없다.
방향이 섞인 예전 영상 결과도 읽을 수 있게 C1이 복사본에서 방향·`offset`을 맞추고 `zones`를 다시 계산한다. 원본 JSON은 바꾸지 않는다.

영상 매장(`meta.source` = `video`)은 빈 공실로 보고 추천한다. C1이 현장 카운터·쇼케이스·가구를 빼고 새로 놓으며,
벽·문·창·기둥·`fixtures`와 사용자가 남긴 물체(`source` 또는 `placement_source` = `user`)는 그대로 둔다.

### v1.16 자동 제안 물체 구분

`objects[].placement_source`는 선택 필드다. `generated`는 배치 엔진이 새로 제안한 물체,
`observed`는 현장 물체, `user`는 사용자 지정 물체다. 필드가 없는 기존 물체도 현장 물체처럼 보존한다.
소형 매장에서 자동 쇼케이스가 모든 착석 공간을 막으면 양끝 위치를 비교한 뒤 새 제안에서 제외하고 이유를 남긴다.
현장·사용자 쇼케이스를 같은 이유로 지우지 않는다. 원본과 기존 스타일별 저장 상태는 자동 변경하지 않는다.

### v1.15 좌석 복원 후보 이력

배치 후보의 선택 필드 `seat_reserve`는 좌석 감소로 뺀 가구를 최대 30개 보관한다.
각 항목은 기존 `furniture` 항목과 같은 형식이다. 좌석 증가 때 복원을 먼저 시도하되,
현재 장애물·통로·주방 작업 접근을 다시 검사한다. 예전 좌표에 강제로 놓지 않는다.
복원 시 새 ID를 부여하고, 사용자가 직접 고른 모델은 보존한다.
이 필드가 없는 기존 후보도 그대로 통과한다. A.X 명령과 공용 ID는 바꾸지 않는다.

### v1.14 좁은 매장용 세로 카운터

`kitchen.equipment_side`는 선택 필드다. `rear`(기본)는 후면 장비 줄,
`counter`는 긴 카운터에 냉장·제빙·싱크·작업 수납을 통합하는 안이다.
`entry_approach`(선택 다각형)는 직원 출입구 바깥 접근 공간으로 손님 가구를 놓지 않는다.
필수 장비와 실제 직원 통로를 유지하며 카운터 방향·길이·위치를 새 제안에서 재계획한다.
저장된 사용자 상태와 원본 공간을 자동으로 덮어쓰지 않는다. A.X op와 공용 ID는 바꾸지 않는다.

### v1.13 별도 주방 (선택 필드)

공간의 `kitchen`은 카운터 뒤 직원 전용 구역이다. `counter_id`는 기준 고정 카운터,
`polygon`은 손님 가구를 놓지 않는 주방 경계, `entry`는 실제로 열린 출입구 양 끝점이다.
`screens`는 후보 `partitions`와 같은 형태의 낮은 가벽 목록이다. 출입구에 닫힌 문을 그리지 않는다.
`profile=coffee_basic`, `staff_count=1`은 현재 커피 중심 1인 운영 기본형이다 (`coffee_large`는 v1.18).
`service_span`은 카운터 길이 축의 작업대 구간이다. 기본 장비는 하부 냉장·제빙·세척 싱크·
별도 손 씻기·작업대/수납·정수/온수·뚜껑 폐기물 용기. 대형 조리 장비는 기본 제외한다.
새 생성에서 예약하고, 기존 저장 장면에는 이 필드를 강제로 추가하지 않는다.
통로·가벽 수치는 프로젝트 설계 목표이며 시설기준 충족을 보증하지 않는다.

- 작성: 조혁준 (공간) · 2026.11.30 확정 · 참조 이름 `space_json_v1 (11.30)`
- **구조·기본값·범위는 이 문서가 기준.** 이름(ID·값 목록), A.X 입출력 값, 사장님께 보이는 문구(실패·경고·확인 질문)는 **통합 ID 명세가 기준** (`docs/id_spec/cafepreset_id_spec.md`, 프로그램은 같은 폴더 json. v1.9부터 xlsx는 v1.7 참고본, 이슈 #55. 지금 버전은 `docs/interface.md`, 팀 기준 문서 7종 1번)
- 통합 ID 명세에서 이 문서를 참조할 때는 `space_json_v1 (11.30)`로 적음
- 음향이 정하는 값(흡음 키, 스피커 모델, `power_w` 기본값, 구역 음악 한 단계 dB)은 **음향 스키마 `음향VL_schema v4.2 (12.07)`** 기준. 이 문서는 구조만 정함
- 이름이 바뀌면 `tools/gen_schemas.py`의 값 목록만 고치고 다시 실행 (지금 값 목록 = 통합 ID 명세 v2.1)

**버전 규칙**
| 바뀌는 것 | 버전 | 할 일 |
| --- | --- | --- |
| 선택 필드 추가, 규칙 숫자 조정 (기존 JSON이 그대로 통과) | v1.1, v1.2 … | 팀에 알리고 `docs/interface.md` 변경 기록 |
| 필드 이름·필수 구조·좌표 규칙 변경 (기존 JSON이 깨짐) | v2.0 | 미리 협의, 예시·검사 코드 같이 배포 |

**변경 기록**
| 버전 | 바뀐 점 |
| --- | --- |
| v1.0 (11.30) | 확정 |
| v1.11 (12.10) | 배치 후보 `metrics` 선택 필드 3개, 마감 색 출처 `surfaces.*_color_source`, 가구 `model_source` 선택 필드. C1 사용자 변경을 3D에서 스타일보다 우선 적용. 기존 JSON 그대로 통과 |
| v1.10 (12.10) | 추가만 (기존 JSON 통과): 배치 후보 `partitions[].kind`에 `pet_gate`(반려동물 동반 작업 구역 낮은 문). "C1이 주방 벽을 제안" 문장을 12.09 결정(주방 벽 없음)에 맞춤 |
| v1.9 (12.08) | ① 스타일·모델 ID를 ID 명세 v2.0/v2.1로: 스타일 `white_minimal`·`vintage_industrial`·`modern`, 모델 스타일 글자 `w`·`i`·`m`, 색 `cognac`. 옛 값은 받는 쪽이 `legacy_ids`로 읽음 ② 배치 후보 `partitions[]`(선택): C1이 제안하는 새 벽(주방 벽) — 공간 JSON은 "있는 것", 새 벽은 "제안"이라 후보 쪽, a·b·c에 같은 값 ③ `walls[].neighbor`에 `inner`(방 안 기존 벽, 양면 넓이) ④ 크기 보정 `scale_method` `furniture`: 크기는 인식 가구 크기로 맞추고 전용면적은 확인(`area_check_ratio`)만 ⑤ 고친 표시(선택): `surfaces.floor_source`·`ceiling_source`, `walls[].material_source`, `fixtures[].source` = `vl`·`user`. `source: user` 부착물은 `pos`·`views`·`visible`·`conf`가 `null`이어도 됨 (#62) ⑥ 머리말 기준을 xlsx → ID 명세 md (#55) |
| v1.8 (12.07) | 바닥 재질 `floor_epoxy`를 `floor_concrete`로 합침 (ID 명세 v1.10, 음향 v4.2, 이슈 #43): `surfaces.floor` 값 4종 + `other`. 옛 값 `floor_epoxy`는 받는 쪽(3D·음향·점검)이 `floor_concrete`로 읽음. 검사 도구: 같은 id 구역이 여러 개(기둥 2개 이상의 `column_side`)일 때 마지막 것만 보던 버그 고침. 참조 문장 ID 명세 v1.10·음향 v4.2 |
| v1.7 (12.04) | 문장만: 4장 이동 거리 0.5·1.5m → 0.3·1.0m (ID 명세 v1.7, 이슈 #29). 형식 그대로 |
| v1.7 (12.04) | 사장님 입력 = **영상 + 주소**. `building` 값은 주소로 건축물대장 조회(병수). 크기 보정 `area` = 전용면적 × `meta.scale_k`(선택, 없으면 1). 선택 필드 `building.address`, `meta.scale_k`. `wall_length`는 이번 버전에서 쓰지 않음(값 목록엔 남김). `meta.recon`에 복원·인식 모델 적기. 경고 코드 `area_unknown` 추가 (문구는 통합 ID 명세 요청). 인식 결과 `column` → `columns[]` |
| v1.1 (11.30) | `user_input` 선택 필드 추가 (점검 결과 형식 v0.1, 병수). `building`은 이번 버전 사장님 입력 |
| v1.6 (12.01) | 배치 후보 `revision`, 실행 결과 `new_revision` 선택 필드. 히트맵·음향 요약·점검 결과는 `candidate_revision`으로 어느 후보 상태로 계산했는지 적음 (점검 결과 형식 v0.2 정할 것 4번) |
| v1.5 (11.30) | (문장 보완: 벽 재질에서 문은 모두 뺌, VL 전 공간 JSON은 전체 형식에 `surfaces` 값만 `null` — PR #10 해찬 의견) VL에 주는 파일에 공간 JSON(`walls`·`openings`로 점 지도를 벽에 맞춤, 유리는 `openings`로 뺌) 추가, `transforms.json`은 매장마다 한 파일·키프레임 목록 |
| v1.6 (12.02) | 형식은 그대로, 참조 문장만: 음향 참조 v3 → `음향VL_schema v4.1 (12.01)` (스피커 모델 4개는 같음) |
| v1.4 (11.30) | VL에 주는 `transforms.json`에 키프레임별 보이는 벽 ID `walls` 추가, 음향 참조 v3 |
| v1.3 (11.30) | 전용면적을 선택 입력으로: 비어 있으면 `scale_method` `none` (복원 크기 그대로) |
| v1.2 (11.30) | 가구 사양표 연결: 펜던트 높이 규칙, 러그·펜던트 겹침 허용, 테이블 크기 조절 0.8·1.2배만. A.X 요구사항 "공간" 줄, 카운터 위치 생략 (ID 명세 v1.4) |

## 0. 파일 구성

```
docs/schemas/space/
├─ 공간JSON_스키마.md             이 문서
├─ schemas/
│  ├─ space.schema.json           공간 JSON 형식
│  ├─ candidate.schema.json       배치 후보 JSON 형식
│  └─ exec_result.schema.json     실행 결과 JSON 형식
├─ examples/
│  ├─ space_S03.json              공간 JSON 예시
│  ├─ candidate_S03_a.json        배치 후보 a 예시
│  └─ exec_result_S03_a.json      실행 결과 예시
└─ tools/
   ├─ gen_schemas.py              값 목록 → schemas/ 생성
   └─ validate_space.py           형식 + 숫자·연결 규칙 검사
```

**검사**: `python tools/validate_space.py examples/space_S03.json examples/candidate_S03_a.json --result examples/exec_result_S03_a.json` → `통과`

---

## 1. 기본 규칙

| 항목 | 규칙 |
| --- | --- |
| 단위 | m, 각도는 도(°). 도면 표기만 mm |
| 원점·축 | **y = 0 = 주 출입구가 있는 벽**, 안쪽으로 +y. x는 입구에서 안을 볼 때 오른쪽 +. z는 바닥 0 → 위 |
| 출입구 | 주 출입구(`is_entrance: true`)는 1개. 애매하면 `quality.warnings`에 `entrance_uncertain` |
| 물체 ID | `{종류}_{번호}`, 종류별 0부터. 수정해도 유지, 새로 추가하면 다음 번호, 지운 번호는 다시 안 씀 |
| 박스 | `center` `[x,y,z]`(z도 상자 중심, 바닥 높이 = z − h/2) + `size` `[w,d,h]` + `rot_z`(0이면 w가 x축 방향, 시계 반대 +). 예외: `pendant_light`는 천장에 매달림, 윗면 = `ceiling_h` − 0.6 → z = `ceiling_h` − 0.6 − h/2 |
| 모름 | 키는 항상 두고 값만 `null` (빈 문자열·0 쓰지 않음) |
| 신뢰도 | `conf` 0~1. 확인 질문 기준(`conf` 0.5 미만 또는 `views` 3장 미만)과 문구는 **통합 ID 명세 기준**, 앱이 띄움 |
| 버전 | 공간 JSON이 바뀔 때마다 `meta.version` +1. 배치 후보·실행 결과는 `base_version`으로 가리킴 |

## 2. 공간 JSON

| 필드 | 만드는 곳 | 내용 |
| --- | --- | --- |
| `meta` | 공간 | `store_id`, `version`, `source`(video·synthetic·manual), `recon`(복원 + 인식 모델, 예: `mast3r_slam+spatiallm_ft1`), `scale_method`(furniture·area·synthetic·none. `furniture`는 v1.9, `wall_length`는 v1.7부터 안 씀), `scale_k`(v1.7, 선택: 전용면적 → 실제 바닥 비율, 없으면 1), `created`, `id_spec`(통합 ID 명세 버전), `schema`(이 스키마 버전, `space_json_v1.9 (12.08)`) |
| `room` | 공간 | `polygon`(벽 안쪽, 시계 반대), `area_m2`, `ceiling_h`(노출 천장은 슬래브까지), `ceiling_h_conf`, `volume_m3`, `surfaces_area`{floor, ceiling, wall, glass}, `above` |
| `walls[]` | 공간 | `id`, `p1`, `p2`, `h`, `thickness`(SpatialLM 값, 3D·도면 표시용), `material`(유리가 아닌 부분의 재질 / `other` / `null`), `neighbor`(unit·street·corridor·`inner`. `inner`는 v1.9: 방 안 기존 벽·가벽, 끝이 바깥 벽에 안 붙어도 됨), `conf`, `material_source`(v1.9 선택: `vl`·`user`) |
| `openings[]` | 공간 | `id`, `type`(door·window·glass_front), `wall`, `offset`(벽 `p1`에서 중심까지), `w`, `h`, `sill`, `conf`. 문만 `is_entrance`, `glazed` |
| `columns[]` | 공간 | `id`, `center` `[x,y]`, `size` `[w,d]`, `h`, `conf` (회전 없음) |
| `objects[]` | 공간 | 영상에서 인식한 가구·고정 물체: `id`, `type`, `model`, `center`, `size`, `rot_z`, `color`(인식 단계는 `null`), `conf`. 테이블은 `top_size`, `top_h` |
| `surfaces` | VL → 공간 (색은 명령 결과) | `floor`, `ceiling`, `floor_conf`, `ceiling_conf`(VL: 그 재질로 답한 사진 수 ÷ 그 면이 보인 사진 수), `floor_color`, `wall_color`, `ceiling_color`(인식 단계는 `null`, `set_color` 결과), `floor_source`·`ceiling_source`(v1.9 선택: `vl` = VL 값 그대로, `user` = 사장님이 앱에서 고침). v1.11 선택: `floor_color_source`·`wall_color_source`·`ceiling_color_source`(같은 값 목록). 재질 변경은 재질 출처, 색 변경은 색 출처를 `user`로 남기고 스타일 변경 뒤에도 보존 |
| `lighting` | 공간 (명령 결과) | `brightness`, `warmth` (−2 ~ +2, 기본 0). 후보 a·b·c 공통 |
| `fixtures[]` | VL → 공간 | `id`, `type`(부착물 7종, 스피커 포함), `pos`, `views`(인식된 사진 수), `visible`(보인 사진 수), `conf`(= views ÷ visible, visible 0이면 `null`), `source`(v1.9 선택: `vl`·`user`. `user` = 사장님이 앱에서 더함 → 위치를 몰라 `pos`·`views`·`visible`·`conf`가 `null`이어도 됨) |
| `zones[]` | C1 | 위치 구역 `id`, `polygon`. 겹치면 `entrance` > `counter` > `column_side` > `window` > `inner`. 같은 `id`가 여러 번 나올 수 있음 (기둥마다 `column_side`) |
| `building` | 건축물대장 값 (병수, 사장님이 입력한 주소로 조회) | `address`(v1.7, 선택: 도로명 + 동·호수), `use`, `floor`(지하는 음수), `area_registered_m2`(전유부 전용면적), `violation`. 조회 실패·여러 호실이면 `null`. 모르면 `null` → 점검은 "확인 필요" |
| `user_input` (v1.1, 선택) | 사장님 입력 (앱 입력 화면, 해찬) | `toilet`(in_unit·shared·none·unknown), `kitchen_partition`(yes·no·planned·unknown), `water_supply`(public·other·unknown), `entrance_step`(none·yes·unknown), `district`(시·군·구 문자열). `unknown` = 모른다고 답함, `null` = 아직 안 받음. 없으면 필드째 빠져도 됨 |
| `quality` | 공간 | `area_check_ratio`(크기 보정 전 복원 면적 ÷ (전용면적 × `scale_k`), 0.7~1.3 밖이면 `area_mismatch`. 전용면적이 없으면 `null`), `warnings` |

**위치 구역 계산 기준** (숫자는 C1 개발 때 조정 가능, 구조는 그대로)
| 구역 | 범위 |
| --- | --- |
| `window` | 유리 전면이 있는 벽에서 안쪽 1.8m (유리 전면이 없으면 창이 있는 벽에서 1.2m) |
| `entrance` | 주 출입구 문 폭 + 양옆 0.3m, 문에서 안쪽 1.5m |
| `counter` | 카운터 앞면에서 1.0m |
| `column_side` | 기둥 둘레 0.6m (기둥마다 하나, 기둥이 없으면 없음) |
| `inner` | 방 전체 윤곽 (우선순위가 가장 낮아 다른 구역에 들지 않는 곳) |

**넓이 규칙**
- `surfaces_area.glass` = 유리 전면 + 창 (유리문은 유리 전면 안이면 포함)
- `surfaces_area.wall` = 벽 전체 − 유리 − 나무문 (`glazed: false`). `neighbor: inner` 벽은 양면이라 2배 (v1.9)
- `scale_method`가 `furniture`면 (v1.9, 기본) 크기는 인식한 가구(테이블 높이·의자 등) 크기로 맞추고, 전용면적은 확인만: `area_check_ratio` = `area_m2` ÷ (`area_registered_m2` × `scale_k`), 0.7–1.3 밖이면 `area_mismatch`. 전용면적이 없으면 `area_check_ratio` `null`
- `scale_method`가 `area`면 `area_m2` = `building.area_registered_m2` × `meta.scale_k` (v1.7. 전용면적은 벽 중심선 기준이라 실제 바닥보다 큼 → `scale_k`는 실사 라이다 면적 ÷ 전용면적으로 정함, 처음 0.9)
- 전용면적은 주소로 조회(v1.7). 조회가 안 되면 `scale_method` = `none`, `quality.warnings`에 `area_unknown` (v1.7): 복원 크기를 보정 없이 쓰고, `area_check_ratio` `null`, `area_mismatch` 없음 (치수 오차가 클 수 있음)
- `none`이어도 전용면적을 찾았으면 **확인은 함** (12.14): 크기는 그대로 두고 `area_check_ratio` = `area_m2` ÷ (`area_registered_m2` × `scale_k`), 0.7–1.3 밖이면 `area_mismatch`. 넣는 코드는 `members/hyukjun/recon/area_check.py`

**인식 결과 → 종류 ID 변환** (값은 샘플로 확인 예정)
| 인식 | 종류 | 규칙 |
| --- | --- | --- |
| table | `bar_table` / `table_2` / `table_4` | 높이 0.9m 이상 → `bar_table`, 아니면 폭 0.9m 미만 → `table_2`, 이상 → `table_4` |
| chair | `armchair` / `bar_stool` / 세트 / `seat_single` | 폭 0.65m 이상 → `armchair` / 상판 0.9m 이상 가구에서 0.8m 안 → `bar_stool` / `table_2`·`table_4` 가장자리 0.6m 안 → 테이블 세트에 합침 / 나머지 → `seat_single` |
| storage | `shelf` | 그대로 |
| column | `columns[]` (v1.7) | `center`·`size`는 상자 x·y, `h`는 상자 높이, 회전은 0으로 맞춤 |
| sofa, counter, showcase | 같음 | |

- `model`은 사장님이 고르거나 C1 배치로 정해진 경우만 채우고, 인식한 가구는 `null` (각 모듈이 종류별 기본값)

## 3. 배치 후보 JSON (C1 → 음향·3D·도면·A.X)

| 필드 | 내용 |
| --- | --- |
| `candidate_id` | `a` / `b` / `c` |
| `store_id`, `base_version` | 어느 공간 JSON 버전에서 만든 후보인지 |
| `revision` (v1.6) | 이 후보의 수정 번호. C1이 만들 때 1, 이 후보를 바꿀 때마다 +1 (가구 이동·추가·삭제·교체·크기·색·스타일·좌석 수·구역 음악, `base_version`이 오를 때 포함). 히트맵·음향 요약·점검 결과는 이 값을 `candidate_revision`으로 적어, 가구만 옮겨서 `base_version`이 그대로일 때도 낡은 결과를 구분함 |
| `style` | 스타일 ID |
| `furniture[]` | 그 후보의 **전체 가구** (고정 물체·그대로 둔 기존 가구 포함, 기둥·스피커 제외): `id`, `type`, `model`, `center`, `size`, `rot_z`, `seats`, `color`. 테이블은 `top_size`, `top_h`. v1.11 선택 `model_source`(`vl`·`user`): `replace`는 `user`로 표시해 3D가 해당 모델을 쓰고, `set_style`은 기본 모델로 바꾸며 이 표시를 해제 |
| `seats[]` | 손님 한 자리: `id`(`s_01`…), `pos` `[x,y]`, `zone`, `area_type`, `furniture`, `seat_type` |
| `speakers[]` | `id`(`speaker_{n}`), `model`, `mount`(ceiling·wall), `pos`, `power_w`(기본값은 **음향 스키마** 기준), `gain_db`(기본 0, 구역 음악 크기 누적, 한 단계 크기는 음향 스키마 기준(지금 3dB), C1 허용 범위 −12 ~ +6) |
| `changed_objects`, `removed_objects` | 바뀐 물체, 지운 물체 ID (지운 기존 스피커 `speaker_{n}` 포함) |
| `metrics` | 필수 `seats`, `min_aisle_m`. v1.11 선택: `main_aisle_m`(입구→주문 접근점 실제 통과 폭, m, 카운터 없으면 `null`), `entrance_clear_m`(문 폭+양옆 0.3 m 구간의 입구 앞 비운 깊이, m, 입구 없으면 `null`), `wheelchair_turn`(손님 통로로 닿는 테이블 옆 지름 1.5 m 회전 공간 여부, boolean). 두 길이는 최대 3 m까지 0.05 m 단위로 측정. 배치·수정 뒤 다시 계산 |
| `partitions[]` (v1.9, 선택) | C1이 새로 세우자고 **제안하는 벽** (공간 JSON `walls`는 영상에서 잰 기존 벽). `id`(`new_wall_{n}`), `kind`(`kitchen` = 카운터 뒤 주방 벽, `pet_gate` = v1.10 반려동물 동반일 때 작업 구역 입구의 낮은 문 1.0 m, 두께 0.04, `wall_wood`, 여닫는 문이라 `door`는 `null`), `p1`, `p2`, `h`(천장까지), `thickness`(0.12), `material`(벽 재질 ID, 기본 `wall_gypsum`), `door`(`offset`·`w`·`h` 또는 `null`). 후보 a·b·c에 같은 값. 음향은 반사면, 스피커 자동 배치는 장애물로 봄 |

**색 저장 위치**: 바닥·벽·천장 색과 조명은 공간 JSON(후보 공통), **가구 색은 배치 후보 `furniture[].color`**(후보마다 다름). `set_color`의 `target`이 `floor`·`wall`·`ceiling`이면 공간 JSON, 물체 ID면 그 후보의 가구

**좌석 수** (`furniture[].seats`, 기준은 **가구 사양표**, 지금 값은 A.X 학습 데이터와 같음): `table_2` 2, `table_4` 4 (의자 포함 세트), `seat_single`·`bar_stool`·`armchair` 1, `sofa` 2, 나머지 0

**상판**: `table_2`·`table_4`는 박스에 의자 포함 → `top_size`·`top_h` 따로. `null`이면 기본값 0.7×0.7m / 1.2×0.8m, `top_h` 0.72m. `bar_table`은 `null`이면 박스 w·d·h

**크기·좌석·모양**: 종류별 기본 크기, 좌석 수, 3D 모양은 가구 사양표(7종 3번)가 기준

**새 벽 (`partitions`, v1.9)**: **12.09부터 C1은 주방 벽을 세우지 않음** (창고·주방 벽 없음, 카운터 뒤 열린 백바. 아래 주방 벽 규칙은 `kitchen_partition`을 다시 쓸 때를 위해 남김). v1.10: 사장님 요구사항 `extras`에 `pet`이 있으면 작업 구역(카운터·같은 줄 쇼케이스 뒤) 양끝 중 벽에 붙지 않은 끝에 `pet_gate` (식품위생법 시행규칙 별표14 8.나.1)아)). 예전 규칙: C1이 배치 전에 정함. 세우는 조건 = 사장님 입력 `kitchen_partition`이 `yes`가 아니고(`no`·`planned`·`unknown`·안 받음), 카운터 뒷면에서 벽까지 ≥ 통로 0.9 + 백바 0.65 + 벽 0.12 + 주방 1.5m (가벽은 카운터 뒤 0.9 + 백바 0.65 에). `yes`(이미 있음)면 공간 JSON `walls`의 `inner` 벽을 그대로 쓰고 새로 세우지 않음 (안 잡혀도 세우지 않음. 점검은 사장님 답 기준). 문은 0.9×2.1m, 한쪽 끝. **카운터 뒤가 좁으면** 카운터 한쪽 끝 옆(포스 쪽), 뒤 벽에 붙여 주방(폭 1.5–3.2m, 옆 벽이 멀면 3.0m, 깊이 2.2m 이상 — 4도어 냉장고·2조 싱크·작업대·창고 선반이 들어가게): 옆 벽이 가까우면 모서리를 써서 가벽 2개, 멀면 가벽 3개, 문은 바리스타 자리 쪽(뒤 1.0m 이상) 또는 앞 가벽. 옆에도 자리가 없으면 세우지 않음 (C1 메모만, 점검은 사장님 답 기준). 가벽 뒤(주방)에는 가구·좌석을 두지 않음. 바·주방 장비(제빙기·테이블 냉장고·싱크·정수기·4도어 냉장고 등)는 C1이 3D 보기용으로만 놓고 배치 후보 형식에는 아직 없음

**겹침**: `rug`(바닥에 깔림)와 `pendant_light`(천장에 매달림)는 다른 가구와 겹쳐도 됨. 나머지 가구끼리·기둥과는 겹치지 않음

**스피커**: 기존 스피커(`fixtures`의 `speaker_{n}`)를 쓰면 같은 ID로 옮김. 높이는 천장형 = 노출 천장이면 `ceiling_h − 0.3`, 아니면 `ceiling_h` / 벽걸이 = 2.5m(천장고 − 0.3 이하). 기본 모델 천장 `dm5c`, 벽 `dm3se` (스피커 모델 목록·기본값은 음향 스키마 기준)

## 4. 실행 결과 JSON (C1 → A.X)

| 필드 | 내용 |
| --- | --- |
| `status` | `ok` / `partial` / `failed` |
| `candidate_id`, `base_version`, `new_version` | |
| `new_revision` (v1.6) | 실행 뒤 그 후보의 `revision`. 바뀐 것이 없으면(모두 실패) 실행 전과 같음 |
| `applied[]` | 된 명령 (`add`면 `new_ids`) |
| `failed[]` | 안 된 명령: `op`, `reason`(실패 사유 14종), `message`(통합 ID 명세 값규칙의 그 사유 문구를 그대로 넣음) |
| `alternatives[]` | `ops`, `effect` |
| `changed` | 바뀐 값 `[전, 후]` (예: `seats`, `min_aisle_m`) |
| `notices[]` | 실패가 아닌 안내. 문구는 통합 ID 명세 값규칙 기준 (예: `set_zone_target` 때 "다른 자리 음악도 함께 작아져요.") |

**C1이 실행하는 명령 (A.X 11종 + `rotate`)**
| op | 바뀌는 곳 | 규칙 |
| --- | --- | --- |
| `move`, `rotate`, `add`, `remove`, `replace` | 그 후보 `furniture` | 겹치면 실패 사유, 통로가 막히면 반영하고 `notices` (v1.19) |
| `resize` | 그 후보 `furniture` | w·d에만 배율, h 그대로. `table_2`·`table_4`는 0.8·1.2배만 (상판도 같은 배율, 좌석 수 그대로), 0.5·1.5배는 `out_of_range`. 목록 밖 종류는 `not_resizable` |
| `set_style` (`value` 또는 `mods`) | 그 후보 `style`, 가구 `model`·`color` | 스타일 정의표(`docs/schemas/style/`, v1.0) 6장: 기본 모델로, 색은 `null`. 마감·조명도 새 스타일 값, 사장님이 고친 마감(`*_source: user`)은 유지 |
| `set_seats` (정수 또는 `"+"`·`"-"`, 기본 2석) | 그 후보 `furniture`·`seats` | 늘릴 때는 빈자리에 `table_2` 세트·`seat_single` 추가, 줄일 때는 안쪽부터 제거. 모자라면 부분 성공 |
| `set_color` | 공간 JSON 또는 그 후보 가구 | 위 "색 저장 위치" |
| `set_material`, `set_light` | 공간 JSON (버전 +1, 후보 `base_version`도 +1) | `wall`은 유리를 뺀 모든 벽, `wall_glass` 제외 |
| `set_zone_target` | 그 후보 `speakers[].gain_db` | 아래 |

- 어느 후보에 적용할지는 **앱이 지금 보고 있는 `candidate_id`를 C1에 넘김** (A.X 출력은 그대로)
- 이번 버전은 A.X가 실행 결과를 설명하지 않음. **앱이 `failed[].message`와 `notices[]`를 그대로 화면에 띄움**
- `set_zone_target`: C1이 구역 좌석 중심에서 가장 가까운 스피커 1대를 골라 배치 후보 `speakers[].gain_db`에 ±3을 더함 (음향은 `power_w × 10^(gain_db/10)`로 계산). 좌석이 없으면 `no_zone_seats`, 매장에 스피커가 하나도 없으면 `no_speaker`, −12 ~ +6을 넘으면 `out_of_range`. `applied`에 `speaker_id`, `gain_db` `[전, 후]`
- **문구는 이 문서에 적지 않음.** C1은 `reason` 코드를 정하고, `message`·`notices` 문장은 통합 ID 명세(나중에는 `cafepreset_id_spec.json`)에서 읽어 넣음
- A.X 입출력 값(이동 조금 0.3m·많이 1.0m(ID 명세 v1.7 `move_offsets_m`), 배율 0.5·0.8·1.2·1.5, 좌석 증감 기본 2석)도 통합 ID 명세 기준

## 5. A.X에 넘기는 문장 (공간이 만드는 함수)

**물체 목록**: `id(설명, 위치)`를 쉼표로
- 설명 = `model`이 있으면 모델 한국어 이름(재질 포함), 없으면 종류 이름만 (예: `sofa_0(소파, 안쪽)`)
- 위치 = 구역 우선순위로 정한 위치 하나
- 고정 물체(`counter_0`, `showcase_0`)와 스피커 포함, 기둥은 제외
- 카운터는 위치 없이 씀: `counter_0(카운터)`
- 직전 실행 결과의 `new_ids`(대화 중 새로 추가한 물체)도 다음 턴 목록에 넣음

**매물 정보 요약**: "전용 N㎡, N층, 일반 벽면"
- 면적: `building.area_registered_m2` 반올림, `null`이면 `room.area_m2`
- 층: "N층" / "지하 N층", `floor`가 `null`이면 뺌
- 벽면: `glass_front`가 있으면 "전면 유리", 없으면 "일반 벽면". 지하층은 "전면 유리"를 쓰지 않음

**요구사항 "공간" 줄** (ID 명세 2.1): `공간: 전용 N㎡(폭 Nm×깊이 Nm), 천장 Nm[(노출)], 전면 유리 | 일반 벽면, 기둥 N개 | 기둥 없음`
- 예: `공간: 전용 83㎡(폭 7.2m×깊이 11.5m), 천장 3.3m(노출), 전면 유리, 기둥 1개`
- 면적·벽면: 매물 정보 요약과 같은 규칙
- 폭·깊이 = `room.polygon`의 x 범위·y 범위, 천장 = `room.ceiling_h`. 소수 1자리, `.0`은 뺌
- `(노출)` = `surfaces.ceiling`이 `ceiling_exposed`일 때만
- 기둥 = `columns` 개수, 0이면 "기둥 없음"

## 5-1. C1이 받는 요구사항 JSON 값 (LLM 정의)

`seats`, `style`, `mods`(스타일 정의표 규칙에 사용), `area_types`, `purpose.*`, `budget_krw`, `music_importance`, `roasting`(true면 로스팅 공간 확보), `missing`(C1은 읽지 않음, A.X 되묻기용)

## 5-2. 경고 코드 문구

- 공간은 `quality.warnings`에 코드 7개만 넣음 (`glass_sparse`, `ceiling_uncertain`, `area_mismatch`, `occluded_wall`, `low_coverage`, `entrance_uncertain`, `area_unknown`(v1.7, 주소로 전용면적을 못 찾음))
- 문구는 **통합 ID 명세 기준** (병수 작성·관리), 앱이 띄움. `entrance_uncertain`은 예/아니요 질문

## 6. VL에 주는 파일 (실제 매장)

| 파일 | 내용 |
| --- | --- |
| `S03_0042.jpg` | MASt3R-SLAM 키프레임 사진 (512) |
| `S03_0042_orig.jpg` | 원본 프레임 |
| `S03_0042.npy` | 점 지도 (높이 × 너비 × 3, float16, 공간 JSON 좌표, 못 믿는 화소 `NaN`) |
| `S03_0042_conf.npy` | 점 신뢰도 지도 |
| `transforms.json` | **매장마다 한 파일**, 키프레임 목록: `{"store_id":"S03","keyframes":[{"image","original","orig_width","orig_height","width","height","scale","crop_x","crop_y","walls"}, …]}`. `x_512 = x_원본 × scale − crop_x`. `walls` = 그 키프레임에 보이는 벽 ID 목록 (공간 JSON `walls[].id`, 예: `["wall_0","wall_2"]`) |
| `S03_space.json` | VL 전 공간 JSON. **공간 JSON 전체 형식 그대로**(검사 통과). VL이 채울 칸만 비움: `surfaces` 안의 값 7개(`floor`, `ceiling`, `*_conf`, `*_color`)는 `null`, `walls[].material`은 `null`, `fixtures`는 빈 목록. `surfaces` 자체를 `null`로 두면 검사에서 실패 |

- 키프레임 파일(`.jpg`, `_orig.jpg`, `.npy`, `_conf.npy`)은 키프레임마다, `transforms.json`과 공간 JSON은 매장마다 1개
- VL이 벽 재질을 정할 때: 점 지도 좌표를 공간 JSON `walls[].p1`·`p2` 선분에 맞춰 사진의 어느 부분이 어느 벽인지 찾고, `openings`에 해당하는 부분(유리 전면·창·**문 전부**, 유리 여부와 상관없음)은 빼고 나머지로 `walls[].material`을 정함

## 7. 검사 규칙 (`validate_space.py`)

| 종류 | 검사 |
| --- | --- |
| 형식 | 3개 JSON Schema (필드, 타입, 값 목록, ID 패턴) |
| 방 | 면적 = 윤곽 넓이, 부피 = 면적 × 천장고, 벽 넓이·유리 넓이 계산값과 일치 |
| 열림 | 붙은 벽이 있고, 벽 길이·높이 안. 주 출입구 1개이고 y = 0 벽 |
| 물체 | ID가 종류로 시작, 중복 없음, z = 상자 중심, 방 안 |
| 부착물 | 천장 이하, `views` ≤ `visible`, `conf` = `views` ÷ `visible` (`source: user`로 위치를 모르면 건너뜀, `conf`는 `null`) |
| 구역 | 방 안, 기둥 유무와 `column_side` 일치 |
| 품질 | `scale_method` furniture면 `area_check_ratio` = `area_m2` ÷ (전용면적 × `scale_k`), area면 전용면적 있음·`area_m2` = 전용면적 × `scale_k`, none이면 전용면적이 있을 때만 `area_check_ratio`(furniture와 같은 식), `area_check_ratio`와 `area_mismatch` 일치, `area_unknown`이면 `none` |
| 배치 후보 | 버전·매장 일치, 실행 결과 `new_revision` = 후보 `revision`, 가구가 방 안·기둥·서로 겹치지 않음, 좌석 수 규칙, 좌석이 가구 박스 안, 펜던트 높이, 러그·펜던트는 겹침 검사 제외, `zone` 우선순위, 기존 물체가 `furniture`나 `removed_objects`에 있음, 스피커 높이·모델 규칙, 새 벽(`partitions`)이 방 안·천장 이하·문이 벽 안·가구와 안 겹침 |

## 8. 확정 뒤 더해질 수 있는 것 (v1.x, 기존 JSON은 그대로 통과)

| 내용 | 언제 | 바뀌는 것 |
| --- | --- | --- |
| ~~점검 사용자 입력 항목~~ | **v1.1에서 반영** | 맨 위 `user_input` 선택 필드 |
| 스타일 정의표 형식 | 혁준 v1.0 (12.08) | `set_style` 실행 규칙만 (JSON 구조 그대로) |
| ~~가구 사양표~~ | **v1.2에서 반영** | 펜던트 높이, 겹침, 테이블 크기 조절 |
| 규칙 숫자 (의자 변환 0.65·0.8·0.6m, 통로 0.9m, 입구 1.2m, 구역 범위) | 샘플·C1 개발 때 | 숫자만 |

## v1.12 분위기 저장 (12.11)

후보 선택 필드 `mods`: ID 명세 7개 분위기의 중복 없는 배열. 생략하면 빈 목록. set_style.mods는 목록을 대체하고 입력 순서를 유지한다. 일반 수정은 유지하며 스타일만 바꾸면 초기화한다. 기존 JSON은 그대로 통과한다.
