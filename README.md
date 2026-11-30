# Dự Án Trí Tuệ Nhân Tạo Pháp Lý - Bộ Luật Hình Sự Việt Nam (BLHS AI)

Dự án nghiên cứu và phát triển mô hình ngôn ngữ lớn (LLM) hỗ trợ tư pháp hình sự: **Dự đoán hành vi có phạm tội hình sự hay không và đưa ra các thông tin quan trọng dựa trên dữ liệu mô tả hành vi đưa vào**.

---

## 1. 🎯 Vấn Đề Đặt Ra & Chiến Lược Triển Khai

1. **Vấn đề đặt ra:**  
   Huấn luyện một mô hình AI có khả năng thẩm định tình huống đời thực, dự đoán chính xác hành vi đưa vào **CÓ PHẠM TỘI HÌNH SỰ HAY KHÔNG**, phân tích các yếu tố cấu thành then chốt, xác định tội danh và ước tính khung hình phạt hoặc định hướng xử lý dân sự/hành chính.

2. **Chiến lược thích ứng với giới hạn phần cứng:**  
   * Do không có cụm phần cứng GPU quy mô lớn (như cụm cluster 8x GPU B300) để train thêm về tầng tri thức tĩnh (knowledge pretraining/continual pretraining), dự án tập trung tối ưu hóa **phần tư duy (thinking)** và **đầu ra chuẩn mực (output)** thông qua phương pháp chưng cất lý luận (Distilled Reasoning CoT).
   * Pipeline này sẽ đạt hiệu quả hoàn chỉnh tối đa khi train trên mô hình nền tảng đã có sẵn kiến thức pháp luật hoặc khi triển khai trên cụm phần cứng cluster GPU hiệu năng cao.
   * Để mô hình nhỏ ($\le 7\text{B}$) đạt hiệu năng tư duy cao nhất, Parse Agent tạo trực tiếp dữ liệu Legal English ngay trong lượt xử lý raw; không cần một lượt dịch riêng.

---

## 2. 📊 Chiến Lược Dữ Liệu & Quy Trình Xử Lý Một Lượt

Corpus nguồn hướng tới **11.000 mẫu** (10.000 mẫu Có tội + 1.000 mẫu Vô tội). Stage train duy nhất chia các bản ghi đã parse theo ID: 150 bản ghi cuối cùng (sắp xếp theo ID) được giữ lại làm evaluation, toàn bộ các bản ghi còn lại ở đầu dùng để train (hiện tại có 3.306 bản ghi train và 150 bản ghi evaluation trên tổng số 3.456 mẫu đã parse). ID bị khuyết được giữ nguyên, không bù bằng mẫu evaluation.

Mỗi văn bản raw tiếng Việt được xử lý bằng đúng **một lượt gọi model trong Parse Agent**. Trong cùng lượt đó, model bóc tách tình tiết đã khử cue tố tụng, phân tích dựa trên kết luận của nguồn, và viết trực tiếp toàn bộ JSON bằng Legal English. Script get_data_analyze.py kiểm tra schema và bốn bước, sau đó ghi ra data_verdicts/train.jsonl và data_verdicts/train.json. Pipeline này không cần chạy một bước dịch riêng.

### A. Dữ liệu cho các trường hợp VÔ TỘI (~1.000 mẫu raw data)
* **Phương pháp:** **Đảo ngược các điều kiện có tội của Bộ luật Hình sự Việt Nam** (BLHS 2015/2017) để tạo ra các tình huống vô tội hoặc không vi phạm pháp luật hình sự.
* **Mục tiêu:** Giúp mô hình nhận diện rõ ranh giới pháp lý, nhận thức rằng có nhiều trường hợp đời thường không phải là tội phạm, qua đó **khắc phục triệt để lỗi "đưa vào case nào mô hình cũng quy kết CÓ TỘI" (*Over-conviction bias*)**.
* **Phân bổ 1.000 mẫu:**
  1. *Tranh chấp Dân sự / Kinh tế thuần túy (350 mẫu):* Vay mượn, cọc đất, trả góp, công nợ thương mại... do rủi ro khách quan, không gian dối, không bỏ trốn $\rightarrow$ Thuộc Bộ luật Dân sự 2015.
  2. *Dưới định lượng cấu thành hình sự (300 mẫu):* Trộm cắp dưới 2 triệu, đánh bạc dưới 5 triệu, thương tích dưới 11%, thiệt hại dưới 2 triệu, pháo nổ dưới 6kg $\rightarrow$ Xử phạt hành chính theo Nghị định 144/2021/NĐ-CP.
  3. *Loại trừ trách nhiệm hình sự (200 mẫu):* Sự kiện bất ngờ (Điều 20), Phòng vệ chính đáng (Điều 22), Tình thế cấp thiết (Điều 23), Bắt giữ tội phạm (Điều 24 BLHS).
  4. *Chưa đủ tuổi chịu trách nhiệm hình sự (150 mẫu):* Dưới 14 tuổi (miễn trừ tuyệt đối) hoặc 14 đến dưới 16 tuổi phạm tội ít nghiêm trọng theo Điều 12 BLHS.

### B. Dữ liệu cho các trường hợp CÓ TỘI (~10.000 mẫu raw data)
* **Nguồn thu thập:** Lấy ngẫu nhiên 10.000 mẫu bản án thực tế từ [Hugging Face: tmquan/cbba-toaan-gov-vn](https://huggingface.co/datasets/tmquan/cbba-toaan-gov-vn).
* **Cơ cấu phân bổ theo Điều 9 BLHS 2015:**
  - **40% Ít nghiêm trọng** (4.000 mẫu)
  - **30% Nghiêm trọng** (3.000 mẫu)
  - **20% Rất nghiêm trọng** (2.000 mẫu)
  - **10% Đặc biệt nghiêm trọng** (1.000 mẫu)
* Dữ liệu ban đầu đã được chuyển thành định dạng markdown và được nạp vào pipeline xử lý sâu.

### C. Quy trình xử lý dữ liệu raw qua Parse Agent

- **Đầu vào:** Một văn bản raw tiếng Việt cho mỗi mẫu.
- **Số lượt gọi:** Một lượt model cho mỗi mẫu; không tạo bản tiếng Việt trung gian và không gọi thêm agent dịch.
- **Schema model trả về:** JSON nghiêm ngặt gồm instruction, thinking, output. Nội dung diễn giải bằng Legal English; giữ nguyên tên riêng tiếng Việt.
- **Đầu ra của script:** data_verdicts/train.jsonl dạng streaming và data_verdicts/train.json dạng JSON Array. Runner thêm id và dựng cấu trúc messages huấn luyện.
- **Tính trung thực:** Giữ dữ kiện, kết luận và chế tài nguồn; không tự định tội, bổ sung chứng cứ, hoặc tính mức án mới.

## 3. ⚙️ Chi Tiết Huấn Luyện (Training Pipeline)

* **Nền tảng phần cứng:** Máy Windows có GPU NVIDIA (phát triển trên RTX 4060, VRAM 8GB).
* **Framework sử dụng:** **PyTorch** cùng `transformers`, `peft` (LoRA) và `bitsandbytes` (nén 4-bit NF4). Bản PyTorch hỗ trợ CUDA được cài riêng (xem `train/requirements-windows.txt`).
* **Mô hình nền tảng:** [IFM/K2-Horizon-3.7B](https://huggingface.co/IFM/K2-Horizon-3.7B) bản BF16 (~10GB, tự tải về cache của Hugging Face ở lần chạy đầu). Model được nén xuống NF4 ngay lúc nạp và không lưu bản nén ra đĩa. Bản MLX `mlx-community/K2-Horizon-3.7B-4bit` không nạp được vào PyTorch nên không còn dùng.
* **Phương pháp Fine-Tuning:** Một stage **QLoRA 4-bit (NF4)**, LoRA rank 32, scale 20 (tương ứng `lora_alpha` = 640 trong PEFT), learning rate `5e-6` không đổi, AdamW (weight decay 0.01); mỗi bước cập nhật dùng một mẫu. Checkpoint (trọng số LoRA + trạng thái optimizer) lưu sau mỗi 200 bước và tự động tiếp tục khi chạy lại.
* **Tối ưu cho VRAM 8GB:** độ dài tối đa 4.096 token (mẫu dài hơn bị bỏ chứ không cắt), bảng embedding đóng băng để ở RAM hệ thống, bật gradient checkpointing, và tính loss theo từng chunk vì từ vựng có 250.624 token.
* **Phân chia dữ liệu:** 150 bản ghi cuối (sắp xếp theo ID, hiện tại là từ ID 3322 đến 3471) dành cho evaluation; toàn bộ các bản ghi trước đó (từ ID 1 đến 3321, tổng 3.306 mẫu) dành cho train. ID bị khuyết được giữ nguyên, không bù bằng dữ liệu evaluation.
* **Reasoning tag:** Dùng trường `think` của chat template K2 để sinh `<ifm|think>...</ifm|think>`.
* **Kết quả huấn luyện:** adapter LoRA tại `train/checkpoints/k2_horizon_3_7b_qlora_hf/final` (safetensors fp32, ~270MB). Adapter được gắn lên model gốc khi sử dụng; việc gộp thành model độc lập hoặc xuất GGUF chưa nằm trong pipeline.

---

## 4. 📈 Phương Pháp Đánh Giá & Benchmark

* **Tập kiểm thử:** 150 bản ghi evaluation cuối cùng trong dữ liệu đã parse (hiện tại từ ID 3322 đến 3471).
* **Bộ dữ liệu đối chiếu:** Sử dụng trường `"output"` chuẩn của các bản ghi evaluation làm Ground-truth tham chiếu.
* **Đầu ra so sánh:** Lấy kết quả suy luận thực tế do mô hình sinh ra sau khi huấn luyện xong.
* **Phương pháp so sánh tự động:**
  - Sử dụng mô hình embedding (**LFM2.5 350m embedding**) để chuyển đổi cả câu trả lời của mô hình và output chuẩn thành vector đặc trưng ngữ nghĩa.
  - Tính toán độ tương đồng cosine (Cosine Semantic Similarity) giữa hai vector.
  - Chia trung bình tỷ lệ trùng khớp ngữ nghĩa trên toàn bộ bản ghi evaluation để đưa ra điểm số đánh giá năng lực của mô hình.

---

## 5. 📂 Cấu Trúc Thư Mục Repository

```text
IntroAI_project/
├── AGENTS.md                  # Hướng dẫn và quy trình vận hành AI Agent (Tiếng Anh)
├── README.md                  # Tài liệu đặc tả kiến trúc toàn diện (Tiếng Việt)
├── data_blhs/                 # Kho tri thức quy phạm BLHS 2015 427 điều [THAM CHIẾU QUY PHẠM / KHÔNG TRAIN]
│   ├── build_blhs_dataset.py  # Pipeline thu thập và bóc tách BLHS
│   ├── train_sft.jsonl        # 2.568 mẫu quy phạm chuẩn hóa phục vụ RAG / Benchmark
│   ├── train_sft.json         # Định dạng JSON Array
│   └── blhs_articles.json     # Cây phân cấp 427 Điều luật
├── data_cases/                # Dữ liệu tình huống đời thực & 1.000 case Vô tội [Stage 2]
│   ├── build_cases_dataset.py # Script sinh 180 Có tội / 1.000 Vô tội qua Rule Engine
│   ├── train_cases_cot.jsonl  # 1.180 mẫu CoT 4 bước chuẩn hóa
│   └── README.md              # Báo cáo kỹ thuật chi tiết
├── data_verdicts/             # 10.000 Bản án thực tế & Pipeline bóc tách [Stage 3]
│   ├── build_verdicts_dataset.py # Script tải 10.000 bản án theo tỷ lệ 40-30-20-10 từ HF
│   ├── raw.json.gz            # 11.180 văn bản raw gộp (Lưu trên Git, 46.0MB)
│   ├── raw.json               # File raw giải nén (gitignored)
│   ├── train.json             # Output Legal English trực tiếp từ Parse Agent
│   └── README.md              # Báo cáo kỹ thuật chi tiết
├── parse_agent/               # Một lượt xử lý raw tiếng Việt thành dữ liệu Legal English
│   ├── get_data_analyze.py    # Batch runner điều phối OpenCode headless & validation gates
│   ├── parser.py              # Module phân tích cấu trúc CoT
│   └── rules/                 # Schema English, khử cue, phân tích pháp lý và kiểm tra
└── train/                     # Pipeline huấn luyện QLoRA trên Windows / NVIDIA CUDA (PyTorch)
    ├── requirements-windows.txt # Gói phụ thuộc: transformers, peft, bitsandbytes (PyTorch CUDA cài riêng)
    ├── train.json / train.jsonl # Bản chép nguyên trạng dữ liệu nguồn từ data_verdicts/
    ├── config_k2_horizon_3_7b_qlora_hf.yaml # Cấu hình K2 Horizon 3.7B, QLoRA NF4 rank 32, LR 5e-6
    ├── prepare_data.py        # Chia tập theo ID và tạo dữ liệu ChatML cho K2 (không phụ thuộc hệ điều hành)
    ├── train_qlora_windows.py # Vòng lặp huấn luyện: mask prompt, loss theo chunk, checkpoint, resume
    ├── run_train.ps1          # Chuẩn bị dữ liệu và chạy stage train duy nhất (PowerShell)
    ├── chat_compare.py        # Kiểm tra thẻ reasoning và so sánh model gốc với model đã fine-tune
    ├── data_k2/               # Sinh tự động bởi prepare_data.py
    └── checkpoints/           # Adapter + trạng thái optimizer sinh tự động [gitignored]
```

---

## 6. 🚀 Hướng Dẫn Vận Hành Từng Bước

Các lệnh dưới đây chạy trong PowerShell, tại thư mục gốc repo.

### Bước 1: Cài đặt môi trường (Windows + GPU NVIDIA)
```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1

# Cài PyTorch bản CUDA trước (lấy lệnh đúng tại https://pytorch.org/get-started/locally/), ví dụ:
pip install torch --index-url https://download.pytorch.org/whl/cu128
python -c "import torch; print(torch.cuda.is_available())"   # phải in True

pip install -r train\requirements-windows.txt
```

### Bước 2: Chạy Parse Agent (một lượt raw sang Legal English)

Chạy xử lý batch qua OpenCode headless. Kết quả JSON tiếng Anh được ghi trực tiếp vào data_verdicts/train.json và data_verdicts/train.jsonl.

    python parse_agent/get_data_analyze.py

> Bước này đã được dùng để tạo dữ liệu hiện có và không cần chạy lại trên Windows; chỉ train lại thì bỏ qua và dùng sẵn train.json / train.jsonl. (Nếu sau này chạy lại, cần đặt `opencode` trong PATH hoặc biến môi trường `OPENCODE_BIN`.)



### Bước 3: Chép nguyên trạng hai file nguồn vào `train/`

Giữ nguyên hai file gốc trong `data_verdicts/`; copy cả JSON và JSONL sang `train/`:

    Copy-Item data_verdicts\train.json, data_verdicts\train.jsonl train\

### Bước 4: Chuẩn bị dữ liệu và chạy stage train duy nhất

Chạy thử trước (chỉ tải tokenizer, in số mẫu, thống kê token và điểm bắt đầu tính loss; chưa tải model):
```powershell
powershell -ExecutionPolicy Bypass -File train\run_train.ps1 -PlanOnly
```

Chạy thật (lần đầu tự tải ~10GB model về cache; chạy lại lệnh này để tiếp tục từ checkpoint gần nhất):
```powershell
powershell -ExecutionPolicy Bypass -File train\run_train.ps1
```

### Bước 5: Kiểm tra thẻ reasoning `<ifm|think>` và thử model
```powershell
python train\chat_compare.py --check-tokens
python train\chat_compare.py
```
Lệnh đầu chỉ kiểm tra tokenizer và chat template. Lệnh sau cho model gốc và model đã fine-tune (adapter `final`) trả lời cùng một số tình huống để so sánh.

---

## 🛠️ Quy Trình Đóng Góp (Mandatory Workflow)
Mọi thay đổi code hoặc dữ liệu đều phải tuân thủ nghiêm ngặt chu trình:
$$\text{Kiểm tra} \longrightarrow \text{Chỉnh sửa} \longrightarrow \text{Kiểm thử} \longrightarrow \text{Git Commit} \longrightarrow \text{Git Push ngay lập tức}$$
