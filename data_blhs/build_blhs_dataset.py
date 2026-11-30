#!/usr/bin/env python3
"""
Pipeline chuẩn hóa dữ liệu Bộ luật Hình sự (BLHS) Việt Nam cho Full Fine-Tuning.

Mục tiêu thiết kế:
1. Instruction (Câu hỏi người dùng): KHÔNG CHỨA ĐỊA CHỈ (không có số Điều, số Khoản).
   Người dùng chỉ hỏi về hành vi, tình huống, dấu hiệu tội phạm hoặc mức phạt thực tế.
2. Output (Câu trả lời của Model): BẮT BUỘC TỰ ĐỘNG ĐƯA RA ĐẦY ĐỦ 3 PHẦN:
   - Phần 1: ĐỊA CHỈ PHÁP LÝ CHÍNH XÁC (Khoản ... Điều ... Bộ luật Hình sự số 100/2015/QH13 sửa đổi, bổ sung 2017).
   - Phần 2: NỘI DUNG HÀNH VI & DẤU HIỆU CẤU THÀNH TỘI PHẠM.
   - Phần 3: KHUNG HÌNH PHẠT ÁP DỤNG (hoặc Hệ quả pháp lý).
"""

import os
import re
import json
import unicodedata
import urllib.request
import pandas as pd

def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = unicodedata.normalize('NFC', text)
    text = text.replace('\u00d0', 'Đ').replace('\u00f0', 'đ')
    return re.sub(r'[ \t]+', ' ', text).strip()

def clean_instruction(q: str, title: str) -> str:
    """Tước bỏ hoàn toàn mọi dấu vết địa chỉ (Điều, Khoản, Luật) trong câu hỏi."""
    # Xóa các cụm mở đầu mớm cung
    q = re.sub(r'^(?:Theo\s+quy\s+định\s+tại|Theo\s+quy\s+định\s+của|Theo|Căn\s+cứ|Tại)\s+(?:khoản\s+\d+\s+)?(?:điểm\s+\w+\s+)?Điều\s+\d+[a-zA-Z]?(?:\s+(?:của\s+)?Bộ\s+luật\s+[hH]ình\s+sự)?(?:\s+năm\s+2015)?(?:\s*[,:]|\s+thì|\s+quy\s+định)?\s*', '', q, flags=re.IGNORECASE)
    # Xóa các cụm ở cuối câu
    q = re.sub(r'\s*(?:theo|căn\s+cứ|tại)\s+(?:quy\s+định\s+(?:tại\s+)?)?(?:khoản\s+\d+\s+)?(?:điểm\s+\w+\s+)?Điều\s+\d+[a-zA-Z]?(?:\s+(?:của\s+)?Bộ\s+luật\s+[hH]ình\s+sự)?(?:\s+năm\s+2015)?(?:\s*[,:]|\s+thì)?', '', q, flags=re.IGNORECASE)
    # Xóa các cụm đứng giữa
    q = re.sub(r'Điều\s+\d+[a-zA-Z]?(?:\s+(?:của\s+)?Bộ\s+luật\s+[hH]ình\s+sự)?(?:\s+năm\s+2015)?\s+(?:quy\s+định\s+)?', '', q, flags=re.IGNORECASE)
    q = re.sub(r'Điều\s+luật\s+\d+[a-zA-Z]?(?:\s+(?:của\s+)?Bộ\s+luật\s+[hH]ình\s+sự)?\s+(?:quy\s+định\s+)?', '', q, flags=re.IGNORECASE)
    q = re.sub(r'Điều\s+\d+[a-zA-Z]?\s+(?:có\s+)?quy\s+định\s+', 'Quy định ', q, flags=re.IGNORECASE)
    q = re.sub(r'\s*của\s+Bộ\s+luật\s+[hH]ình\s+sự\??$', '?', q, flags=re.IGNORECASE)
    q = re.sub(r'\s*trong\s+Bộ\s+luật\s+[hH]ình\s+sự\??$', '?', q, flags=re.IGNORECASE)
    
    # Loại bỏ triệt để bất kỳ chữ Điều X nào còn sót
    q = re.sub(r'\b(?:khoản\s+\d+\s+)?(?:điểm\s+\w+\s+)?Điều\s+\d+[a-zA-Z]?\b', 'điều luật này', q, flags=re.IGNORECASE)
    q = re.sub(r'\bBộ\s+luật\s+[hH]ình\s+sự\b', 'pháp luật hình sự', q, flags=re.IGNORECASE)
    
    q = re.sub(r'\s+', ' ', q).strip()
    if q:
        q = q[0].upper() + q[1:]
    if not q.endswith('?') and not q.endswith('.'):
        q += '?'
    if len(q) < 15:
        q = f'Hành vi và quy định pháp luật liên quan đến {title.lower()} được quy định như thế nào?'
    return q

def parse_clauses_from_context(ctx: str) -> dict:
    """Tách ngữ cảnh Điều luật thành từng Khoản (1, 2, 3...)."""
    clause_pattern = r'\n(?=\d+\.\s+)'
    raw_splits = re.split(clause_pattern, '\n' + ctx)
    clauses = {}
    for block in raw_splits:
        block = block.strip()
        m = re.match(r'^(\d+)\.\s*(.*)', block, re.DOTALL)
        if m:
            clauses[int(m.group(1))] = m.group(2).strip()
    return clauses

def match_clause(q: str, a: str, parsed_clauses: dict) -> int:
    """Xác định hành vi/câu hỏi thuộc Khoản nào của Điều luật."""
    if not parsed_clauses or len(parsed_clauses) <= 1:
        return 1 if len(parsed_clauses) == 1 else None

    combined_text = (q + " " + a).lower()
    
    # 1. Khớp nếu trong câu đã có nhắc đến 'khoản X'
    m_exp = re.search(r'khoản\s+(\d+)', combined_text)
    if m_exp and int(m_exp.group(1)) in parsed_clauses:
        return int(m_exp.group(1))

    # 2. Khớp từ khóa và khung năm tù
    best_c = None
    best_score = 0
    words = set(re.findall(r'\b\w{3,}\b', combined_text))
    
    for c_num, c_text in parsed_clauses.items():
        c_words = set(re.findall(r'\b\w{3,}\b', c_text.lower()))
        overlap = len(words.intersection(c_words))
        
        # Khớp đặc biệt theo mức phạt năm tù/triệu đồng
        for pen_pat in [r'\d+\s+năm', r'\d+\s+tháng', r'\d+\s+triệu', r'tù\s+chung\s+thân', r'tử\s+hình']:
            matches_q = re.findall(pen_pat, combined_text)
            for m in matches_q:
                if m in c_text.lower():
                    overlap += 15
                    
        if overlap > best_score and overlap >= 4:
            best_score = overlap
            best_c = c_num
            
    return best_c

def extract_penalty_info(raw_text: str, clause_text: str) -> str:
    """Trích xuất mức hình phạt chính và bổ sung từ văn bản."""
    pat = (
        r'(?:thì\s+)?bị\s+phạt\s+(?:tiền\s+từ\s+[\d\.]+\s+đồng\s+đến\s+[\d\.]+\s+đồng|'
        r'cải\s+tạo\s+không\s+giam\s+giữ\s+đến\s+\d+\s+năm|'
        r'tù\s+từ\s+\d+\s+(?:tháng|năm)\s+đến\s+\d+\s+năm|'
        r'tù\s+chung\s+thân|tử\s+hình)[^.;\n]*'
    )
    penalties = re.findall(pat, raw_text, re.IGNORECASE)
    if not penalties and clause_text:
        penalties = re.findall(pat, clause_text, re.IGNORECASE)
        
    if penalties:
        clean_pen = [p.strip().rstrip(';,:') for p in penalties if len(p.strip()) > 8]
        if clean_pen:
            res = clean_pen[0]
            if res.lower().startswith('thì '):
                res = res[4:]
            if not res.lower().startswith('bị '):
                res = "Bị " + res
            return res[0].upper() + res[1:]
            
    # Tìm kiếm theo mẫu phạt tù từ ... đến ...
    m_tu = re.search(r'phạt\s+tù\s+từ\s+\d+\s+(?:tháng|năm)\s+đến\s+\d+\s+năm', raw_text + ' ' + clause_text, re.IGNORECASE)
    if m_tu:
        return "Bị " + m_tu.group().lower()
        
    return "Áp dụng khung hình phạt quy định cụ thể tại điều luật."

def build_structured_response(sec: str, art_id: str, art_num: int, art_title: str, chap: str, chap_title: str,
                              matched_clause: int, raw_answer: str, clause_text: str, is_amended: bool, amend_text: str) -> str:
    """Tạo câu trả lời của AI theo chuẩn 3 phần bắt buộc."""
    is_crime = (art_num >= 108 and art_num <= 425) or art_title.lower().startswith('tội ')

    # 1. ĐỊA CHỈ PHÁP LÝ
    if matched_clause:
        addr = f"Khoản {matched_clause} {sec} ({art_title}) Bộ luật Hình sự số 100/2015/QH13 (sửa đổi, bổ sung năm 2017)"
    else:
        addr = f"{sec} ({art_title}) thuộc {chap} Bộ luật Hình sự số 100/2015/QH13 (sửa đổi, bổ sung năm 2017)"

    # Làm sạch nội dung hành vi từ câu trả lời thô
    clean_raw = re.sub(r'^(?:Căn\s+cứ\s+theo\s+quy\s+định\s+tại\s+|Theo\s+quy\s+định\s+tại\s+|Theo\s+)?[^:]*:\s*', '', raw_answer)
    clean_raw = re.sub(r'^Điều\s+\d+[a-zA-Z]?(?:\s+Bộ\s+luật\s+hình\s+sự\s+)?(?:quy\s+định\s+)?', '', clean_raw, flags=re.IGNORECASE).strip()
    clean_raw = clean_raw[0].upper() + clean_raw[1:] if clean_raw else ""

    if is_crime:
        penalty_str = extract_penalty_info(raw_answer, clause_text).rstrip('.')
        out = (
            f"1. ĐỊA CHỈ PHÁP LÝ:\n"
            f"Căn cứ theo quy định tại {addr}.\n\n"
            f"2. NỘI DUNG HÀNH VI & DẤU HIỆU CẤU THÀNH TỘI PHẠM:\n"
            f"- Tội danh: {art_title}.\n"
            f"- Mô tả hành vi vi phạm & Dấu hiệu cấu thành: {clean_raw}\n\n"
            f"3. KHUNG HÌNH PHẠT ÁP DỤNG:\n"
            f"- Mức hình phạt quy định: {penalty_str}."
        )
    else:
        out = (
            f"1. ĐỊA CHỈ PHÁP LÝ:\n"
            f"Căn cứ theo quy định tại {addr}.\n\n"
            f"2. NỘI DUNG QUY ĐỊNH & ĐIỀU KIỆN ÁP DỤNG:\n"
            f"- Chế định: {art_title}.\n"
            f"- Nội dung quy định: {clean_raw}\n\n"
            f"3. HỆ QUẢ PHÁP LÝ & NGUYÊN TẮC ÁP DỤNG:\n"
            f"Quy định này có hiệu lực áp dụng bắt buộc đối với mọi cá nhân, cơ quan, tổ chức theo quy định của pháp luật hình sự Việt Nam."
        )

    if is_amended and amend_text and len(amend_text) > 10:
        out += f"\n\n*Lưu ý sửa đổi, bổ sung theo Luật số 12/2017/QH14:*\n{amend_text}"

    return out

def main():
    print("[1/4] Đang tải ngữ liệu câu hỏi - đáp chuyên sâu BLHS...")
    qa_url = "https://huggingface.co/datasets/chanhhung/bo-luat-hinh-su/raw/main/bo-luat-hinh-su-QA.json"
    req_qa = urllib.request.Request(qa_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req_qa) as resp:
        articles_data = json.loads(resp.read().decode('utf-8'))
    print(f" -> Đã tải {len(articles_data)} Điều luật kèm QA.")

    print("[2/4] Đang tải văn bản Luật sửa đổi, bổ sung số 12/2017/QH14...")
    vlc_url = "https://huggingface.co/datasets/undertheseanlp/UTS_VLC/resolve/main/data/2026-00000-of-00001.parquet"
    df = pd.read_parquet(vlc_url)
    row_2017 = df[df['id'] == '12/2017/QH14'].iloc[0]
    content_2017 = normalize_text(row_2017['content'])

    items = re.split(r'\n+(?=\d+\.\s+Sửa đổi, bổ sung|\d+\.\s+Bãi bỏ)', content_2017)
    amendments = {}
    for it in items:
        m = re.search(r'Sửa đổi, bổ sung (?:một số điều|khoản \d+ của |khoản \d+|điểm \w+ khoản \d+ |các khoản \d+ và \d+ )?(?:của )?Điều (\d+)', it)
        if m:
            art_num = int(m.group(1))
            amendments[art_num] = it.strip()
    print(f" -> Đã bóc tách {len(amendments)} Điều luật có nội dung sửa đổi, bổ sung.")

    # Bổ sung Điều 426 nếu chưa có
    has_d426 = any('426' in str(art.get('section', '')) for art in articles_data)
    if not has_d426:
        articles_data.append({
            "document_id": "100/2015/QH13",
            "tag": "Tài liệu pháp luật",
            "law_name": "Bộ luật hình sự",
            "chapter": "Chương XXVI",
            "chapter_title": "Điều khoản thi hành",
            "section": "Điều 426",
            "section_title": "Hiệu lực thi hành",
            "date": "2015-11-27",
            "context": (
                "Điều 426. Hiệu lực thi hành\n"
                "1. Bộ luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2018 (theo Nghị quyết số 41/2017/QH14).\n"
                "2. Bộ luật hình sự số 15/1999/QH10 và Luật số 37/2009/QH12 sửa đổi, bổ sung một số điều của Bộ luật hình sự "
                "hết hiệu lực thi hành kể từ ngày Bộ luật này có hiệu lực thi hành."
            ),
            "qa_pairs": [
                {
                    "question": "Bộ luật Hình sự năm 2015 chính thức có hiệu lực thi hành từ thời điểm nào?",
                    "answer": "Bộ luật Hình sự năm 2015 chính thức có hiệu lực thi hành từ ngày 01 tháng 01 năm 2018 theo quy định tại Nghị quyết số 41/2017/QH14 của Quốc hội."
                },
                {
                    "question": "Khi Bộ luật Hình sự 2015 có hiệu lực, các văn bản luật hình sự nào trước đó hết hiệu lực?",
                    "answer": "Bộ luật hình sự số 15/1999/QH10 và Luật số 37/2009/QH12 sửa đổi, bổ sung một số điều của Bộ luật hình sự hết hiệu lực thi hành."
                }
            ]
        })

    print("[3/4] Xây dựng dataset SFT chuẩn: Question KHÔNG có địa chỉ -> Output ĐẦY ĐỦ 3 phần...")
    system_prompt = ""

    sft_records = []
    articles_clean = []

    for art in articles_data:
        sec = normalize_text(art.get('section', ''))
        m_num = re.search(r'(\d+[a-zA-Z]?)', sec)
        art_id_str = m_num.group(1) if m_num else "0"
        art_num = int(re.search(r'\d+', art_id_str).group()) if re.search(r'\d+', art_id_str) else 0
        art_title = normalize_text(art.get('section_title', ''))
        chap = normalize_text(art.get('chapter', ''))
        chap_title = normalize_text(art.get('chapter_title', ''))
        ctx = normalize_text(art.get('context', ''))
        
        is_amended = art_num in amendments
        amend_detail = amendments.get(art_num, "")

        parsed_clauses = parse_clauses_from_context(ctx)

        articles_clean.append({
            "article_number": art_id_str,
            "section": sec,
            "title": art_title,
            "chapter": chap,
            "chapter_title": chap_title,
            "context": ctx,
            "is_amended": is_amended,
            "amendment_law": "Luật số 12/2017/QH14" if is_amended else None,
            "amendment_content": amend_detail if is_amended else None,
            "qa_pairs": art.get('qa_pairs', [])
        })

        # --- Dạng 1: Hỏi tổng quan theo tên Tội danh/Chế định (KHÔNG có số Điều trong câu hỏi) ---
        inst_overview = f"Quy định của pháp luật hình sự về {art_title} gồm những hành vi cấu thành và khung hình phạt như thế nào?"
        out_overview = (
            f"1. ĐỊA CHỈ PHÁP LÝ:\n"
            f"Căn cứ theo quy định tại {sec} ({art_title}) thuộc {chap}: {chap_title} "
            f"Bộ luật Hình sự số 100/2015/QH13 (sửa đổi, bổ sung năm 2017).\n\n"
            f"2. NỘI DUNG QUY ĐỊNH & CÁC DẤU HIỆU CẤU THÀNH:\n"
            f"{ctx}\n\n"
            f"3. NGUYÊN TẮC ÁP DỤNG & XỬ LÝ:\n"
            f"Mọi hành vi vi phạm quy định tại {sec} đều bị xử lý nghiêm minh theo các khung hình phạt tương ứng của Bộ luật Hình sự."
        )
        if is_amended and amend_detail:
            out_overview += f"\n\n*Lưu ý sửa đổi, bổ sung theo Luật số 12/2017/QH14:*\n{amend_detail}"

        sft_records.append({
            "id": f"BLHS_D{art_id_str}_OVERVIEW",
            "task_type": "topic_overview",
            "article_number": art_id_str,
            "article_title": art_title,
            "chapter": chap,
            "chapter_title": chap_title,
            "is_amended": is_amended,
            "system": "",
            "instruction": inst_overview,
            "input": "",
            "output": out_overview,
            "messages": [
                {"role": "user", "content": inst_overview},
                {"role": "assistant", "content": out_overview}
            ]
        })

        # --- Dạng 2: Các câu hỏi cụ thể về hành vi & mức phạt (ĐÃ TƯỚC BỎ HOÀN TOÀN ĐỊA CHỈ TRONG CÂU HỎI) ---
        for idx, qa in enumerate(art.get('qa_pairs', []), 1):
            raw_q = normalize_text(qa.get('question', ''))
            raw_a = normalize_text(qa.get('answer', ''))
            
            # Làm sạch câu hỏi: Không chứa Điều X, Khoản Y
            clean_q = clean_instruction(raw_q, art_title)
            
            # Khớp về đúng Khoản của Điều luật
            matched_c = match_clause(clean_q, raw_a, parsed_clauses)
            c_text = parsed_clauses.get(matched_c, "") if matched_c else ""

            # Xây dựng Output chuẩn 3 phần
            structured_ans = build_structured_response(
                sec=sec,
                art_id=art_id_str,
                art_num=art_num,
                art_title=art_title,
                chap=chap,
                chap_title=chap_title,
                matched_clause=matched_c,
                raw_answer=raw_a,
                clause_text=c_text,
                is_amended=is_amended,
                amend_text=amend_detail
            )

            sft_records.append({
                "id": f"BLHS_D{art_id_str}_QA{idx}",
                "task_type": "behavior_crime_qa",
                "article_number": art_id_str,
                "article_title": art_title,
                "chapter": chap,
                "chapter_title": chap_title,
                "matched_clause": matched_c,
                "is_amended": is_amended,
                "system": "",
                "instruction": clean_q,
                "input": "",
                "output": structured_ans,
                "messages": [
                    {"role": "user", "content": clean_q},
                    {"role": "assistant", "content": structured_ans}
                ]
            })

        # --- Dạng 3: Câu hỏi về nội dung sửa đổi, bổ sung (KHÔNG chứa số điều trong câu hỏi) ---
        if is_amended and len(amend_detail) > 15:
            inst_amend = f"Quy định pháp luật về {art_title} đã được sửa đổi, bổ sung theo Luật số 12/2017/QH14 như thế nào?"
            out_amend = (
                f"1. ĐỊA CHỈ PHÁP LÝ:\n"
                f"Căn cứ theo {sec} ({art_title}) Bộ luật Hình sự số 100/2015/QH13, "
                f"đã được sửa đổi, bổ sung bởi Luật số 12/2017/QH14.\n\n"
                f"2. NỘI DUNG SỬA ĐỔI, BỔ SUNG CHI TIẾT:\n"
                f"{amend_detail}\n\n"
                f"3. HIỆU LỰC & ÁP DỤNG:\n"
                f"Nội dung sửa đổi, bổ sung này có hiệu lực thi hành kể từ ngày 01 tháng 01 năm 2018."
            )
            sft_records.append({
                "id": f"BLHS_D{art_id_str}_AMEND",
                "task_type": "amendment_details",
                "article_number": art_id_str,
                "article_title": art_title,
                "chapter": chap,
                "chapter_title": chap_title,
                "is_amended": True,
                "system": "",
                "instruction": inst_amend,
                "input": "",
                "output": out_amend,
                "messages": [
                    {"role": "user", "content": inst_amend},
                    {"role": "assistant", "content": out_amend}
                ]
            })

    print(f" -> Tổng số mẫu SFT tạo thành: {len(sft_records):,} mẫu.")

    # [4/4] Lưu file
    base_dir = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(base_dir) == "data_blhs":
        output_dir = base_dir
    else:
        output_dir = os.path.join(base_dir, "data_blhs")
    os.makedirs(output_dir, exist_ok=True)

    target_jsonl_file = os.path.join(output_dir, "train_sft.jsonl")
    target_json_file = os.path.join(output_dir, "train_sft.json")
    target_articles_file = os.path.join(output_dir, "blhs_articles.json")
    readme_file = os.path.join(output_dir, "README.md")

    print(f"[4/4] Đang ghi dữ liệu vào thư mục {output_dir}...")
    
    with open(target_jsonl_file, "w", encoding="utf-8") as f:
        for rec in sft_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f" -> Đã ghi file SFT JSONL: {target_jsonl_file} ({os.path.getsize(target_jsonl_file):,} bytes)")

    with open(target_json_file, "w", encoding="utf-8") as f:
        json.dump(sft_records, f, ensure_ascii=False, indent=2)
    print(f" -> Đã ghi file SFT JSON Array: {target_json_file} ({os.path.getsize(target_json_file):,} bytes)")

    with open(target_articles_file, "w", encoding="utf-8") as f:
        json.dump(articles_clean, f, ensure_ascii=False, indent=2)
    print(f" -> Đã ghi cây cấu trúc 427 Điều luật: {target_articles_file} ({os.path.getsize(target_articles_file):,} bytes)")

    readme_content = f"""# Bộ Dữ Liệu Huấn Luyện Bộ Luật Hình Sự Việt Nam (BLHS SFT Dataset)

Bộ dữ liệu phục vụ **Full Fine-Tuning** và **Domain Adaptation** chuyên sâu về Bộ luật Hình sự Việt Nam.

## 1. Tiêu Chuẩn Thiết Kế Dữ Liệu Đạt Chuẩn Thực Tế Cao Cấp
1. **Instruction (Câu hỏi):** KHÔNG CHỨA ĐỊA CHỈ (không có chữ "Điều...", "Khoản..."). Người dùng chỉ hỏi thuần túy về hành vi vi phạm, dấu hiệu tội phạm, hoàn cảnh hoặc khung hình phạt.
2. **Output (Câu trả lời):** BẮT BUỘC TỰ ĐỘNG CHỈ RA ĐẦY ĐỦ 3 PHẦN:
   - **Phần 1: ĐỊA CHỈ PHÁP LÝ CHÍNH XÁC** (Khoản ... Điều ... Bộ luật Hình sự số 100/2015/QH13 sửa đổi, bổ sung 2017).
   - **Phần 2: NỘI DUNG HÀNH VI & DẤU HIỆU CẤU THÀNH TỘI PHẠM**.
   - **Phần 3: KHUNG HÌNH PHẠT ÁP DỤNG** (hoặc Hệ quả pháp lý).

## 2. Thống Kê Dữ Liệu
- **Tổng số mẫu SFT:** {len(sft_records):,} mẫu.
- **Tổng số Điều luật được chuẩn hóa:** {len(articles_clean):,} Điều (Điều 1 đến Điều 426 + Điều 217a).
- **Tích hợp sửa đổi:** Toàn bộ các nội dung sửa đổi, bổ sung theo Luật số 12/2017/QH14.

## 3. Các File Trong Thư Mục
| Tên file | Định dạng | Mô tả |
| :--- | :--- | :--- |
| `train_sft.jsonl` | JSONL | Dữ liệu SFT chính, mỗi dòng chứa cả format `Alpaca` và `ShareGPT/ChatML`. |
| `train_sft.json` | JSON Array | Phiên bản JSON chuẩn nạp qua `json.load()` hoặc pandas. |
| `blhs_articles.json` | JSON | Cây cấu trúc chi tiết 427 Điều luật phục vụ RAG. |
"""
    with open(readme_file, "w", encoding="utf-8") as f:
        f.write(readme_content)
    print(f" -> Đã ghi file tài liệu: {readme_file}")

    print("\nHOÀN TẤT TÁI TẠO BỘ DATASET SFT THEO CHUẨN TỰ TRUY XUẤT ĐỊA CHỈ!")

if __name__ == "__main__":
    main()
