# Bộ Dữ Liệu Tình Huống Thực Tế Từ Bản Án & Chuỗi Suy Luận 4 Bước (Giai Đoạn 3)

Bộ dữ liệu phục vụ huấn luyện năng lực **phân tích tình huống phức tạp thực tế đời thường và chuỗi suy luận 4 bước chuẩn mực** cho mô hình ngôn ngữ lớn (LLM), được bóc tách và tinh chế từ các bản án hình sự sơ thẩm thực tế từ năm 2025 trở lại đây.

---

## 1. Mục Tiêu & Cơ Sở Thiết Kế

1. **Chuẩn Hóa Tư Duy 4 Bước (Đồng Bộ Hoàn Toàn Với Giai Đoạn 2):**
   - Không đào tạo mô hình theo văn phong hành chính của bản án hay đóng vai Hội đồng xét xử.
   - Huấn luyện năng lực **Chuyên gia Pháp lý Độc lập**, tự động thực hiện chuỗi tư duy 4 bước:
     - **Bước 1:** Tóm tắt vụ việc & bóc tách tình tiết pháp lý (Chủ thể, Hành vi, Hậu quả/Mục đích, Tình tiết chứng cứ & nhân chứng quan trọng).
     - **Bước 2:** Phân tích 4 yếu tố cấu thành tội phạm (Khách thể, Mặt khách quan, Chủ thể, Mặt chủ quan, Thẩm tra tình tiết loại trừ theo Điều 20, 22, 23 BLHS).
     - **Bước 3:** Kết luận dứt khoát về trách nhiệm hình sự (`👉 KẾT LUẬN: ... CÓ CẤU THÀNH TỘI PHẠM HÌNH SỰ...` hoặc `KHÔNG CẤU THÀNH TỘI PHẠM`).
     - **Bước 4:** Căn cứ pháp lý (Khoản, Điều BLHS 2015), phân tích tình tiết giảm nhẹ (Điều 51), tăng nặng (Điều 52) và khung hình phạt áp dụng.

2. **Khử Hoàn Toàn Dấu Vết Văn Bản Pháp Luật (Zero Legal-Document Cueing):**
   - **Input:** Chỉ bao gồm **Hành vi thực tế + Lời khai nhân chứng/bị hại + Vật chứng/giám định** (những tình tiết quyết định bản chất vụ việc).
   - Tuyệt đối cắt bỏ tiêu đề Tòa án, Viện kiểm sát, Cáo trạng truy tố; đổi danh xưng *"bị cáo"* thành họ tên tự nhiên hoặc *"đối tượng" / "anh/chị [Họ tên]"*.
   - Kết thúc input bằng câu hỏi tình huống tự nhiên.
   - **Output:** Tuyệt đối không dùng ngôi xưng Tòa án / HĐXX, không đưa thủ tục án phí hay quyền kháng cáo.

3. **Cơ Chế Bóc Tách Một Lượt Qua Parse Agent:**
   - Đầu vào là các văn bản raw tiếng Việt trong data_verdicts/raw.json hoặc raw.json.gz.
   - Mỗi văn bản được xử lý bằng một lượt gọi model: bóc tách dữ kiện, suy luận theo kết luận nguồn và viết trực tiếp Legal English.
   - parse_agent/get_data_analyze.py xuất trực tiếp data_verdicts/train.jsonl và data_verdicts/train.json. Chép nguyên trạng hai file này vào train/ để chạy một stage fine-tuning duy nhất. Không cần chạy một bước dịch riêng.

4. **Chuẩn Không Phụ Thuộc System Prompt (Zero-Prompt Standard):**
   - Đặt `"system": ""` trong mọi mẫu huấn luyện.
   - Bản nguồn giữ nguyên cấu trúc hiện tại. Khi chuẩn bị riêng cho K2, `train/prepare_data.py` đưa reasoning vào trường `think` của assistant để chat template sinh thẻ native `<ifm|think>...</ifm|think>`.

---

## 2. Nguồn Dữ Liệu & Quy Mô Gộp (11.180 Mẫu Raw)

- **Nguồn dữ liệu:** 
  1. Cổng thông tin công bố bản án của Tòa án nhân dân tối cao ([congbobanan.toaan.gov.vn](https://congbobanan.toaan.gov.vn/)) thông qua bộ dữ liệu `tmquan/cbba-toaan-gov-vn` (10.000 bản án sơ thẩm).
  2. Tập dữ liệu tình huống đời thực chuẩn mực từ `data_cases/train_cases_cot.jsonl` (1.180 tình huống CoT với input và output gộp).
- **Quy mô:** **11.180 văn bản raw**, xáo trộn ngẫu nhiên toàn bộ tập dữ liệu (`random.shuffle`, random_seed=42).
- **Phân bổ bản án sơ thẩm theo Điều 9 Bộ luật Hình sự 2015:**
  - **40.0% Tội phạm Ít nghiêm trọng** (`it_nghiem_trong`: 4.000 bản án)
  - **30.0% Tội phạm Nghiêm trọng** (`nghiem_trong`: 3.000 bản án)
  - **20.0% Tội phạm Rất nghiêm trọng** (`rat_nghiem_trong`: 2.000 bản án)
  - **10.0% Tội phạm Đặc biệt nghiêm trọng** (`dac_biet_nghiem_trong`: 1.000 bản án)
- **Phân bổ tình huống CoT đời thực:** 1.000 Không phạm tội / Vô tội (84.7%) và 180 Có tội (15.3%).

---

## 3. Cấu Trúc Dữ Liệu Raw (`raw.json` & `raw.json.gz`)

Mỗi phần tử trong `raw.json` gồm định danh duy nhất `id` và trường văn bản `raw`:

```json
[
  {
    "id": 1,
    "raw": "nguyên văn bản chưa xử lí hoặc input + output tình huống gộp..."
  }
]
```

- `raw.json.gz`: Bản nén gzip cấp độ 9 dung lượng **46.0 MB**, được lưu trữ và track trực tiếp trên Git repo.
- `raw.json`: Tệp giải nén nội bộ (>200 MB, được gitignored), chứa 11.180 mẫu với đầy đủ 2 trường `id` (từ 1 đến 11180) và `raw`.
- ID được kế thừa qua train.json và các tập train/benchmark.
- `train.json` và `train.jsonl` tiếp tục là output của Parse Agent tại đây; copy nguyên trạng cả hai vào `train/` làm nguồn cho stage fine-tuning duy nhất.

---

## 4. Danh Mục Tệp Tin

```
data_verdicts/
├── build_verdicts_dataset.py       # Script thu thập dữ liệu từ Hugging Face
├── raw.json.gz                     # 11.180 văn bản raw gộp và nén (trường id & raw, Git tracked, 46.0MB)
├── raw.json                        # 11.180 văn bản raw (trường id & raw, xáo trộn ngẫu nhiên, gitignored >200MB)
├── verdicts_summary.json           # Siêu dữ liệu phân bổ hạn ngạch và trạng thái dữ liệu
├── train.jsonl                     # Dữ liệu Legal English dạng streaming (từ parse_agent)
├── train.json                      # Dữ liệu Legal English dạng JSON Array (đầu ra trực tiếp)
└── README.md                       # Tài liệu thông số dữ liệu bản án
```
