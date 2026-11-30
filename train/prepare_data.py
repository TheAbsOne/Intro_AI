#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import json
import sys
import unicodedata
from pathlib import Path

# Windows consoles default to a legacy code page; force UTF-8 so Vietnamese text and the check mark print.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def load_source_records(jsonl_path: Path, json_path: Path):
    jsonl_records = None
    json_records = None

    if jsonl_path.exists():
        print(f"[*] Reading JSONL source: {jsonl_path}")
        with jsonl_path.open("r", encoding="utf-8") as source:
            jsonl_records = [json.loads(line) for line in source if line.strip()]

    if json_path.exists():
        print(f"[*] Reading JSON source: {json_path}")
        with json_path.open("r", encoding="utf-8") as source:
            data = json.load(source)
        if isinstance(data, list):
            json_records = data
        elif isinstance(data, dict):
            json_records = [data]
        else:
            raise ValueError(f"Expected a JSON array or object in {json_path}.")

    if jsonl_records is None and json_records is None:
        raise FileNotFoundError(f"Neither source file exists: {jsonl_path}, {json_path}")
    if jsonl_records is not None and json_records is not None and jsonl_records != json_records:
        raise ValueError(f"Source files are not identical in content: {jsonl_path} and {json_path}")

    return jsonl_records if jsonl_records is not None else json_records



def prepare_k2_data(
    source_jsonl: str = "train/train.jsonl",
    source_json: str = "train/train.json",
    output_dir: str = "train/data_k2",
    train_id_max: int | None = None,
    eval_count: int | None = 150,
):

    if train_id_max is not None and train_id_max < 1:
        raise ValueError("train_id_max must be at least 1.")

    records = load_source_records(Path(source_jsonl), Path(source_json))
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    validated_records = []
    seen_ids = set()

    for item in records:
        raw_id = item.get("id")
        if isinstance(raw_id, bool):
            raise ValueError(f"Invalid record ID: {raw_id!r}")
        try:
            record_id = int(raw_id)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Record ID must be an integer: {raw_id!r}") from exc
        if record_id < 1:
            raise ValueError(f"Record ID must be positive: {record_id}")
        if record_id in seen_ids:
            raise ValueError(f"Duplicate record ID: {record_id}")
        seen_ids.add(record_id)

        instruction = unicodedata.normalize(
            "NFC", item.get("instruction", "") or item.get("input", "")
        ).strip()
        thinking = unicodedata.normalize("NFC", item.get("thinking", "")).strip()
        output = unicodedata.normalize("NFC", item.get("output", "")).strip()
        if not instruction or not thinking or not output:
            raise ValueError(f"Record id={record_id} is missing instruction, thinking, or output.")

        sample = {
            "id": record_id,
            "messages": [
                {"role": "user", "content": instruction},
                {"role": "assistant", "think": thinking, "content": output},
            ],
        }
        validated_records.append(sample)

    validated_records.sort(key=lambda sample: sample["id"])

    if train_id_max is not None:
        train_samples = [s for s in validated_records if s["id"] <= train_id_max]
        evaluation_samples = [s for s in validated_records if s["id"] > train_id_max]
        effective_cutoff = train_id_max
    elif eval_count is not None:
        if eval_count < 1 or eval_count >= len(validated_records):
            raise ValueError(
                f"eval_count must be between 1 and {len(validated_records) - 1}."
            )
        train_samples = validated_records[:-eval_count]
        evaluation_samples = validated_records[-eval_count:]
        effective_cutoff = train_samples[-1]["id"]
    else:
        raise ValueError("Either train_id_max or eval_count must be specified.")

    if not train_samples:
        raise ValueError("No training records found with current split.")
    if not evaluation_samples:
        raise ValueError("No evaluation records found with current split.")

    train_ids = {sample["id"] for sample in train_samples}
    evaluation_ids = {sample["id"] for sample in evaluation_samples}
    if train_ids & evaluation_ids:
        raise AssertionError("Training and evaluation IDs overlap.")

    missing_train_ids = sorted(set(range(1, effective_cutoff + 1)) - seen_ids)
    print(f"[*] Source records: {len(records)}")
    print(f"[*] Training IDs (up to ID {effective_cutoff}): {len(train_samples)} records")
    print(f"[*] Evaluation IDs ({evaluation_samples[0]['id']}+): {len(evaluation_samples)} records")
    if missing_train_ids:
        print(f"[!] Missing source IDs in training range ({len(missing_train_ids)}): {missing_train_ids}")

    train_file = output_path / "train.jsonl"
    evaluation_file = output_path / "benchmark.jsonl"
    validation_file = output_path / "valid.jsonl"

    for destination, samples in (
        (train_file, train_samples),
        (evaluation_file, evaluation_samples),
        (validation_file, evaluation_samples),
    ):
        with destination.open("w", encoding="utf-8") as output:
            for sample in samples:
                output.write(json.dumps(sample, ensure_ascii=False) + "\n")

    print(f"[✓] Training data: {train_file} ({len(train_samples)} records)")
    print(f"[✓] Evaluation data: {evaluation_file} ({len(evaluation_samples)} records)")
    print(f"[✓] Validation data: {validation_file} ({len(evaluation_samples)} records)")
    return len(train_samples), len(evaluation_samples)


def main():
    parser = argparse.ArgumentParser(
        description="Prepare the single K2 Horizon 3.7B QLoRA training stage."
    )
    parser.add_argument("--source-jsonl", default="train/train.jsonl")
    parser.add_argument("--source-json", default="train/train.json")
    parser.add_argument("--output-dir", default="train/data_k2")
    parser.add_argument(
        "--train-id-max",
        type=int,
        default=None,
        help="IDs 1 through this value train; every larger ID is evaluation.",
    )
    parser.add_argument(
        "--eval-count",
        type=int,
        default=150,
        help="Number of records reserved for evaluation from the end (default: 150).",
    )
    args = parser.parse_args()
    prepare_k2_data(
        source_jsonl=args.source_jsonl,
        source_json=args.source_json,
        output_dir=args.output_dir,
        train_id_max=args.train_id_max,
        eval_count=args.eval_count if args.train_id_max is None else None,
    )


if __name__ == "__main__":
    main()
