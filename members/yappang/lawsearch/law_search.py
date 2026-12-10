# -*- coding: utf-8 -*-
"""관련 법령 검색 (M5): KURE-v1 뜻 검색으로 조문 조각을 최대 5개 찾음. 답을 지어내지 않고 A.X를 부르지 않음.
data/M5 의 chunks.jsonl, models/KURE-v1 이 필요함 (git 제외). CPU로 실행 (GPU는 A.X가 사용).
쓰는 법: 서버를 켤 때 warmup()을 뒤에서 한 번 부르고, 질문마다 search(). 준비됐는지는 ready().
조문 계산 결과는 data/M5/embed_cache.npz 에 저장하고, 조문이 바뀌면 다시 계산함.
범위 밖 판단: 가장 높은 유사도가 MIN_SIM 아래면 found=False ("찾지 못했어요").
결과 개수: 5개를 채우지 않고, 유사도 MIN_ITEM 이상이면서 1위와의 차이가 MAX_GAP 이하인 것만 보여 줌 (1위는 항상 포함)."""
import hashlib, json, os, threading

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.."))
M5 = os.path.join(ROOT, "data", "M5")
CACHE = os.path.join(M5, "embed_cache.npz")
MIN_SIM = 0.52  # 12.08: 범위 안 100문항 중 2개를 못 찾고, 범위 밖 24문항 중 4개는 조문을 보여 줌 (data/M5/calib_scope.py)
# 12.08: 평가 100문항 Recall@5 93.0 → 92.5, 평균 개수 4.90 → 3.18, 범위 밖 24문항에 보이는 조문 0.83 → 0.38개 (data/M5/cut_eval.py)
# 12.10: 조문 90 → 95개 (장애인등편의법 시행규칙 별표 1, 다중이용업소법). 같은 기준(q096 정답 1개 추가)으로 Recall 92.0 → 91.7, 정답 1개 이상 93 → 93, 범위 밖 24문항에 보이는 조문 0.38 → 0.38개. 기준값은 그대로
MIN_ITEM = 0.50
MAX_GAP = 0.07
_state, _lock = {}, threading.Lock()


def ready():
    return "D" in _state


def warmup():
    """모델과 조문 계산 결과를 읽음. 여러 번 불러도 한 번만 읽음."""
    with _lock:
        if ready():
            return
        import numpy as np
        from sentence_transformers import SentenceTransformer
        chunks = [json.loads(l) for l in open(os.path.join(M5, "chunks.jsonl"), encoding="utf-8")]
        texts = [" ".join(c[k] for k in ("law", "where", "title", "text")) for c in chunks]
        key = hashlib.sha256(json.dumps(texts, ensure_ascii=False).encode("utf-8")).hexdigest()
        model = SentenceTransformer(os.path.join(M5, "models", "KURE-v1"), device="cpu")
        D = None
        try:
            with np.load(CACHE) as z:
                if str(z["key"]) == key:
                    D = z["D"]
        except (OSError, ValueError, KeyError):
            pass
        if D is None:
            D = model.encode(texts, normalize_embeddings=True, batch_size=8)
            np.savez(CACHE, key=key, D=D)
        model.encode(["준비"], normalize_embeddings=True)
        _state.update(chunks=chunks, model=model, D=D)


def search(query, top=5, min_sim=None):
    """{"found", "best", "results": [{"chunk_id", "law", "where", "summary", "text"}]}"""
    query = (query or "").strip()
    if not query:
        return {"found": False, "best": 0.0, "results": []}
    warmup()
    with _lock:
        sim = _state["D"] @ _state["model"].encode([query], normalize_embeddings=True)[0]
    best = float(max(sim))
    if best < (MIN_SIM if min_sim is None else min_sim):
        return {"found": False, "best": round(best, 3), "results": []}
    picked = sorted(range(len(sim)), key=lambda i: (-sim[i], i))[:top]
    picked = [i for i in picked if i == picked[0] or (sim[i] >= MIN_ITEM and best - sim[i] <= MAX_GAP)]
    keys = ("chunk_id", "law", "where", "summary", "text")
    return {"found": True, "best": round(best, 3), "results": [{k: _state["chunks"][i][k] for k in keys} for i in picked]}
