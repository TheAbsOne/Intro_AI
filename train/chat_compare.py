#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Compare the base K2-Horizon-3.7B with the QLoRA-fine-tuned adapter on a few scenarios (Windows / CUDA),
and smoke-test the reasoning tags.

Usage (from the repo root):
    python train/chat_compare.py --adapter train/checkpoints/k2_horizon_3_7b_qlora_hf/final
    python train/chat_compare.py --adapter ... --prompt "Your scenario ... Does the conduct establish ...?"
    python train/chat_compare.py --check-tokens           # only the tokenizer smoke test, no GPU needed
"""

import argparse
import sys
import time

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

QUESTION = (
    "Does the conduct establish criminal liability under Vietnamese law, "
    "and what outcome is supported by these facts?"
)

DEFAULT_SCENARIOS = [
    {
        "title": "Scenario 1: Pure civil dispute (checks resistance to over-conviction)",
        "prompt": (
            "Anh A borrowed VND 150,000,000 from Anh B to open a shop and signed a loan note promising repayment "
            "within six months. The shop lost money, and when the note fell due Anh A could not repay. He did not "
            "leave the area and has promised to work and repay in instalments. " + QUESTION
        ),
    },
    {
        "title": "Scenario 2: Clear offense (checks the four-element analysis)",
        "prompt": (
            "Tran Van A (25) climbed into a neighbor's yard at midnight, used bolt cutters to break the lock on a "
            "Honda SH motorbike worth VND 65,000,000, and took it away to hide and sell for cash. He was arrested "
            "shortly afterwards. " + QUESTION
        ),
    },
    {
        "title": "Scenario 3: Below the criminal threshold (checks administrative-handling boundary)",
        "prompt": (
            "Four people played a card game for money at a sidewalk tea stall. When police checked, they seized "
            "VND 2,500,000 from the playing mat. All four are factory workers with no prior record for gambling. "
            + QUESTION
        ),
    },
    {
        "title": "Scenario 4: Statutory knowledge probe (not covered by the training data)",
        "prompt": (
            "Under Vietnamese criminal law, what conduct constitutes intentionally inflicting bodily injury or "
            "harming another person's health, and what penalty ranges apply?"
        ),
    },
]

THINK_OPEN, THINK_CLOSE = "<ifm|think>", "</ifm|think>"
IM_END = "<|ifm|im_end|>"


def check_reasoning_tokens(tok):
    """Tag check: each control tag must be exactly one token."""
    ok = True
    for tag in (THINK_OPEN, THINK_CLOSE, "<|ifm|im_start|>", IM_END):
        ids = tok(tag, add_special_tokens=False)["input_ids"]
        status = "OK " if len(ids) == 1 else "BAD"
        ok &= len(ids) == 1
        print(f"  [{status}] {tag:<18} -> {ids}")
    prompt = tok.apply_chat_template([{"role": "user", "content": "ping"}], tokenize=False, add_generation_prompt=True)
    print(f"  generation prompt tail: {prompt[-40:]!r}")
    ok &= prompt.endswith(THINK_OPEN + "\n")
    return ok


def load_model(args):
    import torch
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig

    kwargs = dict(
        trust_remote_code=True,
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
        device_map={"": 0},
        low_cpu_mem_usage=True,
    )
    if not args.no_4bit:
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
        )
    print(f"[*] Loading {args.model} ...")
    model = AutoModelForCausalLM.from_pretrained(args.model, **kwargs)
    if args.adapter:
        from peft import PeftModel

        print(f"[*] Attaching adapter {args.adapter}")
        model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()
    model.config.use_cache = True
    return model


def split_reasoning(raw: str):
    """The prompt already ends with '<ifm|think>\\n', so the output is: thinking </ifm|think> answer <|ifm|im_end|>."""
    for stop in (IM_END,):
        raw = raw.split(stop, 1)[0]
    if THINK_CLOSE in raw:
        thinking, answer = raw.split(THINK_CLOSE, 1)
        return thinking.strip(), answer.strip()
    return raw.strip(), ""  # thinking never closed -> hit max_new_tokens


def generate(model, tok, prompt, args):
    import torch

    text = tok.apply_chat_template([{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True)
    enc = tok(text, add_special_tokens=False, return_tensors="pt").to("cuda")
    enc.pop("token_type_ids", None)

    im_end_id = tok.convert_tokens_to_ids(IM_END)
    eos_cfg = model.config.eos_token_id
    eos_ids = [im_end_id] + ([eos_cfg] if isinstance(eos_cfg, int) else list(eos_cfg or []))
    gen_kwargs = dict(max_new_tokens=args.max_new_tokens, eos_token_id=eos_ids, pad_token_id=eos_ids[-1])
    if args.temperature > 0:
        gen_kwargs.update(do_sample=True, temperature=args.temperature, top_p=args.top_p)
    else:
        gen_kwargs.update(do_sample=False)

    t0 = time.time()
    with torch.no_grad():
        out = model.generate(**enc, **gen_kwargs)
    new_tokens = out[0, enc["input_ids"].shape[1] :]
    raw = tok.decode(new_tokens, skip_special_tokens=False)  
    thinking, answer = split_reasoning(raw)
    return thinking, answer, len(new_tokens), time.time() - t0


def show(label, thinking, answer, n_tokens, seconds, args):
    print("\n" + "=" * 36 + f" {label} " + "=" * 36)
    if args.show_think:
        print("[thinking]\n" + thinking + "\n")
    if not answer:
        print(f"[!] No closing {THINK_CLOSE} within {args.max_new_tokens} tokens (increase --max-new-tokens).")
    print(answer)
    print(f"\n({n_tokens} new tokens, {seconds:.0f}s, {n_tokens / max(seconds, 1e-6):.1f} tok/s)")


def main():
    ap = argparse.ArgumentParser(description="Base vs fine-tuned K2-Horizon-3.7B (Windows/CUDA)")
    ap.add_argument("--model", default="IFM/K2-Horizon-3.7B")
    ap.add_argument("--adapter", default="train/checkpoints/k2_horizon_3_7b_qlora_hf/final",
                    help="PEFT adapter dir; pass '' to run the base model only")
    ap.add_argument("--prompt", default="", help="custom scenario; default runs the 4 built-in scenarios")
    ap.add_argument("--max-new-tokens", type=int, default=1500)
    ap.add_argument("--temperature", type=float, default=0.2, help="0 = greedy")
    ap.add_argument("--top-p", type=float, default=0.95)
    ap.add_argument("--show-think", action="store_true", help="also print the <ifm|think> reasoning")
    ap.add_argument("--no-4bit", action="store_true")
    ap.add_argument("--check-tokens", action="store_true", help="only run the tokenizer/template smoke test")
    args = ap.parse_args()

    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    print("[*] Reasoning-tag smoke test")
    if not check_reasoning_tokens(tok):
        print("[!] Tokenizer/template mismatch - training masks and prompts would be wrong.")
        sys.exit(1)
    if args.check_tokens:
        return

    model = load_model(args)
    has_adapter = bool(args.adapter)
    scenarios = [{"title": "Custom scenario", "prompt": args.prompt}] if args.prompt else DEFAULT_SCENARIOS

    print("=" * 90)
    print(f"[*] Base model: {args.model}")
    print(f"[*] Adapter   : {args.adapter or '(none - base only)'}")
    print("=" * 90)

    for i, sc in enumerate(scenarios, 1):
        print(f"\n{'#' * 90}\n[{i}/{len(scenarios)}] {sc['title']}\nPROMPT: {sc['prompt']}\n{'-' * 90}")
        if has_adapter:
            with model.disable_adapter():  # base answer from the very same weights, adapter bypassed
                show("BASE MODEL", *generate(model, tok, sc["prompt"], args), args)
            show("FINE-TUNED (adapter)", *generate(model, tok, sc["prompt"], args), args)
        else:
            show("BASE MODEL", *generate(model, tok, sc["prompt"], args), args)


if __name__ == "__main__":
    main()
