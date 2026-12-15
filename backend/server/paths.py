"""저장소 안의 자리를 한 곳에 모음 (12.15 폴더 구조: frontend / backend / training).

폴더를 옮기면 여기만 고치면 됨. 기능 모듈 자리는 pipeline._module 이 받는 '저장소 기준 경로' 문자열.
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# 화면 (브라우저)
FRONTEND_APP = REPO_ROOT / "frontend" / "app"  # 앱 화면: home·upload·plan.html, css, js
FRONTEND_VIEWER = REPO_ROOT / "frontend" / "viewer"  # 3D 보기 (혁준)

# 기능 모듈 (저장소 기준)
LAYOUT = "backend/layout"  # 배치·수정·도면 (혁준 C1 + 3D 보기 Python)
SPACE = "backend/space"  # 영상 → 공간 복원 (혁준)
VISION = "backend/vision"  # 재질·부착물 인식 VL (해찬)
ACOUSTIC = "backend/acoustic"  # 음향 (해찬)
LLM_BLD = "backend/llm/bld"  # 건축물대장 (병수)
LLM_CHECKUP = "backend/llm/checkup"  # 개업 점검 (병수)
LLM_LAWSEARCH = "backend/llm/lawsearch"  # 법령 검색 (병수)
LLM_AX_CLIENT = "backend/llm/ax/client"  # A.X 연결 (병수)

ASSETS = REPO_ROOT / "backend" / "assets"  # 3D 모델·질감 목록, 스타일 프리셋 (혁준)
DOCS = REPO_ROOT / "docs"
DATA = REPO_ROOT / "data"
ID_SPEC = DOCS / "id_spec" / "cafepreset_id_spec.json"
