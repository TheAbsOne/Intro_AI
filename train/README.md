# Huấn luyện K2 Horizon 3.7B bằng PyTorch (Windows / NVIDIA CUDA)

Thư mục này chạy **một stage fine-tuning duy nhất**: QLoRA 4-bit (NF4) trên GPU NVIDIA (phát triển trên RTX 4060 8GB) với `IFM/K2-Horizon-3.7B`.


## Dữ liệu

Hai file `train.json` và `train.jsonl` được chép nguyên trạng từ `data_verdicts/` vào thư mục này. Script xác nhận hai bản có cùng nội dung, giữ ID nguồn và phân tập như sau:

- 150 bộ dữ liệu cuối (sắp xếp theo ID) được giữ làm evaluation (`data_k2/valid.jsonl` và `data_k2/benchmark.jsonl`).
- Toàn bộ các bộ dữ liệu còn lại ở đầu được dùng cho train (`data_k2/train.jsonl`).
- ID khuyết không được bù hoặc lấy từ tập evaluation.

> Trong dữ liệu hiện tại (tổng 3.456 bản ghi), train có 3.306 bản ghi (từ ID 1 đến 3321, thiếu 15 ID); evaluation có 150 bản ghi cuối (từ ID 3322 đến 3471). Các số này được suy ra từ ID thực tế trong file nguồn.

`prepare_data.py` tạo `data_k2/train.jsonl`, `data_k2/valid.jsonl` và `data_k2/benchmark.jsonl`. Nó lấy `instruction`, `thinking` và `output` từ dữ liệu nguồn; assistant message lưu reasoning vào trường `think`, không sửa hai file nguồn. K2 tokenizer tự áp dụng thẻ đặc biệt `<ifm|think>...</ifm|think>`.

## Cấu hình

`config_k2_horizon_3_7b_qlora_hf.yaml` dùng 36 layers (toàn bộ), LoRA rank 32, scale 20 (tương ứng `lora_alpha` = 640 trong PEFT), learning rate `5e-6`, batch size 1, gradient accumulation 1 và tối đa **4.096 token** (mẫu dài hơn bị loại, không cắt). Để vừa 8GB VRAM: model nạp NF4, bảng embedding đóng băng để ở RAM hệ thống, bật gradient checkpointing và tính cross-entropy theo từng chunk (từ vựng 250.624 token).

`run_train.ps1` chuẩn bị dữ liệu rồi gọi `train_qlora_windows.py`. Checkpoint (trọng số LoRA + trạng thái optimizer) được lưu trong `checkpoints/k2_horizon_3_7b_qlora_hf/` mỗi 200 bước, giữ 3 bản gần nhất, và lần chạy sau tự tiếp tục từ checkpoint gần nhất. Khi hoàn tất, adapter nằm ở `checkpoints/k2_horizon_3_7b_qlora_hf/final`.


## Chạy

Các lệnh chạy trong PowerShell, tại thư mục gốc repo, sau khi đã cài môi trường (xem `README.md` gốc, Bước 1).

```powershell
# Chép nguyên trạng hai file nguồn (giữ bản gốc trong data_verdicts/)
Copy-Item data_verdicts\train.json, data_verdicts\train.jsonl train\

# Xem số mẫu, thống kê token và điểm resume mà không tải model hoặc train
powershell -ExecutionPolicy Bypass -File train\run_train.ps1 -PlanOnly

# Chuẩn bị theo ID rồi train; chạy lại cùng lệnh để tiếp tục từ checkpoint
powershell -ExecutionPolicy Bypass -File train\run_train.ps1

# Bỏ qua checkpoint cũ và train lại từ đầu
powershell -ExecutionPolicy Bypass -File train\run_train.ps1 -Resume none

# Smoke test thẻ reasoning (chỉ tokenizer, không cần GPU)
python train\chat_compare.py --check-tokens

# So sánh model gốc và model đã fine-tune
python train\chat_compare.py
```

`chat_compare.py --check-tokens` xác nhận bốn thẻ điều khiển (`<ifm|think>`, `</ifm|think>`, `<|ifm|im_start|>`, `<|ifm|im_end|>`) mỗi thẻ là đúng một token và generation prompt kết thúc bằng `<ifm|think>`.

