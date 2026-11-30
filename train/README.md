# Huấn luyện K2 Horizon 3.7B bằng MLX

Thư mục này chạy **một stage fine-tuning duy nhất**: QLoRA 4-bit trên Apple Silicon với `mlx-community/K2-Horizon-3.7B-4bit`.

## Dữ liệu

Hai file `train.json` và `train.jsonl` được chép nguyên trạng từ `data_verdicts/` vào thư mục này. Script xác nhận hai bản có cùng nội dung, giữ ID nguồn và phân tập như sau:

- 150 bộ dữ liệu cuối (sắp xếp theo ID) được giữ làm evaluation (`data_k2/valid.jsonl` và `data_k2/benchmark.jsonl`).
- Toàn bộ các bộ dữ liệu còn lại ở đầu được dùng cho train (`data_k2/train.jsonl`).
- ID khuyết không được bù hoặc lấy từ tập evaluation.

> Trong dữ liệu hiện tại (tổng 3.456 bản ghi), train có 3.306 bản ghi (từ ID 1 đến 3321, thiếu 15 ID); evaluation có 150 bản ghi cuối (từ ID 3322 đến 3471). Các số này được suy ra từ ID thực tế trong file nguồn.

`prepare_data.py` tạo `data_k2/train.jsonl`, `data_k2/valid.jsonl` và `data_k2/benchmark.jsonl`. Nó lấy `instruction`, `thinking` và `output` từ dữ liệu nguồn; assistant message lưu reasoning vào trường `think`, không sửa hai file nguồn. K2 tokenizer tự áp dụng thẻ đặc biệt `<ifm|think>...</ifm|think>`.

## Cấu hình

`config_k2_horizon_3_7b_qlora.yaml` dùng 36 layers, LoRA rank 32, scale 20, learning rate `5e-6`, batch size 1, gradient accumulation 1 và tối đa 16.384 token. MLX áp dụng scale trực tiếp lên nhánh LoRA; 20 là giá trị trong ví dụ cấu hình MLX-LM. Rank 32 có một nửa số tham số LoRA so với rank 64 trên cùng kiến trúc. Với các projection attention và MLP hiện cấu hình, adapter có khoảng 67,829,760 tham số.

`train_k2_horizon_3_7b.sh` tự động chuẩn bị dữ liệu và gọi trực tiếp `mlx_lm.lora` với giao diện hiển thị bảng tiến độ TrainUI nguyên bản của MLX (thanh tiến trình động, màu sắc, loss, tốc độ token/giây). Script tự động phát hiện checkpoint gần nhất trong `checkpoints/k2_horizon_3_7b_qlora/` để tiếp tục train nếu bị ngắt quãng, lưu checkpoint tích lũy và tạo `adapters.safetensors` khi hoàn tất.

## Chạy

```bash
# Chép nguyên trạng hai file nguồn (giữ bản gốc trong data_verdicts/)
cp data_verdicts/train.json data_verdicts/train.jsonl train/

# Chuẩn bị theo ID rồi chạy stage train duy nhất; chạy lại để tiếp tục từ ID kế tiếp
bash train/train_k2_horizon_3_7b.sh

# Xem ID bắt đầu/checkpoint sẽ dùng mà không tải model hoặc train
bash train/train_k2_horizon_3_7b.sh --plan-only

# Smoke test native reasoning tag trên model 4-bit
python3 train/test_k2_think.py
```

`test_k2_think.py` tải model bằng MLX, xác nhận hai thẻ reasoning mỗi thẻ là một token, rồi sinh câu trả lời ngắn và kiểm tra thẻ đóng `</ifm|think>`.