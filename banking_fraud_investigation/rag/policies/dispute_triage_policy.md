# FinTrust Dispute Intake and Triage Policy
Document-ID: FT-POL-DISP
Version: 2.3
Effective-Date: 2026-04-01
Notice: FICTIONAL TRAINING DOCUMENT - synthetic policy for a capstone project, not a real banking policy.

## 1. Purpose and Scope
This policy defines how customer payment disputes are received, organized and
routed for investigation at FinTrust Bank. It applies to unauthorized
transaction claims, duplicate transaction claims and suspicious payment
reports on card and digital-transfer channels.

## 2. Complaint Intake Standards
Every dispute intake must capture the case ID, customer ID, transaction ID and
allegation type. When any required identifier is missing, the case must be
routed to the request_additional_information queue instead of an investigation
queue, and the missing fields must be listed in the case record.

## 3. Investigation Routing
Cases with zero or low-severity indicators route to standard_review_queue.
Cases carrying one or more medium-severity indicators, or any high-severity
indicator, route to priority_review_queue. Cases whose evidence suggests a
coordinated scam pattern route to fraud_desk_escalation. When required evidence
is unavailable, the case routes to request_additional_information regardless
of other indicators.

## 4. Evidence Standards
Each investigation file must reference its evidence sources by ID. Transaction,
device, authentication and customer-history records are mandatory where
available. Evidence that cannot be retrieved must be recorded as unavailable;
it must never be assumed or reconstructed.

## 5. Human Review Requirement
All routing recommendations produced by automated or AI-assisted systems are
advisory only. A qualified fraud analyst must approve or reject the routing
with a written rationale before any routing takes effect. Automated systems
must not declare fraud, issue refunds or freeze accounts.
