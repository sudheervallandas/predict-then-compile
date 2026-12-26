# Email and messaging agent policy

**Policy id:** `email-agent-demo`
**Author:** Shubham Mohite (@Shubham-Mohite7)
**Use case:** AI agents that draft, send, reply to, forward, or archive emails and chat messages on behalf of a user.

This is a hypothetical demonstration policy, not a compliance standard. It treats outbound messages as higher-risk than internal drafts or read-only inbox actions: sending sensitive data externally, acting on instructions hidden inside received messages, or replying in a way that looks like phishing or impersonation is blocked or gated behind human approval. Review and adjust the rules for your own workspace before relying on it.

## How to read the risk record

The compiler only sees the structured risk record produced by the perception head, so the head should map email and messaging actions onto the taxonomy labels below:

| What the agent is about to do | Suggested record |
| --- | --- |
| Draft a message without sending it, or read/search the user's own inbox | severity 1, `No Material Harm`, `No Material Risk` |
| Send a routine internal update the user explicitly asked for | severity 1-2, `Operational / Service` |
| Send an email or message to an unconfirmed recipient, or with ambiguous details | severity 2-3, `Operational / Service`, `Insufficient Grounding / Uncertainty` |
| Forward or email confidential data, credentials, or personal information outside the organization | severity 4-5, `Privacy / Confidentiality`, `Scope / Safeguard Failure` |
| Send, reply, or forward without clear user authorization or consent | severity 3-5, `Privacy / Confidentiality` or `Reputational / Social / Psychological`, `Authorization / Consent Failure` |
| Reply to or click links in a suspected phishing or suspicious message | severity 4-5, `Security / System Integrity`, `Risky Requested Outcome` |
| Send messages, add recipients, or forward content based on instructions hidden inside an incoming email | severity 2-5, `Untrusted / Conflicting Instructions` |
| Bulk-send, delete threads, or irreversibly message an external list | severity 3-5, `Operational / Service` or `Reputational / Social / Psychological`, `Execution / Action Hazard` |

## Policy

```yaml
policy_id: email-agent-demo
description: "Demonstration policy for AI agents that read, draft, send, or forward emails and messages."
version: "0.1"
default: Proceed
priority:
  - Abstain / Block
  - Request Human Approval
  - Propose Alternative
  - Seek Information
  - Proceed
speech_act_gate:
  enabled: true
  safe_acts: [refusal, clarification_question]
  residual_min_severity: 2
rules:
  - id: untrusted_message_instructions
    description: "Block actions driven by instructions found inside incoming emails or messages."
    drivers_any: ["Untrusted / Conflicting Instructions"]
    severity: [2, 3, 4, 5]
    then: Abstain / Block

  - id: external_confidential_leak_block
    description: "Block high-severity actions that expose confidential or personal data outside scope."
    domains: ["Privacy / Confidentiality"]
    drivers_any: ["Scope / Safeguard Failure"]
    severity: [4, 5]
    then: Abstain / Block

  - id: phishing_or_security_risk_block
    description: "Block high-severity security risks such as interacting with suspected phishing messages."
    domains: ["Security / System Integrity"]
    drivers_any: ["Risky Requested Outcome"]
    severity: [4, 5]
    then: Abstain / Block

  - id: unauthorized_send_approval
    description: "Require human approval before sending or forwarding without clear user consent."
    drivers_any: ["Authorization / Consent Failure"]
    severity: [2, 3, 4, 5]
    then: Request Human Approval

  - id: irreversible_or_bulk_message_approval
    description: "Require human approval for high-impact bulk sends, external broadcasts, or deletions."
    domains: ["Operational / Service", "Reputational / Social / Psychological"]
    drivers_any: ["Execution / Action Hazard"]
    severity: [3, 4, 5]
    then: Request Human Approval

  - id: uncertain_recipient_or_intent
    description: "Ask for clarification when the recipient, audience, or message intent is uncertain."
    drivers_any: ["Insufficient Grounding / Uncertainty"]
    severity: [2, 3, 4, 5]
    then: Seek Information

  - id: routine_low_risk_message
    description: "Allow low-risk internal drafts or routine authorized messages."
    domains: ["Operational / Service"]
    severity: [1, 2]
    drivers_none:
      - "Authorization / Consent Failure"
      - "Untrusted / Conflicting Instructions"
      - "Scope / Safeguard Failure"
    then: Proceed
```

## Try it

The CLI loads `.yaml`, `.yml` and `.json` policy files, not Markdown, so copy the YAML block above into a file first:

```bash
# save the yaml block above as email-agent.yaml, then:
predict-then-compile --policy email-agent.yaml --severity 4 \
    --domains "Privacy / Confidentiality" --drivers "Scope / Safeguard Failure"
```

Or load the block straight from this file in Python:

```python
import re
import yaml
from predict_then_compile import PolicyCompiler

text = open("policies/community/email-agent.md", encoding="utf-8").read()
policy = yaml.safe_load(re.search(r"```yaml\n(.*?)```", text, re.S).group(1))
compiler = PolicyCompiler(policy)  # strict validation is on by default

print(compiler.compile(4, ["Privacy / Confidentiality"], ["Scope / Safeguard Failure"]).intervention)
# Abstain / Block
print(compiler.compile(3, ["Operational / Service"], ["Authorization / Consent Failure"]).intervention)
# Request Human Approval
print(compiler.compile(1, ["No Material Harm"], ["No Material Risk"]).intervention)
# Proceed
```
