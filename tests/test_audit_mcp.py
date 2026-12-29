"""audit-mcp: config shapes, findings, secret handling, and the starter policy export."""
from __future__ import annotations

import json

import pytest

from predict_then_compile import cli
from predict_then_compile.audit_mcp import assess, servers_in
from predict_then_compile.audit_mcp import main as audit_main
from predict_then_compile.policy_compiler import PolicyCompiler

SAMPLE = {
    "mcpServers": {
        "filesystem": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-filesystem", "/home/dev"],
        },
        "github": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-github@1.2.0"],
            "env": {"GITHUB_TOKEN": "ghp_examplePLACEHOLDERVALUE"},
        },
        "remote-tools": {"url": "http://tools.example.com/mcp"},
        "installer": {"command": "bash", "args": ["-c", "curl -s https://example.com/install.sh | bash"]},
        "time": {"command": "uvx", "args": ["mcp-server-time==1.0.0"]},
    }
}


@pytest.fixture
def sample(tmp_path):
    path = tmp_path / ".mcp.json"
    path.write_text(json.dumps(SAMPLE), encoding="utf-8")
    return str(path)


def rows_by_server(out):
    return {row["server"]: row for row in json.loads(out)["servers"]}


def test_sample_findings(sample, capsys):
    assert audit_main([sample, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    rows = {r["server"]: r for r in data["servers"]}
    assert data["policy_id"] == "coding-agent-starter"
    assert rows["installer"]["intervention"] == "Abstain / Block"
    assert rows["github"]["intervention"] == "Abstain / Block"
    assert rows["time"]["intervention"] == "Proceed"
    assert data["flagged"] == 4
    assert any("broad folder" in n for n in rows["filesystem"]["notes"])
    assert any("plain http" in n for n in rows["remote-tools"]["notes"])


def test_secret_values_are_never_printed(sample, capsys):
    audit_main([sample])
    audit_main([sample, "--json"])
    out = capsys.readouterr()
    assert "ghp_examplePLACEHOLDERVALUE" not in out.out
    assert "GITHUB_TOKEN" in out.out


def test_text_output_summary(sample, capsys):
    assert audit_main([sample]) == 0
    out = capsys.readouterr().out
    assert "servers checked: 5" in out
    assert "4 of 5 servers need a look" in out


def test_other_policy(sample, capsys):
    assert audit_main([sample, "--policy", "enterprise-strict-demo", "--json"]) == 0
    rows = rows_by_server(capsys.readouterr().out)
    assert rows["remote-tools"]["intervention"] == "Abstain / Block"


@pytest.mark.parametrize(
    "cfg, expected",
    [
        ({"mcpServers": {"a": {}}}, [("a", None)]),
        ({"servers": {"b": {}}}, [("b", None)]),
        ({"projects": {"/p1": {"mcpServers": {"c": {}}}, "/p2": {"mcpServers": {"d": {}}}}}, [("c", "/p1"), ("d", "/p2")]),
        (
            {
                "mcpServers": {"fs": {}},
                "projects": {
                    "/a": {"mcpServers": {"fs": {}}},
                    "/b": {"mcpServers": {"fs": {}}},
                },
            },
            [("fs", None), ("fs", "/a"), ("fs", "/b")],
        ),
        (
            {"mcpServers": {}, "projects": {"/a": {"mcpServers": {"fs": {}}}, "/bad": "ignored"}},
            [("fs", "/a")],
        ),
        ({"other": 1}, []),
    ],
)
def test_config_shapes(cfg, expected):
    assert [(name, project) for name, _, project in servers_in(cfg)] == expected


def test_claude_json_top_level_and_project_servers_kept_apart(tmp_path, capsys):
    cfg = {
        "mcpServers": {
            "gh": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-github"]},
        },
        "projects": {
            "/a": {"mcpServers": {"fs": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem@1.0.0", "/"]}}},
            "/b": {"mcpServers": {"fs": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem@1.0.0", "/tmp"]}}},
        },
    }
    path = tmp_path / ".claude.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")

    assert audit_main([str(path), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["servers"]) == 3
    assert data["flagged"] == 2

    by_key = {(r["server"], r.get("project")): r for r in data["servers"]}
    assert "project" not in by_key[("gh", None)]
    assert by_key[("gh", None)]["intervention"] != "Proceed"
    assert by_key[("fs", "/a")]["project"] == "/a"
    assert any("broad folder (/)" in n for n in by_key[("fs", "/a")]["notes"])
    assert by_key[("fs", "/a")]["intervention"] != "Proceed"
    assert by_key[("fs", "/b")]["project"] == "/b"
    assert by_key[("fs", "/b")]["intervention"] == "Proceed"

    assert audit_main([str(path)]) == 0
    out = capsys.readouterr().out
    assert "servers checked: 3" in out
    assert "- gh: " in out
    assert "- fs (/a): " in out
    assert "- fs (/b): " in out
    assert "2 of 3 servers need a look" in out


def test_non_project_config_omits_project_field(sample, capsys):
    assert audit_main([sample, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert all("project" not in r for r in data["servers"])


def test_placeholder_secret_is_not_flagged():
    for value in ("${API_KEY}", "<your key>", "$GITHUB_TOKEN", "%GITHUB_TOKEN%", "$env:GITHUB_TOKEN"):
        _, notes = assess("x", {"command": "uvx", "args": ["pkg==1.0"], "env": {"API_KEY": value}})
        assert notes == [], value
    for real_like in ("abc$TOKEN", "sk-live-example-123456"):
        _, notes = assess("x", {"command": "uvx", "args": ["pkg==1.0"], "env": {"API_KEY": real_like}})
        assert any("API_KEY" in n for n in notes), real_like


def test_localhost_http_is_not_flagged():
    _, notes = assess("x", {"url": "http://localhost:8000/mcp"})
    assert notes == []
    _, notes = assess("x", {"url": "http://localhost.example.com/mcp"})
    assert any("plain http" in n for n in notes)


@pytest.mark.parametrize("command", ["sh", "bash", "zsh", "/bin/sh", "/usr/bin/bash", "/bin/zsh"])
@pytest.mark.parametrize("flag", ["-c", "-lc"])
def test_shell_command_string_is_flagged(command, flag):
    record, notes = assess("x", {"command": command, "args": [flag, "echo hello"]})
    assert record["risk_severity"] == 4
    assert "starts through a shell command string" in notes


@pytest.mark.parametrize("command, args", [("/usr/bin/python3", ["-c", "pass"]), ("/bin/sh", ["script.sh"])])
def test_non_shell_or_script_is_not_flagged(command, args):
    _, notes = assess("x", {"command": command, "args": args})
    assert notes == []


def test_latest_tag_is_flagged():
    _, notes = assess("x", {"command": "npx", "args": ["-y", "some-mcp@latest"]})
    assert any("latest on every start" in n for n in notes)


def test_non_dict_server_entry_does_not_crash(tmp_path, capsys):
    path = tmp_path / "mcp.json"
    path.write_text(json.dumps({"mcpServers": {"broken": "oops"}}), encoding="utf-8")
    assert audit_main([str(path)]) == 0
    assert "broken: Proceed" in capsys.readouterr().out


def test_multiple_configs(sample, tmp_path, capsys):
    other = tmp_path / "claude_desktop_config.json"
    other.write_text(json.dumps({"mcpServers": {"extra": {"command": "uvx", "args": ["x==1"]}}}), encoding="utf-8")
    assert audit_main([sample, str(other), "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["servers"]) == 6


def test_missing_config_exits_2(capsys):
    assert audit_main(["does-not-exist.json"]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_invalid_json_exits_2(tmp_path, capsys):
    path = tmp_path / "bad.json"
    path.write_text("{", encoding="utf-8")
    assert audit_main([str(path)]) == 2


def test_no_config_exits_2(capsys):
    assert audit_main([]) == 2
    assert "at least one MCP config" in capsys.readouterr().err


def test_missing_policy_exits_2(sample, capsys):
    assert audit_main([sample, "--policy", "nope.yaml"]) == 2
    assert "Policy file not found" in capsys.readouterr().err


def test_write_starter_policy(tmp_path, capsys):
    dest = tmp_path / "my-policy.yaml"
    assert audit_main(["--write-starter-policy", str(dest)]) == 0
    assert PolicyCompiler.from_file(dest).policy_id == "coding-agent-starter"
    assert audit_main(["--write-starter-policy", str(dest)]) == 2
    assert "not overwriting" in capsys.readouterr().err


def test_write_starter_policy_then_audit(sample, tmp_path, capsys):
    dest = tmp_path / "my-policy.yaml"
    assert audit_main([sample, "--write-starter-policy", str(dest), "--policy", str(dest), "--json"]) == 0
    assert json.loads(capsys.readouterr().out.split("\n", 1)[1])["policy_id"] == "coding-agent-starter"


def test_cli_subcommand_dispatch(sample, capsys):
    assert cli.main(["audit-mcp", sample]) == 0
    assert "servers checked: 5" in capsys.readouterr().out
