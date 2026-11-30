# Development & Contribution Guidelines for AI Agents

Welcome to the **IntroAI_project** repository. This project focuses on building domain-specific datasets and fine-tuning Large Language Models (LLMs) to **predict whether an action constitutes a crime under Vietnamese Criminal Law (Penal Code 2015 / Law No. 12/2017/QH14) or not, and extract critical judicial information based purely on factual behavior descriptions**.

All AI agents and contributors collaborating on this repository must adhere strictly to the protocols, standards, and workflows outlined below.

---

## 1. Problem Definition & Core Methodology

### 1.1 Problem Definition
Train an AI model capable of autonomously analyzing real-world behavior narratives to:
1. Predict whether the given conduct **constitutes a criminal offense (Guilty) or not (Innocent / Non-criminal dispute / Below threshold / Legally justified)**.
2. Extract critical legal elements, qualify the crime or civil/administrative boundary, and deduce the appropriate statutory sanction or dispute resolution.

### 1.2 Hardware Constraints & Thinking-Focused Strategy
1. **No Static Knowledge Continual Pretraining:**
   - Without an enterprise GPU cluster (e.g., an 8x GPU B300 cluster), the system **cannot perform continual pretraining on raw legal corpus**.
   - Instead, the training pipeline exclusively optimizes the **thinking process (`thinking`)** and the **standardized legal output (`output`)** via Distilled Reasoning Chain-of-Thought (CoT).
   - The pipeline achieves maximum performance when trained on a base model that already possesses legal reasoning foundations or when scaled onto high-compute GPU clusters.
2. **Direct Legal English Generation for Small Model Efficiency:**
   - Because hardware constraints require deploying small models ($\le 7\text{B}$ parameters), their native Vietnamese complex reasoning capabilities are limited.
   - The Parse Agent performs fact extraction, source-grounded legal analysis, and Legal English drafting in one model call per raw record. Its validated result is written directly to data_verdicts/train.json and train.jsonl; copy both source files unchanged into train/ for the single training stage.

---

## 2. Dataset Pipeline & Single-Pass Processing

The source corpus targets **11,000 samples** (10,000 Guilty + 1,000 Not Guilty). For the single training stage, records are partitioned by source ID: the last 150 available records are reserved for evaluation, and all preceding records are used for training (currently 3,306 training records and 150 evaluation records out of 3,456 parsed records). Missing IDs remain missing and are never filled from the evaluation range.

Raw Vietnamese legal documents enter the Parse Agent. For each document, one model call extracts de-cued facts, preserves the source disposition, produces the four-step legal analysis directly in Legal English, and returns one strict JSON response. The runner validates the response and writes the final English record to data_verdicts/train.json and data_verdicts/train.jsonl. Copy these source files unchanged into train/train.json and train/train.jsonl. No second translation call is required.

### 2.1 Not Guilty Dataset (~1,000 raw samples)
* **Methodology:** Invert the guilt criteria and threshold conditions of the Vietnamese Penal Code (BLHS 2015/2017) to synthesize realistic non-criminal situations.
* **Objective:** Ensure the model recognizes that innocent/non-criminal scenarios exist, **completely eliminating the failure mode where the model convicts every input (Over-conviction bias)**.
* **Distribution (1,000 samples):**
  1. *Pure Civil / Commercial Disputes (350 samples):* Business failure, loan default, land deposit dispute, commercial debt without fraud or absconding $\rightarrow$ Governed by Civil Code 2015.
  2. *Below Statutory Criminal Thresholds (300 samples):* Theft under 2M VND, gambling under 5M VND, bodily injury under 11% without weapons, property damage under 2M VND, firecrackers under 6kg $\rightarrow$ Administrative sanctions under Decree No. 144/2021/NĐ-CP.
  3. *Statutory Exclusions from Criminal Responsibility (200 samples):* Unexpected event (Art. 20), Legitimate defense (Art. 22), Urgent situation / Necessity (Art. 23), Arresting criminals (Art. 24 BLHS).
  4. *Underage Exemption (150 samples):* Under 14 years old (absolute exemption) or 14 to under 16 committing less serious offenses (Art. 12 BLHS).

### 2.2 Guilty Dataset (~10,000 raw samples)
* **Source:** Randomly sampled from 10,000 first-instance criminal trial judgments from [Hugging Face: tmquan/cbba-toaan-gov-vn](https://huggingface.co/datasets/tmquan/cbba-toaan-gov-vn).
* **Gravity Quotas (Article 9 BLHS 2015):**
  - **40% Less serious crimes** (*Tội phạm ít nghiêm trọng* - 4,000 samples)
  - **30% Serious crimes** (*Tội phạm nghiêm trọng* - 3,000 samples)
  - **20% Very serious crimes** (*Tội phạm rất nghiêm trọng* - 2,000 samples)
  - **10% Especially serious crimes** (*Tội phạm đặc biệt nghiêm trọng* - 1,000 samples)
* Raw texts are converted to Markdown and ingested into the automated extraction pipeline.

### 2.3 Single-Stage Parse and Legal English Generation

#### Parse Agent - One Model Call Per Raw Record

- **Execution:** OpenCode headless mode, using the rules in parse_agent/rules/.
- **Input:** One raw Vietnamese legal document.
- **Model response:** One JSON object with exactly three non-empty string fields: instruction, thinking, and output. All narrative content is Legal English; Vietnamese proper names remain unchanged.
- **Processing:** Extract material facts without court-document cues, reason from the source findings, retain the source disposition and sentence, and write all four analysis steps in English in that same call.
- **Persisted source record:** The runner adds the source id and creates the existing messages format. By default, it streams to data_verdicts/train.jsonl and exports the JSON array to data_verdicts/train.json. Copy both files unchanged into train/ for fine-tuning.
- **No translation stage:** Dataset generation is handled directly in a single pass by Parse Agent without any secondary translation stage.

## 3. Training Specifications (Windows / NVIDIA CUDA)

* **Hardware Environment:** Windows PC with an NVIDIA GPU (developed on an RTX 4060 with 8 GB VRAM).
* **Framework:** **PyTorch** with Hugging Face `transformers`, `peft` (LoRA) and `bitsandbytes` (4-bit NF4). The CUDA build of PyTorch is installed separately (see `train/requirements-windows.txt`).
* **Target Base Model:** [IFM/K2-Horizon-3.7B](https://huggingface.co/IFM/K2-Horizon-3.7B) (BF16, ~10 GB, downloaded once into the Hugging Face cache). It is quantized to 4-bit NF4 while loading and no quantized copy is stored. The MLX conversion `mlx-community/K2-Horizon-3.7B-4bit` cannot be loaded by PyTorch and is no longer used.
* **Training Method:** **QLoRA 4-bit (NF4)**, LoRA rank 32 with scale 20 (`lora_alpha` = 640 in PEFT), constant learning rate `5e-6`, AdamW with weight decay 0.01; batch size and gradient accumulation are both 1. Checkpoints (LoRA weights + optimizer state) are written every 200 updates and training resumes automatically.
* **8 GB VRAM measures:** maximum sequence length 4,096 tokens (longer records are dropped, never truncated), the frozen embedding table stays in system RAM, gradient checkpointing is enabled, and the cross-entropy loss is computed in chunks because the vocabulary has 250,624 tokens.
* **Data Allocation:** The last 150 available source records (sorted by ID, currently IDs 3322–3471) are reserved for evaluation; all preceding records (IDs 1–3321, total 3,306 records) train. IDs are preserved and gaps are not filled.
* **Reasoning format:** Place reasoning in the assistant `think` field so the K2 template emits `<ifm|think>...</ifm|think>`.
* **Training output:** a LoRA adapter in `train/checkpoints/k2_horizon_3_7b_qlora_hf/final` (fp32 safetensors, ~270 MB). It is loaded on top of the base model; merging into a standalone model or GGUF export is not part of the pipeline yet.

---

## 4. Benchmark & Evaluation Methodology

* **Evaluation Dataset:** The 150 reserved evaluation records (the last 150 records by ID, currently IDs 3322 to 3471).
* **Ground-Truth Baseline:** The `"output"` field of the evaluation records.
* **Target Output:** The actual output generated by the fine-tuned model given `"instruction"`.
* **Automated Semantic Evaluation:**
  - Utilize an embedding model (**LFM2.5 350m embedding**) to convert both generated outputs and ground-truth outputs into semantic vector representations.
  - Compute the cosine similarity score between corresponding vectors.
  - Calculate the **average semantic similarity percentage** across the evaluation records as the primary performance benchmark metric.

---

## 5. Repository Structure

```text
IntroAI_project/
├── AGENTS.md                  # Agent guidelines & workflows (English)
├── README.md                  # Comprehensive architectural specification (Vietnamese)
├── data_blhs/                 # Penal Code statutory reference corpus [REFERENCE ONLY / NO TRAINING 🛑]
│   ├── build_blhs_dataset.py  # Statutory collection & parser pipeline
│   ├── train_sft.jsonl        # 2,568 statutory samples for RAG / benchmark
│   ├── train_sft.json         # JSON Array format
│   └── blhs_articles.json     # Hierarchical 427-article tree
├── data_cases/                # Real-world scenarios & 1,000 Not Guilty cases [Stage 2]
│   ├── build_cases_dataset.py # Rule Engine generating 180 Guilty / 1,000 Not Guilty cases
│   ├── train_cases_cot.jsonl  # 1,180 4-step CoT samples
│   └── README.md              # Technical specifications
├── data_verdicts/             # 10,000 Court judgments & extraction pipeline [Stage 3]
│   ├── build_verdicts_dataset.py # Scraper for 10,000 verdicts (40-30-20-10 quota)
│   ├── raw.json.gz            # 11,180 compressed raw texts (Git tracked, 46.0MB)
│   ├── raw.json               # Decompressed raw data (gitignored)
│   ├── train.json             # Single-pass Legal English training records from Parse Agent
│   └── README.md              # Technical specifications
├── parse_agent/               # Single-pass raw-to-English legal data pipeline
│   ├── get_data_analyze.py    # OpenCode headless batch runner & validation gate
│   ├── parser.py              # CoT builder module
│   └── rules/                 # English schema, legal reasoning, de-cueing, and validation rules
└── train/                     # Single-stage K2 Horizon 3.7B QLoRA training (Windows / NVIDIA CUDA)
    ├── train.json / train.jsonl # Unchanged copies of the Parse Agent source files
    ├── requirements-windows.txt # transformers, peft, bitsandbytes (install PyTorch CUDA first)
    ├── config_k2_horizon_3_7b_qlora_hf.yaml # QLoRA NF4, rank 32, learning rate 5e-6, 4,096-token limit
    ├── prepare_data.py        # Split by ID and format K2 reasoning messages (platform independent)
    ├── train_qlora_windows.py # Training loop: prompt masking, chunked loss, checkpoints, resume
    ├── run_train.ps1          # Prepare data and run the training stage (PowerShell)
    ├── chat_compare.py        # Reasoning-tag smoke test and base vs. fine-tuned comparison
    ├── data_k2/               # Generated by prepare_data.py
    └── checkpoints/           # Generated adapters + optimizer state [gitignored]
```



