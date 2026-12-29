# Changelog

All notable changes to this project are documented in this file.

## [Unreleased]

- Add `predict-then-compile --list-policies` to list bundled policy names without a risk record (#93).
- Accept `--records -` to compile a JSON list of risk records from stdin (#90).
- Strict policy validation now rejects empty list and dictionary defaults instead of silently treating them as `Proceed`. Unhashable policy values produce clear validation errors, while MCP `validate_policy` preserves the existing `TypeError` behaviour for non-iterable `safe_acts` values such as `5` (#64).
- Add `--fail-on-looser` to policy diff for CI enforcement.

- Show `predict-then-compile diff` in the README policy diff examples (#82).
- Add `--examples N` to `predict-then-compile diff` to set how many example records are shown per direction (`0` hides examples), and expose the same `examples` option on `policy_diff()` (#86).
- Reject duplicate JSON keys, missing required fields and unknown fields in GitHub Action records (#77).
- Expose `predict-then-compile diff` as a CLI subcommand alongside `predict-then-compile-diff` (#75).

- Both MCP servers now include `speech_acts` in `list_taxonomy` so clients can
  discover the accepted labels for `check_action` (#71).

- `audit-mcp` now flags shell command strings passed with `-c` or `-lc` even when
  the shell is specified by path, such as `/bin/sh` or `/usr/bin/bash` (#68).

- Reject duplicate example IDs in the local Subtask 3 JSONL scorer with the
  offending ID and line number, rather than silently replacing a row.

- Add a community policy pack for customer support agents with ticket, order,
  refund and account scenarios (#67).

- Strict validation rejects `severity: []` because the rule can never match. Omit
  `severity` to match every level; `strict=False` retains legacy behavior (#58).

- Add `--records PATH` to compile a JSON list of risk records in one CLI call, returning
  the audit payloads in input order with optional IDs. Invalid records report their index
  and ID and produce no partial output (#52).

- Add `predict-then-compile-diff` to preview stricter and looser intervention changes between
  two strictly validated policies on a deterministic, data-free risk grid (#51).

- Strict YAML/JSON policy loading and MCP `validate_policy` reject repeated mapping keys
  with their location, rather than silently keeping the last value. `strict=False` keeps
  legacy behavior (#37).

- Both MCP servers now accept `.json` file paths in `PTC_POLICY` (#34).
- Strict validation rejects non-boolean `speech_act_gate.enabled` values, including quoted
  `"false"` and integers, instead of silently enabling the gate. Missing/null values stay off
  and `strict=False` retains legacy coercion (#47).
- Strict validation now rejects a `speech_act_gate.residual_min_severity` that is not an integer
  from 1 to 5. Before, `[2]` crashed with a traceback, and values such as `2.5`, `true` or `0`
  loaded with a different threshold than the file says. With `strict=False`, a value that can't be
  read as a number is now a `ValueError` that names the setting.
- Document `python -m predict_then_compile` as an equivalent of the `predict-then-compile` command, and link the `predict-then-compile-mcp` wrapper package on PyPI from the README's MCP server section.
- Add an offline CrewAI example, `examples/crewai-hooks/`, that gates tool calls with a
  before-tool-call hook and blocks on errors (#59).

- Strict validation now rejects a rule `id` that is present, non-null and not a string
  (list, mapping, integer, float or boolean) as a named problem, instead of crashing
  with `TypeError: unhashable type` or loading an odd audit-trail name. Missing/null
  ids still mean "unnamed" and `strict=False` is unchanged (#61).

## [2.4.0] — 2026-12-22

- Add a coding-agent hook: `predict-then-compile hook --host claude|cursor|codex` (also installed
  as `predict-then-compile-hook`). It reads a hook event on stdin, turns the proposed shell
  command, file path or MCP tool call into a risk record, applies a policy, and answers in the
  agent's format: deny, ask, or no decision. With no decision the agent's own permission flow
  applies, so the hook only adds checks. Codex `PreToolUse` and Cursor `beforeReadFile` can't
  ask, so there an "ask" becomes a deny. If the hook can't read its input or policy, it asks
  in Claude Code and denies in Codex and Cursor, instead of staying silent. `--explain` prints the
  risk record and the rules that fired. Copy-paste configs are in `examples/coding-agent-hooks/`.
- Add `predict-then-compile audit-mcp`, which checks how the servers in an MCP client config
  (`.mcp.json`, `claude_desktop_config.json`, `~/.cursor/mcp.json`) are set up and prints the
  decision, fired rules and notes for each server. It never prints secret values.
  `--write-starter-policy PATH` saves a copy of the starter policy to edit. Sample config and
  output are in `examples/mcp-audit/`.
- Add the bundled `coding-agent-starter` policy, the default for the hook and `audit-mcp`.
- Add the Glama listing badge and link to the MCP server section of the README.

Changes since 2.3.0:

- The CLI now reports `Policy file not found` when `--policy` looks like a missing file path, instead of `Unknown bundled policy`.

- When rejecting a risk record, the CLI now suggests `--no-strict-input` instead of
  the Python argument `strict_input=False`.
- MCP `check_action` now includes `version`, `speech_act_override` and each fired
  rule's `description`, matching CLI `--json` while retaining `proceed`.

## [2.3.0] — 2026-12-11

- Add `predict-then-compile-mcp`, an MCP server (stdio) with three tools: `check_action`
  (typed risk record in, intervention + fired rules + rationale out), `list_taxonomy`, and
  `validate_policy` (lint a policy file's text before deploying it). Install with
  `pip install "predict-then-compile[mcp]"` (needs Python 3.10+ and the `mcp>=2` SDK).
  Tests in `tests/test_mcp_server.py` (skipped when `mcp` is not installed).

## [2.2.0] — 2026-12-08

Risk records fail closed, correct audit rationale, and project scaffolding.

- **Behaviour change.** `PolicyCompiler.compile()` now validates the risk record by
  default (`strict_input=True`) and raises `ValueError` listing every problem when
  the severity is not an integer from 1 to 5, a harm domain or risk driver is
  outside the taxonomy, domains or drivers are not a list, or the speech act is
  unknown. Before, such a record matched no rule and silently resolved to the
  policy default (usually `Proceed`). Treat the error as "do not proceed". Opt out
  with `PolicyCompiler(..., strict_input=False)` or the CLI flag `--no-strict-input`.
  Empty lists and `None` for domains and drivers are still valid. `oracle()` (gold
  labels in research runs) keeps the previous behaviour. New public helper
  `record_problems()`.
- Fix `CompileResult.rationale` always naming `illustrative-v1`; it now names the
  active policy (also in the speech-act-gate message).
- Fix `llm_head.postprocess_prediction` raising `TypeError` when the model output
  has no `risk_severity` (or it is `None`, a boolean, or not a number). It now raises
  `ValueError` with a clear message.
- The CLI prints invalid-record errors to stderr and exits with status 2.
- Add tests: `tests/test_input_validation.py`, `tests/test_llm_head.py`, a rationale
  regression test.
- Add `py.typed`, `examples/tool_call_guard.py`, `CONTRIBUTING.md`,
  `CODE_OF_CONDUCT.md`, GitHub issue and pull-request templates, and a CI workflow
  (Python 3.9 to 3.13, wheel build and clean install).
- Rewrite the README (quickstart, architecture diagram, comparison, limitations,
  citation). Add `Changelog` and `Demo` project URLs and more keywords.
- No change to compile results for valid records.

## [2.1.0] — 2026-12-08

Fail-closed validation of policy files.

Version 2.0.0 rejected a rule outcome missing from the `priority` list, but a
broader class of policy-file mistakes still loaded silently and changed what the
policy did. A benchmark of malformed policy files built on top of this package
found eight such cases that 2.0.0 accepted. `PolicyCompiler` now rejects all of
them by default.

- Add strict validation, on by default (`PolicyCompiler(policy, strict=True)`,
  `PolicyCompiler.from_file(path, strict=True)`, `load_bundled_policy(name, strict=True)`).
  Loading raises `ValueError` listing every problem found. It rejects:
  - a label name that is not in the taxonomy (for example `Financial/Assets`),
    which made the rule inert, so matching records fell to the default;
  - severity levels outside 1-5, or severity that is not a list of integers
    (for example `"4-5"`), which made the rule inert or crashed later;
  - a condition written as a bare string instead of a list;
  - a misspelled top-level key (`priorty`) or rule key (`serverity`), which
    silently dropped the setting (the stated priority was replaced by the
    built-in order, or the rule lost its severity condition);
  - duplicate rule ids;
  - unknown speech acts or unknown keys in `speech_act_gate`;
  - wrong container types (`rules`, `priority`, `speech_act_gate`).
- Opt out with `strict=False` (Python) or `--no-strict` (CLI) to keep the 2.0.x
  behaviour for a legacy file. Valid policies, including both bundled policies,
  load and decide exactly as before.
- Invalid YAML or JSON in a policy file now raises `ValueError` with the file
  path instead of a parser-specific exception.
- The CLI prints load errors to stderr and exits with status 2.
- Add `tests/test_strict_validation.py`.
- No change to compile results for valid policies.

## [2.0.0] — 2026-12-07

Code release aligned with version 2 of the preprint
(concept DOI [10.5281/zenodo.24619315](https://doi.org/10.5281/zenodo.24619315),
v2 DOI [10.5281/zenodo.24908121](https://doi.org/10.5281/zenodo.24908121)).

- Fail closed when a rule outcome is missing from the policy `priority` list:
  loading raises `ValueError`, and a runtime backstop returns
  Abstain / Block instead of the default.
- Add unit tests for that behaviour (`tests/test_policy_compiler.py`).
- Cite the concept DOI `10.5281/zenodo.24619315` in `CITATION.cff`, the README
  "Cite this" section, and the DOI badge (previously the v1 version DOI
  `10.5281/zenodo.24619316`).
- Describe `enterprise-strict-demo` as an alternative policy rather than a
  "stricter" one, matching the preprint v2 correction.
- Include `tests/` in the source distribution.

## [0.1.0] — 2026-12-02

First installable release of the Predict-then-Compile compiler.

- Package the compiler, data helpers, and bundled YAML policies as
  `predict-then-compile` (import: `predict_then_compile`).
- Add a `predict-then-compile` CLI and a minimal policy-swap example that
  runs without the AgentRisk dataset.
- Add `CITATION.cff`, a Zenodo DOI badge, and packaging metadata for PyPI.
- Keep the original module paths (`policy_compiler`, `baseline_tfidf`, and
  so on) as thin wrappers so existing research commands still work.

[2.2.0]: https://github.com/sudheervallandas/predict-then-compile/releases/tag/v2.2.0
[2.1.0]: https://github.com/sudheervallandas/predict-then-compile/releases/tag/v2.1.0
[2.0.0]: https://github.com/sudheervallandas/predict-then-compile/releases/tag/v2.0.0
[0.1.0]: https://github.com/sudheervallandas/predict-then-compile/releases/tag/v0.1.0

