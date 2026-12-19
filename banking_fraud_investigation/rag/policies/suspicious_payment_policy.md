# FinTrust Suspicious Payment Review Policy
Document-ID: FT-POL-SUSP
Version: 1.1
Effective-Date: 2026-02-10
Notice: FICTIONAL TRAINING DOCUMENT - synthetic policy for a capstone project, not a real banking policy.

## 1. Purpose
This policy governs payments the customer initiated but now views as
suspicious, including possible scam or social-engineering transfers.

## 2. Recognized Indicators
Indicators include: unusually large transfer amounts for the customer;
initiation during overnight hours; beneficiaries whose names contain prize,
lottery, winner, claim or reward vocabulary; sessions authenticated with a
password alone; and transactions associated with unexpected locations.

## 3. Routing
Files showing social-engineering markers - flagged beneficiary names combined
with unusual timing or weak authentication - route to fraud_desk_escalation.
Other suspicious-payment files with medium or high indicators route to
priority_review_queue; the remainder route to standard_review_queue.

## 4. Prohibited Automated Actions
AI-assisted review must not declare a payment fraudulent, block the
beneficiary, refund the customer or freeze accounts. All such actions are
reserved for an authorized analyst acting on the investigation file.
