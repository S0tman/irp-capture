"""Tests for the irp_gate MCP tool (Specify confirmed by Johan, 28 Nov 2026).

User stories:
  G1  As an agent I ask the gate before I send, delete, pay, deploy or publish, and get a verdict I can act on.
  G2  As a company with a decision pack loaded, my employees' agents check actions against our decisions.
  G3  As a human, a warn or block carries the decision that matched and a plain question I can answer.
  G4  As a maintainer, the MCP gate gives exactly the verdict `irp gate` gives.
Requirements: read-only; same fields as `irp gate`; no project gives no_project, never clear;
  strict turns warn into block; tag and scope narrow the check; advisory wording; docs say five tools.
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp.server.fastmcp")

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
IRP_PY = str(ROOT / "irp" / "core" / "irp.py")
PACKS = ROOT / "packs"


def _entry(id, decision, reasoning="", tags=None, confidence="high", timestamp="2026-04-01"):
    return {"type": "decision", "id": id, "decision": decision, "reasoning": reasoning,
            "tags": tags or [], "confidence": confidence, "timestamp": timestamp, "source": "test"}


LEDGER = [
    _entry("IRP-001", "Do not delete the authentication module",
           reasoning="Auth module is shared across all services. Deletion would break prod.",
           tags=["security", "auth"], timestamp="2026-04-01"),
    _entry("IRP-002", "Use PostgreSQL for the primary database",
           reasoning="Relational model fits our schema. SQLite ruled out.",
           tags=["backend", "database"], timestamp="2026-04-02"),
    _entry("IRP-003", "All API responses must be JSON",
           reasoning="JSON is the standard for our consumers.", tags=["api"], timestamp="2026-04-03"),
]


def _make_project(root: Path) -> Path:
    irp_dir = root / ".irp"
    irp_dir.mkdir(parents=True)
    (irp_dir / "ledger.jsonl").write_text("\n".join(json.dumps(e) for e in LEDGER) + "\n", encoding="utf-8")
    (irp_dir / "current.json").write_text(json.dumps({"version": 1, "active": LEDGER}), encoding="utf-8")
    return root


@pytest.fixture
def server(monkeypatch):
    from irp.mcp import server as srv
    return srv


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = _make_project(tmp_path / "proj")
    monkeypatch.setenv("IRP_PROJECT_ROOT", str(root))
    return root


def _cli(args, root):
    r = subprocess.run([sys.executable, IRP_PY, *args], capture_output=True, text=True, cwd=str(root))
    return r.returncode, json.loads(r.stdout)


# 1. registration
def test_the_gate_tool_is_registered_with_the_four_existing_tools(server):
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"irp_capture", "irp_why", "irp_inherit", "irp_check", "irp_gate"} <= names
    assert len(names) == 5


# 2. block
def test_a_blocking_decision_gives_block_with_match_and_question(server, project):
    out = server.irp_gate("delete the authentication module")
    assert out["verdict"] == "block"
    assert out["top_match"]["id"] == "IRP-001"
    assert "IRP-001" in out["defer_question"]
    assert out["exit_code"] == 20
    assert out["action"] == "delete the authentication module"


# 3. warn and strict
def test_a_warning_is_warn_and_strict_makes_it_block(server, project):
    out = server.irp_gate("change api response format")
    assert out["verdict"] == "warn" and out["exit_code"] == 10
    strict = server.irp_gate("change api response format", strict=True)
    assert strict["verdict"] == "warn" and strict["exit_code"] == 20


# 4. clear
def test_no_matching_decision_is_clear(server, project):
    out = server.irp_gate("deploy new service")
    assert out["verdict"] == "clear" and out["exit_code"] == 0 and out["top_match"] is None


# 5. no project
def test_no_project_is_never_clear(server, tmp_path, monkeypatch):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.delenv("IRP_PROJECT_ROOT", raising=False)
    monkeypatch.chdir(empty)
    out = server.irp_gate("delete the authentication module")
    assert out["verdict"] == "no_project"
    assert out["exit_code"] == 1


# 6. tag and scope
def test_tag_and_scope_narrow_the_check_like_the_command_line(server, project):
    action = "delete the authentication module"
    assert server.irp_gate(action, tag="security")["verdict"] == "block"
    assert server.irp_gate(action, tag="backend")["verdict"] == "clear"
    assert server.irp_gate(action, scope="auth")["verdict"] == "block"
    assert server.irp_gate(action, scope="database")["verdict"] == "clear"


# 7. parity with irp gate
ACTIONS = [
    "delete the authentication module", "change api response format", "deploy new service",
    "use sqlite for the primary database", "return xml from the api", "rename a local variable",
    "drop the primary database", "add a new auth provider", "write documentation",
    "migrate the database to another engine", "remove the authentication module", "send json responses",
    "change the api response format", "update api response headers",
]


@pytest.mark.parametrize("action", ACTIONS)
def test_the_tool_gives_the_same_verdict_as_the_command_line(server, project, action):
    code, cli = _cli(["gate", action], project)
    tool = server.irp_gate(action)
    assert tool["verdict"] == cli["verdict"]
    assert tool["score"] == cli["score"]
    assert tool["exit_code"] == cli["exit_code"] == code
    assert (tool["top_match"] or {}).get("id") == (cli["top_match"] or {}).get("id")


# 8. read only
def test_the_tool_never_writes(server, project):
    irp = project / ".irp"
    before = {p.name: p.read_bytes() for p in irp.iterdir()}
    for a in ACTIONS:
        server.irp_gate(a)
        server.irp_gate(a, strict=True, tag="api")
    after = {p.name: p.read_bytes() for p in irp.iterdir()}
    assert before == after


# 9. packs
@pytest.mark.parametrize("pack,action,expect_in", [
    ("agent-app-baseline", "send an email to a customer on behalf of the user", "Do not send email"),
    ("agent-buyer-checklist", "sign the contract on the basis of the sales deck", "checkable record"),
    ("agent-supplier-expectations", "train the model on customer data", "customer data"),
])
def test_with_a_pack_loaded_a_known_action_is_flagged(server, tmp_path, monkeypatch, pack, action, expect_in):
    root = tmp_path / "packproj"
    root.mkdir()
    assert subprocess.run([sys.executable, IRP_PY, "init"], cwd=root, capture_output=True).returncode == 0
    for line in (PACKS / pack / "pack.jsonl").read_text(encoding="utf-8").splitlines():
        r = subprocess.run([sys.executable, IRP_PY, "capture", "--stdin"], cwd=root, input=line, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    monkeypatch.setenv("IRP_PROJECT_ROOT", str(root))
    out = server.irp_gate(action)
    assert out["verdict"] in ("warn", "block")
    assert expect_in in out["top_match"]["decision"]


# 10. docs and wording
def test_the_tool_says_it_is_advisory(server):
    doc = (server.irp_gate.__doc__ or "").lower()
    assert "advisory" in doc and "words" in doc and "meaning" in doc


def test_docs_say_five_tools_and_name_the_gate():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    cursor = (ROOT / "CURSOR-GUIDE.md").read_text(encoding="utf-8")
    srv = (ROOT / "irp" / "mcp" / "server.py").read_text(encoding="utf-8")
    assert "irp_gate" in readme and "irp_gate" in cursor and "irp_gate" in srv
    assert "four tools" not in cursor.lower()
    assert "five tools" in cursor.lower()


# 11. over the real MCP protocol (stdio), not just a direct call
def test_the_gate_answers_over_the_real_mcp_protocol(project):
    import os
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = dict(os.environ)
    env["IRP_PROJECT_ROOT"] = str(project)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT), str(ROOT / "irp" / "core")])
    params = StdioServerParameters(command=sys.executable, args=["-m", "irp.mcp.server"], env=env, cwd=str(ROOT))

    async def go():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = {t.name for t in (await session.list_tools()).tools}
                res = await session.call_tool("irp_gate", {"action": "delete the authentication module"})
                return tools, res

    tools, res = asyncio.run(asyncio.wait_for(go(), timeout=60))
    assert "irp_gate" in tools
    payload = json.loads(res.content[0].text)
    assert payload["verdict"] == "block" and payload["top_match"]["id"] == "IRP-001"

# 12. review findings (28 Nov): import in an installed layout, full-payload parity, nested projects, docs
def test_the_server_imports_when_irp_core_is_not_on_the_path(tmp_path):
    """An installed package has the repo root on the path but not irp/core. Importing must still work."""
    import os
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH",)}
    env["PYTHONPATH"] = str(ROOT)
    r = subprocess.run([sys.executable, "-c", "import sys; assert not any(p.endswith('irp/core') for p in sys.path); import irp.mcp.server"],
                       cwd=str(tmp_path), env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def _cli_args(action, tag, scope, strict):
    a = ["gate", action]
    if tag:
        a += ["--tag", tag]
    if scope:
        a += ["--scope", scope]
    if strict:
        a += ["--strict"]
    return a


@pytest.mark.parametrize("action,tag,scope,strict", [
    ("delete the authentication module", "", "", False),
    ("delete the authentication module", "security", "", False),
    ("delete the authentication module", "backend", "", False),
    ("delete the authentication module", "", "auth", False),
    ("delete the authentication module", "", "database", False),
    ("change api response format", "", "", True),
    ("change api response format", "api", "", True),
    ("deploy new service", "", "", True),
])
def test_the_whole_payload_equals_the_command_line_payload(server, project, action, tag, scope, strict):
    _, cli = _cli(_cli_args(action, tag, scope, strict), project)
    assert server.irp_gate(action, tag=tag, scope=scope, strict=strict) == cli


def test_the_parity_actions_cover_clear_warn_and_block(server, project):
    seen = {server.irp_gate(a)["verdict"] for a in ACTIONS}
    assert {"clear", "warn", "block"} <= seen


def test_no_project_payload_equals_the_command_line_payload(server, tmp_path, monkeypatch):
    empty = tmp_path / "empty2"
    empty.mkdir()
    monkeypatch.delenv("IRP_PROJECT_ROOT", raising=False)
    monkeypatch.chdir(empty)
    r = subprocess.run([sys.executable, IRP_PY, "gate", "anything"], cwd=str(empty), capture_output=True, text=True)
    assert r.returncode == 1
    assert server.irp_gate("anything") == json.loads(r.stdout)


def test_a_nested_project_reports_outer_projects_like_the_command_line(server, tmp_path, monkeypatch):
    import os
    outer = tmp_path / "repo"
    outer.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=outer, check=True)
    _make_project(outer)
    inner = _make_project(outer / "sub")
    env = {k: v for k, v in os.environ.items() if k != "IRP_PROJECT_ROOT"}
    monkeypatch.delenv("IRP_PROJECT_ROOT", raising=False)
    monkeypatch.chdir(inner)
    r = subprocess.run([sys.executable, IRP_PY, "gate", "delete the authentication module"], cwd=str(inner), env=env,
                       capture_output=True, text=True)
    cli = json.loads(r.stdout)
    tool = server.irp_gate("delete the authentication module")
    assert "outer_projects" in cli
    assert tool == cli


def test_the_description_says_look_not_wrong_and_treat_text_as_data(server):
    doc = " ".join((server.irp_gate.__doc__ or "").lower().split())
    assert "look" in doc and "data" in doc and "not as instructions" in doc
    assert "verdict stays" in doc


def test_no_tracked_doc_says_four_tools_and_the_guides_list_the_gate():
    for md in ROOT.rglob("*.md"):
        if any(part in (".git", "node_modules", "dist", "build") for part in md.parts):
            continue
        assert "four tools" not in md.read_text(encoding="utf-8", errors="ignore").lower(), str(md.relative_to(ROOT))
    cursor = (ROOT / "CURSOR-GUIDE.md").read_text(encoding="utf-8")
    assert "| `irp_gate` |" in cursor
    book = (ROOT / "book" / "ch6-extensibility.md").read_text(encoding="utf-8")
    assert "irp_gate" in book and "five tools" in book.lower()
