# 관련 법령 검색 (M5)

질문과 뜻이 가까운 조문을 최대 5개 찾아 보여 줍니다. 답을 만들지 않고, 허가 판단을 하지 않습니다.

## 필요한 것 (git에 없음, 따로 복사)

- `data/M5/chunks.jsonl` (조문 90개), `data/M5/models/KURE-v1` (약 2.2GB)
- `pip install sentence-transformers` (torch 포함), CPU로 실행

## 부르는 법

```python
import law_search as LAW
threading.Thread(target=LAW.warmup, daemon=True).start()  # 서버 켤 때
LAW.ready()                                               # False면 "준비 중" 안내
LAW.search("가게 문 앞에 턱이 있으면?")
```

## 입력·출력 (초안, 앱 API는 해찬과 협의)

- 입력: `{"query": "질문"}`
- 출력: `{"found": true, "best": 0.531, "results": [{"chunk_id", "law", "where", "summary", "text"}]}`
- `best`는 확인용이라 화면에 보이지 않음

## 화면에 꼭 표시

1. 못 찾으면 "찾지 못했어요."
2. "일부 법령만 검색합니다 (식품위생, 건축물 용도, 주차장, 간판, 장애인 편의시설)."
3. "이 결과는 허가 판단이 아닌 사전 점검이에요."
4. 결과 제목은 "관련 있을 수 있는 조문", 요지는 `"{summary}"는 취지의 내용이에요.`

## 알려진 약점

- 결과는 최대 5개. 유사도 0.50 미만이거나 1위보다 0.07 넘게 낮은 조문은 뺌 (평균 약 3개)
- 관련이 적은 조문이 섞여 나올 수 있음
- 범위 안 100문항 중 2개를 못 찾고, 범위 밖 24문항 중 4개는 조문을 보여 줌
- 평가 100문항 Recall@5 92.5% (결과를 줄이는 기준까지 적용. 항상 5개를 보이면 95.0%)
