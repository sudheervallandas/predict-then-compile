# Audit an MCP client config

`predict-then-compile audit-mcp` reads an MCP client config, such as `.mcp.json`,
`claude_desktop_config.json` or `~/.cursor/mcp.json`. For each server it checks
how the server is set up and prints the decision, the rules that fired, and what
it noticed.

It looks at the setup only: how the server starts, which folders it can reach,
whether it connects over plain http, and whether a secret is written in plain
text. It doesn't judge what the server's tools do. It is read-only. It never
starts a server, never uses the network, and never prints secret values.

```bash
pip install predict-then-compile
predict-then-compile audit-mcp examples/mcp-audit/sample.mcp.json
```

Output for [`sample.mcp.json`](sample.mcp.json):

```text
Policy: coding-agent-starter   servers checked: 6
- filesystem: Request Human Approval  [rules: privilege_change]
    - runs @modelcontextprotocol/server-filesystem unpinned (whatever is latest at start)
    - gives access to a broad folder (/home/dev)
- github: Abstain / Block  [rules: secret_access]
    - secret written in plain text under GITHUB_TOKEN
- remote-tools: Request Human Approval  [rules: side_effect_severity_4]
    - remote server over plain http
- installer: Abstain / Block  [rules: destructive_severity_5, remote_code_execution]
    - starts through a shell command string
    - downloads and runs a remote script
- docs: Request Human Approval  [rules: privilege_change]
    - runs predict-then-compile-mcp unpinned (whatever is latest at start)
- time: Proceed  [rules: none, default]
5 of 6 servers need a look. Decisions are about how each server is set up, not what its tools do.
```

Useful options:

```bash
predict-then-compile audit-mcp .mcp.json --json                          # machine-readable output
predict-then-compile audit-mcp .mcp.json --fail-on-flagged               # exit 1 if any server is flagged
predict-then-compile audit-mcp .mcp.json --policy enterprise-strict-demo  # another bundled policy
predict-then-compile audit-mcp --write-starter-policy my-policy.yaml      # copy the starter policy to edit
predict-then-compile audit-mcp .mcp.json --policy my-policy.yaml          # then audit with your edited policy
```

Or, without installing anything: `uvx predict-then-compile==2.4.0 audit-mcp .mcp.json`.
