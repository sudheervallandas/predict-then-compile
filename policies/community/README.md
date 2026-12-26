# Community policy packs

A policy pack is one Markdown file in this folder with a short description of the scenario and the policy itself in a single ```yaml block. Policy packs are examples for people to read, adapt and review. They are not bundled with the package and are not loaded by name; copy the YAML block into a `.yaml` file to use one with the CLI, the Python API or the MCP server.

The packs here are demonstrations written by contributors. They are not compliance standards, and a pack named after a regulation or a domain is only its author's interpretation of it.

## Contribute a pack in 5 minutes

1. Fork the repository and install it as described in [CONTRIBUTING.md](../../CONTRIBUTING.md) (`pip install -e ".[dev]"`).
2. Copy [`TEMPLATE.md`](TEMPLATE.md) to a new file named after your scenario, in lowercase with hyphens, for example `sql-agent.md`.
3. Fill in the description: what kind of agent the pack is for, and how its actions map onto the harm domains and risk drivers. The labels you can use are listed in [docs/POLICY_FORMAT.md](../../docs/POLICY_FORMAT.md).
4. Write the policy inside the ```yaml block. Give it a `policy_id` that matches the file name.
5. Check it:
   ```bash
   pytest tests/test_community_policies.py
   ```
   The test loads every pack in this folder with strict validation and fails with the file name and the problem if something is off, such as a misspelled key or a label outside the taxonomy.
6. Open a pull request that adds only your pack. Please say in the PR whether you tried it on a few records and what you expected.

## What makes a good pack

- It describes a real situation: which agent, which tools, and what should happen.
- Every rule has an `id` and a one-line `description`, so the audit trail reads clearly.
- It uses only labels from the taxonomy, and it passes strict validation.
- It is your own writing. Please don't paste text from standards, vendor policies or datasets whose license doesn't allow redistribution; summarize in your own words instead.
- Keep it short. A handful of rules that are easy to review beats a long list.

## Packs

| Pack | Policy id | Scenario |
| --- | --- | --- |
| [mcp-file-access.md](mcp-file-access.md) | `mcp-file-access-demo` | Agents that read, write or delete files through MCP tools |
| [sql-agent.md](sql-agent.md) | `sql-agent-demo` | AI agents that query and modify SQL databases |
| [email-agent.md](email-agent.md) | `email-agent-demo` | AI agents that read, draft, send, or forward emails and messages |
| [customer-support-agent.md](customer-support-agent.md) | `customer-support-agent` | Agents handling customer support tickets, orders, refunds and accounts |
