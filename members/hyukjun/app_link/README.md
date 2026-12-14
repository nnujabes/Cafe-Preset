# 앱에 최신 공간·배치 코드 연결하기 (12.14, 혁준 → 해찬)

앱(#106·#107)에 들어 있는 `members/hyukjun`·`docs`는 12.11 전달본(r2)이라 그 뒤 바뀐 것이 빠져 있음. **모델 파일은 그대로**, 코드만 바뀜.
아래 내용은 #107(`7942a8e`)에 최신 코드를 합친 복사본에서 시험한 것.

## 1. 순서

1. 앱 브랜치에 main을 합침. 충돌은 `members/hyukjun`·`docs`·`members/yappang`은 **main 것**, `members/haechan`은 **앱 것**
2. 앱 코드 패치 적용: `git apply members/hyukjun/app_link/app_buttons.patch`
3. 앱 시험 → S104로 화면 확인

## 2. 빠져 있던 것

| 기능 | 최신 코드 | 앱에서 할 일 | 패치 |
| --- | --- | --- | --- |
| 영상 매장은 빈 공실로 보고 추천 | C1이 있던 가구·카운터를 스스로 비움 | 3D "빈 공실"에서도 가구를 비움 (`viewer3d.py`) | 있음 |
| 27㎡ 미만은 추천 안 함 | `layout.LayoutInfeasible` 문장 | 지금은 "분석 실패" 문구만 보임 → C1이 준 이유를 보여 줌 | 있음 |
| 전용면적으로 판단, 넓이 차이 경고 | `recon/area_check.py` | 추천 전에 건축물대장 값을 공간 JSON에 넣음 (지금은 점검에만 넣음) | 있음 |
| 좌석 늘리기·줄이기 | `set_seats` | 버튼 + `/edit` | 있음 |
| 가구 추가·없애기 | `add`, `remove` | 버튼 + `/edit` | 있음 |
| 시작 전에 거절한 명령의 이유 | `ax_bridge.apply(...)["dropped"]` | 실패 문구에 합침 (지금은 아무 말 없이 안 바뀜) | 있음 |
| 가구 하나만 수정 | 옆 가구를 밀거나 빼지 않음 | 없음. C1에 들어 있음 | – |
| 스타일 바꾸기 | 추천 3안이 스타일별로 따로 배치됨 | 없음. A·B·C 전환이 그 기능 | – |
| 3D 끌어서 옮기기 없앰 | viewer에서 제거, 누르기는 유지 | `plan.html`의 `fix3dDrag` 함수와 부르는 줄 지우기 | 직접 |
| 벽 방향·가짜 벽 고침 | `recon/vl2_space.py` | 없음. `video_pipeline._space_script`의 우회는 그대로 둬도 되고 지워도 됨 | – |
| MASt3R 설정 | `recon/exp_cfg/sub2.yaml`, `main_wsl_thread.patch` | 추정해서 쓰던 `sub2.yaml`을 이 파일로 바꿈 | 직접 |
| 촬영 안내 문구, 20초·2분 제한 | `recon/촬영_안내.md` | `upload.html`에 문구, 올릴 때 길이 검사 | 직접 |
| 수도·배수 안내 | – | 추천 화면에 "원래 수도·배수 위치는 알 수 없어요. 현장에서 확인해 주세요." | 직접 |

## 3. 패치가 바꾸는 것

- `pipeline.py`: `with_building()`, `infeasible_text()`, `modify()`가 `dropped`를 실패 이유에 합침
- `app.py`: `POST /stores/{id}/candidates/{cid}/edit`, 추천 전에 전용면적 넣기, `/jobs` 응답에 `user_message`
- `viewer3d.py`: 영상 매장의 빈 공실은 가구 없음
- `static/plan.html`: 좌석 줄이기·늘리기(2석씩), 추가하기(2인·4인 테이블, 소파, 화분, 선반), 이 가구 없애기

`/edit` 요청. 응답과 진행은 `/move`와 같음(`job_id` → `/jobs/{id}`):

```json
{"op": "set_seats", "delta": 2, "revision": 1, "base_version": 1}
{"op": "add", "type": "table_2", "revision": 1, "base_version": 1}
{"op": "remove", "target": "table_2_0", "revision": 1, "base_version": 1}
```

카운터·쇼케이스는 없앨 수 없고 이유가 옴. 자리가 모자라면 되는 만큼만 늘리고 알림이 옴.

## 4. 시험 결과

- S104를 앱 요청으로 끝까지: 추천 14 / 12 / 22석 (약 20초), 좌석 +2 → 16석, –2 → 14석, 추가·없애기, 3D 장면(빈 공실·A·B) 응답 확인. 버튼 한 번에 2초 안쪽
- S107 + 전용면적 24㎡: 이유 문장과 함께 추천 안 함
- `test_app`: 70개 중 **69개 통과**. 실패 1개 `test_wall_snap_goes_to_the_wall`: 벽까지 거리를 재는 `snap_to_wall`은 통로 검사를 안 하는데, 실제 수정은 통로가 좁아지면 거절해서 생김. 대화창의 "벽에 붙여줘"에만 쓰이고 지금 화면에는 없음 → 급하지 않음. 고칠 때는 시험이 아니라 `pipeline.snap_to_wall`을 고치기: 거리를 정할 때 `ax_bridge.apply_checked`로도 확인하고, 거절되면 더 짧은 거리를 찾기 (코드만 보고 정한 방법, 실행 전)
- **확인 안 한 것:** 브라우저에서 버튼을 직접 누르기, GPU로 영상부터 끝까지 (문법 검사와 서버 응답만 확인)

## 5. 조심할 것

- **시연은 S104 + "주소를 아직 몰라요(건너뛰기)".** 다른 건물 주소를 넣으면 그 전용면적으로 배치가 바뀜. 40㎡를 넣으면 세 안이 모두 8석으로 줄고 `area_mismatch`가 붙음. 실제 넓이에 가까운 74㎡는 14 / 18 / 22석
- S104 새 폴더는 벽 번호와 좌표가 바뀌었음. 예전 폴더와 섞지 말고 통째로 바꾸고 VL을 다시 돌림
- 시험 공간 `T2`는 같이 온 예전 3안을 그대로 보여 줌(`demo_candidates`). 새 C1 결과를 보려면 그 폴더의 `candidate_*.json`을 빼기
- 3D 모델은 12.11 전달본(`Haechan_Complete_20261211_r2` + `Kitchen_20261211_9c8e8f6`) 이후 새로 만든 파일이 없음. 장비가 안 보이면 Kitchen 폴더를 빠뜨렸는지 확인
- C1은 3안을 여러 프로세스로 나눠 만듦. 스크립트로 직접 부를 때는 `if __name__ == "__main__":` 안에서 부르기 (uvicorn으로 켠 앱은 상관없음)
