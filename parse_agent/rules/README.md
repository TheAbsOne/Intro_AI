# Parse Agent Rules (Only works on Linux/Mac)

The rules in this directory define a single-pass pipeline from raw Vietnamese legal text to a validated Legal English training record. Each raw record receives one model call. The model performs fact extraction, de-cueing, source-grounded legal analysis, and English drafting in that call.

Rule files:

- 01_schema_structure_rules.md: Strict JSON response schema and final training-record mapping.
- 02_legal_grounding_decueing_rules.md: Evidence-grounded factual scenario and removal of court-document cues.
- 03_cot_reasoning_protocol_rules.md: Four-step legal analysis that preserves the source outcome.
- 04_text_quality_cleaning_rules.md: Legal English style, accuracy, and output length.
- 05_validation_rejection_rules.md: JSON, heading, conclusion, and citation requirements.

The model must return instruction, thinking, and output as English strings. The runner adds id, constructs messages, and writes directly to data_verdicts/train.jsonl and data_verdicts/train.json. The separate Translate Agent is not part of this workflow.
