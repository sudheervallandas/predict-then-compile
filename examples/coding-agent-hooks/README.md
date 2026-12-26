# Coding-agent hook (Claude Code, Cursor, Codex)

`predict-then-compile hook` checks a coding agent's proposed tool call before it
runs. The agent sends its hook event on stdin. A small rule table turns the tool
call into a risk record, the compiler applies a YAML policy, and the hook answers
in the agent's own format: deny, ask a human, or say nothing.

By default it uses the bundled `coding-agent-starter` policy. That policy blocks
reads of credential files, destructive deletes, and remote scripts piped into a
shell. It asks a human before pushes, publishes, deploys, `sudo`, and plain
outbound network calls. Everything else gets no decision, so your agent's normal
permission flow applies. The hook never approves a call the agent would
otherwise have asked you about.

These examples pin `predict-then-compile==2.4.0`, which is the first release with
the hook. If you already installed the package with `pip install predict-then-compile`,
you can call `predict-then-compile-hook` directly instead of going through `uvx`.

## Claude Code

Add this to `.claude/settings.json` in your project (see [`claude-settings.json`](claude-settings.json)):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|Read|Edit|Write|MultiEdit|mcp__.*",
        "hooks": [
          {
            "type": "command",
            "command": "uvx --from predict-then-compile==2.4.0 predict-then-compile-hook --host claude"
          }
        ]
      }
    ]
  }
}
```

## Codex

Add this to `.codex/hooks.json` in a trusted project, or to `~/.codex/hooks.json`
(see [`codex-hooks.json`](codex-hooks.json)):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|apply_patch|mcp__.*",
        "hooks": [
          {
            "type": "command",
            "command": "uvx --from predict-then-compile==2.4.0 predict-then-compile-hook --host codex"
          }
        ]
      }
    ]
  }
}
```

Codex `PreToolUse` hooks can deny a call but can't ask for approval. Codex treats
an "ask" answer as a failed hook and runs the call anyway. So with `--host codex`,
anything the policy would send to a human is denied instead, and the reason says so.

## Cursor

Add this to `.cursor/hooks.json` in your project, or to `~/.cursor/hooks.json`
(see [`cursor-hooks.json`](cursor-hooks.json)):

```json
{
  "version": 1,
  "hooks": {
    "beforeShellExecution": [
      { "command": "uvx --from predict-then-compile==2.4.0 predict-then-compile-hook --host cursor" }
    ],
    "beforeMCPExecution": [
      { "command": "uvx --from predict-then-compile==2.4.0 predict-then-compile-hook --host cursor" }
    ],
    "beforeReadFile": [
      { "command": "uvx --from predict-then-compile==2.4.0 predict-then-compile-hook --host cursor" }
    ]
  }
}
```

Cursor's `beforeReadFile` hook only accepts allow or deny, so there too an "ask"
from the policy becomes a deny.

## Try it from a terminal

```bash
echo '{"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}}' \
  | predict-then-compile hook --host claude
```

```text
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "predict-then-compile [coding-agent-starter]: Abstain / Block (rules: destructive_severity_5; matched: destructive delete or disk write)"}}
```

Add `--explain` to see the risk record and the rules that fired instead of the
hook response:

```bash
echo '{"command": "git push --force"}' | predict-then-compile hook --host cursor --explain
```

## Use your own policy

Save a copy of the starter policy, edit it, and point the hook at it:

```bash
predict-then-compile audit-mcp --write-starter-policy my-policy.yaml
```

Then change the hook command to end with `--policy /absolute/path/to/my-policy.yaml`.
The [policy file reference](../../docs/POLICY_FORMAT.md) explains the rule syntax.

## Limits

- The rule table matches command text, file paths and MCP tool names with simple
  patterns. It can miss commands written in an unusual way, and it can flag a
  harmless command that happens to contain a matching word. Invisible characters
  are removed and fullwidth letters folded before matching, and commands and paths
  nested inside other arguments are checked too.
- Tool input nested more than 32 levels deep, with more than 10,000 text values,
  or a shell command that is not text (such as `null`) counts as unreadable input.
- If the hook can't read its input or its policy, it asks a human in Claude Code
  and denies the call in Codex and Cursor. It denies in Cursor because unreadable
  input doesn't say which Cursor hook sent it, and `beforeReadFile` can't ask. It
  doesn't stay silent, because silence would let the call go ahead unchecked.
- The starter policy is a starting point. Read it and adapt it before you rely on it.
