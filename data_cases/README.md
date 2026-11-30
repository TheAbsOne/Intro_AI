# Bộ Dữ Liệu Tình Huống Pháp Lý & Chuỗi Suy Luận CoT (Giai Đoạn 2)

Bộ dữ liệu phục vụ huấn luyện năng lực **xem xét sự việc đời thường, phân định Có tội / Vô tội, bóc tách hành vi và tự động lập luận 4 bước** cho mô hình ngôn ngữ lớn (LLM).

Tập dữ liệu chứa **100% tình huống thực tế đời thường thuần túy** (không trộn điều luật Stage 1), tập trung tối đa vào kỹ năng tư duy phản biện pháp lý và chống ảo giác quy kết tội oan.

---

## 1. Mục Tiêu Thiết Kế
1. **Rèn luyện quy trình các bước suy luận chuẩn mực (Reasoning Protocol):**
   Mọi câu trả lời của mô hình cho tình huống đều phải tuân thủ nghiêm ngặt 4 bước:
   - **Bước 1:** Tóm tắt vụ việc & bóc tách tình tiết pháp lý.
   - **Bước 2:** Phân tích 4 yếu tố cấu thành tội phạm (Khách thể, Mặt khách quan, Chủ thể, Mặt chủ quan) và thẩm tra tình tiết loại trừ.
   - **Bước 3:** Đưa ra kết luận dứt khoát: **CÓ CẤU THÀNH TỘI PHẠM** hay **KHÔNG CẤU THÀNH TỘI PHẠM (VÔ TỘI)**.
   - **Bước 4:** Chỉ rõ Căn cứ pháp lý (Khoản, Điều, BLHS 2015) & Khung hình phạt (nếu có tội) hoặc Giải thích lý do và Hướng xử lý dân sự/hành chính (nếu vô tội).

2. **Cơ cấu phân bổ mẫu tập trung chống ghép tội oan (1180 mẫu):**
   - **CÓ TỘI (180 mẫu - 15.3%):** Huấn luyện kỹ năng chứng minh đủ 4 yếu tố cấu thành và định lượng hình phạt.
   - **VÔ TỘI / KHÔNG VI PHẠM (1000 mẫu - 84.7%):** Tối đa hóa khả năng nhận diện ranh giới dân sự/hình sự, vi phạm hành chính, phòng vệ chính đáng và tuổi chịu trách nhiệm hình sự.

3. **Chuẩn Không Phụ Thuộc System Prompt (Zero-Prompt Inductive Bias):**
   - Đặt `"system": ""` trong mọi mẫu huấn luyện.
   - Cấu trúc `messages` chỉ bao gồm trực tiếp lượt thoại `user` $ightarrow$ `assistant`.

---

## 2. Thống Kê Chi Tiết Phân Bổ (Tổng 1180 mẫu)

| Nhóm dữ liệu | Tỷ lệ tổng | Số lượng | Mô tả nội dung |
| :--- | :---: | :---: | :--- |
| **CÓ TỘI (Positive Cases)** | **15.3%** | **180** | Trộm cắp (Đ173), Cướp (Đ168), Cướp giật (Đ171), Lừa đảo (Đ174), Lạm dụng tín nhiệm (Đ175), Cố ý gây thương tích (Đ134), Tàng trữ ma túy (Đ249), Đánh bạc (Đ321), Vi phạm giao thông (Đ260), Cho vay nặng lãi (Đ201). |
| **Tranh chấp Dân sự thuần túy** | 29.7% | 350 | Vay mượn kinh doanh thua lỗ, vi phạm hợp đồng mua bán, đặt cọc không bán đất, trả góp chậm đóng kỳ, công nợ thương mại... không gian dối hay bỏ trốn $ightarrow$ Bộ luật Dân sự 2015. |
| **Dưới định lượng & Hành chính** | 25.4% | 300 | Trộm dưới 2 triệu, đánh bạc dưới 5 triệu, gây thương tích dưới 11% tay không, hư hỏng tài sản dưới 2 triệu, pháo nổ dưới 6kg $ightarrow$ Xử phạt hành chính Nghị định 144/2021/NĐ-CP. |
| **Loại trừ trách nhiệm hình sự** | 16.9% | 200 | Phòng vệ chính đáng (Điều 22), Tình thế cấp thiết (Điều 23), Sự kiện bất ngờ (Điều 20), Bắt giữ tội phạm (Điều 24 BLHS). |
| **Chưa đủ tuổi chịu TNHS** | 12.7% | 150 | Dưới 14 tuổi (miễn trừ tuyệt đối) hoặc 14 đến dưới 16 tuổi phạm tội ít nghiêm trọng theo Điều 12 BLHS. |
| **TỔNG CỘNG** | **100.0%** | **1180** | Format ChatML / Alpaca, sẵn sàng nạp cho Hugging Face (transformers + PEFT) / Unsloth / LLaMA-Factory. |

---

## 3. Bản Chất Dữ Liệu & Nguồn Gốc

Dữ liệu được xây dựng dựa trên **3 trụ cột nguồn chính thống**:
* **Văn bản Quy phạm Pháp luật Thực định:** Bộ luật Hình sự 2015 (sửa đổi 2017), Bộ luật Dân sự 2015, Nghị định 144/2021/NĐ-CP.
* **Thực tiễn Xét xử & Án lệ Tòa án Nhân dân Tối cao:** Án lệ số 01/2016/AL, Án lệ số 17/2018/AL, Án lệ số 47/2021/AL và các vụ án mẫu từ Cổng công bố bản án TANDTC.
* **Ngân hàng Tình huống Pháp lý Học thuật:** Đại học Luật Hà Nội (HLU), Đại học Luật TP.HCM (ULAW) và Học viện Tư pháp.
