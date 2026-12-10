# A.X 연결 모듈 (client)

앱·시험 화면이 A.X(llama-server)를 부르는 코드입니다. 표준 라이브러리만 씁니다. (12.04 기본 틀, 해찬 의견 받아 수정 예정)

| 파일 | 내용 |
| --- | --- |
| `ax_client.py` | 입력 문장 만들기(`sys_requirements`, `sys_modify`, `sys_explain`, `sys_explain_style`) → A.X 대화 형식 → llama-server 호출 → 안전장치 |
| `postcheck.py` | 안전장치: 고정 물체 이동 → 거절, 주방·바 장비를 옮기거나 바꾸라는 말 → 거절(명세 v2.2), 명세 밖 명령·값 → 되묻기, 요구사항 명세 밖 값 버림 (12.03 `serve/`에서 옮김) |

```python
from ax_client import AXClient
ax = AXClient("http://127.0.0.1:8080", "data/AX4Light/V1.7/spec/cafepreset_id_spec_v1.8_draft.json")
s = ax.sys_modify("nordic", 22, [("counter_0", "카운터"), ("partition_0", "가벽, 안쪽")])
r = ax.ask(s, history=[], user="가벽 왼쪽으로 조금 밀어 줘")
r["final"]    # {"intent":"modify","ops":[{"op":"move","target":"partition_0","dx":-0.3,"dy":0}]}
r["history"]  # 다음 턴에 그대로 넘김
```

- 모델 실행: `llama-server.exe -m ax-run4-Q4_K_M.gguf -ngl 99 -c 2048 --port 8080`
- 대화 형식은 학습 템플릿과 157/157 같음, 글자 입력 토큰도 157/157 같음 (12.04 4060 측정)
- 설명(explain) 답은 고치지 않고 금지 표현만 `notes`로 알림
- `[해찬 확인]` 표시: 앱과 맞출 곳 (공간 줄·물체 목록을 만드는 쪽, new_ids, 설명 화면 처리)
