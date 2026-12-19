# FinTrust Unauthorized Transaction Handling Policy
Document-ID: FT-POL-UNAUTH
Version: 1.2
Effective-Date: 2026-03-01
Notice: FICTIONAL TRAINING DOCUMENT - synthetic policy for a capstone project, not a real banking policy.

## 1. Purpose
This policy governs investigations where a customer alleges they did not
initiate or approve a card or digital payment.

## 2. Recognized Risk Indicators
Indicators considered during review include: mismatch between the customer-
reported location and the transaction-associated location; an unrecognized
device initiating the payment; pending or absent authentication confirmation;
and a history of prior disputes on the account. No single indicator proves
unauthorized use.

## 3. Evidence Requirements
An unauthorized-transaction file should contain the transaction record,
device recognition record, authentication record and customer dispute
history. Where authentication evidence is still pending, the case must note
this explicitly rather than treating the transaction as confirmed or denied.

## 4. Routing
Files carrying a high-severity indicator, or two or more medium-severity
indicators, route to priority_review_queue. All other unauthorized claims
route to standard_review_queue. Cases with pending authentication evidence
must not be closed until that evidence is resolved.

## 5. Prohibited Automated Actions
No automated component may decide that a transaction is fraudulent, reverse
or refund the payment, or freeze the customer account. Those actions require
an authorized analyst decision recorded with rationale.
