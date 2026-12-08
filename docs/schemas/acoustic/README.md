# 음향·VL이 넘기는 파일 형식 (④⑤⑥)

기준: 해찬 (팀 기준 문서 7종 4번) · 작성 2026.11.30

**버전: 음향VL_schema v4.4 (12.08)** · 통합 ID 시트에서 "스키마 참조"로 가리키는 대상입니다. 이름은 시트, 구조는 `*.schema.json`, 음향·VL이 정하는 값·기본값·범위는 [values.md](values.md)를 따릅니다. 바뀌면 버전을 올려 알립니다.

`values.md`는 직접 고치지 않습니다. 해찬이 음향 코드와 값 표에서 다시 만듭니다.

| # | 파일 | 형식 정의 | 예시 | 받는 사람 | 예시의 출처 |
| --- | --- | --- | --- | --- | --- |
| ④ | VL 결과 | `vl_result.schema.json` | `vl_result.example.json` | 공간 | **손으로 만든 견본.** 실제 인식 결과가 아님 (12.07~12.10 작업 후) |
| ⑤ | 히트맵 | `heatmap.schema.json` | `heatmap.example.json` | 공간(3D·도면), 화면 | 음향 코드가 예시 매장을 계산한 값 |
| ⑥ | 음향 요약 | `acoustic_summary.schema.json` | `acoustic_summary.example.json` | 자연어, 화면 | 위와 같은 계산 |

검사: `python check.py` (예시 3개) 또는 `python check.py <파일.json>`. `jsonschema`가 필요합니다.

## 합의해 반영한 것

- `views` = 인식된 사진 수, `visible` = 보인 사진 수, `conf` = `views ÷ visible`
- 후보 이름은 `candidate_id` (값 `a`, `b`, `c`)
- 손님 상태는 `occ_empty`, `occ_weekday`, `occ_peak`
- `visible`이 0이면 `conf`는 `null` (VL 결과에는 인식한 설비만 넣어 실제로는 생기지 않음)
- 스피커 기본 출력 `power_w` = 0.001W (음향 담당 결정)
- 구역 음악 크기: 배치 후보 `speakers[].gain_db` (기본 0, 누적, −12~+6). 음향은 `power_w` × 10^(`gain_db`/10)로 계산
- 히트맵·음향 요약에 `base_version` (배치 후보와 같은 값, 정수, 없으면 `null`). 공간 담당 확인 (11.30)
- VL 결과 `surfaces`에 `floor_conf`, `ceiling_conf` = 그 재질로 답한 사진 수 ÷ 그 면이 보인 사진 수 (재질이 `null`이면 `null`)
- 마감 색(`floor_color`, `wall_color`, `ceiling_color`)은 VL 결과에 넣지 않음. 공간이 `null`로 채움
- 히트맵·음향 요약에 `candidate_revision` (계산에 쓴 배치 후보의 `revision`, 1 이상 정수, 없으면 `null`). 공간 스키마 v1.6, 이슈 #18
- 음향 요약의 `warnings`는 문장 대신 코드와 숫자 (점검 담당 제안). `rt60_over`: `occupancy`·`value`·`limit`, `seat_spread_over`: `value`·`limit`. 코드 설명은 [values.md](values.md) 3장, 사장님께 보이는 문구는 통합 ID 명세
- 흡음률: 천장 텍스(`ceiling_tex`)는 석고 텍스로 보고 석고 계열 값(500Hz 0.10), 벽돌(`wall_brick`)은 줄눈 있는 노출 벽돌 값(0.12). 이슈 #24. 합성 사진의 텍스 천장 겉모양은 이 값과 별개

## 버전 내역

| 버전 | 바뀐 점 |
| --- | --- |
| v1 (11.30) | 값 목록 `values.md` 추가 |
| v2 (11.30) | ⑤⑥에 `base_version` 추가(필수), `gain_db` 반영 |
| v3 (11.30) | ④ `surfaces`에 `floor_conf`, `ceiling_conf` 추가(필수). ⑤⑥은 바뀌지 않음 |
| v4 (12.01) | ⑤⑥에 `candidate_revision` 추가(필수), ⑥ `warnings`를 코드와 숫자로. ④는 바뀌지 않음 |
| v4.1 (12.01) | 값만 바뀜: `ceiling_tex` 흡음률을 석고 계열로 (500Hz 0.53 → 0.10). 파일 형식은 그대로 |
| v4.2 (12.07) | 바닥 재질 `floor_epoxy`를 `floor_concrete`로 합침(이슈 #43): ④ `floor` 목록에서 `floor_epoxy` 뺌, 흡음률은 콘크리트 값 하나. 옛 `floor_epoxy`는 콘크리트로 읽음 |
| v4.3 (12.07) | 값만 추가: 스피커 자동 배치 규칙(values.md 1-1). 파일 형식은 그대로 |
| v4.4 (12.08) | 값만 추가: 주방 가벽 `partitions[]`·방 안 벽 `inner`를 읽는 규칙(values.md 1-2, 이슈 #71, 공간 스키마 v1.9). 파일 형식은 그대로 |

## 정해지지 않은 것

| 항목 | 지금 파일 | 쟁점 |
| --- | --- | --- |
| 균일도 판정, 지향성 | 팀 문서 방식 (반사음 포함, 천장 Q=2) | 팀 결정 전 |
| 이웃 소음 경고 | **없음.** 벽별 음압(`wall_levels`)만 | 기준값과 `walls[].neighbor` 사용 방법을 점검 담당과 정해야 함 |
| 벽 재질을 어느 벽에 넣는지 | `walls[].id` + `material` | 점 지도로 벽을 판단하는 방법은 아직 구현 전 |

## 읽을 때 주의

- 음압은 예측값이며 실측 검증을 하지 않았습니다. 후보끼리 비교하는 용도입니다.
- ⑤⑥ 예시는 음향 코드의 예시 매장(후보 a)을 계산한 값입니다. 공간 스키마 예시 매장(S03)과 다른 매장입니다.
- 예시의 히트맵은 거의 평평합니다. 지금 계산식 때문입니다. 좌석 음압 약 60dB는 예시 매장 값이며, 목표 음량은 근거 자료가 없는 가정입니다.
- 확인 질문 기준(`conf` 0.5 미만 또는 `views` 3장 미만)은 받는 쪽에서 판단합니다. 파일에는 상태 항목이 없습니다.
