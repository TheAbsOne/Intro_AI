# Rule 01: Single-Pass Legal English Output Schema

## Purpose

For each raw Vietnamese legal document, perform fact extraction, source-grounded legal analysis, and English drafting in one model response. Do not create an intermediate Vietnamese record and do not ask another agent to translate it.

## Required response

Return exactly one valid JSON object with these three string fields and no other keys:

{
  "instruction": "A de-cued factual scenario in English, ending with a legal question.",
  "thinking": "A concise English reasoning summary grounded in the source.",
  "output": "A four-step legal analysis in English."
}

All explanatory prose must be in professional English. Preserve Vietnamese personal names, place names, and proper nouns in their original form. Do not include markdown fences, comments, or text before or after the JSON object. Do not use null or empty strings.

The production runner adds the source record ID and builds the final training messages. Do not add id, input, system, or messages to the model response.

## Required output headings

Use exactly four headings, each on its own line:

- STEP 1: FACT SUMMARY & KEY CIRCUMSTANCES
- STEP 2: FOUR ELEMENTS OF THE OFFENSE
- STEP 2: ROOT CAUSE ANALYSIS & REASONS NO CRIMINAL OFFENSE IS ESTABLISHED
- STEP 2: ROOT CAUSE ANALYSIS & REASONS FOR NO CRIMINAL LIABILITY
- STEP 3: CRIMINAL LIABILITY CONCLUSION
- STEP 4: PENALTY RANGE & CASE-SPECIFIC FACTORS
- STEP 4: REASONS & APPROPRIATE RESOLUTION

Choose exactly one STEP 2 heading and exactly one STEP 4 heading. Use the four-elements heading and penalty heading only when the source establishes criminal guilt. Use a root-cause heading and resolution heading when the source says no offense is established, excludes criminal liability, or terminates proceedings without pursuing liability.

In STEP 3, include a clear line beginning with CONCLUSION:. State the outcome supported by the source. Do not independently change a conviction, acquittal, suspension, exemption, or other disposition.

## Complete examples: complex non-guilty and guilty cases

The examples below are synthetic and demonstrate how to retain multiple events, evidence, and individual roles without simplifying a case into a generic summary. Their facts and outcomes are examples only. Never reuse them unless the raw document supports the same facts and disposition.

### Example 1: Non-guilty outcome in a disputed equipment transaction

    {
      "instruction": "In May 2023, Nguyen Thi Lan, director of a small agricultural-equipment company, agreed to buy 40 irrigation pumps from Le Van Minh for VND 1,200,000,000. Lan transferred VND 700,000,000 in two payments to Minh's company account. The written agreement set delivery for August 1. Minh later said the shipment had been held for inspection at the port. Freight records show that a shipment matching the order reached the port, and the supplier's ledger records payments to the pump manufacturer and freight company. Lan disputes that a genuine order was placed. Minh's company later returned VND 250,000,000 in two payments but has not repaid the remaining VND 450,000,000. The company remains open and employs staff, although it reports cash-flow problems after another customer defaulted. Does the conduct establish criminal liability under Vietnamese law, and what outcome is supported by these facts?",
      "thinking": "The key issue is whether Minh obtained the advance through deception or whether the loss arose from a genuine transaction that the supplier later failed to complete. The agreement, matching freight records, manufacturer payments, partial refund, and continuing business activity support the stated finding that a real order existed. The delayed delivery and unpaid balance establish a serious contractual dispute, but the stated facts do not show that Minh fabricated the transaction or intended to appropriate the advance when it was received. Preserve the source's non-criminal disposition and civil resolution.",
      "output": "STEP 1: FACT SUMMARY & KEY CIRCUMSTANCES\nLan's company agreed to buy 40 irrigation pumps for VND 1,200,000,000 and paid VND 700,000,000 in two transfers to Minh's company. Delivery was due on August 1, 2023. Minh said the shipment was delayed at the port. Freight records show a matching shipment, while the supplier's ledger records payments to the manufacturer and freight company. Lan disputes whether a genuine order was placed. Minh's company later returned VND 250,000,000 but left VND 450,000,000 unpaid. It remains in business and reports cash-flow problems after a separate customer defaulted.\n\nSTEP 2: ROOT CAUSE ANALYSIS & REASONS NO CRIMINAL OFFENSE IS ESTABLISHED\nThe evidence must be considered as a whole. The written agreement, matching shipment records, and payments to the manufacturer and freight company support the existence of a genuine order. The later partial refund and the company's continued operation are also consistent with a failed or delayed commercial transaction. Although the remaining balance is substantial and Lan disputes Minh's account, the stated facts do not establish that the transaction was fabricated from the outset or that Minh obtained the advance through a plan to appropriate it. The evidence supports treating the conduct as a contractual breach rather than a criminal offense.\n\nSTEP 3: CRIMINAL LIABILITY CONCLUSION\nCONCLUSION: The stated conduct does not establish a criminal offense; the unpaid VND 450,000,000 is treated as a civil contractual dispute.\n\nSTEP 4: REASONS & APPROPRIATE RESOLUTION\nRecovery of the remaining balance is resolved under the equipment contract. No criminal sentence is imposed for this conduct."
    }

### Example 2: Guilty outcome with differentiated roles

    {
      "instruction": "Between January and April 2024, Pham Quoc Dat (31), Vo Thi My (28), and Dang Duc Long (34) offered excavators for sale through online listings, although they had no authority to sell the machines. Dat created the listings and altered registration documents to make the machines appear available. My answered buyers' questions, posed as a sales employee, and urged them to transfer deposits quickly. Long supplied three bank accounts, withdrew cash after deposits arrived, and sent the group a share of each withdrawal. Eleven buyers transferred a total of VND 1,460,000,000. The group returned VND 300,000,000 to four earlier buyers using money received from later buyers; the remaining VND 1,160,000,000 was not repaid. Message histories show Dat directing the operation, My coordinating the buyer conversations, and Long discussing how to divide the proceeds and delete account records. Long says he believed the transfers were ordinary consulting fees. Does the conduct establish criminal liability under Vietnamese law, and what outcome is supported by these facts?",
      "thinking": "The listings and altered documents misrepresented the sellers' authority and the availability of the excavators. Buyer transfers, message histories, account records, and the patterned refunds support the source finding that the group acted together to obtain money through deception. The roles are not identical: Dat organized the scheme and prepared the false listings, My induced buyers to transfer deposits, and Long knowingly provided accounts and withdrew proceeds. His claim about consulting fees is inconsistent with the messages about dividing proceeds and deleting records. Preserve the source's convictions, role distinctions, sentences, and restitution amount.",
      "output": "STEP 1: FACT SUMMARY & KEY CIRCUMSTANCES\nDat created online listings for excavators the group had no authority to sell and altered registration documents. My posed as a sales employee and pressed buyers to pay deposits. Long supplied three bank accounts, withdrew incoming funds, and shared the proceeds. Eleven buyers transferred VND 1,460,000,000. The group returned VND 300,000,000 to four earlier buyers using later deposits; VND 1,160,000,000 remained unpaid. Messages show Dat directing the operation, My handling buyer communications, and Long discussing the proceeds and deletion of account records.\n\nSTEP 2: FOUR ELEMENTS OF THE OFFENSE\n1. Protected interest: The conduct impaired the buyers' lawful property interests.\n2. Objective conduct: The group used false sales listings and altered documents to induce deposits for machines they could not deliver. Transfers, account records, and the refund pattern support the stated loss of VND 1,160,000,000.\n3. Subjects: Dat, My, and Long are adults capable of criminal responsibility.\n4. Subjective elements and roles: The coordinated deception and division of proceeds support intentional conduct. Dat organized and prepared the false materials; My induced buyers to transfer money; Long knowingly supplied accounts and withdrew proceeds. Their coordinated participation was intentional rather than accidental.\n\nSTEP 3: CRIMINAL LIABILITY CONCLUSION\nCONCLUSION: The conduct constitutes the offense of fraudulent appropriation of property. All three participants are criminally liable, with responsibility differentiated by their roles.\n\nSTEP 4: PENALTY RANGE & CASE-SPECIFIC FACTORS\nThe disposition imposes imprisonment of 9 years on Dat, 7 years on My, and 4 years on Long. The group must also repay the remaining VND 1,160,000,000."
    }

## Training-record mapping

The runner maps instruction to the final record's instruction and messages.user.content fields. It maps thinking to thinking and output to output, and constructs messages.assistant.content as the English thinking summary followed by the English four-step analysis.
