# FinTrust Duplicate Transaction Resolution Policy
Document-ID: FT-POL-DUP
Version: 1.4
Effective-Date: 2025-11-15
Notice: FICTIONAL TRAINING DOCUMENT - synthetic policy for a capstone project, not a real banking policy.

## 1. Purpose
This policy governs disputes where a customer alleges they were charged more
than once for a single purchase or payment.

## 2. Duplicate Verification Criteria
A suspected duplicate is supported when two settled transactions share the
same customer, merchant and amount within a fifteen-minute window, or when the
customer confirms one charge and denies the other. Matching pairs must be
listed in the case file with both transaction evidence IDs.

## 3. Routing
Files meeting the verification criteria route to duplicate_resolution_queue.
Files where the alleged duplicate cannot be matched route to
standard_review_queue for manual comparison. Missing transaction records
route to request_additional_information.

## 4. Customer Handling
Where one charge of a suspected pair was verified by the customer (for
example chip-and-PIN confirmation), the file must record which transaction
was confirmed. Resolution outcomes must never be applied automatically;
an analyst approves the routing.
