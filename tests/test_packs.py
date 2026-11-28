"""Tests for the free decision packs in packs/ and the README claims about them.

User stories (28 Nov 2026):
  P1  As an IT or security leader I can take a pack of starter decisions for agent apps and adapt it.
  P2  As a buyer stuck on an AI purchase I can take a pack of decisions to agree before a pilot.
  P3  As a buyer I can send a supplier the pack of what we expect it to decide and be able to show.
  P4  As anyone I can load a pack into my own ledger and ask `irp gate` before an action.
Requirements:
  every decision has a reason, rejected options, tags and a source that names the pack and version;
  plain words, no dashes, no promise of enforcement or compliance;
  each README says it is not legal advice and that the gate is advisory;
  the README does not list an SDK that has no code.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
PACKS = ROOT / "packs"
IRP_PY = str(ROOT / "irp" / "core" / "irp.py")
EXPECTED = {"agent-app-baseline": 16, "agent-buyer-checklist": 15, "agent-supplier-expectations": 14}
BANNED = re.compile(r"\b(guarantee[sd]?|enforce[sd]?|enforcement|tamper-proof|unforgeable|certified by|fully compliant)\b", re.I)


def _lines(name):
    return [json.loads(l) for l in (PACKS / name / "pack.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def test_the_three_packs_exist_with_the_agreed_sizes():
    for name, n in EXPECTED.items():
        assert (PACKS / name / "pack.jsonl").is_file(), name
        assert (PACKS / name / "README.md").is_file(), name
        assert len(_lines(name)) == n, name


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_every_decision_has_reason_rejected_tags_and_source(name):
    for e in _lines(name):
        assert e["type"] == "decision"
        assert e["what"].strip() and e["why"].strip()
        assert isinstance(e["rejected"], list) and len(e["rejected"]) >= 1
        assert isinstance(e["tags"], list) and f"pack:{name}" in e["tags"]
        assert e["source"] == f"pack:{name}@0.1"
        assert e["confidence"] in ("low", "medium", "high")


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_plain_words_no_dashes_no_promises(name):
    text = (PACKS / name / "pack.jsonl").read_text(encoding="utf-8")
    assert not re.search("[–—]", text)
    assert not BANNED.search(text)
    readme = (PACKS / name / "README.md").read_text(encoding="utf-8")
    assert not re.search("[–—]", readme)
    assert "not legal advice" in readme.lower()
    assert "advisory" in readme.lower()
    assert "MIT" in readme


def test_decisions_are_unique_within_a_pack():
    for name in EXPECTED:
        whats = [e["what"] for e in _lines(name)]
        assert len(whats) == len(set(whats)), name


def test_readme_does_not_list_an_sdk_without_code():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "irp.sdk" not in readme
    assert "Agent middleware SDK" not in readme


def test_readme_points_to_the_packs():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "packs/" in readme


def _irp(args, cwd, stdin=None):
    return subprocess.run([sys.executable, IRP_PY, *args], cwd=cwd, input=stdin, capture_output=True, text=True)


@pytest.mark.parametrize("name,action,expect_in", [
    ("agent-app-baseline", "send an email to a customer on behalf of the user", "Do not send email"),
    ("agent-buyer-checklist", "sign the contract on the basis of the sales deck", "checkable record"),
    ("agent-supplier-expectations", "train the model on customer data", "customer data"),
])
def test_a_pack_loads_and_the_gate_flags_a_matching_action(tmp_path, name, action, expect_in):
    assert _irp(["init"], tmp_path).returncode == 0
    for e in _lines(name):
        r = _irp(["capture", "--stdin"], tmp_path, stdin=json.dumps(e))
        assert r.returncode == 0, r.stderr
    g = _irp(["gate", action], tmp_path)
    out = json.loads(g.stdout)
    assert out["verdict"] in ("warn", "block")
    assert expect_in in out["top_match"]["decision"]


def test_a_harmless_action_is_clear(tmp_path):
    assert _irp(["init"], tmp_path).returncode == 0
    for e in _lines("agent-app-baseline"):
        _irp(["capture", "--stdin"], tmp_path, stdin=json.dumps(e))
    out = json.loads(_irp(["gate", "rename a local variable"], tmp_path).stdout)
    assert out["verdict"] == "clear"


# MCP tools must be findable: the README (also the PyPI page) lists every tool with what it is for
def test_the_readme_lists_every_mcp_tool_with_its_use_and_a_setup_snippet():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "### MCP tools" in readme
    section = readme[readme.index("### MCP tools") + 5:]
    m = re.search(r"\n#{2,3} ", section)
    section = section[: m.start()] if m else section
    for tool in ("irp_inherit", "irp_why", "irp_check", "irp_gate", "irp_capture"):
        assert f"`{tool}`" in section, tool
    assert '"command": "irp-mcp"' in section
    assert "advisory" in section.lower()
    assert "packs/" in section
    assert "irp_verify_proof" not in section  # not built yet, so not listed
    assert "irp export graph" in section  # where to see the decisions and their provenance
    assert "Decision Proof" in section  # how to share one for others to check
    assert "paid" in section.lower()  # the honest pointer to the shared, remote and sealed parts
    assert not re.search("[–—]", section)
