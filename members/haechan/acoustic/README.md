# 음향 엔진 (C2)

공간 JSON과 배치 후보로 울림 시간, 좌석 음압, 히트맵을 계산합니다. 학습 모델 없이 공식만 씁니다. **예측값이며 실측 검증은 하지 않았습니다.**

```
cd members/haechan/acoustic
python -I acoustics.py 예시/space_example.json 예시/candidate_a.json 예시/candidate_b.json --out 결과 --purpose long_work
python -I test_acoustics.py
```

| 선택 | 값 | 기본 |
| --- | --- | --- |
| `--purpose` | meeting, long_work, date, takeout, dessert (울림 시간 목표) | 1.0초 |
| `--q` | team (천장 2, 벽 4), cone (지향각으로 계산) | team (팀 결정 전) |
| `--occupancy` | 히트맵의 손님 상태: occ_empty, occ_weekday, occ_peak | occ_weekday |
| `--place` | 스피커 자동 배치 후 계산. 후보의 `speakers[]` 를 바꾸고 `candidate_<id>_auto.json` 으로 저장 (규칙은 `docs/schemas/acoustic/values.md` 1-1, 코드에서는 `place_speakers()`) | 끔 |

출력(음향VL_schema v4.1): 후보마다 `result_*.json`, `heatmap_*.json`, `heatmap_*.png`. 결과에 `candidate_revision` 을 적고, `warnings` 는 코드와 숫자입니다. 색 범위는 함께 실행한 후보끼리 같습니다. 형식은 `데이터/팀공유/schemas/`.

흡음률·가구·모델별·스피커 값은 이 폴더의 `values/`에 있는 CSV와 `values/pyroomacoustics/materials.json`(MIT, 라이선스 같이 둠)을 읽습니다. 값을 고치면 `values/`만 고치면 됩니다. 모델별 값의 근거는 `values/모델별_흡음값.md`입니다.

## 입력 형식 (2026.11.30 합의)

| 위치 | 읽는 것 |
| --- | --- |
| 공간 JSON | `room.polygon`, `ceiling_h`, `volume_m3`(선택) · `walls[].id,p1,p2,h,material,neighbor`(`inner`는 양면·가림) · `openings[].id,wall,offset,w,h,sill,glazed` · `columns[].center,size[w,d],h` · `surfaces.floor,ceiling` |
| 배치 후보 | `candidate_id` · `base_version`(정수) · `revision`(1 이상 정수, 없으면 결과에 `null`) · `furniture[]` · `seats[].pos,seat_type` · `speakers[].id,model,mount,pos` · `power_w`(없으면 0.001) · `gain_db`(없으면 0) · `removed_objects` · `partitions[]`(공간 v1.9 주방 가벽: 양면 반사면·가림·자동 배치 장애물, 문 자리 비움) |
| 가구 | `type`, `center[x,y,z]`(상자 중심), `size[w,d,h]`, `rot_z`(도, 시계 반대 +), `seats`, `top_size[w,d]`, `model` |

- **`furniture`가 매장의 전체 가구**입니다. 공간 JSON의 `objects`는 `furniture`가 없을 때만 씁니다. 기둥은 `columns`에서만 읽습니다.
- 좌석 목록 `seats`가 있으면 좌석 음압과 손님 흡음에 씁니다. 없으면 가구의 `seats` 수로 위치를 만듭니다.

## 가구 종류별 계산

| `type` | 흡음 | 가림 |
| --- | --- | --- |
| `seat_single`, `bar_stool` | 목재 의자 × 좌석 수 | O |
| `armchair` / `sofa` | 패브릭 의자 / 패브릭 소파 × 좌석 수 | O |
| `table_2`, `table_4` | 목재 의자 × 좌석 수 + 상판 | O |
| `bar_table` | 상판 (좌석 없음) | O |
| `counter`, `showcase`, `shelf`, `partition`, `column` | 겉넓이 × 계수 | O |
| `curtain` | 긴 변 × 높이 × 계수 | X |
| `rug` | 그 넓이만큼 바닥값을 대신함 | X |
| `pendant_light`, `plant`, `speaker` | 넣지 않음 | X |

위 표는 `model`이 없을 때의 값입니다. `model`이 있으면 `모델별_흡음값.csv`의 좌석 값과 상판·선반 재질을 씁니다 (12.01). 손님 흡음은 `seats[].furniture`로 가구를 찾습니다.

상판: `top_size`가 없으면 `table_2` 0.7×0.7m, `table_4` 1.2×0.8m, `bar_table`은 `size`의 w·d. `top_h`는 계산에 쓰지 않습니다.

공간 스키마 v1.2(11.30) 예시로 확인: 문·창은 `openings[]`와 `type`, `base_version`은 정수. `base_version`이 공간 JSON의 `meta.version`과 다르면 `notes`에 알립니다 (사용자 경고 문구는 만들지 않음).

## 아직 가정인 것

| 항목 | 코드의 가정 |
| --- | --- |
| 좌석 흡음 재질 | `model`이 없으면 테이블 세트와 바 스툴의 의자는 목재, 암체어·소파는 패브릭 |
| 모델별 흡음값 | 있는 자료를 재질에 연결한 값 (ID 명세 v2.0, 54개). 금속·벨벳·린넨 등은 비슷한 값, 방석 있는 바 스툴과 월넛 1인 의자는 목재 값. 옛 모델 ID는 새 ID로 읽음 |
| 모르는 재질 | 바닥 타일, 벽 페인트, 천장 석고로 계산하고 "확인 필요" 표시 |

## 팀 문서와 다르게 한 것

- 가림은 평면이 아니라 높이와 회전을 포함해 판정 (귀 높이 1.2m). 그래서 귀 높이 이하 칸막이(`partition` 1.0~1.2m)는 천장·벽걸이 스피커의 직접음을 막지 않음
- 가벽·방 안 벽의 가림은 가구와 같은 계수(0.25). 실제 벽은 더 많이 막지만, 문 틈·회절을 단순하게 본 값 (values.md 1-2)
- 사람 흡음은 좌석 종류별 추가값 (`음향_자료_정리.md` 1장)
- `seats.direct_spread`(반사음을 뺀 좌석 간 차이)는 참고 지표. 경고에는 쓰지 않음

## 아직 없는 것

- 대화 쾌적도 점수 (식이 정해지지 않음), 이웃 소음 경고 (기준 없음)
- pyroomacoustics 비교 (12.14), 공기 흡음
- 구역 음악 크기: 스피커 선택은 C1이 하고, 바뀐 `gain_db`(3dB 단위, −12~+6)를 받아 다시 계산함

## 예시에서 보인 문제

1. **히트맵이 거의 평평함.** 예시 후보의 좌석 음압 차이가 0.3~0.4dB. 팀 문서의 식에서는 방 전체의 반사음이 직접음보다 커서, 균일도 경고(6dB)가 거의 발생하지 않음. 반사음을 빼면 2.9~4.7dB (팀 결정 전, 반영하지 않음)

기본 출력은 1W(좌석 약 90dB)에서 **0.001W**로 바꿈 (2026.11.30, 음향 담당 결정). 예시 매장 좌석 평균은 노출 천장 약 60~61dB, 텍스 천장(석고 계열 값, 12.01 합의) 약 59~60dB. 목표 음량(50~65dB)은 근거 자료가 없는 가정이며 실측하지 않음
