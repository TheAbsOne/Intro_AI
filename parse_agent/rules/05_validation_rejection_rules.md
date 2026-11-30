# Rule 05: Single-Pass English Output Validation

Before responding, verify all of the following:

1. The response is one strict JSON object with exactly the keys instruction, thinking, and output.
2. Each value is a non-empty string written in English, except for proper names and place names that remain Vietnamese.
3. Instruction contains a de-cued factual scenario and ends with a natural legal question. It does not reveal the source disposition, court, trial, indictment, procedural case number, or legal article citation.
4. Output contains exactly four ordered step headings: the required STEP 1, one permitted STEP 2, the required STEP 3, and one permitted STEP 4 heading.
5. STEP 3 contains a non-empty line beginning with CONCLUSION: and faithfully states the source outcome.
6. No field contains statutory article, clause, or point citations.
7. No field contains invented facts, unsupported evidence, an independently changed disposition, a new sentence, markdown fences, null, or empty text.

If any requirement cannot be met from the raw source, do not fabricate a completion. Return the best source-grounded JSON possible; the runner will reject malformed output for review.
