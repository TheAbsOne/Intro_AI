# Prepares the data and runs the single QLoRA training stage on Windows (NVIDIA CUDA).
#
#   powershell -ExecutionPolicy Bypass -File train\run_train.ps1              # train / resume automatically
#   powershell -ExecutionPolicy Bypass -File train\run_train.ps1 -PlanOnly    # token stats + resume point, no model
#   powershell -ExecutionPolicy Bypass -File train\run_train.ps1 -Resume none # ignore existing checkpoints
#
# (-ExecutionPolicy Bypass is needed because Windows blocks unsigned .ps1 files by default.)
param(
    [switch]$PlanOnly,
    [string]$Resume = "auto"
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"                       # prepare_data.py prints Vietnamese text and symbols like the check mark
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"  # Windows has no symlinks by default; harmless warning otherwise

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

# Data step: prepare_data.py splits by ID and writes train/data_k2/.
# ORIGINAL comment: "Same data step as the .sh script - prepare_data.py is platform independent and unchanged.
#   (cp data_verdicts/train.* train/ becomes: Copy-Item data_verdicts\train.json, data_verdicts\train.jsonl train\)"
python train/prepare_data.py --eval-count 150
if ($LASTEXITCODE -ne 0) { throw "prepare_data.py failed (exit code $LASTEXITCODE)" }

$TrainArgs = @("train/train_qlora_windows.py", "--config", "train/config_k2_horizon_3_7b_qlora_hf.yaml", "--resume", $Resume)
if ($PlanOnly) { $TrainArgs += "--plan-only" }

python @TrainArgs
if ($LASTEXITCODE -ne 0) { throw "training script failed (exit code $LASTEXITCODE)" }
