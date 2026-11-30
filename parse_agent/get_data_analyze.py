#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
parse_agent/get_data_analyze.py - OpenCode Headless Processor & Train Data Builder
1. Receives raw legal document text.
2. Injects ONLY the rules and the raw document (NO system prompt).
3. Invokes OpenCode in headless mode (opencode run --auto).
4. Extracts and validates one-pass Legal English JSON, then appends the final training record.
"""

import os
import sys
import json
import gzip
import re
import argparse
import subprocess
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
# Đảm bảo tiến trình luôn cd trực tiếp vào thư mục parse_agent
os.chdir(CURRENT_DIR)

PROJECT_DIR = os.path.dirname(CURRENT_DIR)
DATA_VERDICTS_DIR = os.path.join(PROJECT_DIR, "data_verdicts")
DEFAULT_RAW_FILE = os.path.join(DATA_VERDICTS_DIR, "raw.json")
DEFAULT_RAW_GZ_FILE = os.path.join(DATA_VERDICTS_DIR, "raw.json.gz")
DEFAULT_OUTPUT_JSONL = os.path.join(DATA_VERDICTS_DIR, "train.jsonl")
DEFAULT_OUTPUT_JSON = os.path.join(DATA_VERDICTS_DIR, "train.json")
DEFAULT_REJECT_FILE = os.path.join(CURRENT_DIR, "rejected_parsed.jsonl")

OPENCODE_BIN = os.getenv("OPENCODE_BIN", "/Users/mac/.opencode/bin/opencode")
if not os.path.exists(OPENCODE_BIN):
    OPENCODE_BIN = "opencode"


def build_opencode_prompt(raw_document_text: str) -> str:
    """
    Returns purely the raw document text.
    All system instructions, directives, and output formatting schemas reside
    exclusively within the rule specifications loaded by opencode.json.
    Zero system prompt standard.
    """
    return raw_document_text.strip()


def get_configured_model() -> Optional[str]:
    cfg_path = os.path.join(CURRENT_DIR, "opencode.json")
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("model")
        except Exception:
            pass
    return None


def run_opencode_headless(prompt: str, timeout: int = 1500) -> str:
    """
    Executes OpenCode CLI in headless mode with --auto flag.
    Runs each raw document in an isolated single-session execution.
    """
    model = get_configured_model()
    cmd = [OPENCODE_BIN, "run", "--auto", "--dir", CURRENT_DIR]
    if model:
        cmd.extend(["-m", model])
    cmd.append(prompt)
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Calling OpenCode CLI in headless mode with model '{model or 'default'}' in directory '{CURRENT_DIR}'...")
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=CURRENT_DIR
        )
        if res.returncode != 0:
            print(f"OpenCode CLI error code {res.returncode}: {res.stderr}")
        else:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] OpenCode CLI finished successfully.")
        return res.stdout
    except subprocess.TimeoutExpired:
        print(f"Error: OpenCode CLI execution timed out (>{timeout}s).")
        return ""
    except Exception as e:
        print(f"Error invoking OpenCode process: {e}")
        return ""


def extract_json_payload(opencode_output: str) -> Optional[Dict[str, Any]]:
    """
    Accepts only one bare JSON object, with no markdown or surrounding text.
    """
    if not opencode_output:
        return None
    try:
        payload = json.loads(opencode_output.strip())
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(payload, dict) or set(payload) != {"instruction", "thinking", "output"}:
        return None
    return payload


def post_process_english_record(parsed_json: Dict[str, Any], record_id: Any = None) -> Optional[Dict[str, Any]]:
    """
    Validates the single-pass English response and builds the final SFT record.
    """
    instruction_val = parsed_json.get("instruction")
    instruction_text = (instruction_val or "").strip() if isinstance(instruction_val, str) else ""

    thinking_val = parsed_json.get("thinking")
    thinking_text = (thinking_val or "").strip() if isinstance(thinking_val, str) else ""

    output_val = parsed_json.get("output")
    output_text = (output_val or "").strip() if isinstance(output_val, str) else ""

    if not instruction_text or not thinking_text or not output_text:
        print(f"Validation Error (ID: {record_id}): Missing or empty instruction/thinking/output text.")
        return None

    # Keep procedural and judgment cues out of the factual user prompt.
    forbidden_instruction_cues = [
        "judgment no.", "the people's court", "people's procuracy", "the indictment",
        "trial panel", "at the trial", "during the hearing", "according to the case file",
        "court fee", "appeal within", "bản án số", "tòa án nhân dân", "viện kiểm sát",
        "cáo trạng số", "hội đồng xét xử", "tại phiên tòa", "theo hồ sơ vụ án",
        "bị cáo", "án phí", "kháng cáo"
    ]
    for cue in forbidden_instruction_cues:
        if cue.casefold() in instruction_text.casefold():
            print(f"Validation Error: Found forbidden document/procedural marker '{cue}' in instruction.")
            return None

    citation_pattern = r"\b(?:Article|Art\.|Clause|Point|Section)\s+\d+[A-Za-z]?\b|(?:Điều|Khoản)\s+\d+"
    if re.search(citation_pattern, instruction_text, re.IGNORECASE):
        print("Validation Error: Found a statutory citation in instruction.")
        return None
    if re.search(citation_pattern, thinking_text, re.IGNORECASE):
        print("Validation Error: Found a statutory citation in thinking.")
        return None
    if re.search(citation_pattern, output_text, re.IGNORECASE):
        print("Validation Error: Found a statutory citation in output.")
        return None

    # Require exactly four English step headings in the prescribed order.
    headings = [
        line.strip()
        for line in output_text.splitlines()
        if re.match(r"^STEP [1-4]:", line.strip())
    ]
    allowed_step2 = {
        "STEP 2: FOUR ELEMENTS OF THE OFFENSE",
        "STEP 2: ROOT CAUSE ANALYSIS & REASONS NO CRIMINAL OFFENSE IS ESTABLISHED",
        "STEP 2: ROOT CAUSE ANALYSIS & REASONS FOR NO CRIMINAL LIABILITY",
    }
    allowed_step4 = {
        "STEP 4: PENALTY RANGE & CASE-SPECIFIC FACTORS",
        "STEP 4: REASONS & APPROPRIATE RESOLUTION",
    }
    if (
        len(headings) != 4
        or headings[0] != "STEP 1: FACT SUMMARY & KEY CIRCUMSTANCES"
        or headings[1] not in allowed_step2
        or headings[2] != "STEP 3: CRIMINAL LIABILITY CONCLUSION"
        or headings[3] not in allowed_step4
    ):
        print("Validation Error: Invalid, missing, or duplicate English four-step headings.")
        return None

    if not re.search(r"(?im)^CONCLUSION:\s*\S", output_text):
        print("Validation Error: Missing conclusion text after 'CONCLUSION:'.")
        return None

    assistant_content = f"<think>\n{thinking_text}\n</think>\n\n{output_text}"
    final_record = {
        "id": record_id,
        "instruction": instruction_text,
        "input": "",
        "thinking": thinking_text,
        "output": output_text,
        "system": "",
        "messages": [
            {"role": "user", "content": instruction_text},
            {"role": "assistant", "content": assistant_content}
        ]
    }
    return final_record


def append_to_train_dataset(record: Dict[str, Any], target_file: str = DEFAULT_OUTPUT_JSONL):
    """
    Atomically appends validated record into training JSONL file.
    """
    with open(target_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
        f.flush()


def export_jsonl_to_json(jsonl_path: str, json_path: str):
    """
    Converts streaming JSONL dataset into a standardized JSON Array file.
    """
    if not os.path.exists(jsonl_path):
        return
    records = []
    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except Exception:
                    pass
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    print(f"-> Successfully synchronized {len(records)} records into {json_path}")


def process_single_document(raw_document_text: str, target_jsonl: str = DEFAULT_OUTPUT_JSONL, record_id: Any = None) -> bool:
    """
    Single-Session Execution: Raw text -> OpenCode Headless -> Validation -> Streaming Append.
    """
    prompt = build_opencode_prompt(raw_document_text)
    opencode_output = run_opencode_headless(prompt)

    if not opencode_output:
        print(f"Processing failed (ID: {record_id}): Empty output from OpenCode.")
        with open(DEFAULT_REJECT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "id": record_id,
                "reason": "empty_opencode_output"
            }, ensure_ascii=False) + "\n")
        return False

    extracted_json = extract_json_payload(opencode_output)
    if not extracted_json:
        print(f"Processing failed (ID: {record_id}): Unable to parse JSON from OpenCode response.")
        with open(DEFAULT_REJECT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "id": record_id,
                "reason": "json_parse_error",
                "raw_output": opencode_output[:2000]
            }, ensure_ascii=False) + "\n")
        return False

    try:
        final_record = post_process_english_record(extracted_json, record_id=record_id)
    except Exception as e:
        print(f"Validation Error (ID: {record_id}): Exception during validation: {e}")
        with open(DEFAULT_REJECT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "id": record_id,
                "reason": f"exception: {str(e)}",
                "parsed_json": extracted_json
            }, ensure_ascii=False) + "\n")
        return False

    if not final_record:
        print(f"Processing failed (ID: {record_id}): Failed validation gates (missing steps or empty fields).")
        with open(DEFAULT_REJECT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "id": record_id,
                "reason": "validation_gate_failure",
                "parsed_json": extracted_json
            }, ensure_ascii=False) + "\n")
        return False

    append_to_train_dataset(final_record, target_file=target_jsonl)
    return True


def get_handled_ids(target_jsonl: str, reject_file: str) -> set:
    """
    Returns the set of all record IDs already processed into train.jsonl or rejected.
    """
    handled = set()
    if os.path.exists(target_jsonl):
        with open(target_jsonl, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        d = json.loads(line)
                        if "id" in d and d["id"] is not None:
                            handled.add(d["id"])
                    except Exception:
                        pass
    if os.path.exists(reject_file):
        with open(reject_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        d = json.loads(line)
                        if "id" in d and d["id"] is not None:
                            handled.add(d["id"])
                    except Exception:
                        pass
    return handled


def load_raw_dataset(raw_path: str) -> List[Dict[str, Any]]:
    """
    Loads raw items list from raw.json or raw.json.gz.
    """
    if os.path.exists(raw_path):
        print(f"Loading raw dataset from {raw_path}...")
        if raw_path.endswith(".gz"):
            with gzip.open(raw_path, "rt", encoding="utf-8") as f:
                return json.load(f)
        else:
            with open(raw_path, "r", encoding="utf-8") as f:
                return json.load(f)
    elif os.path.exists(DEFAULT_RAW_GZ_FILE):
        print(f"Loading compressed raw dataset from {DEFAULT_RAW_GZ_FILE}...")
        with gzip.open(DEFAULT_RAW_GZ_FILE, "rt", encoding="utf-8") as f:
            return json.load(f)
    else:
        raise FileNotFoundError(f"Neither {raw_path} nor {DEFAULT_RAW_GZ_FILE} found.")


def run_batch_processing(
    raw_path: str = DEFAULT_RAW_FILE,
    output_jsonl: str = DEFAULT_OUTPUT_JSONL,
    output_json: str = DEFAULT_OUTPUT_JSON,
    start_idx: int = 0,
    limit: Optional[int] = None,
    resume: bool = True
):
    """
    Iterates through raw items, running an isolated OpenCode headless session per document.
    Outputs streaming JSONL and synchronized final train.json.
    """
    dataset = load_raw_dataset(raw_path)
    total_items = len(dataset)
    print(f"Loaded {total_items} raw items from dataset.")

    handled_ids = get_handled_ids(output_jsonl, DEFAULT_REJECT_FILE) if resume else set()
    if resume and handled_ids:
        print(f"Resume mode: Found {len(handled_ids)} already handled IDs (train + reject).")

    success_count = 0
    fail_count = 0
    items_processed_in_run = 0

    for idx, item in enumerate(dataset):
        if idx < start_idx:
            continue

        item_id = item.get("id", idx + 1)
        if resume and item_id in handled_ids:
            continue

        if limit is not None and items_processed_in_run >= limit:
            print(f"Reached execution limit of {limit} items.")
            break

        raw_text = item.get("raw", "")
        if not raw_text:
            print(f"[{idx+1}/{total_items}] Warning: Empty 'raw' field at index {idx}. Skipping.")
            continue

        print(f"\n=======================================================")
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Processing item {idx+1}/{total_items} (ID: {item_id}) ({(idx+1)/total_items*100:.2f}%) - Length: {len(raw_text)} chars")
        print(f"=======================================================")

        success = process_single_document(raw_text, target_jsonl=output_jsonl, record_id=item_id)
        items_processed_in_run += 1

        if success:
            success_count += 1
            print(f"-> Item {idx+1} (ID: {item_id}) processed successfully.")
            export_jsonl_to_json(output_jsonl, output_json)
        else:
            fail_count += 1
            print(f"-> Item {idx+1} (ID: {item_id}) rejected / failed processing.")

    # Final export
    export_jsonl_to_json(output_jsonl, output_json)
    print(f"\nBatch processing finished!")
    print(f"Summary: Success: {success_count}, Failed/Rejected: {fail_count}, Total in run: {items_processed_in_run}")
    print(f"Final output saved to:\n  - JSONL: {output_jsonl}\n  - JSON Array: {output_json}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Parse Agent - OpenCode Headless Batch & Single Processor")
    parser.add_argument("--raw-file", type=str, default=DEFAULT_RAW_FILE, help="Path to raw.json or raw.json.gz")
    parser.add_argument("--output-jsonl", type=str, default=DEFAULT_OUTPUT_JSONL, help="Path to output train.jsonl")
    parser.add_argument("--output-json", type=str, default=DEFAULT_OUTPUT_JSON, help="Path to output train.json")
    parser.add_argument("--start-idx", type=int, default=0, help="Starting index in raw dataset")
    parser.add_argument("--limit", type=int, default=None, help="Maximum number of items to process")
    parser.add_argument("--no-resume", action="store_true", help="Disable automatic resume from existing output")
    parser.add_argument("--single-file", type=str, default=None, help="Run on a single text file instead of batch dataset")

    args = parser.parse_args()

    if args.single_file:
        if not os.path.exists(args.single_file):
            print(f"Error: Single file {args.single_file} not found.")
            sys.exit(1)
        with open(args.single_file, "r", encoding="utf-8") as f:
            doc_text = f.read()
        print(f"Processing single file: {args.single_file} ({len(doc_text)} chars)...")
        success = process_single_document(doc_text, target_jsonl=args.output_jsonl, record_id=1)
        if success:
            export_jsonl_to_json(args.output_jsonl, args.output_json)
            print("Successfully processed single file!")
        else:
            print("Processing single file failed.")
    else:
        run_batch_processing(
            raw_path=args.raw_file,
            output_jsonl=args.output_jsonl,
            output_json=args.output_json,
            start_idx=args.start_idx,
            limit=args.limit,
            resume=not args.no_resume
        )
