#!/usr/bin/env python3
"""Tests for protocol.py v2.3. Run: python tools/protocol.py selftest"""
from __future__ import annotations

import shutil
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace

import protocol

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(__file__).resolve().parent / ".test-tmp" / uuid.uuid4().hex
        self.base.mkdir(parents=True)
        self.skill = self.base / "SKILL.md"
        self.skill.write_text("# test skill\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def seal(self, path):
        protocol.seal(SimpleNamespace(session=str(path)))

    def new_session(self, tier="standard", visual=False):
        path = self.base / "session.json"
        data = {
            "schema": protocol.SCHEMA,
            "task_id": "T-1",
            "tier": tier,
            "created_at": protocol.now(),
            "request": {
                "text": "build a verifiable protocol session",
                "approved_by": "user",
                "approved_at": protocol.now(),
                "approval_message": "ok",
            },
            "load_evidence": {
                "path": str(self.skill),
                "sha256": protocol.sha256_file(self.skill),
                "read_at": protocol.now(),
                "tool": "read",
            },
            "goal": {"id": "", "objective": ""},
            "meta": {"visual": visual, "risk": "normal", "mutates": True},
            "roles": [{
                "name": "流程工程",
                "capability": "协议设计、校验器、回归测试",
                "authority": "Python 官方文档与仓库测试",
                "expert_source": "https://docs.python.org/3/library/json.html",
                "why_not_fewer": "需要同时改规则与校验器，避免自证",
                "verifier": False,
            }],
            "steps": [{
                "id": "S1",
                "role": "流程工程",
                "target": "改造协议校验器",
                "expected": "新增证据链检查",
                "acceptance": "selftest 全部通过",
                "status": "done",
                "result": "已新增并通过测试",
                "evidence_ids": ["E1"],
            }],
            "evidence": [],
            "gates": {
                "g0": True,
                "g2": {
                    "applicable": visual,
                    "type": "UI" if visual else "",
                    "anchor": "existing panel" if visual else "",
                    "user_choice": "A" if visual else "",
                    "quote": "按现有风格" if visual else "",
                    "rewrite": "沿用现有机器面板风格" if visual else "",
                    "plain_confirmation": "用户确认沿用" if visual else "",
                    "reason": "internal docs only" if not visual else "",
                },
                "g5": {
                    "goal_conclusion": "na",
                    "traceability": True,
                    "failure_ledger": True,
                    "reuse_review": "first use; no workflow reuse",
                },
            },
        }
        evidence = self.base / "evidence"
        evidence.mkdir()
        (evidence / "01.png").write_bytes(PNG)
        data["evidence"] = [{
            "id": "E1",
            "kind": "image",
            "path": "evidence/01.png",
            "sha256": "",
            "size": 0,
            "mime": "",
            "command": "write fixture",
            "exit_code": 0,
            "captured_at": protocol.now(),
            "git_commit": protocol.git_head(self.base),
        }]
        protocol.save(path, data)
        self.seal(path)
        return path, protocol.load(path)

    def test_standard_passes(self):
        path, data = self.new_session()
        self.assertEqual(protocol.check(data, str(path)), [])

    def test_standard_requires_load(self):
        path, data = self.new_session()
        data["load_evidence"] = {}
        self.assertTrue(any("load_evidence" in e for e in protocol.check(data, str(path))))

    def test_stale_load_fails(self):
        path, data = self.new_session()
        self.skill.write_text("# changed\n", encoding="utf-8")
        self.assertTrue(any("sha256 mismatch" in e for e in protocol.check(data, str(path))))

    def test_role_source_must_be_concrete(self):
        path, data = self.new_session()
        data["roles"][0]["expert_source"] = "经验"
        self.assertTrue(any("expert_source" in e for e in protocol.check(data, str(path))))

    def test_role_cap(self):
        path, data = self.new_session()
        for i in range(4):
            data["roles"].append(dict(data["roles"][0], name=f"R{i}"))
        self.assertTrue(any("cap 4" in e for e in protocol.check(data, str(path))))

    def test_step_acceptance_required(self):
        path, data = self.new_session()
        data["steps"][0]["acceptance"] = "x"
        self.assertTrue(any("acceptance" in e for e in protocol.check(data, str(path))))

    def test_evidence_tamper(self):
        path, data = self.new_session()
        (self.base / "evidence" / "01.png").write_bytes(PNG + b"x")
        self.assertTrue(any("sha256 mismatch" in e for e in protocol.check(data, str(path))))

    def test_evidence_missing(self):
        path, data = self.new_session()
        (self.base / "evidence" / "01.png").unlink()
        self.assertTrue(any("file not found" in e for e in protocol.check(data, str(path))))

    def test_visual_requires_image(self):
        path, data = self.new_session(visual=True)
        data["evidence"][0]["kind"] = "log"
        self.seal(path)
        self.assertTrue(any("visual task" in e for e in protocol.check(data, str(path))))

    def test_strict_requires_verifier(self):
        path, data = self.new_session(tier="strict")
        data["steps"].append(dict(data["steps"][0], id="S2", evidence_ids=["E2"]))
        data["evidence"].append(dict(data["evidence"][0], id="E2"))
        self.seal(path)
        self.assertTrue(any("verifier" in e for e in protocol.check(data, str(path))))

    def test_strict_requires_command(self):
        path, data = self.new_session(tier="strict")
        data["roles"].append(dict(data["roles"][0], name="独立验收", verifier=True))
        data["steps"][0]["evidence_ids"] = ["E1"]
        data["steps"].append(dict(data["steps"][0], id="S2", role="独立验收", evidence_ids=["E2"]))
        data["evidence"][0]["command"] = ""
        data["evidence"].append(dict(data["evidence"][0], id="E2", command="run test", exit_code=0))
        self.seal(path)
        self.assertTrue(any("capture command" in e for e in protocol.check(data, str(path))))

    def test_lite_passes_without_roles(self):
        path, data = self.new_session(tier="lite")
        data["roles"] = []
        data["steps"] = []
        data["evidence"] = []
        data["load_evidence"] = {}
        self.assertEqual(protocol.check(data, str(path)), [])

    def test_classify(self):
        self.assertEqual(protocol.classify(False, 1, False, "low", False), "lite")
        self.assertEqual(protocol.classify(True, 1, False, "normal", False), "standard")
        self.assertEqual(protocol.classify(True, 3, False, "normal", True), "strict")

    def test_report(self):
        path, data = self.new_session()
        text = protocol.report(data)
        self.assertIn("T-1", text)
        self.assertIn("E1", text)


if __name__ == "__main__":
    unittest.main()
