# 음향·VL 값 목록 — 음향VL_schema v4.2 (12.07)

작성: 정해찬. 음향 코드와 값 표에서 자동으로 만든 문서입니다. **흡음률과 가정값은 초안이며 실측 검증을 하지 않았습니다.**

- 이름(ID·필드)은 통합 ID 시트를 따릅니다. 이 문서는 음향이 정하는 **값·기본값·범위**를 담습니다.
- JSON 구조는 같은 폴더의 `*.schema.json`, 입력(공간·배치 후보)의 구조는 공간 스키마를 따릅니다.
- 값이 바뀌면 버전을 올려 알립니다.

## 1. 스피커

| 항목 | 값 |
| --- | --- |
| `power_w` 기본값 (없을 때) | 0.001W |
| `power_w` 범위 | 0 이하는 계산 중단, 계산에 쓰는 출력이 연속 허용 전력을 넘으면 알림 |
| `gain_db` 기본값 / 범위 | 0 / -12 ~ +6dB, 누적값. 3dB씩 바꾸고 범위 제한은 C1 (`out_of_range`). 음향은 범위 밖이면 알림만 남기고 받은 값으로 계산 |
| 계산에 쓰는 출력 | `power_w` × 10^(`gain_db` / 10) |
| 천장형 높이 (z가 없을 때) | `ceiling_h`, 노출 천장은 −0.3m |
| 벽걸이 높이 (z가 없을 때) | 2.5m, `ceiling_h` − 0.3m를 넘지 않음 |
| 지향성 Q | 팀 문서 값이 기본 (팀 결정 전) |

| 모델 ID | 모델 | 형태 | 감도 dB (1W 1m) | 지향각 | 연속 허용 W | Q 팀 문서 | Q 지향각 계산 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `dm5c` | Bose DesignMax DM5C | ceiling | 87 | 130° | 60 | 2 | 3.46 |
| `dm8c` | Bose DesignMax DM8C | ceiling | 91 | 135° | 150 | 2 | 3.24 |
| `dm3se` | Bose DesignMax DM3SE | wall | 86 | 140° | 30 | 4 | 3.04 |
| `dm5se` | Bose DesignMax DM5SE | wall | 89 | 135° | 60 | 4 | 3.24 |

## 2. 계산 기준

| 항목 | 값 |
| --- | --- |
| 울림 시간 상한 (`rt60_limit`, 500Hz~1kHz) | meeting 0.7초, long_work 0.8초, date 0.8초, takeout 1초, dessert 1초, 지정 없음 1초 |
| 좌석 음압 차이 경고 (`seats.spread`) | 6dB 초과 (판정 방식 팀 결정 전) |
| 손님 상태별 착석 비율 (가정) | `occ_empty` 0%, `occ_weekday` 50%, `occ_peak` 100% |
| 히트맵 격자 / 높이 | 0.25m / 1.2m |
| 가려진 직접음 계수 | 0.25 |
| 벽 음압을 재는 거리 | 0.5m |
| `base_version` | 배치 후보의 값(정수)을 히트맵·음향 요약에 기록. 없으면 `null`, 공간 JSON `meta.version` 과 다르면 `notes` 에 알림 |
| `candidate_revision` | 배치 후보 `revision` (1 이상 정수)을 히트맵·음향 요약에 기록. 후보에 없으면 `null` |

## 3. 경고 코드 (`warnings`)

음향 요약의 `warnings` 는 코드와 숫자입니다. 사장님께 보이는 문구는 통합 ID 명세를 따릅니다.

| `code` | 다른 항목 | 생기는 조건 |
| --- | --- | --- |
| `rt60_over` | `occupancy`, `value`(초), `limit`(초) | 그 손님 상태의 울림 시간(500Hz~1kHz)이 `rt60_limit` 초과. 넘는 상태마다 하나 |
| `seat_spread_over` | `value`(dB), `limit`(dB) | 좌석 음압 차이가 6dB 초과. `heatmap_occupancy` 기준, 최대 하나 |

## 4. 가구 종류별 계산

| 종류 | 흡음 | 비고 |
| --- | --- | --- |
| `seat_single` | `absorb_seat_wood` × 좌석 수 | 좌석 수가 없으면 1석 |
| `table_2` | `absorb_seat_wood` × 좌석 수 + `absorb_table` × 상판 | 좌석 수가 없으면 2석 |
| `table_4` | `absorb_seat_wood` × 좌석 수 + `absorb_table` × 상판 | 좌석 수가 없으면 4석 |
| `armchair` | `absorb_seat_fabric` × 좌석 수 | 좌석 수가 없으면 1석 |
| `bar_stool` | `absorb_seat_wood` × 좌석 수 | 좌석 수가 없으면 1석 |
| `sofa` | `absorb_sofa_fabric` × 좌석 수 | 좌석 수가 없으면 폭 0.6m당 1석 |
| `bar_table` | `absorb_table` × 상판 | 좌석 없음 |
| `counter` | `absorb_counter` × 겉넓이 | 윗면 + 옆면 |
| `showcase` | `absorb_showcase` × 겉넓이 | 윗면 + 옆면 |
| `shelf` | `absorb_shelf` × 겉넓이 | 윗면 + 옆면 |
| `partition` | `absorb_partition` × 겉넓이 | 윗면 + 옆면 |
| `column` | `absorb_column` × 겉넓이 | 옆면 |
| `curtain` | `absorb_curtain` × 긴 변 × 높이 | 가림 없음 |
| `rug` | `absorb_rug` × 넓이 | 그 넓이만큼 바닥값을 대신함 |
| `pendant_light`, `plant`, `speaker` | 넣지 않음 |  |

- `top_size`가 없을 때의 상판: `table_2` 0.7×0.7m, `table_4` 1.2×0.8m, `bar_table` 박스의 w·d
- 테이블 세트와 바 스툴의 의자는 목재, 암체어·소파는 패브릭 (가정)

## 5. 가구·사람 흡음량 (초안)

| 키 | 이름 | 단위 | 125Hz | 250Hz | 500Hz | 1000Hz | 2000Hz | 4000Hz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `absorb_seat_wood` | 목재 의자(방석 없음) (빈자리) | 1석 | 0.025 | 0.04 | 0.05 | 0.06 | 0.06 | 0.06 |
| `absorb_seat_wood_person` | 목재 의자(방석 없음)에 손님이 앉을 때 더하는 값 | 1명 | 0.135 | 0.2 | 0.51 | 0.63 | 0.75 | 0.72 |
| `absorb_seat_plastic` | 플라스틱 의자 (빈자리) | 1석 | 0.03 | 0.05 | 0.05 | 0.1 | 0.15 | 0.1 |
| `absorb_seat_plastic_person` | 플라스틱 의자에 손님이 앉을 때 더하는 값 | 1명 | 0.13 | 0.19 | 0.51 | 0.59 | 0.66 | 0.68 |
| `absorb_seat_fabric` | 패브릭 의자 (빈자리) | 1석 | 0.22 | 0.3 | 0.385 | 0.445 | 0.41 | 0.35 |
| `absorb_seat_fabric_person` | 패브릭 의자에 손님이 앉을 때 더하는 값 | 1명 | 0 | 0 | 0.175 | 0.245 | 0.4 | 0.43 |
| `absorb_seat_leather` | 가죽 의자·가죽 소파 1석 (빈자리) | 1석 | 0.2 | 0.25 | 0.29 | 0.305 | 0.29 | 0.25 |
| `absorb_seat_leather_person` | 가죽 의자·가죽 소파 1석에 손님이 앉을 때 더하는 값 | 1명 | 0 | 0 | 0.27 | 0.385 | 0.52 | 0.53 |
| `absorb_sofa_fabric` | 패브릭 소파 1석 (빈자리) | 1석 | 0.35 | 0.38 | 0.405 | 0.42 | 0.42 | 0.405 |
| `absorb_sofa_fabric_person` | 패브릭 소파 1석에 손님이 앉을 때 더하는 값 | 1명 | 0 | 0 | 0.155 | 0.27 | 0.39 | 0.375 |
| `absorb_curtain` | 커튼(면, 주름) | 1㎡ | 0.03 | 0.12 | 0.15 | 0.27 | 0.37 | 0.42 |
| `absorb_rug` | 러그 | 1㎡ | 0.08 | 0.08 | 0.3 | 0.6 | 0.75 | 0.8 |
| `absorb_table` | 테이블 | 겉넓이 1㎡ | 0.18 | 0.12 | 0.1 | 0.09 | 0.08 | 0.07 |
| `absorb_counter` | 카운터 | 겉넓이 1㎡ | 0.18 | 0.12 | 0.1 | 0.09 | 0.08 | 0.07 |
| `absorb_shelf` | 선반 | 겉넓이 1㎡ | 0.18 | 0.12 | 0.1 | 0.09 | 0.08 | 0.07 |
| `absorb_partition` | 가벽 | 겉넓이 1㎡ | 0.18 | 0.12 | 0.1 | 0.09 | 0.08 | 0.07 |
| `absorb_showcase` | 쇼케이스 | 겉넓이 1㎡ | 0.1 | 0.05 | 0.04 | 0.03 | 0.03 | 0.03 |
| `absorb_column` | 기둥 | 겉넓이 1㎡ | 0.02 | 0.02 | 0.03 | 0.03 | 0.04 | 0.05 |

## 6. 면 흡음률 (초안)

| 재질 ID | 125Hz | 250Hz | 500Hz | 1000Hz | 2000Hz | 4000Hz |
| --- | --- | --- | --- | --- | --- | --- |
| `floor_tile` | 0.01 | 0.01 | 0.01 | 0.02 | 0.02 | 0.02 |
| `floor_decotile` | 0.02 | 0.03 | 0.03 | 0.03 | 0.03 | 0.02 |
| `floor_wood` | 0.09 | 0.06 | 0.05 | 0.05 | 0.05 | 0.04 |
| `floor_concrete` | 0.01 | 0.03 | 0.05 | 0.02 | 0.02 | 0.02 |
| `wall_paint` | 0.02 | 0.02 | 0.03 | 0.03 | 0.04 | 0.05 |
| `wall_gypsum` | 0.15 | 0.1 | 0.06 | 0.04 | 0.04 | 0.05 |
| `wall_brick` | 0.08 | 0.09 | 0.12 | 0.16 | 0.22 | 0.24 |
| `wall_tile` | 0.01 | 0.01 | 0.01 | 0.02 | 0.02 | 0.02 |
| `wall_glass` | 0.1 | 0.05 | 0.04 | 0.03 | 0.03 | 0.03 |
| `wall_wood` | 0.27 | 0.23 | 0.22 | 0.15 | 0.1 | 0.07 |
| `ceiling_exposed` | 0.02 | 0.03 | 0.03 | 0.03 | 0.04 | 0.07 |
| `ceiling_tex` | 0.2 | 0.15 | 0.1 | 0.08 | 0.04 | 0.02 |
| `ceiling_gypsum` | 0.2 | 0.15 | 0.1 | 0.08 | 0.04 | 0.02 |
| `ceiling_wood` | 0.27 | 0.23 | 0.22 | 0.15 | 0.1 | 0.07 |

- 바닥 `floor_epoxy`(에폭시)는 12.07에 `floor_concrete`(콘크리트)로 합쳐 바닥 재질이 4종입니다(이슈 #43). 옛 값 `floor_epoxy`가 들어와도 `floor_concrete`로 읽습니다
- 재질이 `null`·`other`·목록 밖이면 기본 재질로 계산하고 확인 필요로 표시 (가정): floor `floor_tile`, wall `wall_paint`, ceiling `ceiling_gypsum`
- 유리가 아닌 문(`glazed: false`)은 나무문 값: 0.14, 0.1, 0.06, 0.08, 0.1, 0.1

## 7. VL

| 항목 | 값 |
| --- | --- |
| 라벨 박스 | [x1, y1, x2, y2], 0~1000 상대 좌표, x1 < x2, y1 < y2 |
| `views` / `visible` | 인식한 사진 수 / 그 위치가 보인 사진 수. `conf` = `views` ÷ `visible`, `visible` 0이면 `null` |
| `floor_conf` / `ceiling_conf` | 그 재질로 답한 사진 수 ÷ 그 면이 보인 사진 수. 재질이 `null` 이면 `null` |
| 마감 색 | VL 결과에 넣지 않음 (공간이 `null` 로 채움) |
| 같은 부착물로 합치는 거리 | 0.3m (가정, 12.07 뒤 조정, 코드 미작성) |
