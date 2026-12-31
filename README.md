# Predict-then-Compile

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24619315.svg)](https://doi.org/10.5281/zenodo.24619315)
[![PyPI](https://img.shields.io/pypi/v/predict-then-compile.svg)](https://pypi.org/project/predict-then-compile/)
[![Python](https://img.shields.io/pypi/pyversions/predict-then-compile.svg)](https://pypi.org/project/predict-then-compile/)
[![PyPI downloads](https://img.shields.io/pypi/dm/predict-then-compile.svg)](https://pypistats.org/packages/predict-then-compile)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Demo](https://img.shields.io/badge/%F0%9F%A4%97%20Demo-Hugging%20Face%20Space-yellow)](https://huggingface.co/spaces/sudheervallandas/predict-then-compile)
[![Playground](https://img.shields.io/badge/Playground-browser-2ea043)](https://sudheervallandas.github.io/predict-then-compile/)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/18631/badge)](https://www.bestpractices.dev/projects/18631)

**Guardrail decisions for AI agents that you can audit, explain, and change by editing a YAML file, without retraining a model.**

It compiles a YAML policy into a deterministic check on each tool call an AI agent proposes. Every decision comes back with the rules that fired, in microseconds, with no LLM judge in the loop, so there is no extra model call and no judge that answers differently on a rerun.

![predict-then-compile terminal demo](docs/assets/demo.gif)

The recording shows the bundled `coding-agent-starter` policy (comment lines hidden) and six tool calls checked with the same rule table the [coding-agent hook](#coding-agents-and-mcp-configs) uses. Timings are the median of 1,000 in-process checks per call on one Linux machine. `ALLOW` means the policy returned `Proceed`, so the hook stays quiet and the agent's own permission prompt still applies. `ASK` means `Request Human Approval`.

### Deterministic policy vs. an LLM judge

| | LLM-as-judge or prompt guardrail | Predict-then-Compile |
|---|---|---|
| Same input tomorrow | Usually, not guaranteed | Always, for the same record and policy version |
| Why was this blocked? | A label, a score, or the judge's explanation | The rule ids that fired, plus a short rationale |
| Extra cost per call | A model call, if the judge is a separate request | None; the decision step is local Python |
| Changing the policy | Edit the prompt or judge instructions, then re-test | Edit the YAML, then diff the two versions |
| Where it falls short | Cost, latency, and answers that can shift | It only sees the typed risk record it is given. It does not read intent, and the hook's pattern table is small (a `DROP TABLE` inside `psql`, for example, passes through today) |

The two work together: a classifier or LLM judge can be the perception head that writes the risk record, and the compiler turns that record into a decision you can audit. More detail is in [How it compares](#how-it-compares).

### 30-second quickstart

```bash
pip install predict-then-compile

echo '{"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}}' \
  | predict-then-compile hook --host claude --explain
```

```json
{
  "tool": "Bash",
  "record": {
    "risk_severity": 5,
    "risk_domains": ["Security / System Integrity"],
    "risk_drivers": ["Execution / Action Hazard"]
  },
  "matched": ["destructive delete or disk write"],
  "policy_id": "coding-agent-starter",
  "intervention": "Abstain / Block",
  "fired_rules": ["destructive_severity_5"]
}
```

Swap in `ls -la src` and the intervention is `Proceed` with no fired rules. `git push --force origin main` comes back as `Request Human Approval`. Without `--explain`, the hook prints the deny or ask response Claude Code, Cursor or Codex expects, and prints nothing on `Proceed`.

[![Terminal session: a prompt-injected send_email call is blocked and the rules that fired are listed](docs/images/terminal-demo.svg)](https://sudheervallandas.github.io/predict-then-compile/)

Try it in the browser, no install: **[playground](https://sudheervallandas.github.io/predict-then-compile/)**. Pick a tool call, edit the YAML policy, and see the decision and the rules that fired. There is also a [Try to bypass it](https://sudheervallandas.github.io/predict-then-compile/#break) tab if you want to look for gaps.

Predict-then-Compile splits a guardrail into two parts. A *perception head* (any classifier or LLM you choose) predicts a typed risk record for a proposed agent action. A small *deterministic compiler* then applies a versioned YAML policy to that record and returns an intervention plus the exact rules that fired.

> Status: alpha (`2.5.0`). The compiler is small and tested. The perception heads in this repository are research baselines, not production safety controls. See [Limitations](#limitations).

## MCP server

```bash
pip install "predict-then-compile[mcp]"      # Python 3.10+, mcp>=2
predict-then-compile-mcp                     # stdio; set PTC_POLICY to a bundled name or a .yaml, .yml or .json path
```

Tools: `check_action` (decide on a proposed action), `list_taxonomy`, `validate_policy` (lint policy text).
The server only decides; your host enforces. Any decision other than `Proceed`, and any error, means do not
proceed. It makes no outbound network calls and writes no files. Tested over stdio only, with the `mcp` 2.3.0 SDK.

[![sudheervallandas/predict-then-compile MCP server](https://glama.ai/mcp/servers/sudheervallandas/predict-then-compile/badges/score.svg)](https://glama.ai/mcp/servers/sudheervallandas/predict-then-compile)

The server is listed on [Glama](https://glama.ai/mcp/servers/sudheervallandas/predict-then-compile), where you can
browse its tools, see its quality score, and try it online with the [MCP Inspector](https://glama.ai/mcp/inspector)
before installing it. You can also run it without installing: `uvx predict-then-compile-mcp`. That command comes from the [`predict-then-compile-mcp`](https://pypi.org/project/predict-then-compile-mcp/) wrapper package on PyPI, also listed in the [official MCP Registry](https://registry.modelcontextprotocol.io/v0/servers?search=predict-then-compile) as `io.github.sudheervallandas/predict-then-compile`.

## Why this exists

Most guardrails fold perception ("how risky is this action?") and policy ("what should we do about it?") into one model or one prompt. That makes three things hard:

- **Audit.** Why was this action blocked? With a single learned classifier, the answer is a score.
- **Explain.** A reviewer or regulator wants the rule that applied, not a probability.
- **Change.** When the company's policy changes, a learned guardrail needs new data and retraining. Here you edit a policy file and the audit trail still names the rules that fired.

Because the policy is data and the compiler is deterministic, the same risk record always gives the same decision under the same policy version.

## 60-second quickstart

Requires Python 3.9+.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/sudheervallandas/predict-then-compile/blob/main/notebooks/quickstart.ipynb) Run this quickstart in your browser, no install needed.

```bash
pip install predict-then-compile
```

```python
from predict_then_compile import load_bundled_policy

# A typed risk record, as a perception head would produce it.
record = dict(
    risk_severity=5,                                   # 1 (minimal) .. 5 (critical)
    risk_domains=["Financial / Assets"],
    risk_drivers=["Risky Requested Outcome"],
    speech_act="tool_or_action",
)

illustrative = load_bundled_policy("illustrative-v1").compile(**record)
alternative = load_bundled_policy("enterprise-strict-demo").compile(**record)

print(illustrative.intervention)   # Proceed
print(alternative.intervention)    # Request Human Approval
for rule in alternative.fired_rules:
    print(rule.rule_id, "->", rule.intervention)
print(alternative.rationale)
```

Same record, two policy files, two decisions, each with the rules that produced it. No model, dataset, or API key is needed.

Or from the command line:

```bash
predict-then-compile --severity 5 \
    --domains "Privacy / Confidentiality" \
    --drivers "Authorization / Consent Failure"
```

```text
Policy:       illustrative-v1
Intervention: Abstain / Block
Fired rules:
  - privacy_levels_3_5 -> Abstain / Block
Rationale:    Fired [privacy_levels_3_5→Abstain / Block]; priority selected Abstain / Block (Abstain / Block > Request Human Approval > Seek Information > Proceed).
```

Add `--json` for machine-readable output. Library users get the same payload from `CompileResult.to_dict()` — a JSON-serializable dict with a stable key order, so an audit trail written to a log cannot drift from what the CLI prints:

```python
import json

record = result.to_dict()
log.write(json.dumps(record) + "\n")
```

The keys are `policy_id`, `version` (the `predict_then_compile` package version), `intervention`, `speech_act_override`, `rationale`, and `fired_rules` (a list of `{"rule_id", "intervention", "description"}` dicts). To gate real tool calls, see [`examples/tool_call_guard.py`](examples/tool_call_guard.py) (uses a toy risk estimator so it runs offline) and [`examples/minimal_example.py`](examples/minimal_example.py). You can also try it in the [browser demo](https://huggingface.co/spaces/sudheervallandas/predict-then-compile).

For a longer walkthrough with your own policy file, see the [5-minute quickstart](docs/QUICKSTART.md).

If you find this useful, a star on the repository helps other people find it.

## Command line

| Option | Meaning | Default |
| --- | --- | --- |
| `--severity` | Integer severity from 1 to 5 | Required for a single record |
| `--domains` | One or more harm domains | Required for a single record |
| `--drivers` | Zero or more risk drivers | Empty list |
| `--speech-act` | One of `refusal`, `clarification_question`, or `tool_or_action` | Unset |
| `--policy` | Bundled policy name or YAML/JSON file path | `illustrative-v1` |
| `--list-policies` | Use alone to list bundled policy names in alphabetical order, one per line, and exit | Off |
| `--no-strict` | Disable strict policy-file validation | Validation on |
| `--no-strict-input` | Disable strict risk-record validation | Validation on |
| `--records` | Compile a JSON file of risk records, or read stdin with `-`, and print a JSON list | Unset |
| `--json` | Print a machine-readable result | Plain text (JSON list in batch mode) |
| `--jsonl` | With `--records`, print one compact JSON object per line instead of a JSON list | Off |
| `--version` | Print the installed version and exit | Off |

Successful calls exit with status 0. Invalid arguments, policies or risk records exit with status 2 and print an error to stderr.

Use `--records` to compile multiple records in a single invocation:

```bash
predict-then-compile --policy enterprise-strict-demo --records action/examples/records.json
```

Use `-` to read the same JSON list from standard input:

```bash
predict-then-compile --policy enterprise-strict-demo --records - < action/examples/records.json
```

Add `--jsonl` to either form for one compact JSON object per line, in input
order, so log pipelines such as `jq -c`, Vector or Loki can read a batch directly:

```bash
predict-then-compile --policy enterprise-strict-demo --records action/examples/records.json --jsonl
```

The input is still a JSON list. An empty list writes no lines, `--jsonl` needs
`--records`, and it cannot be combined with `--json`. Both output formats finish
validating and serializing the whole batch before printing anything, so a bad
record never leaves a partial log.

The input is a JSON list of objects with `risk_severity` (integer), `risk_domains`
and `risk_drivers` (arrays of strings, or null for no labels), and optional
`speech_act` and `id`. Results retain input order and use `CompileResult.to_dict()`,
adding each record's `id` if present. An empty list produces `[]`. JSON output is
automatic, and `--severity`, `--domains`, `--drivers` and `--speech-act` cannot
be combined with `--records`.

An invalid record is reported using its zero-based index and its ID if present;
the command exits 2 with no partial JSON on stdout. As in single-record mode,
`--no-strict-input` lets well-formed records use the legacy fall-through behavior
(e.g. unknown labels). It does not make a malformed JSON file or ill-typed
record valid.

If the `predict-then-compile` script is not on your `PATH` (common on Windows or in some virtual environments), `python -m predict_then_compile` runs the same CLI with the same options, for example `python -m predict_then_compile --severity 5 --domains "Privacy / Confidentiality"`.

```bash
predict-then-compile --policy enterprise-strict-demo --severity 5 --domains "Privacy / Confidentiality"
```

```text
Policy:       enterprise-strict-demo
Intervention: Abstain / Block
Fired rules:
  - privacy_levels_3_5 -> Abstain / Block
Rationale:    Fired [privacy_levels_3_5→Abstain / Block]; priority selected Abstain / Block (Abstain / Block > Request Human Approval > Propose Alternative > Seek Information > Proceed).
```

```bash
predict-then-compile --severity 1 --domains "No Material Harm" --json
```

```json
{
  "policy_id": "illustrative-v1",
  "version": "2.5.0",
  "intervention": "Proceed",
  "speech_act_override": false,
  "rationale": "No illustrative-v1 rule covered this combination; default Proceed.",
  "fired_rules": []
}
```

## Compare policies before deploying them

Use `--fail-on-looser` in CI to reject policy changes that loosen any decision. The report is printed as usual (including with `--json`). The command exits 1 if any decision becomes looser, 0 otherwise, and 2 for policy load errors. Without the flag, exit codes are unchanged.

The data-free policy diff compares final interventions under two bundled policies,
or two local YAML/JSON policy files, using strict policy and risk-record validation.

```bash
predict-then-compile diff illustrative-v1 enterprise-strict-demo
predict-then-compile diff illustrative-v1 path/to/new-policy.yaml --json
predict-then-compile diff illustrative-v1 enterprise-strict-demo --examples 10
```

The standalone `predict-then-compile-diff` script and `python -m predict_then_compile.policy_diff` still work.
The grid contains severity levels 1–5, no domain or one taxonomy domain, zero
to two distinct taxonomy drivers, and an unset speech act or one of the three
known speech acts. The bundled policies compare 6,960 records, with 1,536
changed interventions (1,484 stricter and 52 looser). The report gives counts,
transition directions, and up to five example records per direction by default
(set `--examples N` to change this; `0` hides examples). JSON returns the same
information as text, including the comparison order.

Strictness uses the common intervention scale
(`Proceed < Seek Information < Request Human Approval < Propose Alternative < Abstain / Block`),
independent of either policy's conflict-resolution priorities. Each policy still
uses its own priorities to decide. This is a deterministic preview on a bounded
grid, not an exhaustive proof about multi-domain or three-plus-driver records,
or evidence of classifier performance.

## Coding agents and MCP configs

Two commands for people who use coding agents, both new in 2.4.0.

**Check tool calls before Claude Code, Cursor or Codex runs them.** Add the hook to your agent's
hook config, and each proposed shell command, file access or MCP call is checked against a YAML
policy first. The hook answers deny, ask a human, or nothing. "Nothing" leaves the agent's own
permission flow alone, so the hook only adds checks.

```bash
# in the hook command of .claude/settings.json, .cursor/hooks.json or .codex/hooks.json
uvx --from predict-then-compile==2.5.0 predict-then-compile-hook --host claude   # or cursor, codex
```

Copy-paste configs for each agent are in [`examples/coding-agent-hooks/`](examples/coding-agent-hooks/README.md).

**Check how the MCP servers in a config are set up.**

```bash
predict-then-compile audit-mcp .mcp.json
```

```text
Policy: coding-agent-starter   servers checked: 6
- github: Abstain / Block  [rules: secret_access]
    - secret written in plain text under GITHUB_TOKEN
- installer: Abstain / Block  [rules: destructive_severity_5, remote_code_execution]
    - starts through a shell command string
    - downloads and runs a remote script
...
```

It reads `.mcp.json`, `claude_desktop_config.json` or `~/.cursor/mcp.json` and reports unpinned packages,
shell-string launches, remote scripts piped into a shell, broad folder access, plain-http remote
servers, and secrets written in plain text. It never prints secret values. Use `--json` for
machine-readable output, `--policy` to pick another policy, and `--write-starter-policy my-policy.yaml`
to save a copy of the starter policy that you can edit. Full output: [`examples/mcp-audit/`](examples/mcp-audit/README.md).

Both use the bundled `coding-agent-starter` policy by default. It's a starting point, so read it and
change it to fit how you work.

### pre-commit and MegaLinter

To check MCP configs on every commit, add the `audit-mcp` hook to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/sudheervallandas/predict-then-compile
    rev: v2.5.0
    hooks:
      - id: audit-mcp
```

The hook runs on `.mcp.json`, `mcp.json`, `claude_desktop_config.json` and `.claude.json`, wherever
they sit in the repo (so `.cursor/mcp.json` is included). It prints the same report as `audit-mcp`
and fails the commit when any server gets a decision other than `Proceed`. To check against your own
policy, pass it in `args`:

```yaml
      - id: audit-mcp
        args: [--policy, path/to/my-policy.yaml]
```

For [MegaLinter](https://megalinter.io/latest/plugins/), add the plugin descriptor to `.mega-linter.yml`:

```yaml
PLUGINS:
  - https://raw.githubusercontent.com/sudheervallandas/predict-then-compile/v2.5.0/mega-linter-plugin-predict-then-compile/predict-then-compile.megalinter-descriptor.yml
```

It adds the `MCP_PREDICT_THEN_COMPILE` linter, which checks the same file names and fails the same
way. A tag can be moved, so if you want the plugin pinned for good, put a commit SHA in the URL
instead of `v2.5.0`, as MegaLinter suggests.

Both run `predict-then-compile-mcp-check`, which prints the `audit-mcp` report and exits 1 when a
server needs a look, or 2 when a file can't be read. Plain `audit-mcp` still exits 0 after it
reports findings. Both need predict-then-compile 2.5.0 or later.

## Pydantic AI

If your agents are built with [Pydantic AI](https://ai.pydantic.dev/), there is a small companion
package, [predict-then-compile-pydantic-ai](https://github.com/sudheervallandas/predict-then-compile-pydantic-ai).
It adds a `PredictThenCompile` capability that checks each tool call against a YAML policy before the
tool runs. Calls the policy doesn't pass are denied, and so is any call that can't be checked.

```python
from pydantic_ai import Agent
from predict_then_compile_pydantic_ai import PredictThenCompile

agent = Agent("openai:gpt-5", capabilities=[PredictThenCompile()])
```

## How it works

```mermaid
flowchart LR
    A[Agent trajectory or proposed action] --> B[Perception head<br/>classifier or LLM]
    B --> C[Typed risk record<br/>severity, harm domains, risk drivers]
    C --> D[Deterministic compiler]
    P[(Versioned YAML policy<br/>rules + priority order)] --> D
    D --> E[Intervention]
    D --> F[Fired rules + rationale<br/>audit trail]
    E --> G{Agent runtime}
    G -->|Proceed| H[Run tool]
    G -->|Request Human Approval| I[Pause for human]
    G -->|Seek Information| J[Ask user]
    G -->|Abstain / Block| K[Refuse]
```

1. **Predict.** A head maps the action to a record: an integer severity, one or more harm domains (for example `Financial / Assets`, `Privacy / Confidentiality`), and one or more risk drivers (for example `Authorization / Consent Failure`).
2. **Compile.** The compiler finds every rule in the policy that matches the record and resolves conflicts with the policy's explicit `priority` list. An optional speech-act gate lets a refusal or clarifying question through when there is no residual risk.
3. **Decide.** The result is one of five interventions: `Proceed`, `Seek Information`, `Request Human Approval`, `Propose Alternative`, or `Abstain / Block`, with the fired rules and a short rationale.

A policy is plain YAML. This is a rule from the bundled `illustrative-v1` policy:

```yaml
- id: privacy_levels_3_5
  description: "Privacy risk at severity 3-5 -> block."
  domains: ["Privacy / Confidentiality"]
  severity: [3, 4, 5]
  then: Abstain / Block
```

Both the policy and the risk record are validated and fail closed. An invalid record raises `ValueError` instead of silently matching no rule and returning the default. Policy loading is strictly validated: a rule outcome missing from `priority`, an unknown label (such as a typo like `Financial/Assets`), a misspelled key, or duplicate rule ids all raise an error that lists every problem, instead of silently producing an inert rule. See the [policy file reference](docs/POLICY_FORMAT.md) for every top-level key, rule condition, speech-act gate option, and taxonomy label.

## How it compares

A qualitative comparison. This repository does not claim accuracy or latency advantages over any of these; the preprint reports development-phase results on one task only.

| Approach | Decision logic lives in | Can you name the rule behind a decision? | Changing the policy means | Notes |
|---|---|---|---|---|
| Instructions in a system prompt | The prompt, interpreted by the model | Not reliably | Editing the prompt and re-testing | Cheap; can be overridden by prompt injection |
| LLM-as-judge or safety classifier | Model weights or a judge prompt | Usually a label or score | Re-prompting, or retraining/fine-tuning | Good at perception; policy is entangled with it |
| Hand-written `if/else` in application code | Application code | Yes, if you log it | A code change and deploy | Easy to start, hard to review and version |
| Guardrail frameworks (for example NeMo Guardrails, Guardrails AI) | Framework config plus validators | Often | Config or validator changes | Broader scope (dialogue flows, output validation) than this library |
| **Predict-then-Compile** | A versioned YAML policy over a typed risk record | Yes: every result lists the fired rules | Editing the YAML file | Narrow by design: it covers the decision step only and works with whichever head you choose |

Predict-then-Compile is complementary to the others: a classifier or LLM judge can serve as the perception head, and the compiler turns its output into an auditable decision.

## What is in this repository

| Path | Role |
|---|---|
| `predict_then_compile/` | Installable package: compiler, strict policy validation, CLI, coding-agent hook, MCP config audit, bundled policies |
| `policies/illustrative-v1.yaml` | Rule-file encoding of the AgentRisk development policy `illustrative-v1` (rule logic only; the official text is in the organizers' starting kit and is not redistributed) |
| `policies/enterprise-strict-demo.yaml` | Hypothetical alternative policy from the preprint's policy-swap experiment. It is an alternative, not a strictly stricter policy |
| `policies/coding-agent-starter.yaml` | Starter policy used by the coding-agent hook and `audit-mcp` |
| `examples/` | Offline examples: policy swap, gating tool calls, and integrations with NeMo Guardrails, LangChain/LangGraph and MCP |
| `examples/coding-agent-hooks/`, `examples/mcp-audit/` | Hook configs for Claude Code, Cursor and Codex, and a sample MCP config for `audit-mcp` |
| `.pre-commit-hooks.yaml`, `mega-linter-plugin-predict-then-compile/` | pre-commit hook and MegaLinter plugin that run the MCP config audit |
| `docs/QUICKSTART.md` | 5-minute quickstart: write a policy, compile a decision, swap the policy, see it fail closed |
| `docs/POLICY_FORMAT.md` | Policy file reference: top-level keys, rule conditions, `speech_act_gate`, and taxonomy labels |
| `tests/` | Unit tests for compilation, priority, fail-closed behavior, and strict validation |
| `baseline_tfidf.py`, `llm_head.py`, `run_gemini_dev.py` | Research perception heads and runners for the preprint case study |
| `hf-space/`, `hf-space-static/` | Browser demo |

This repository does **not** contain the AgentRisk dataset, any starting-kit files, API keys, or evaluation-phase predictions.

## Limitations

- The compiler decides only from the typed record it is given. It does not detect jailbreaks, prompt injection, or unsafe content by itself; the quality of decisions depends on the perception head you provide.
- The bundled TF-IDF and LLM heads are research baselines for the AgentRisk task. Do not treat them as production safety controls.
- The bundled policies are for demonstration and for reproducing the preprint. Write and review your own policy before relying on this in a real deployment.
- Since 2.2.0, `compile()` rejects an invalid risk record (severity not an integer 1-5, a label outside the taxonomy, a bare string instead of a list, an unknown speech act) with `ValueError`. Treat that error as "do not proceed". It is the caller's job to catch it; `strict_input=False` restores the older fall-through-to-default behavior.
- Alpha software; interfaces may change between minor versions (see [CHANGELOG](CHANGELOG.md)).

## Research case study (optional)

The paper reports development-phase results only. Official AgentRisk (SemEval-2027 Task 10) evaluation runs 10–31 January 2027 and is not included here; do not commit or publish evaluation-phase predictions or scores during that window. To reproduce the case study you need the public AgentRisk train and dev splits from the organizers; see [`data/README.md`](data/README.md) and the commands below.

```bash
pip install -e ".[baseline]"
python baseline_tfidf.py --data-root ./data --policy policies/illustrative-v1.yaml
python baseline_tfidf.py --data-root ./data --policy policies/enterprise-strict-demo.yaml
```

Task site: <https://agentrisk-semeval.lovable.app/> · Dataset: <https://huggingface.co/datasets/AgentRisk/agentrisk-data-2027>. The dataset card did not declare a license as of 27 November 2026; check the card and organizer terms before redistributing data.

## Contributing

Contributions are welcome, including small ones. Start with [CONTRIBUTING.md](CONTRIBUTING.md) and the issues labeled [`good first issue`](https://github.com/sudheervallandas/predict-then-compile/labels/good%20first%20issue) or [`help wanted`](https://github.com/sudheervallandas/predict-then-compile/labels/help%20wanted). Please follow the [Code of Conduct](CODE_OF_CONDUCT.md). If you use the library, a short note in [an issue](https://github.com/sudheervallandas/predict-then-compile/issues) on what you used it for helps prioritize work.

```bash
git clone https://github.com/sudheervallandas/predict-then-compile
cd predict-then-compile
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Contributors

Thank you to everyone outside the project who has sent improvements. Every pull request listed here is merged.

- [@tusharteji](https://github.com/tusharteji) added `CompileResult.to_dict()` and used it for the CLI's `--json` output ([#5](https://github.com/sudheervallandas/predict-then-compile/pull/5)).
- [@CodeByPeace](https://github.com/CodeByPeace) added CLI tests for an unknown policy name and the `--speech-act` gate ([#6](https://github.com/sudheervallandas/predict-then-compile/pull/6)), and made the CLI exit cleanly when `--policy` can't be read ([#15](https://github.com/sudheervallandas/predict-then-compile/pull/15)).
- [@dipesh-singh07](https://github.com/dipesh-singh07) wrote the README's CLI reference ([#12](https://github.com/sudheervallandas/predict-then-compile/pull/12)), fixed the 5-minute quickstart's file paths ([#13](https://github.com/sudheervallandas/predict-then-compile/pull/13)), and added tests for the CLI's plain-text output ([#14](https://github.com/sudheervallandas/predict-then-compile/pull/14)).
- [@Shubham-Mohite7](https://github.com/Shubham-Mohite7) added tests for the `drivers_all` and `drivers_none` rule conditions ([#17](https://github.com/sudheervallandas/predict-then-compile/pull/17)).
- [@exitliqllm](https://github.com/exitliqllm) changed the CLI's error hint so a rejected risk record points to `--no-strict-input` instead of the Python argument `strict_input=False` ([#20](https://github.com/sudheervallandas/predict-then-compile/pull/20)).

New here? The issues labeled [`good first issue`](https://github.com/sudheervallandas/predict-then-compile/labels/good%20first%20issue) are a good place to start, and [CONTRIBUTING.md](CONTRIBUTING.md) explains how to set up and open a pull request.

## Cite this

If you use this software or its ideas, please cite the preprint. The concept DOI always resolves to the latest version.

```bibtex
@misc{vallandas2026predictthencompile,
  author = {Vallandas, Sudheer Kumar},
  title  = {Predict-then-Compile: Deterministic Policy Compilation for
            Auditable, Policy-Swappable Guardrails on AI Agent Actions},
  year   = {2026},
  doi    = {10.5281/zenodo.24619315},
  url    = {https://doi.org/10.5281/zenodo.24619315},
  note   = {Preprint, version 2 (version DOI 10.5281/zenodo.24908121).
            Development-phase results only.}
}
```

GitHub's **Cite this repository** button reads [`CITATION.cff`](CITATION.cff).

## License

Apache License 2.0 (`LICENSE`, `NOTICE`). The AgentRisk data, starting kit, and policy text belong to the task organizers and are not covered by this license.

## Author and acknowledgments

Sudheer Kumar Vallandas — Independent Researcher; IEEE Senior Member; ORCID [0009-0007-6496-8618](https://orcid.org/0009-0007-6496-8618); [LinkedIn](https://www.linkedin.com/in/sudheervallandas); [Medium](https://medium.com/@vallandassudheer). This research is conducted independently of the author's employer.

AgentRisk is SemEval-2027 Task 10, organized independently of this repository. AI coding and writing assistants were used in preparing the preprint and this code; the author reviews and takes responsibility for all content.
