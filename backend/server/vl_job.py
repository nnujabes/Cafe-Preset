"""영상 한 건의 VL 답 만들기. torch·transformers·peft 가 있는 파이썬(.venv-vl)으로 실행.

사용: python vl_job.py <requests.jsonl 이 있는 폴더> <어댑터 폴더>
해찬 vl_run.py 를 그대로 쓰고, 입출력 폴더만 바꿈.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "vision"))  # backend/vision
import vl_run  # noqa: E402

folder = pathlib.Path(sys.argv[1]).resolve()
adapter = pathlib.Path(sys.argv[2]).resolve()
vl_run.OUT = folder
vl_run.ROOT = adapter.parent.parent.parent  # 데이터/비전음향 (meta 의 어댑터 상대 경로용)
vl_run.main(["--model", "Qwen/Qwen3-VL-4B-Instruct", "--quant", "4bit", "--adapter", str(adapter)])
