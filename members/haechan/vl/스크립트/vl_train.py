"""M3 VL 학습 (Qwen3-VL LoRA / QLoRA). 아직 팀 결정 전 시험용: 학습 장비·방식은 팀 결정 대기.

실행 (데이터/비전음향 폴더에서, .venv-vl 파이썬):
  python -I -X utf8 스크립트/vl_train.py --smoke          몇 스텝만 돌려 메모리·속도 확인 (저장 안 함)
  python -I -X utf8 스크립트/vl_train.py                   전체 학습 (4bit QLoRA, 이 PC 4060 8GB 용)
  python -I -X utf8 스크립트/vl_train.py --quant none      bf16 LoRA (4080 Super 16GB 이상 권장)

학습 자료: 변환/m3_dms_v1, m3_fixtures_v2, m3_fixtures_lvis_v1 의 train.jsonl (사진·질문·정답). 1차(v1)는 m3_fixtures_v1 이었다.
검증 손실: 어댑터를 저장할 때마다 검증 사진 60장(고정)의 정답 손실을 log.jsonl 에 {"step", "valid_loss"} 로 남긴다 (--valid-rows 0 이면 안 잼).
정답 글자(답 부분)에만 손실을 계산한다. 비전 인코더는 얼리고 언어 모델의 q/k/v/o/gate/up/down 에 LoRA.
결과: 학습/<이름>/adapter_*  (중간 저장), 학습/<이름>/log.jsonl, run.json(설정)
평가는 vl_run.py 와 같은 사진 크기·정밀도로 비교해야 하므로 PIXELS 를 vl_run.py 에서 가져온다.
"""
import argparse
import json
import math
import pathlib
import random
import sys
import time

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT  # 사진 경로는 데이터/비전음향 기준
sys.path.append(str(HERE))
from vl_run import PIXELS, limit_pixels, load  # noqa: E402

BUNDLES = ["m3_dms_v1", "m3_fixtures_v2", "m3_fixtures_lvis_v1"]  # v2 (12.07): 1차(v1)는 m3_fixtures_v1 이었음. --bundles 로 바꿀 수 있다
TARGETS = r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)"


def read_jsonl(path):
    return [json.loads(line) for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def load_rows(split, bundles=None):
    rows = []
    for bundle in bundles or BUNDLES:
        for row in read_jsonl(ROOT / "변환" / bundle / f"{split}.jsonl"):
            rows.append(row)
    return rows


def encode(processor, row):
    """(입력, 정답 토큰 수). 사진은 데이터/비전음향 기준 경로."""
    from PIL import Image, ImageOps

    with Image.open(REPO / row["image"]) as opened:
        picture = ImageOps.exif_transpose(opened).convert("RGB")
    text = row["prompt"].replace("<image>", "").strip()
    user = {"role": "user", "content": [{"type": "image", "image": picture}, {"type": "text", "text": text}]}
    prompt = processor.apply_chat_template([user], tokenize=True, add_generation_prompt=True,
                                           return_dict=True, return_tensors="pt")
    full = processor.apply_chat_template(
        [user, {"role": "assistant", "content": [{"type": "text", "text": row["answer"]}]}],
        tokenize=True, add_generation_prompt=False, return_dict=True, return_tensors="pt")
    answer_len = full["input_ids"].shape[1] - prompt["input_ids"].shape[1]
    # 마지막 줄바꿈 토큰은 손실에서 빼도 되지만 그대로 둔다(<|im_end|> 가 포함되어야 멈춤)
    return full, answer_len


def answer_loss(model, inputs, answer_len):
    import torch.nn.functional as F

    out = model(**inputs, logits_to_keep=answer_len + 1)
    logits = out.logits[0, :-1].float()
    targets = inputs["input_ids"][0, -answer_len:]
    return F.cross_entropy(logits, targets)


def valid_loss(torch, model, processor, rows):
    """검증 사진의 정답 손실 평균 (학습 안 한 사진으로 과적합을 본다). 학습 상태는 호출한 쪽이 되돌린다."""
    model.eval()
    total = 0.0
    with torch.no_grad():
        for row in rows:
            inputs, answer_len = encode(processor, row)
            total += answer_loss(model, inputs.to(model.device), answer_len).item()
    return total / len(rows)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="M3 VL LoRA 학습")
    parser.add_argument("--bundles", nargs="+", help="학습 묶음 폴더 이름 (변환/ 아래). 기본은 BUNDLES")
    parser.add_argument("--valid-rows", type=int, default=60, help="검증 손실을 잴 사진 수 (검증 목록에서 고정 추출, 0 이면 안 잼)")
    parser.add_argument("--model", default="Qwen/Qwen3-VL-4B-Instruct")
    parser.add_argument("--quant", choices=["none", "4bit"], default="4bit")
    parser.add_argument("--name", default="qwen3vl4b_lora_v1")
    parser.add_argument("--epochs", type=float, default=2.0)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--accum", type=int, default=16, help="몇 장마다 한 번 갱신할지")
    parser.add_argument("--rank", type=int, default=16)
    parser.add_argument("--save-every", type=int, default=50, help="갱신 몇 번마다 어댑터 저장")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--smoke", action="store_true", help="8장 4스텝만, 저장 안 함")
    args = parser.parse_args(argv)

    import torch
    from peft import LoraConfig, get_peft_model

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    bundles = args.bundles or BUNDLES
    rows = load_rows("train", bundles)
    missing = [r["image"] for r in rows if not (REPO / r["image"]).is_file()]
    if missing:
        raise SystemExit(f"사진이 없음 {len(missing)}장: {missing[:3]}")
    valid_rows = []
    if args.valid_rows:
        pool = load_rows("valid", bundles)
        valid_rows = random.Random(0).sample(pool, min(args.valid_rows, len(pool)))  # 학습 순서와 따로, 항상 같은 사진
    if args.smoke:
        rows = random.sample(rows, 8)
        valid_rows = valid_rows[:4]
        args.accum = 2
        args.epochs = 1.0
    out_dir = ROOT / "학습" / args.name
    if not args.smoke:
        out_dir.mkdir(parents=True, exist_ok=True)

    torch_mod, processor, model = load(args.model, args.quant)
    limit_pixels(processor)
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=args.rank, lora_alpha=args.rank * 2, lora_dropout=0.05,
                                             target_modules=TARGETS, task_type="CAUSAL_LM"))
    model.print_trainable_parameters()
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(params, lr=args.lr, weight_decay=0.0)

    total_updates = max(1, math.ceil(len(rows) * args.epochs / args.accum))
    warmup = min(20, max(1, total_updates // 10))

    def lr_at(step):
        if step < warmup:
            return args.lr * (step + 1) / warmup
        progress = (step - warmup) / max(1, total_updates - warmup)
        return args.lr * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * progress)))

    run = {"model": args.model, "quant": args.quant, "rank": args.rank, "lr": args.lr, "accum": args.accum,
           "epochs": args.epochs, "train_rows": len(rows), "updates": total_updates, "pixels": list(PIXELS),
           "bundles": bundles, "targets": TARGETS, "seed": args.seed, "gpu": torch.cuda.get_device_name(0),
           "torch": torch.__version__, "valid_rows": len(valid_rows)}
    if not args.smoke:
        (out_dir / "run.json").write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"학습 {len(rows)}장 × {args.epochs}바퀴, 갱신 {total_updates}번, 사진 픽셀 {PIXELS}")

    model.train()
    order = []
    while len(order) < total_updates * args.accum:
        epoch = rows[:]
        random.shuffle(epoch)
        order += epoch
    order = order[:total_updates * args.accum]

    started = time.perf_counter()
    log = open(out_dir / "log.jsonl", "a", encoding="utf-8") if not args.smoke else None
    losses = []
    for step in range(total_updates):
        for group in optimizer.param_groups:
            group["lr"] = lr_at(step)
        batch = order[step * args.accum:(step + 1) * args.accum]
        step_loss = 0.0
        for row in batch:
            inputs, answer_len = encode(processor, row)
            inputs = inputs.to(model.device)
            loss = answer_loss(model, inputs, answer_len) / len(batch)
            loss.backward()
            step_loss += loss.item()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        losses.append(step_loss)
        record = {"step": step + 1, "loss": round(step_loss, 4), "lr": lr_at(step),
                  "sec": round(time.perf_counter() - started),
                  "gpu_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2)}
        print(json.dumps(record), flush=True)
        if log:
            log.write(json.dumps(record) + "\n")
            log.flush()
        saving = not args.smoke and ((step + 1) % args.save_every == 0 or step + 1 == total_updates)
        if saving:
            model.save_pretrained(out_dir / f"adapter_step{step + 1}")
        if valid_rows and (saving or (args.smoke and step + 1 == total_updates)):
            torch.cuda.empty_cache()
            record = {"step": step + 1, "valid_loss": round(valid_loss(torch, model, processor, valid_rows), 4),
                      "valid_rows": len(valid_rows)}
            model.train()
            print(json.dumps(record), flush=True)
            if log:
                log.write(json.dumps(record) + "\n")
                log.flush()
    if not args.smoke:
        model.save_pretrained(out_dir / "adapter_final")
    print(f"끝: {time.perf_counter() - started:.0f}초, 최대 GPU 메모리 "
          f"{torch.cuda.max_memory_allocated() / 1e9:.1f}GB")


if __name__ == "__main__":
    main()
