"""M3 VL 원본 모델 실행: requests.jsonl 을 읽어 답을 만든다. 채점은 vl_eval.py score.

실행 (데이터/비전음향 폴더에서, GPU 용 torch·transformers 가 있는 파이썬):
  python -I 스크립트/vl_run.py --model Qwen/Qwen3-VL-4B-Instruct --quant 4bit
  python -I 스크립트/vl_run.py --model Qwen/Qwen2.5-VL-3B-Instruct --quant 4bit
  python -I 스크립트/vl_run.py --model Qwen/Qwen3-VL-4B-Instruct --quant 4bit --adapter 학습/qwen3vl4b_qlora_v1/adapter_final
                                                  학습한 어댑터를 얹어 평가 (같은 정밀도·사진 크기)
  python -I 스크립트/vl_run.py --dry-run          모델 없이 요청 파일과 사진만 확인
  (--limit 3 처럼 몇 장만 먼저 돌려 볼 수 있다)

결과 → 평가/baseline_v1/답_<모델>_<정밀도>.jsonl  (끊기면 다시 실행, 이미 답한 id 는 건너뜀)
  {"id", "output": 채점할 글, "raw": 모델이 낸 글 그대로, "size": 모델에 들어간 사진 크기 [w, h]}
Qwen2.5-VL 은 박스를 모델에 들어간 사진의 픽셀 좌표로 내는 것으로 보고, 질문도 픽셀 좌표로 바꾼 뒤
output 에서 0~1000 으로 바꾼다. 첫 실행 때 몇 장의 박스를 사진에 그려 좌표 형식을 확인해야 한다.
Qwen3-VL 은 0~1000 상대 좌표라 그대로 둔다. 같은 이름의 .meta.json 에 실행 설정을 남긴다.
원본과 학습 모델은 같은 정밀도·사진 크기로 비교해야 한다.
"""
import argparse
import hashlib
import json
import pathlib
import sys
import time

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "평가" / "baseline_v1"
sys.path.append(str(HERE))
from vl_eval import parse_answer, read_lines  # noqa: E402

PIXELS = (256 * 28 * 28, 1280 * 28 * 28)  # 사진 크기 하한·상한 (8GB GPU 를 생각한 값)


def box_scale(model_name):
    """박스 좌표 형식. 'pixel' 은 모델에 들어간 사진 기준 픽셀, 'relative' 는 0~1000."""
    name = model_name.lower()
    if "qwen3-vl" in name:
        return "relative"
    if "qwen2.5-vl" in name:
        return "pixel"
    raise SystemExit(f"박스 좌표 형식을 모르는 모델: {model_name} (--boxes 로 지정)")


def prompt_for_model(prompt, boxes):
    """픽셀 좌표를 내는 모델에는 좌표 설명을 그 형식으로 바꿔 묻는다."""
    return prompt.replace("좌표는 0~1000.", "좌표는 사진의 픽셀 좌표.") if boxes == "pixel" else prompt


def to_relative(text, width, height):
    """픽셀 좌표 답을 0~1000 으로 바꾼 JSON 글. JSON 으로 못 읽으면 원래 글."""
    parsed = parse_answer(text)
    if parsed is None:
        return text
    value, boxes = parsed
    scaled = [{"label": kind, "bbox": [round(box[0] * 1000 / width, 1), round(box[1] * 1000 / height, 1),
                                       round(box[2] * 1000 / width, 1), round(box[3] * 1000 / height, 1)]}
              for kind, box in boxes]
    result = {k: v for k, v in value.items() if k not in ("objects", "fixtures")}
    result["objects"] = scaled
    return json.dumps(result, ensure_ascii=False)


def request_key(request):
    return hashlib.sha1(f"{request['image']}\n{request['prompt']}".encode("utf-8")).hexdigest()[:12]


def current_answers(answers, requests):
    """지금 요청과 사진·질문이 같은 답만. request 항목이 없는 옛 답은 부착물(fx_)만 인정한다."""
    keys = {r["id"]: request_key(r) for r in requests}
    return [a for a in answers if a["id"] in keys
            and a.get("request", keys[a["id"]] if a["id"].startswith("fx_") else None) == keys[a["id"]]]


def load(model_name, quant):
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    if not torch.cuda.is_available():
        raise SystemExit("GPU 를 쓸 수 없음: CUDA 용 torch 가 설치된 파이썬으로 실행")
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    options = {"dtype": dtype, "device_map": {"": 0}}
    if quant == "4bit":
        from transformers import BitsAndBytesConfig
        options["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=dtype)
    processor = AutoProcessor.from_pretrained(model_name)
    model = AutoModelForImageTextToText.from_pretrained(model_name, **options).eval()
    return torch, processor, model


def limit_pixels(processor):
    image = processor.image_processor
    image.size = {"shortest_edge": PIXELS[0], "longest_edge": PIXELS[1]}
    for name, value in zip(("min_pixels", "max_pixels"), PIXELS):
        if hasattr(image, name):
            setattr(image, name, value)


def prepare(processor, path, prompt):
    """모델 입력과 모델에 들어간 사진 크기 (w, h)."""
    from PIL import Image, ImageOps

    with Image.open(path) as opened:
        picture = ImageOps.exif_transpose(opened).convert("RGB")
    text = prompt.replace("<image>", "").strip()
    messages = [{"role": "user", "content": [{"type": "image", "image": picture},
                                             {"type": "text", "text": text}]}]
    inputs = processor.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                                           return_dict=True, return_tensors="pt")
    _, rows, cols = (int(v) for v in inputs["image_grid_thw"][0])
    patch = processor.image_processor.patch_size
    return inputs, (cols * patch, rows * patch)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="VL 원본 모델 실행")
    parser.add_argument("--model")
    parser.add_argument("--quant", choices=["none", "4bit"], default="4bit")
    parser.add_argument("--boxes", choices=["relative", "pixel"])
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-new-tokens", type=int, default=768)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--adapter", help="학습한 LoRA 어댑터 폴더 (예: 학습/qwen3vl4b_qlora_v1/adapter_final). 같은 모델·정밀도 위에 얹어 돌린다")
    args = parser.parse_args(argv)

    requests = read_lines(OUT / "requests.jsonl")
    missing = [r["image"] for r in requests if not (ROOT / r["image"]).is_file()]
    if missing:
        raise SystemExit(f"사진이 없음 {len(missing)}장: {missing[:3]}")
    if args.dry_run:
        print(f"요청 {len(requests)}개, 사진 모두 있음")
        print(requests[0]["prompt"])
        return
    if not args.model:
        raise SystemExit("--model 이 필요함")
    boxes = args.boxes or box_scale(args.model)
    name = f"{args.model.rstrip('/').split('/')[-1]}_{args.quant}"
    adapter = None
    if args.adapter:
        adapter = pathlib.Path(args.adapter)
        adapter = adapter if adapter.is_absolute() else ROOT / adapter
        if not (adapter / "adapter_model.safetensors").is_file():
            raise SystemExit(f"어댑터 파일이 없음: {adapter}")
        name += f"_lora-{adapter.parent.name}-{adapter.name}"  # 예: ..._4bit_lora-qwen3vl4b_qlora_v1-adapter_final
    target = OUT / f"답_{name}.jsonl"
    old = read_lines(target) if target.is_file() else []
    kept = current_answers(old, requests)
    if len(kept) != len(old):  # 평가 목록을 다시 만들어 사진이나 질문이 달라진 답은 버린다
        print(f"지난 답 {len(old) - len(kept)}개는 지금 질문과 달라 다시 실행")
        target.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept), encoding="utf-8")
    done = {r["id"] for r in kept}
    todo = [r for r in requests if r["id"] not in done][:args.limit]
    if not todo:
        print("남은 요청 없음:", target)
        return

    torch, processor, model = load(args.model, args.quant)
    if adapter is not None:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, str(adapter)).eval()
    limit_pixels(processor)
    meta = {"model": args.model, "adapter": str(adapter.relative_to(ROOT)) if adapter else None,
            "revision": getattr(model.config, "_commit_hash", None), "quant": args.quant,
            "dtype": str(model.config.dtype), "pixels": list(PIXELS), "boxes": boxes,
            "max_new_tokens": args.max_new_tokens, "decode": "greedy",
            "gpu": torch.cuda.get_device_name(0), "torch": torch.__version__}
    target.with_suffix(".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    started = time.perf_counter()
    with open(target, "a", encoding="utf-8") as f:
        for number, request in enumerate(todo, 1):
            inputs, size = prepare(processor, ROOT / request["image"],
                                   prompt_for_model(request["prompt"], boxes))
            inputs = inputs.to(model.device)
            with torch.inference_mode():
                made = model.generate(**inputs, max_new_tokens=args.max_new_tokens, do_sample=False)
            raw = processor.batch_decode(made[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)[0]
            output = to_relative(raw, *size) if boxes == "pixel" else raw
            f.write(json.dumps({"id": request["id"], "output": output, "raw": raw, "size": list(size),
                                "request": request_key(request)}, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{number}/{len(todo)} {request['id']} ({time.perf_counter() - started:.0f}초)")
    print(f"저장 {target}\n최대 GPU 메모리 {torch.cuda.max_memory_allocated() / 1e9:.1f}GB")
    print(f"채점: python -I 스크립트/vl_eval.py score \"{target}\" --name {name}")


if __name__ == "__main__":
    main()
