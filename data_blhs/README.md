# Kho Tri Thức Quy Phạm Pháp Luật BLHS 2015 (Reference Knowledge Base)

> 🛑 **CHÍNH SÁCH HUẤN LUYỆN QUAN TRỌNG: KHÔNG TRAIN TRỰC TIẾP TRÊN BỘ DỮ LIỆU NÀY**  
> Bộ dữ liệu `data_blhs/` được bảo toàn nghiêm ngặt làm **Kho tri thức quy phạm tham chiếu (Ground-truth Reference Corpus) & Cơ sở dữ liệu RAG**.  
> **Toàn bộ pipeline huấn luyện KHÔNG sử dụng `data_blhs/`** để ngăn chặn mô hình học vẹt điều luật rời rạc, tránh ảo giác gán ghép điều luật khi chưa có tình tiết thực tế. Việc huấn luyện chỉ diễn ra trên Giai đoạn 2 (Case CoT) và Giai đoạn 3 (Bản án thực tế).

---

## 1. Vai Trò Của Thư Mục `data_blhs/`
1. **Nguồn Tham Chiếu Chuẩn Mực (Ground Truth):** Cung cấp toàn văn chính xác 427 Điều luật của Bộ luật Hình sự số 100/2015/QH13 (sửa đổi, bổ sung 2017 theo Luật số 12/2017/QH14).
2. **Cơ Sở Dữ Liệu RAG (Retrieval-Augmented Generation):** Cung cấp cấu trúc phân cấp Điều/Khoản/Điểm để các hệ thống truy xuất thông tin ngữ cảnh khi suy luận.
3. **Thao Trường Đánh Giá Chuẩn Quy Phạm (Statutory Benchmark):** Dùng để kiểm thử độc lập xem mô hình có thể truy xuất chính xác nội dung câu chữ của điều luật hay không sau khi đã được huấn luyện tư duy ở Stage 2 và Stage 3.

---

## 2. Tiêu Chuẩn Cấu Trúc Dữ Liệu Quy Phạm 3 Phần (Tham Chiếu)
Mỗi mẫu dữ liệu quy phạm trong thư mục này được xây dựng theo chuẩn 3 phần:
1. **Instruction:** Tình huống hoặc câu hỏi nghiệp vụ không mớm sẵn địa chỉ luật.
2. **Output:** 
   - **Phần 1: ĐỊA CHỈ PHÁP LÝ CHÍNH XÁC:** Viện dẫn chính xác Khoản, Điều BLHS 2015 (sửa đổi 2017).
   - **Phần 2: NỘI DUNG HÀNH VI & DẤU HIỆU CẤU THÀNH:** Bóc tách yếu tố định tội, định khung tăng nặng.
   - **Phần 3: KHUNG HÌNH PHẠT ÁP DỤNG:** Khung phạt tù, cải tạo không giam giữ hoặc phạt tiền luật định.

---

## 3. Thống Kê Dữ Liệu
* **Tổng số mẫu:** 2,568 mẫu (427 mẫu tổng quan điều luật + 2,141 câu hỏi chi tiết từng khoản).
* **Độ bao phủ:** 427 Điều luật (Điều 1 đến Điều 426 + Điều 217a).
* **Trạng thái huấn luyện:** **Loại bỏ 100% khỏi pipeline huấn luyện (0 mẫu được nạp vào train).**

---

## 4. Các File Trong Thư Mục
| Tên file | Định dạng | Vai trò & Mục đích sử dụng |
| :--- | :--- | :--- |
| `train_sft.jsonl` | JSONL | 2,568 mẫu quy phạm chuẩn hóa (Alpaca & ShareGPT) phục vụ RAG / Benchmark. |
| `train_sft.json` | JSON Array | Phiên bản JSON Array nạp qua `json.load()` để tra cứu và lập chỉ mục. |
| `blhs_articles.json` | JSON | Cây phả hệ phân cấp 427 Điều luật phục vụ RAG Chunking. |
| `build_blhs_dataset.py` | Python | Pipeline tự động hóa thu thập và phân tích cú pháp BLHS. |
