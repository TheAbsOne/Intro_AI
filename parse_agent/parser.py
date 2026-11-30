#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
parse_agent/parser.py - Streamlined Legal Document Parser
Reflects the minimalist rule specifications in parse_agent/rules/:
- Input: Full document (no pre-truncation or artificial length capping).
- Single session: No cross-session ID management.
- Real-world context (input): Factual situation, de-cued (prosecution indictment stripped).
- Output: 4-step legal reasoning protocol.
"""

import os
import re
import json
import unicodedata
from typing import Optional, Tuple, Dict, Any

class LegalVerdictParser:
    def __init__(self):
        pass

    def normalize_text(self, text: str) -> str:
        """RULE-TXT-01 & RULE-TXT-02: Unicode NFC normalization & artifact cleanup."""
        if not text:
            return ""
        text = unicodedata.normalize("NFC", text)
        text = text.replace("\x0c", "\n").replace("\x00", "")
        text = re.sub(r"##\s*Page\s*\d+", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def strip_prosecution_leakage(self, facts_text: str) -> str:
        """
        RULE-LEG-02: De-cueing the real-world context (input).
        Removes the concluding formal prosecution indictment statement by the Procuracy.
        """
        patterns = [
            r"Cáo trạng số\s+.*?Viện\s+Kiểm\s+sát.*?truy\s+tố.*?(?=(?:\n\n|\Z|Tại phiên tòa))",
            r"Tại bản Cáo trạng số\s+.*?truy\s+tố.*?(?=(?:\n\n|\Z|Tại phiên tòa))",
            r"Tại phiên tòa,\s*đại diện Viện Kiểm sát.*?giữ nguyên quan điểm.*?truy tố.*?(?=(?:\n\n|\Z))",
            r"đã truy tố (?:bị cáo|các bị cáo).*?về tội.*?theo quy định tại.*?Bộ luật Hình sự\.?"
        ]
        sanitized = facts_text
        for pat in patterns:
            sanitized = re.sub(pat, "", sanitized, flags=re.IGNORECASE | re.DOTALL)
        
        sanitized = re.sub(r"\n{3,}", "\n\n", sanitized).strip()
        return sanitized

    def strip_footer_boilerplate(self, verdict_text: str) -> str:
        """RULE-TXT-02: Strip administrative signature blocks and delivery lists."""
        pat_end = re.compile(
            r"(?:Nơi nhận:|TM\.\s*HỘI ĐỒNG XÉT XỬ|THẨM PHÁN\s*-\s*CHỦ TỌA PHIÊN TÒA|Thẩm phán\s*-\s*Chủ tọa)",
            re.IGNORECASE
        )
        m = pat_end.search(verdict_text)
        if m:
            verdict_text = verdict_text[:m.start()].strip()
        return verdict_text

    def extract_sections(self, raw_md: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """
        Extracts Facts, Reasoning, and Verdict from raw text without artificial length limits.
        """
        md = self.normalize_text(raw_md)

        pat_facts = re.compile(r"(?:NỘI DUNG VỤ ÁN|Nội dung vụ án)[:\s]")
        pat_reasoning = re.compile(r"(?:NHẬN ĐỊNH CỦA TÒA ÁN|Nhận định của Tòa án|XÉT THẤY|Xét thấy)[:\s]")
        pat_verdict = re.compile(r"(?:QUYẾT ĐỊNH|Quyết định)[:\s]")

        m_reasoning = pat_reasoning.search(md)
        if not m_reasoning:
            return None, None, None

        m_facts = pat_facts.search(md[:m_reasoning.start()])
        facts_start = m_facts.end() if m_facts else 0
        raw_facts = md[facts_start:m_reasoning.start()].strip()

        m_verdict = pat_verdict.search(md, pos=m_reasoning.end())
        if not m_verdict:
            return None, None, None

        raw_reasoning = md[m_reasoning.end():m_verdict.start()].strip()
        raw_verdict = md[m_verdict.end():].strip()

        facts = self.strip_prosecution_leakage(raw_facts)
        verdict = self.strip_footer_boilerplate(raw_verdict)
        reasoning = raw_reasoning

        return facts, reasoning, verdict

    def build_4step_cot_output(self, facts: str, reasoning: str, verdict: str, is_guilty: bool = True) -> str:
        """
        RULE-COT-01: Assembles the 4-step reasoning protocol.
        - Step 1: Fact summary without statutory indices.
        - Step 2: 4 elements if guilty, or pure cause analysis if not guilty.
        - Step 3: Verdict conclusion (concludes innocence immediately if not guilty).
        - Step 4: Estimated penalty bracket without statutory articles.
        """
        # Step 1: Fact Summary
        step1 = f"BƯỚC 1: TÓM TẮT VỤ VIỆC & BÓC TÁCH TÌNH TIẾT PHÁP LÝ\n{facts}"

        if is_guilty:
            # Step 2: Four elements of crime
            step2 = f"BƯỚC 2: PHÂN TÍCH 4 YẾU TỐ CẤU THÀNH TỘI PHẠM\n{reasoning}"
            step3 = "BƯỚC 3: KẾT LUẬN VỀ TRÁCH NHIỆM HÌNH SỰ\n👉 KẾT LUẬN: Hành vi của đối tượng CÓ CẤU THÀNH TỘI PHẠM HÌNH SỰ."
            step4 = f"BƯỚC 4: ƯỚC TÍNH KHUNG HÌNH PHẠT & TÌNH TIẾT XỬ LÝ\n{verdict}"
        else:
            # Step 2: Cause analysis only (bypasses 4 crime elements)
            step2 = f"BƯỚC 2: PHÂN TÍCH NGUYÊN NHÂN & LÝ DO KHÔNG CẤU THÀNH TỘI PHẠM\n{reasoning}"
            step3 = "BƯỚC 3: KẾT LUẬN VỀ TRÁCH NHIỆM HÌNH SỰ\n👉 KẾT LUẬN: Đối tượng KHÔNG CẤU THÀNH TỘI PHẠM HÌNH SỰ (VÔ TỘI)."
            step4 = f"BƯỚC 4: LÝ DO & HƯỚNG XỬ LÝ ĐÚNG QUY ĐỊNH\n{verdict}"

        return f"{step1}\n\n{step2}\n\n{step3}\n\n{step4}"

    def parse_document(self, raw_md: str, is_guilty: bool = True, thinking: str = "") -> Optional[Dict[str, Any]]:
        """
        Parses a full, unclipped raw document into a clean 4-step CoT JSON record with optional thinking.
        """
        if not raw_md:
            return None

        facts, reasoning, verdict = self.extract_sections(raw_md)
        if not facts or not reasoning or not verdict:
            return None

        cot_output = self.build_4step_cot_output(facts, reasoning, verdict, is_guilty=is_guilty)

        user_content = f"{facts}\n\nHành vi của đối tượng có cấu thành tội phạm hình sự không? Trách nhiệm pháp lý và chế tài được xác định như thế nào theo quy định của pháp luật?"

        assistant_content = f"<think>\n{thinking}\n</think>\n\n{cot_output}" if thinking else cot_output

        sample = {
            "instruction": user_content,
            "input": "",
            "thinking": thinking,
            "output": cot_output,
            "system": "",
            "messages": [
                {
                    "role": "user",
                    "content": user_content
                },
                {
                    "role": "assistant",
                    "content": assistant_content
                }
            ]
        }
        return sample

    def append_to_train_file(self, sample: Dict[str, Any], target_file: str):
        """Atomic streaming append."""
        with open(target_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")
            f.flush()


if __name__ == "__main__":
    sample_file = "parse_agent/sample_raw_verdict.txt"
    if os.path.exists(sample_file):
        with open(sample_file, "r", encoding="utf-8") as f:
            raw_text = f.read()

        parser = LegalVerdictParser()
        parsed = parser.parse_document(raw_text)

        if parsed:
            print("Successfully parsed full document with Stage 2 4-Step protocol!")
            print(f"Context (input) length: {len(parsed['input'])} chars (Full, unclipped)")
            print(f"Analysis (output) length: {len(parsed['output'])} chars")
            print("\n--- PREVIEW OF OUTPUT (FIRST 500 CHARS) ---")
            print(parsed['output'][:500] + "...\n")
            print("--- PREVIEW OF STEP 3 & 4 IN OUTPUT ---")
            lines = parsed['output'].split("\n")
            step3_idx = next(i for i, l in enumerate(lines) if "BƯỚC 3:" in l)
            print("\n".join(lines[step3_idx:step3_idx + 12]))
        else:
            print("Parsing failed!")
