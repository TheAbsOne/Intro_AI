#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QLoRA fine-tuning of IFM/K2-Horizon-3.7B on Windows (CUDA) with PyTorch + PEFT + bitsandbytes.

Single QLoRA training stage. Design goals:
  * data format            : reads train/data_k2/{train,valid}.jsonl produced by prepare_data.py
  * hyper-params           : rank 32, scale 20, lr 5e-6 constant, batch 1, loss on assistant tokens only
# ORIGINAL docstring: "Port of the MLX stage (`mlx_lm.lora` + train_k2_horizon_3_7b.sh)" with the two goals
#   above worded as "identical data format ... from the UNCHANGED prepare_data.py" / "identical hyper-params".
  * fits in 8 GB VRAM      : NF4 weights, frozen embedding on CPU, gradient checkpointing,
                             chunked cross-entropy (vocab = 250,624 -> full logits would need GBs)
  * resumable              : checkpoint every `save_every` steps (LoRA + optimizer), `--resume auto`
"""

import argparse
import json
import math
import random
import shutil
import statistics
import sys
import time
from pathlib import Path

# Windows consoles/pipes default to a legacy code page; force UTF-8 for Vietnamese names and symbols.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

import torch
import torch.nn.functional as F
import yaml
from torch.utils.checkpoint import checkpoint

# --------------------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------------------


def read_jsonl(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def encode_record(tok, record, max_len, mask_prompt):
    messages = record["messages"]
    full = tok.apply_chat_template(messages, tokenize=False)
    prompt = tok.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True)
    if not full.startswith(prompt):
        raise ValueError(f"id={record.get('id')}: prompt is not a prefix of the full conversation text")

    # The template already emits BOS itself -> add_special_tokens=False to avoid a double BOS.
    enc = tok(full, add_special_tokens=False, return_offsets_mapping=True)
    ids = enc["input_ids"]
    if len(ids) > max_len:
        return None  # dropped (not truncated): truncation would remove the answer and the stop token

    labels = list(ids)
    n_prompt = 0
    if mask_prompt:
        n_prompt = next((i for i, (start, _end) in enumerate(enc["offset_mapping"]) if start >= len(prompt)), len(ids))
        labels[:n_prompt] = [-100] * n_prompt
    if all(x == -100 for x in labels[1:]):
        return None
    return {
        "id": record.get("id"),
        "input_ids": torch.tensor(ids, dtype=torch.long),
        "labels": torch.tensor(labels, dtype=torch.long),
        "n_prompt": n_prompt,
    }


def build_dataset(tok, records, max_len, mask_prompt, name):
    kept, dropped = [], 0
    for rec in records:
        item = encode_record(tok, rec, max_len, mask_prompt)
        if item is None:
            dropped += 1
        else:
            kept.append(item)
    lengths = [len(x["input_ids"]) for x in kept]
    if lengths:
        lengths_sorted = sorted(lengths)
        p95 = lengths_sorted[int(0.95 * (len(lengths_sorted) - 1))]
        print(
            f"[*] {name}: {len(kept)} kept, {dropped} dropped (> {max_len} tokens)  |  "
            f"tokens mean {statistics.mean(lengths):.0f}, median {statistics.median(lengths):.0f}, "
            f"p95 {p95}, max {max(lengths)}"
        )
    else:
        print(f"[!] {name}: no usable records")
    return kept


# --------------------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------------------


def load_model(cfg, args, device):
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig

    q = cfg.get("quantization", {})
    kwargs = dict(
        trust_remote_code=cfg.get("trust_remote_code", True),
        dtype=torch.bfloat16,
        attn_implementation="sdpa",  # flash-attn has no Windows wheels; SDPA is built into PyTorch
        low_cpu_mem_usage=True,
    )
    if cfg.get("revision"):
        kwargs["revision"] = cfg["revision"]
    if args.no_4bit:
        kwargs["device_map"] = {"": (device.index or 0) if device.type == "cuda" else "cpu"}
    else:
        kwargs["device_map"] = {"": 0}
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type=q.get("type", "nf4"),
            bnb_4bit_use_double_quant=q.get("double_quant", True),
            bnb_4bit_compute_dtype=getattr(torch, q.get("compute_dtype", "bfloat16")),
        )

    print(f"[*] Loading {cfg['model']} ({'bf16' if args.no_4bit else '4-bit NF4'}) ...")
    model = AutoModelForCausalLM.from_pretrained(cfg["model"], **kwargs)
    model.config.use_cache = False

    if cfg.get("embed_on_cpu", True) and device.type == "cuda":
        # Frozen 250,624 x 2560 table = 1.28 GB in bf16. Lookup on CPU, ship only [seq, 2560] to the GPU.
        model.model.embed_tokens.to("cpu")
        torch.cuda.empty_cache()

    if cfg.get("grad_checkpoint", True):
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})

    lp = cfg["lora_parameters"]
    n_layers = model.config.num_hidden_layers
    num_layers = cfg.get("num_layers", n_layers)
    lora_cfg = LoraConfig(
        r=lp["rank"],
        lora_alpha=lp["rank"] * lp["scale"],  # PEFT scaling = alpha / r  ==  `scale` in the config (ORIGINAL: "== MLX `scale`")
        lora_dropout=lp.get("dropout", 0.0),
        target_modules=list(lp["keys"]),
        layers_to_transform=None if num_layers >= n_layers else list(range(n_layers - num_layers, n_layers)),
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora_cfg)

    # lr = 5e-6 is far below bf16 resolution (~4e-3 relative): updates to bf16 weights would be rounded
    # away. Adapter weights must live in fp32 (PEFT usually does this; enforce it).
    n_trainable = 0
    for p in model.parameters():
        if p.requires_grad:
            if p.dtype != torch.float32:
                p.data = p.data.float()
            n_trainable += p.numel()
    # ORIGINAL: print(f"[*] Trainable LoRA parameters: {n_trainable:,} (MLX README reports 67,829,760 for rank 32)")
    print(f"[*] Trainable LoRA parameters: {n_trainable:,}")
    if device.type == "cuda":
        print(f"[*] GPU memory after load: {torch.cuda.memory_allocated() / 2**30:.2f} GiB allocated")
    return model


# --------------------------------------------------------------------------------------
# Loss
# --------------------------------------------------------------------------------------


def _ce_sum(hidden_chunk, target_chunk, lm_head):
    logits = lm_head(hidden_chunk).float()
    return F.cross_entropy(logits, target_chunk, reduction="sum")


def sample_loss(model, item, device, loss_chunk, embed_on_cpu, grad_enabled):
    """Mean cross-entropy over the supervised tokens of one sample (the reported loss).
    # ORIGINAL: "... (what MLX reports as loss)."

    We bypass `model.forward(labels=...)` on purpose: it materialises logits for *every* position
    ([seq, 250624] in fp32 = ~4 GB at 4k tokens). Instead we run the transformer body, keep only
    positions that have a label, and compute lm_head + CE in small checkpointed chunks.
    """
    inner = model.get_base_model()  # K2HorizonForCausalLM with LoRA layers injected in place
    ids = item["input_ids"].unsqueeze(0)

    if embed_on_cpu and device.type == "cuda":
        embeds = F.embedding(ids, inner.model.embed_tokens.weight).to(device=device, dtype=torch.bfloat16)
    else:
        embeds = inner.model.embed_tokens(ids.to(device))

    with torch.autocast(device_type=device.type, dtype=torch.bfloat16):
        hidden = inner.model(inputs_embeds=embeds, use_cache=False).last_hidden_state[0]

    targets = item["labels"].to(device)[1:]
    hidden = hidden[:-1]
    keep = targets != -100
    hidden, targets = hidden[keep], targets[keep]
    n_tokens = targets.numel()

    total = hidden.new_zeros((), dtype=torch.float32)
    for i in range(0, n_tokens, loss_chunk):
        h, y = hidden[i : i + loss_chunk], targets[i : i + loss_chunk]
        if grad_enabled:
            total = total + checkpoint(_ce_sum, h, y, inner.lm_head, use_reentrant=False)
        else:
            total = total + _ce_sum(h, y, inner.lm_head)
    return total / n_tokens, n_tokens


@torch.no_grad()
def evaluate(model, dataset, device, cfg, limit):
    model.eval()
    items = dataset if limit < 0 else dataset[:limit]
    total, count = 0.0, 0
    for item in items:
        loss, n = sample_loss(model, item, device, cfg["loss_chunk"], cfg["embed_on_cpu"], grad_enabled=False)
        total += loss.item() * n
        count += n
    model.train()
    return total / max(count, 1)


# --------------------------------------------------------------------------------------
# Checkpoints
# --------------------------------------------------------------------------------------


def list_checkpoints(root: Path):
    found = []
    for d in root.glob("step_*"):
        if (d / "trainer_state.pt").is_file() and (d / "adapter_model.safetensors").is_file():
            try:
                found.append((int(d.name.split("_")[1]), d))
            except ValueError:
                pass
    return sorted(found)


def save_checkpoint(model, optimizer, step, root: Path, keep: int):
    d = root / f"step_{step:07d}"
    d.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(d)  # PEFT: adapter_config.json + adapter_model.safetensors
    torch.save({"step": step, "optimizer": optimizer.state_dict()}, d / "trainer_state.pt")
    ckpts = list_checkpoints(root)
    for _, old in ckpts[:-keep] if keep > 0 else []:
        shutil.rmtree(old, ignore_errors=True)
    print(f"[✓] Saved checkpoint: {d}")


def load_checkpoint(model, optimizer, d: Path, device):
    from peft import set_peft_model_state_dict
    from safetensors.torch import load_file

    set_peft_model_state_dict(model, load_file(str(d / "adapter_model.safetensors"), device="cpu"))
    state = torch.load(d / "trainer_state.pt", map_location="cpu")
    optimizer.load_state_dict(state["optimizer"])
    return int(state["step"])


# --------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------


def parse_args():
    # ORIGINAL description: "... (Windows/CUDA port)"
    p = argparse.ArgumentParser(description="QLoRA fine-tuning of K2-Horizon-3.7B (Windows/CUDA)")
    p.add_argument("--config", default="train/config_k2_horizon_3_7b_qlora_hf.yaml")
    p.add_argument("--resume", default="auto", help="'auto' = latest checkpoint, 'none', or a checkpoint dir")
    p.add_argument("--iters", type=int, default=None, help="override number of optimizer updates")
    p.add_argument("--max-seq-length", type=int, default=None, help="override config max_seq_length")
    p.add_argument("--plan-only", action="store_true", help="tokenize, print stats + resume point, then exit")
    p.add_argument("--model", default=None, help="override model id/path (also used for tiny CPU tests)")
    p.add_argument("--no-4bit", action="store_true", help="load in bf16 instead of NF4 (big GPUs / CPU tests)")
    p.add_argument("--device", default=None, help="cuda (default if available) or cpu")
    return p.parse_args()


def main():
    args = parse_args()
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    if args.model:
        cfg["model"] = args.model
    if args.max_seq_length:
        cfg["max_seq_length"] = args.max_seq_length
    cfg.setdefault("loss_chunk", 128)
    cfg.setdefault("embed_on_cpu", True)

    device = torch.device(args.device or ("cuda" if torch.cuda.is_available() else "cpu"))
    if device.type == "cpu" and not args.plan_only:
        print("[!] CUDA not available - running on CPU (only sensible for tiny test models).")
    random.seed(cfg["seed"])
    torch.manual_seed(cfg["seed"])

    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(cfg["model"], trust_remote_code=cfg.get("trust_remote_code", True))
    if not getattr(tok, "is_fast", False):
        raise RuntimeError("A fast tokenizer is required (character offsets are used to mask the prompt).")

    data_dir = Path(cfg["data"])
    train_records = read_jsonl(data_dir / "train.jsonl")
    valid_records = read_jsonl(data_dir / "valid.jsonl")
    train_ds = build_dataset(tok, train_records, cfg["max_seq_length"], cfg["mask_prompt"], "train")
    valid_ds = build_dataset(tok, valid_records, cfg["max_seq_length"], cfg["mask_prompt"], "valid")
    if not train_ds:
        raise RuntimeError("No training data after filtering.")

    # Show exactly where the loss starts for the first sample (should be right after '<ifm|think>\n').
    s = train_ds[0]
    b = s["n_prompt"]
    print(f"[*] Loss boundary check (id={s['id']}): ...{tok.decode(s['input_ids'][max(0, b - 6) : b])!r} | "
          f"LOSS STARTS: {tok.decode(s['input_ids'][b : b + 8])!r}...")
    print(f"[*] Loss ends with: {tok.decode(s['input_ids'][-4:])!r}")

    accum = cfg.get("grad_accumulation_steps", 1)
    if cfg.get("batch_size", 1) != 1:
        # ORIGINAL message: "This port keeps batch_size = 1 ..."
        raise ValueError("This script keeps batch_size = 1 (use grad_accumulation_steps to emulate larger batches).")
    epochs = cfg.get("epochs", 1)
    total_steps = args.iters or (
        math.ceil(len(train_ds) / accum) * epochs if str(cfg.get("iters", "auto")) == "auto" else int(cfg["iters"])
    )

    ckpt_root = Path(cfg["adapter_path"])
    start_step, resume_dir = 0, None
    if args.resume == "auto":
        ckpts = list_checkpoints(ckpt_root) if ckpt_root.exists() else []
        if ckpts:
            start_step, resume_dir = ckpts[-1]
    elif args.resume != "none":
        resume_dir = Path(args.resume)
        start_step = int(resume_dir.name.split("_")[1])

    print(f"[*] Training records: {len(train_ds)} | optimizer updates planned: {total_steps}")
    print(f"[*] Latest checkpoint step: {start_step}" + (f" ({resume_dir})" if resume_dir else " (starting fresh)"))
    if args.plan_only:
        return
    if start_step >= total_steps:
        print("[✓] Training already complete.")
        return

    model = load_model(cfg, args, device)
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(
        params,
        lr=cfg["learning_rate"],
        betas=(0.9, 0.999),
        eps=1e-8,
        weight_decay=cfg.get("weight_decay", 0.01),
        fused=(device.type == "cuda"),
    )
    if resume_dir:
        start_step = load_checkpoint(model, optimizer, resume_dir, device)
        print(f"[*] Resumed from {resume_dir} at step {start_step}")
    model.train()

    # Deterministic sample order (one shuffled pass per epoch) so a resumed run continues exactly.
    order, epoch_idx = [], 0
    while len(order) < total_steps * accum:
        perm = list(range(len(train_ds)))
        random.Random(cfg["seed"] + epoch_idx).shuffle(perm)
        order.extend(perm)
        epoch_idx += 1

    max_norm = cfg.get("max_grad_norm", 0.0)
    report_every = cfg.get("steps_per_report", 1)
    eval_every = cfg.get("steps_per_eval", 200)
    save_every = cfg.get("save_every", 200)
    keep = cfg.get("save_total_limit", 3)
    ooms_in_row = 0

    def checkpoint_now(step):
        save_checkpoint(model, optimizer, step, ckpt_root, keep)

    t_run = time.time()
    step = start_step
    try:
        for step in range(start_step, total_steps):
            t0 = time.time()
            step_loss, step_tokens, seq_tokens = 0.0, 0, 0
            try:
                for micro in range(accum):
                    item = train_ds[order[step * accum + micro]]
                    loss, n = sample_loss(model, item, device, cfg["loss_chunk"], cfg["embed_on_cpu"], True)
                    (loss / accum).backward()
                    step_loss += loss.item() / accum
                    step_tokens += n
                    seq_tokens += len(item["input_ids"])
                if max_norm and max_norm > 0:
                    torch.nn.utils.clip_grad_norm_(params, max_norm)
                optimizer.step()
                optimizer.zero_grad(set_to_none=True)
                ooms_in_row = 0
            except torch.cuda.OutOfMemoryError:
                optimizer.zero_grad(set_to_none=True)
                torch.cuda.empty_cache()
                ooms_in_row += 1
                print(f"[!] CUDA OOM at step {step + 1} (id={item['id']}, {len(item['input_ids'])} tokens) - sample skipped. "
                      f"Lower max_seq_length / loss_chunk if this repeats.")
                if ooms_in_row >= 5:
                    raise RuntimeError("5 consecutive OOMs - reduce max_seq_length or loss_chunk.")
                continue

            done = step + 1
            if done % report_every == 0:
                dt = time.time() - t0
                peak = f" | peak {torch.cuda.max_memory_allocated() / 2**30:.2f} GiB" if device.type == "cuda" else ""
                elapsed = time.time() - t_run
                eta = elapsed / (done - start_step) * (total_steps - done)
                print(f"[step {done}/{total_steps}] loss {step_loss:.4f} | {seq_tokens} tok | {dt:.1f}s "
                      f"({seq_tokens / dt:.0f} tok/s){peak} | ETA {eta / 3600:.1f}h")
            if valid_ds and eval_every and done % eval_every == 0:
                print(f"[eval @ {done}] valid loss {evaluate(model, valid_ds, device, cfg, cfg.get('val_batches', -1)):.4f}")
            if save_every and done % save_every == 0 and done != total_steps:
                checkpoint_now(done)
    except KeyboardInterrupt:
        print("\n[!] Interrupted - saving a checkpoint so the run can be resumed.")
        if step > start_step:
            checkpoint_now(step)  # `step` updates have completed
        return

    checkpoint_now(total_steps)
    final_dir = ckpt_root / "final"
    model.save_pretrained(final_dir)
    print(f"[✓] Training finished. Final adapter: {final_dir}")
    if valid_ds:
        print(f"[eval @ final] valid loss {evaluate(model, valid_ds, device, cfg, cfg.get('val_batches', -1)):.4f}")


if __name__ == "__main__":
    main()
