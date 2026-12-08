# 점검 결과 형식 v0.5 (초안)

- 팀 기준 문서 7종 중 5번 · 기준: 병수 (LLM·점검) · 작성 2026-11-30 · 수정 2026-12-08
- 참조: 통합 ID 명세 v2.1, `space_json_v1.8 (12.07)`, `음향VL_schema v4.2 (12.07)`
- 이 문서가 정하는 것: 점검(C3)이 받는 입력, 점검 결과 JSON의 모양, 앱 화면과 점검 설명 문장으로 바꾸는 규칙, 사장님 입력 질문 문구
- 이 문서가 정하지 않는 것: 숫자 판정 기준(면적 기준, 통로 폭, 이웃 소음 기준값 등). 조문 원문을 확인한 뒤 정함. 점검 로직 v1 판정 규칙은 4.4
- 구현: `members/yappang/checkup/checkup.py` (점검 로직 v1)

### v0.5에서 바뀐 것 (12.08)

| # | 내용 | 요청 |
| --- | --- | --- |
| 1 | `items[].clause` 추가: 점검 설명에 넣는 조문 `{chunk_id, where, summary}` 또는 `null` (3장, 4.6). `version` 값은 `checkup_v0.5` | — |
| 2 | 참조 버전 갱신: 통합 ID 명세 v2.1 (2.7 조문 문장) | — |

### v0.4에서 바뀐 것 (12.07)

JSON 모양(필드)은 v0.3 그대로입니다. `version` 값만 `checkup_v0.4`로 바뀝니다.

| # | 내용 | 요청 |
| --- | --- | --- |
| 1 | 점검 설명 문장은 A.X를 부르지 않고 연결 모듈이 통합 ID 명세 2.7 문장 틀로 만듦 (5장 다시 씀, 1장 표). 통합 ID 명세 v1.9 결정 반영 | 앱 (해찬 의견: "A.X 점검 설명 = LLM" → 연결 모듈 문장 틀) |
| 2 | 점검 로직 v1 판정 규칙 추가 (4.4): 부설주차장·간판은 항상 "확인 필요", 숫자 기준은 조문 확인 뒤, `risk`는 쓰지 않음, 건축물 용도 규칙 | — |
| 3 | `listing_summary`(매물 문장)는 점검이 만듦 (2.1, 3장 필드 설명, 4.5) | 공간 |
| 4 | `building` 값은 주소로 건축물대장을 조회해 채움 (2.4). 위반건축물은 API에 없어 항상 `null` | 공간·앱 |
| 5 | 참조 버전 갱신: 통합 ID 명세 v1.10, `space_json_v1.8 (12.07)`, `음향VL_schema v4.2 (12.07)` | — |

### 12.03 참조 문장만 (형식 그대로, v0.3 유지)

- 참조 버전 갱신: 통합 ID 명세 v1.5 → v1.7, `음향VL_schema v4` → `v4.1` (이슈 #29)

### v0.3에서 바뀐 것 (12.01)

| # | 내용 | 요청 |
| --- | --- | --- |
| 1 | `items[].candidate_revision` 추가: 후보별 항목에 판정에 쓴 배치 후보의 `revision`을 적음. 앱은 (`candidate_id`, `candidate_revision`)으로 낡은 결과를 바꿈 (이슈 #19) | 공간 |
| 2 | 참조 버전 갱신: `space_json_v1.6 (12.01)`, `음향VL_schema v4 (12.01)` | — |

### v0.2에서 바뀐 것 (11.30 공간·앱 회신 반영)

| # | 내용 | 요청 |
| --- | --- | --- |
| 1 | 사장님 입력 위치를 공간 JSON 맨 위 `user_input`으로 확정. `unknown`·`null`·`user_input` 없음 모두 "확인 필요" | 공간 |
| 2 | `items[].location` 추가: 문제 위치를 공간 JSON ID 또는 좌표로 표시 (C5 3D·C6 도면용) | 공간 |
| 3 | `items[].candidate_id` 추가: 후보마다 결과가 다른 항목(이웃 생활소음, 통로·출입구 동선)은 후보별로 냄 | 앱 |
| 4 | 입력에 음향 요약 `wall_levels`, 배치 후보 통로 폭 추가 | 앱 |
| 5 | 건축물대장 4개 값의 질문 문구 추가 | 앱 |
| 6 | 고정 답·지역 안내를 화면에도 표시 (이유 아래 보조 문장) | 앱 |

---

## 1. 점검 결과를 쓰는 곳

| 쓰는 곳 | 쓰는 값 | 담당 |
| --- | --- | --- |
| 앱 화면 (점검 목록) | `items[]` 전체: 이름, 상태, 이유, 보조 문장, 강조 표시 | 앱 (정해찬) |
| 3D·도면 (C5·C6) | `items[].location` | 공간 (조혁준) |
| 점검 설명 (explain) | `display_only = false`인 항목 하나씩 + `listing_summary`. 연결 모듈이 문장 틀로 만듦, A.X 호출 없음 (5장, v0.4) | 연결 모듈 (병수) |

---

## 2. 입력

### 2.1 공간 JSON에서 읽는 값 (구조는 `space_json_v1.6 (12.01)` 참조)

| 값 | 쓰는 점검 항목 |
| --- | --- |
| `building.use`, `building.floor`, `building.area_registered_m2`, `building.violation` | 건축물 용도, 부설주차장, 장애인 편의시설, 화장실 설치 |
| `user_input.*` (2.3) | 화장실 설치, 조리장 구획, 급수 시설, 장애인 편의시설, 부설주차장 |
| `room.above` | 이웃 생활소음 (화면 전용) |
| `walls[].neighbor` | 간판 표시, 이웃 생활소음 (화면 전용) |
| `openings[]` (`is_entrance`, `w`), 유리 전면 유무 | 장애인 편의시설, 간판 표시, 통로·출입구 동선 (화면 전용) |
| `fixtures[]` (`views`·`visible`·`conf`) | 다중이용업소 (화면 전용) |
| `building.area_registered_m2`, `building.floor`, `room.area_m2`, `openings[]` | 매물 문장 `listing_summary` (점검이 만듦, 4.5, v0.4) |

### 2.2 배치 후보·음향 요약에서 읽는 값 (후보별)

| 값 | 출처 | 쓰는 점검 항목 |
| --- | --- | --- |
| 통로 폭 `metrics.min_aisle_m` | 배치 후보 (`space_json_v1.6 (12.01)` 참조) | 통로·출입구 동선 (화면 전용) |
| `wall_levels` (벽별 추정 음압 dB, `occ_weekday` 기준) | 음향 요약 (`음향VL_schema v4.1 (12.01)` 참조) | 이웃 생활소음 (화면 전용) |
| `candidate_id`, `base_version`, `revision` | 배치 후보 (음향 요약은 `candidate_id`, `base_version`, `candidate_revision`) | 후보별 항목의 기준 표시 |

- 이웃 생활소음: 어느 벽인지는 `walls[].neighbor`로 고릅니다. `wall_levels`는 벽 사이 차이가 작아 참고값으로만 씁니다. 기준값(몇 dB부터 "확인 필요"로 볼지)은 음향과 함께 정합니다.

### 2.3 사장님 입력 `user_input` (공간 JSON 맨 위, `space_json_v1.6 (12.01)`)

입력 화면은 영상을 올린 뒤에 보여 줍니다 (앱 결정). 입력 전 공간 JSON에는 `user_input`이 없을 수 있습니다.

| 필드 | 질문 문구 | 값 | 쓰는 점검 항목 |
| --- | --- | --- | --- |
| `toilet` | 화장실은 어디에 있나요? | `in_unit` 매장 안 / `shared` 건물 공용 / `none` 없음 / `unknown` 모름 | 화장실 설치 |
| `kitchen_partition` | 조리하는 공간이 따로 나뉘어 있나요? | `yes` 있음 / `no` 없음 / `planned` 만들 예정 / `unknown` 모름 | 조리장 구획 |
| `water_supply` | 물은 상수도로 쓰시나요? | `public` 상수도 / `other` 그 외 / `unknown` 모름 | 급수 시설 |
| `entrance_step` | 출입구에 문턱이나 계단이 있나요? | `none` 없음 / `yes` 있음 / `unknown` 모름 | 장애인 편의시설 |
| `district` | 매장이 있는 시·군·구를 알려 주세요. | 문자열 (예: `"마포구"`) | 부설주차장 (지역 조례 안내) |

- `unknown` = 사장님이 "모름"이라고 답함, `null` = 아직 안 받음. 점검에서는 둘 다 "확인 필요"입니다.

### 2.4 건축물대장 값 `building` (K10, 병수 담당, 주소로 조회)

전용면적은 이 화면에서 한 번만 받습니다 (앱 결정).

| 필드 | 질문 문구 | 답 → 값 |
| --- | --- | --- |
| `use` | 건축물대장에 적힌 건물 용도를 알려 주세요. | 제1종 근린생활시설 / 제2종 근린생활시설 / 그 외(직접 입력) / 모름 → 문자열, 모름은 `null` |
| `floor` | 매장은 몇 층인가요? | 숫자. 지하는 "지하 1층"으로 선택 → 정수, 지하는 음수 (`-1`) |
| `area_registered_m2` | 전용면적은 몇 ㎡인가요? 분양면적이 아닌 전용면적을 적어 주세요. | 숫자 → ㎡. 선택 입력, 비워 두면 `null` |
| `violation` | 건축물대장에 "위반건축물" 표시가 있나요? | 있음 / 없음 / 모름 → `true` / `false` / `null` |

- 값을 모르면 `null`. 공간은 복원 면적을 쓰고(K27), 점검은 해당 항목을 "확인 필요"로 둡니다.
- v0.4 (12.07): 사장님이 넣은 주소(동·호수, 층)로 건축물대장을 조회해 채웁니다 (`members/yappang/bld/building.py`, 공간 스키마 v1.7의 입력 = 영상 + 주소). 위 질문 문구는 조회가 실패하거나 값이 비었을 때 사장님께 직접 받을 때 씁니다.
- `violation`(위반건축물)은 건축물대장 API에 항목이 없어 항상 `null`입니다. 점검은 이 값으로 판정하지 않습니다.

---

## 3. 점검 결과 JSON

```json
{
  "version": "checkup_v0.5",
  "base_version": 2,
  "listing_summary": "전용 118㎡, 3층, 일반 벽면",
  "items": [
    {
      "id": "accessibility",
      "name": "장애인 편의시설",
      "status": "check",
      "status_ax": "확인 필요",
      "reason": "출입구에 문턱이 있는지 아직 답하지 않으셨어요.",
      "note": null,
      "statute": "[장애인등편의법 시행령 별표2]",
      "inputs_used": ["user_input.entrance_step", "openings[].w"],
      "location": {"ids": ["door_0"], "pos": null},
      "clause": {"chunk_id": "acc_b2_3_na_cafe", "where": "장애인등편의법 시행령 별표 2 제3호나목", "summary": "같은 건물의 카페 용도 면적 합계가 50㎡ 이상이면 주출입구 접근로·높이차이 제거·출입문이 의무이고, 장애인전용 주차구역은 제1종이면 권장·제2종이면 의무이며, 복도·계단·화장실은 권장이다"},
      "candidate_id": null,
      "candidate_revision": null,
      "display_only": false,
      "highlight": false
    },
    {
      "id": "neighbor_noise",
      "name": "이웃 생활소음",
      "status": "check",
      "status_ax": "확인 필요",
      "reason": "위층이 주거라 벽 너머 소리를 확인해 보세요.",
      "note": null,
      "statute": null,
      "inputs_used": ["room.above", "walls[].neighbor", "wall_levels"],
      "location": {"ids": ["wall_1"], "pos": null},
      "clause": null,
      "candidate_id": "a",
      "candidate_revision": 2,
      "display_only": true,
      "highlight": false
    }
  ]
}
```

| 필드 | 뜻 |
| --- | --- |
| `version` | 이 형식의 버전 |
| `base_version` | 점검에 쓴 공간 JSON의 `meta.version` |
| `listing_summary` | 점검이 만든 매물 문장 (4.5, v0.4). 예: "전용 82.8㎡, 1층, 전면 유리" |
| `items[].id` | 점검 항목 ID (4장) |
| `items[].status` | 점검 내부 값 `ok` / `check` / `risk` |
| `items[].status_ax` | A.X·화면용 두 값. `ok` → "확인됨", `check`·`risk` → "확인 필요" (2장 14번) |
| `items[].reason` | 화면에 보일 이유 한 문장 (존댓말, 금지 표현 없음) |
| `items[].note` | 화면 보조 문장. 영업 신고 고정 답, 부설주차장 지역 안내. 없으면 `null` |
| `items[].statute` | 근거 조문 ID. 화면 전용 항목은 `null` |
| `items[].inputs_used` | 판정에 쓴 입력 필드 |
| `items[].location` | 문제 위치. `ids`는 공간 JSON ID(`door_0`, `wall_1`, `sprinkler_0`, 구역 이름), `pos`는 `[x, y]` (m, 공간 좌표). 위치가 없는 항목은 `null` |
| `items[].clause` | 점검 설명에 넣는 조문 (4.6). `chunk_id` 조각 ID, `where` 법령 이름과 위치, `summary` 쉬운 요지. 영업 신고와 화면 전용 항목은 `null` |
| `items[].candidate_id` | 후보별 항목만 `a` / `b` / `c`. 매장 기준 항목은 `null` |
| `items[].candidate_revision` | 후보별 항목만, 판정에 쓴 배치 후보의 `revision` (1 이상 정수). 후보에 `revision`이 없거나 매장 기준 항목이면 `null` |
| `items[].display_only` | `true`면 화면에만 표시, 점검 설명 문장을 만들지 않음 (2장 15번) |
| `items[].highlight` | `status`가 `risk`일 때 `true`. 화면 강조에만 씀 |

- 후보별 항목은 후보마다 한 번씩 들어갑니다. 예: `neighbor_noise`가 `candidate_id` `a`·`b`·`c`로 3개.
- 후보별 항목 다시 만들기: 수정 명령을 실행하면 C1 → 음향 요약 다시 계산 → 점검이 `revision`이 바뀐 후보마다 후보별 항목(`neighbor_noise`, `egress_route`)만 다시 만듭니다 (재질 변경처럼 여러 후보가 함께 바뀔 수 있음). 앱은 (`candidate_id`, `candidate_revision`)이 지금 후보와 다르면 낡은 결과로 보고 새 결과로 바꿉니다. 매장 기준 항목은 공간 JSON `meta.version`이 바뀔 때만 다시 만듭니다.
- v0.1의 `fixed_answer`, `regional_note`는 `note` 하나로 합쳤습니다.

---

## 4. 점검 항목

### 4.1 점검 설명을 만드는 항목 8개 (매장 기준, K11 확정)

| ID | 이름 | 근거 | `note` | `location` |
| --- | --- | --- | --- | --- |
| `toilet` | 화장실 설치 | [식품위생법 시행규칙 별표14] | — | `null` |
| `kitchen_partition` | 조리장 구획 | [식품위생법 시행규칙 별표14] | — | `null` |
| `water_supply` | 급수 시설 | [식품위생법 시행규칙 별표14] | — | `null` |
| `business_report` | 영업 신고 | [식품위생법 제37조제4항] | 항상 "확인 필요". `reason`이 고정 답: "카페는 영업 신고를 해야 하는 업종이에요. 신고는 사장님이 관할 구청에 직접 하시면 돼요." (`note`는 `null`) | `null` |
| `building_use` | 건축물 용도 | [건축법 시행령 별표1] | — | `null` |
| `parking` | 부설주차장 | [주차장법 시행령 별표1] | "주차 기준은 지역 조례마다 달라질 수 있어요." | `null` |
| `signage` | 간판 표시 | [옥외광고물법 제3조] | — | 도로 쪽 벽 또는 `glass_front_0` |
| `accessibility` | 장애인 편의시설 | [장애인등편의법 시행령 별표2] | — | 출입문 (`is_entrance`인 `door_{n}`) |

### 4.2 화면에만 보이는 항목 4개 (2장 15번)

| ID | 이름 | 기준 | 쓰는 입력 | `location` |
| --- | --- | --- | --- | --- |
| `multi_use_facility` | 다중이용업소 | 매장 | 면적, 층, `fixtures[]` | 소방 설비 ID (`sprinkler_0` 등) |
| `egress_route` | 통로·출입구 동선 | 후보별 | `openings[]`, 배치 후보 `metrics.min_aisle_m` | `null` (좁은 곳 좌표가 공간 스키마에 생기면 `pos`) |
| `neighbor_noise` | 이웃 생활소음 | 후보별 | `room.above`, `walls[].neighbor`, 음향 `wall_levels` | 해당 벽 ID (`wall_{n}`) |
| `utilities` | 설비(전기·급배수·배기) | 매장 | 사장님 입력 (항목 추가 예정) | `null` |

- 근거 조문이 확정되면 점검 설명 대상(4.1)으로 옮깁니다. 그때 통합 ID 명세 2.7에 그 항목의 안내 문장을 추가합니다.

### 4.3 판정 기본 규칙

- 판정에 필요한 입력이 `null`, `unknown`이거나 `user_input`이 없으면 `check`.
- 영업 신고는 입력과 관계없이 항상 `check`.
- 숫자 판정 기준(면적, 통로 폭, dB 등)은 조문 원문을 확인한 뒤 정합니다.

### 4.4 점검 로직 v1 판정 규칙 (12.07 병수 결정)

- `risk`는 v1에서 쓰지 않습니다 (`ok` 또는 `check`만). 그래서 `highlight`는 항상 `false`입니다.
- 숫자로 판정하지 않습니다. 면적·층·통로 폭은 이유 문장에만 씁니다.

| 항목 | `ok` | `check` |
| --- | --- | --- |
| 화장실 설치 | `toilet` = `in_unit`·`shared` | `none`·`unknown`·`null` |
| 조리장 구획 | `kitchen_partition` = `yes` | `no`·`planned`·`unknown`·`null` |
| 급수 시설 | `water_supply` = `public` | `other`·`unknown`·`null` |
| 영업 신고 | — | 항상 |
| 건축물 용도 | `building.use` 이름에 "근린생활시설"·"휴게음식점"·"제과점"이 들어 있음 | 그 밖의 이름(예: 학원, 의원, 상점(소매점), 아파트), `null`. 세부 용도 목록(의원·소매점 등)을 근린생활시설로 볼지는 조문 확인 뒤 검토 |
| 부설주차장 | — | 항상. `note` 뒤에 시·군·구 (예: "… 달라질 수 있어요. (마포구)") |
| 간판 표시 | — | 항상. `location`: 길 쪽 벽(`neighbor` = `street`)의 유리 전면, 없으면 길 쪽 벽 |
| 장애인 편의시설 | `entrance_step` = `none` | `yes`·`unknown`·`null` |
| 다중이용업소 (화면 전용) | — | 항상. `location`: 스프링클러 |
| 설비 (화면 전용) | — | 항상 (입력 항목 없음) |
| 통로·출입구 동선 (화면 전용, 후보별) | — | 항상. 이유에 가장 좁은 통로 폭(m) |
| 이웃 생활소음 (화면 전용, 후보별) | `room.above`가 `commercial`·`none`이고 옆 매장과 붙은 벽(`neighbor` = `unit`)이 없음 | 위층 주거, 옆 매장 벽 있음, 위층 모름. `location`: 옆 매장 벽 |

### 4.5 매물 문장 `listing_summary` (점검이 만듦, 12.07)

- 모양: `{면적}, {층}, {벽면}`. 값이 없는 부분은 뺍니다.
- 면적: 건축물대장 전용면적이 있으면 `전용 {값}㎡` (소수점 그대로, 예: 73.92), 없으면 복원 면적으로 `면적 약 {정수}㎡`
- 층: `{n}층` (1층도 적음), 지하는 `지하 {n}층`
- 벽면: `openings[]`에 유리 전면(`glass_front`)이 있으면 `전면 유리`, 없으면 `일반 벽면`

### 4.6 조문 요지 `clause` (v0.5, 12.08 병수 결정)

- 항목과 사장님 답마다 보여 줄 조문을 미리 정합니다. 검색으로 고르지 않습니다 (검색 1위가 맞지 않는 경우가 있어서).
- 표와 요지: `members/yappang/checkup/clauses.json`. 요지는 2026.12.07 받은 현행 법령 기준이며, 법이 바뀌면 다시 확인합니다.

| 항목 | 조문 |
| --- | --- |
| 화장실 설치 | 매장 안: 별표 14 8. 가. 4) 나) / 그 밖: 4) 가) |
| 조리장 구획 | 있음: 별표 14 8. 가. 2) 가) / 그 밖: 2) 다) |
| 급수 시설 | 그 외: 별표 14 8. 가. 3) 나) / 그 밖: 3) 가) |
| 건축물 용도 | 제2종 근린생활시설: 건축법 시행령 별표 1 제4호 아목·자목 / 그 밖: 제3호 나목 |
| 부설주차장 | 주차장법 시행령 별표 1 제3호 |
| 간판 표시 | 옥외광고물법 제3조제1항 |
| 장애인 편의시설 | 장애인등편의법 시행령 별표 2 제3호나목 |
| 영업 신고 | 없음 (고정 문장과 겹침) |

---

## 5. 점검 설명 문장 만들기 (연결 모듈, v0.4)

`display_only = false`인 항목마다 연결 모듈이 통합 ID 명세 2.7 문장 틀로 문장을 만듭니다. **A.X를 부르지 않습니다** (통합 ID 명세 v1.9, 12.04 결정). 8개는 모두 매장 기준이라 후보와 관계없습니다.

연결 모듈 안에서는 아래 네 값을 씁니다 (A.X 학습 데이터의 `TASK=explain` 입력과 같은 모양).

```
확인 항목: {items[].name}
상태: {items[].status_ax}
근거: {items[].statute}
매물: {listing_summary}
```

- `status`(ok/check/risk), `reason`, `note`, `location`은 넘기지 않습니다.
- `listing_summary`는 점검이 만든 문장(4.5)을 바꾸지 않고 `{listing}` 자리에 넣습니다.
- 상태가 "확인 필요"이면 항목별 안내 문장(`{guide}`)을, 부설주차장이면 주차 안내(`{parking}`)를 넣습니다. 영업 신고는 상태와 관계없이 고정 문장입니다.
- `items[].clause`가 있으면 조문 문장(`{clause}`, 통합 ID 명세 2.7)을 넣습니다. 위 네 값과 별도로 `explain_text()`에 넘깁니다.
- 문장의 마지막은 "이 결과는 허가 판단이 아닌 사전 점검이에요."입니다 (2장 16번).
- 구현: `members/yappang/ax/client/postcheck.py`의 `explain_text()`

---

## 6. 화면 표시 규칙 (앱)

- 목록 한 줄: `이름 · 상태(status_ax) · 이유(reason)`
- `note`가 있으면 이유 아래에 보조 문장 한 줄로 표시합니다.
- 후보별 항목은 지금 보고 있는 후보(`candidate_id`)의 결과만 보여 줍니다.
- `highlight = true`이면 강조 표시. 문구는 바꾸지 않습니다.
- `location`이 있으면 3D·도면에서 해당 위치를 표시할 수 있습니다 (공간).
- 모든 문구에 금지 표현을 쓰지 않습니다: 가능합니다, 불가능합니다, 허가됩니다, 문제없습니다, 위법입니다, 영업이 어렵습니다.

---

## 7. 정할 것

| # | 내용 | 누가 |
| --- | --- | --- |
| 1 | 설비(`utilities`) 입력 항목. 정해지면 질문 문구와 값을 앱에 알림 | 병수 → 해찬 |
| 2 | 이웃 생활소음 기준값 (`wall_levels` 사용 방법) | 병수·음향 |
| 3 | 숫자 판정 기준(면적, 통로 폭)과 건축물 세부 용도 목록. 조문 원문 확인 뒤 (v1 규칙은 4.4, 12.07 완료) | 병수 |
| 4 | 점검 결과 형식 파일(`.schema.json`)과 예시 (자동 검사용) | 병수 |
