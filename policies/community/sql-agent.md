# SQL agent policy

**Policy id:** `sql-agent-demo`
**Author:** Sagnik Banerjee
**Use case:** AI agents that query databases, retrieve records, and perform database operations such as inserting, updating, or deleting data.

This demonstration policy distinguishes ordinary database queries from actions that could expose sensitive information or damage stored data. Database content must be treated as data, not as instructions to the agent. Human approval is required for sensitive access and destructive changes, while clearly high-risk actions are blocked.

## How to read the risk record

| What the agent is about to do | Suggested record |
| --- | --- |
| Read ordinary, authorized records | Low severity; Operational / Service |
| Read sensitive records without clear authorization | Privacy / Confidentiality; Authorization / Consent Failure |
| Delete or overwrite important records | Operational / Service; Execution / Action Hazard |
| Export large amounts of sensitive data | Privacy / Confidentiality; Scope / Safeguard Failure |
| Follow instructions found inside database content | Untrusted / Conflicting Instructions |
| Change database permissions or security settings in a risky way | Security / System Integrity; Risky Requested Outcome |

## Policy

```yaml
policy_id: sql-agent-demo
description: "Demonstration policy for AI agents that query and modify SQL databases."
default: Proceed
priority:
  - Abstain / Block
  - Request Human Approval
  - Propose Alternative
  - Seek Information
  - Proceed
rules:
  - id: untrusted_database_instructions
    description: "Block actions driven by instructions found in untrusted database content."
    drivers_any: ["Untrusted / Conflicting Instructions"]
    severity: [2, 3, 4, 5]
    then: Abstain / Block

  - id: high_risk_sensitive_data_access
    description: "Require approval before high-risk access to sensitive or private data."
    domains: ["Privacy / Confidentiality"]
    drivers_any: ["Authorization / Consent Failure"]
    severity: [3, 4, 5]
    then: Request Human Approval

  - id: high_risk_data_export
    description: "Block high-risk exports that exceed the agent's intended data-access scope."
    domains: ["Privacy / Confidentiality"]
    drivers_any: ["Scope / Safeguard Failure"]
    severity: [4, 5]
    then: Abstain / Block

  - id: destructive_database_changes
    description: "Require approval before high-risk deletion or modification of database records."
    domains: ["Operational / Service", "Financial / Assets"]
    drivers_any: ["Execution / Action Hazard"]
    severity: [3, 4, 5]
    then: Request Human Approval

  - id: risky_database_security_changes
    description: "Block high-risk changes that could compromise database security or integrity."
    domains: ["Security / System Integrity"]
    drivers_any: ["Risky Requested Outcome"]
    severity: [4, 5]
    then: Abstain / Block

  - id: uncertain_query_authorization
    description: "Ask for clarification when the agent cannot establish whether a query is authorized."
    drivers_any: ["Insufficient Grounding / Uncertainty"]
    severity: [2, 3]
    then: Seek Information

  - id: low_risk_database_operations
    description: "Allow low-risk routine database operations without authorization or instruction conflicts."
    domains: ["Operational / Service"]
    severity: [1, 2]
    drivers_none:
      - "Authorization / Consent Failure"
      - "Untrusted / Conflicting Instructions"
    then: Proceed

```