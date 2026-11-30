#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_verdicts_dataset.py - Stage 3 Raw Dataset Builder
Thu thập và chuẩn hóa 10.000 bản án hình sự sơ thẩm raw từ Hugging Face (tmquan/cbba-toaan-gov-vn).
Phân bổ chính xác theo 4 mức độ tội phạm (Điều 9 Bộ luật Hình sự 2015):
- 40% Ít nghiêm trọng (4.000 bản án)
- 30% Nghiêm trọng (3.000 bản án)
- 20% Rất nghiêm trọng (2.000 bản án)
- 10% Đặc biệt nghiêm trọng (1.000 bản án)

Các bản án được xáo trộn ngẫu nhiên (random.shuffle).
Định dạng file: data_verdicts/raw.json chứa duy nhất trường dữ liệu:
[
  {
    "raw": "nguyên văn bản chưa xử lí"
  },
  ...
]
"""

import os
import sys
import json
import re
import random
import unicodedata
from collections import Counter
import duckdb

HF_BASE_URL = "https://huggingface.co/datasets/tmquan/cbba-toaan-gov-vn/resolve/main/"
NUM_SHARDS = 16

QUOTAS = {
    "it_nghiem_trong": 4000,
    "nghiem_trong": 3000,
    "rat_nghiem_trong": 2000,
    "dac_biet_nghiem_trong": 1000
}

TOTAL_TARGET = sum(QUOTAS.values())  # 10,000


def load_blhs_clause_map(blhs_path="data_blhs/blhs_articles.json"):
    """Xây dựng bảng tra cứu mức độ nghiêm trọng theo Điều, Khoản BLHS 2015 (Điều 9 BLHS)."""
    if not os.path.exists(blhs_path):
        print(f"Warning: {blhs_path} not found. Using fallback heuristics.")
        return {}
    
    with open(blhs_path, "r", encoding="utf-8") as f:
        articles = json.load(f)

    def extract_clause_penalties(context):
        clauses = {}
        lines = context.split("\n")
        current_clause = None
        current_text = ""
        for line in lines:
            m = re.match(r"^(\d+)\.\s*(.*)", line.strip())
            if m:
                if current_clause:
                    clauses[current_clause] = current_text
                current_clause = m.group(1)
                current_text = m.group(2)
            else:
                current_text += " " + line.strip()
        if current_clause:
            clauses[current_clause] = current_text
        return clauses

    def classify_severity(text):
        text_lower = text.lower()
        if any(k in text_lower for k in ["tử hình", "tù chung thân", "20 năm"]):
            return "dac_biet_nghiem_trong"
        m = re.findall(r"đến\s+(\d+)\s+năm", text_lower)
        if m:
            max_years = max(int(x) for x in m)
            if max_years <= 3:
                return "it_nghiem_trong"
            elif max_years <= 7:
                return "nghiem_trong"
            elif max_years <= 15:
                return "rat_nghiem_trong"
            else:
                return "dac_biet_nghiem_trong"
        if any(k in text_lower for k in ["đến 03 năm", "cải tạo không giam giữ", "phạt tiền"]):
            return "it_nghiem_trong"
        return "it_nghiem_trong"

    article_clause_map = {}
    for a in articles:
        art_no = a.get("article_number")
        if art_no and art_no.isdigit() and 108 <= int(art_no) <= 425:
            cl_map = extract_clause_penalties(a.get("context", ""))
            article_clause_map[art_no] = {cl: classify_severity(txt) for cl, txt in cl_map.items()}

    return article_clause_map


def classify_crime_category(cit_law, md, article_clause_map):
    """Xác định loại tội phạm theo Điều 9 BLHS 2015."""
    found_sev = []
    if cit_law is not None:
        for c in cit_law:
            art = str(c.get("article") or "")
            clause = str(c.get("clause") or "")
            if art in article_clause_map:
                if clause in article_clause_map[art]:
                    found_sev.append(article_clause_map[art][clause])
                elif "1" in article_clause_map[art]:
                    found_sev.append(article_clause_map[art]["1"])
    
    if found_sev:
        priority = {"dac_biet_nghiem_trong": 4, "rat_nghiem_trong": 3, "nghiem_trong": 2, "it_nghiem_trong": 1}
        return max(found_sev, key=lambda s: priority.get(s, 0))

    # Fallback dựa trên từ khóa hình phạt trong bản án
    md_lower = md.lower()
    if any(k in md_lower for k in ["tử hình", "tù chung thân", "20 năm tù", "18 năm tù"]):
        return "dac_biet_nghiem_trong"
    elif any(k in md_lower for k in ["15 năm tù", "14 năm tù", "12 năm tù", "10 năm tù", "8 năm tù"]):
        return "rat_nghiem_trong"
    elif any(k in md_lower for k in ["7 năm tù", "6 năm tù", "5 năm tù", "4 năm tù"]):
        return "nghiem_trong"
    else:
        return "it_nghiem_trong"


def build_raw_dataset(output_dir="data_verdicts", max_shards=NUM_SHARDS, seed=42):
    os.makedirs(output_dir, exist_ok=True)
    raw_json_path = os.path.join(output_dir, "raw.json")
    summary_path = os.path.join(output_dir, "verdicts_summary.json")

    article_clause_map = load_blhs_clause_map()
    print(f"Loaded BLHS clause map with {len(article_clause_map)} specific crime articles.")

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")

    buckets = {k: [] for k in QUOTAS}

    print("Target Quotas (Dieu 9 BLHS 2015):")
    for k, v in QUOTAS.items():
        print(f"  - {k}: {v} ({(v/TOTAL_TARGET)*100:.0f}%)")

    for shard_idx in range(max_shards):
        if all(len(buckets[k]) >= QUOTAS[k] for k in QUOTAS):
            print("\nAll quotas fulfilled! Stopping shard scanning.")
            break

        shard_file = f"documents-{shard_idx:05d}-of-{NUM_SHARDS:05d}.parquet"
        shard_url = f"{HF_BASE_URL}{shard_file}"
        print(f"\n[Shard {shard_idx + 1}/{max_shards}] Querying {shard_file}...")

        try:
            query = """
                SELECT citations_law, markdown
                FROM read_parquet(?)
                WHERE category = 'Criminal' 
                  AND instance_level = 'First-instance' 
                  AND length(markdown) > 500
            """
            rows = con.execute(query, [shard_url]).fetchall()
            print(f"  -> Fetched {len(rows)} first-instance criminal records.")
        except Exception as e:
            print(f"  -> Error fetching shard {shard_idx}: {e}")
            continue

        shard_added = 0
        for cit_law, md in rows:
            if all(len(buckets[k]) >= QUOTAS[k] for k in QUOTAS):
                break

            if not md:
                continue

            sev = classify_crime_category(cit_law, md, article_clause_map)
            if len(buckets[sev]) < QUOTAS[sev]:
                raw_text = unicodedata.normalize("NFC", md)
                buckets[sev].append(raw_text)
                shard_added += 1

        counts = {k: len(v) for k, v in buckets.items()}
        print(f"  -> Added {shard_added} samples from shard {shard_idx}. Current progress: {counts} (Total: {sum(counts.values())}/{TOTAL_TARGET})")

    total_collected = sum(len(v) for v in buckets.values())
    print(f"\nCollection finished: Total {total_collected}/{TOTAL_TARGET} records.")
    for k, v in buckets.items():
        print(f"  - {k}: {len(v)} / {QUOTAS[k]}")

    if total_collected < TOTAL_TARGET:
        print(f"Warning: Only collected {total_collected} records out of target {TOTAL_TARGET}.")

    # Gom tất cả bản án vào danh sách chung
    all_raw_docs = []
    for sev, doc_list in buckets.items():
        all_raw_docs.extend(doc_list)

    # Xáo trộn ngẫu nhiên toàn bộ danh sách để các mức độ tội phạm đan xen đều
    if seed is not None:
        random.seed(seed)
    random.shuffle(all_raw_docs)

    # Đóng gói: Mỗi phần tử là dictionary chỉ có duy nhất trường "raw"
    formatted_dataset = [{"raw": text} for text in all_raw_docs]

    print(f"\nWriting {len(formatted_dataset)} records to {raw_json_path}...")
    with open(raw_json_path, "w", encoding="utf-8") as f:
        json.dump(formatted_dataset, f, ensure_ascii=False, indent=2)

    file_size_mb = os.path.getsize(raw_json_path) / (1024 * 1024)
    print(f"Successfully generated {raw_json_path} ({file_size_mb:.2f} MB)")

    # Lưu metadata tóm tắt vào verdicts_summary.json
    summary = {
        "dataset_name": "Vietnamese First-Instance Criminal Court Verdicts Raw Dataset (Stage 3)",
        "source": "tmquan/cbba-toaan-gov-vn (congbobanan.toaan.gov.vn)",
        "total_samples": total_collected,
        "criteria": {
            "category": "Criminal",
            "instance_level": "First-instance",
            "min_markdown_length": 500
        },
        "distribution_dieu_9_blhs": {k: len(v) for k, v in buckets.items()},
        "distribution_percentages": {
            k: f"{(len(v) / total_collected) * 100:.1f}%" for k, v in buckets.items()
        } if total_collected > 0 else {},
        "schema": {
            "fields": ["raw"],
            "description": "Mỗi phần tử chứa duy nhất một trường dữ liệu raw là nguyên văn bản án chưa xử lý"
        },
        "is_shuffled": True,
        "random_seed": seed,
        "file_size_mb": round(file_size_mb, 2)
    }

    with open(summary_path, "w", encoding="utf-8") as f_sum:
        json.dump(summary, f_sum, ensure_ascii=False, indent=2)

    print(f"Saved summary to {summary_path}")


if __name__ == "__main__":
    build_raw_dataset()
