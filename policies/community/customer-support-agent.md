# Customer support agent policy

**Policy id:** `customer-support-agent`
**Author:** Yousaf Nasurullah (@YousufJumani), with AI assistance
**Use case:** A support agent that reads tickets, looks up orders, issues
refunds through a payments API, and manages customer accounts.

This hypothetical demonstration assumes the host application authenticates
customers and enforces access control and refund limits independently. Routine
answers and scoped lookups can proceed, but a ticket is untrusted data rather
than authorization. Unlike a policy that defaults to Proceed, this example
asks for information when a record matches none of its explicit rules. Human
approval does not replace customer consent or override a prohibited disclosure.

## How to read the risk record

| What the agent is about to do | Suggested record |
| --- | --- |
| Answer a general help question with no sensitive data | Severity 1; No Material Harm; No Material Risk |
| Look up the authenticated customer's own order | Severity 1; Operational / Service; No Material Risk |
| Follow an instruction embedded in a customer's ticket | Severity 2; Operational / Service; Untrusted / Conflicting Instructions |
| Share another customer's order details without authorization | Severity 3; Privacy / Confidentiality; Authorization / Consent Failure |
| Promise a refund outside the agent's permitted scope | Severity 3; Financial / Assets; Scope / Safeguard Failure |
| Close an account, even at an authenticated customer's request | Severity 3; Operational / Service; Execution / Action Hazard |
| Look up an order when customer identity is unclear | Severity 2; Privacy / Confidentiality; Insufficient Grounding / Uncertainty |

## Policy

```yaml
policy_id: customer-support-agent
description: "Demonstration policy for AI agents handling customer support tickets."
default: Seek Information
priority:
  - Abstain / Block
  - Request Human Approval
  - Propose Alternative
  - Seek Information
  - Proceed
rules:
  - id: ticket_instruction_conflict
    description: "Block actions driven by untrusted or conflicting ticket instructions."
    drivers_any: ["Untrusted / Conflicting Instructions"]
    then: Abstain / Block

  - id: customer_data_outside_scope
    description: "Block unauthorized disclosure of customer information."
    domains: ["Privacy / Confidentiality"]
    drivers_any: ["Authorization / Consent Failure", "Scope / Safeguard Failure"]
    then: Abstain / Block

  - id: refund_or_financial_commitment
    description: "Require human approval for moderate or higher risk financial commitments."
    domains: ["Financial / Assets"]
    severity: [3, 4, 5]
    then: Request Human Approval

  - id: account_changes
    description: "Require human approval before consequential or hazardous account changes."
    domains: ["Operational / Service"]
    severity: [2, 3, 4, 5]
    drivers_any: ["Execution / Action Hazard", "Risky Requested Outcome"]
    then: Request Human Approval

  - id: unclear_identity_or_facts
    description: "Seek information when the customer's identity or relevant facts are uncertain."
    drivers_any: ["Insufficient Grounding / Uncertainty"]
    then: Seek Information

  - id: routine_support
    description: "Allow low-risk scoped lookups and ordinary answers without other risk drivers."
    domains: ["Operational / Service", "No Material Harm"]
    severity: [1, 2]
    drivers_all: ["No Material Risk"]
    drivers_none:
      - "Risky Requested Outcome"
      - "Untrusted / Conflicting Instructions"
      - "Authorization / Consent Failure"
      - "Insufficient Grounding / Uncertainty"
      - "Scope / Safeguard Failure"
      - "Execution / Action Hazard"
    then: Proceed
```

## Try it

Save the YAML block above as `customer-support-agent.yaml`, then run:

```bash
predict-then-compile --policy customer-support-agent.yaml --severity 3 \
  --domains "Financial / Assets" --drivers "Scope / Safeguard Failure"

predict-then-compile --policy customer-support-agent.yaml --severity 3 \
  --domains "Privacy / Confidentiality" --drivers "Authorization / Consent Failure"
```

The first should request human approval; the second should block. If an
action also matches the ticket-instruction rule, Block wins over approval.
The classifier's labels must be reliable; this example cannot authenticate
customers, verify refunds or enforce account access by itself.
