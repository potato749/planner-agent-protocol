#!/usr/bin/env python3
"""Planner Agent Protocol v2.3 machine-readable session + evidence gate.

Design goals:
- The session JSON is the source of truth; Markdown is a generated view.
- Evidence is bound to a SHA-256, size, command, exit code and capture time.
- Load evidence proves the skill file was read before the first action.
- Tiering keeps read-only work light and raises the bar for mutations/releases.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SCHEMA = "planner-agent-protocol/v2.3"
TIERS = ("lite", "standard", "strict")
ROLE_CAP = {"lite": 1, "standard": 4, "strict": 6}
KINDS = {"image", "video", "log", "doc", "build", "data", "audio"}
GATE_RESULTS = {"na", "achieved", "partial", "not_achieved", "pending"}
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def file_meta(path: Path) -> dict:
    return {
        "sha256": sha256_file(path),
        "size": path.stat().st_size,
        "mime": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
    }


def load(path: str | Path) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save(path: str | Path, data: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def rel_inside(base: Path, value: str) -> Path:
    p = Path(value)
    if p.is_absolute():
        raise ValueError("evidence path must be relative to the session directory")
    resolved = (base / p).resolve()
    try:
        resolved.relative_to(base.resolve())
    except ValueError as exc:
        raise ValueError(f"evidence path escapes session directory: {value}") from exc
    return resolved


def git_head(start: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(start), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10, check=False,
        )
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def classify(mutates: bool, steps: int, visual: bool, risk: str, goal: bool) -> str:
    if risk == "high" or (mutates and goal) or (mutates and steps >= 3):
        return "strict"
    if mutates or steps > 1 or visual:
        return "standard"
    return "lite"


def init_session(args: argparse.Namespace) -> int:
    tier = classify(args.mutates, args.steps, args.visual, args.risk, args.goal) if args.tier == "auto" else args.tier
    if tier not in TIERS:
        raise SystemExit(f"invalid tier: {tier}")
    base = Path(args.out).resolve().parent
    load_evidence = {}
    if args.load_path:
        p = Path(args.load_path).resolve()
        if not p.is_file():
            raise SystemExit(f"load path not found: {p}")
        load_evidence = {
            "path": str(p),
            "sha256": sha256_file(p),
            "read_at": args.loaded_at or now(),
            "tool": args.load_tool,
        }
    data = {
        "schema": SCHEMA,
        "task_id": args.task_id,
        "tier": tier,
        "created_at": now(),
        "request": {
            "text": args.request,
            "approved_by": args.approved_by,
            "approved_at": args.approved_at or now(),
            "approval_message": args.approval_message or "",
        },
        "load_evidence": load_evidence,
        "goal": {"id": args.goal_id or "", "objective": args.goal_objective or ""},
        "meta": {"visual": bool(args.visual), "risk": args.risk, "mutates": bool(args.mutates)},
        "roles": [],
        "steps": [],
        "evidence": [],
        "gates": {
            "g0": True,
            "g2": {
                "applicable": bool(args.visual),
                "type": "",
                "anchor": "",
                "user_choice": "",
                "quote": "",
                "rewrite": "",
                "plain_confirmation": "",
                "reason": "" if args.visual else "not applicable unless player-visible assets are generated",
            },
            "g5": {
                "goal_conclusion": "pending" if args.goal_id else "na",
                "traceability": False,
                "failure_ledger": False,
                "reuse_review": "",
            },
        },
    }
    save(args.out, data)
    print(f"created {args.out} tier={tier}")
    return 0


def add_role(args: argparse.Namespace) -> int:
    data = load(args.session)
    data.setdefault("roles", []).append({
        "name": args.name,
        "capability": args.capability,
        "authority": args.authority,
        "expert_source": args.expert_source,
        "why_not_fewer": args.why_not_fewer,
        "verifier": bool(args.verifier),
    })
    save(args.session, data)
    print(f"role added: {args.name}")
    return 0


def add_step(args: argparse.Namespace) -> int:
    data = load(args.session)
    data.setdefault("steps", []).append({
        "id": args.id,
        "role": args.role,
        "target": args.target,
        "expected": args.expected,
        "acceptance": args.acceptance,
        "status": "pending",
        "result": "",
        "evidence_ids": [],
    })
    save(args.session, data)
    print(f"step added: {args.id}")
    return 0


def finish_step(args: argparse.Namespace) -> int:
    data = load(args.session)
    for step in data.get("steps", []):
        if step.get("id") == args.id:
            step["status"] = "done"
            step["result"] = args.result
            step["evidence_ids"] = args.evidence or []
            save(args.session, data)
            print(f"step done: {args.id}")
            return 0
    raise SystemExit(f"step not found: {args.id}")


def add_evidence(args: argparse.Namespace) -> int:
    data = load(args.session)
    base = Path(args.session).resolve().parent
    target = rel_inside(base, args.path)
    if not target.is_file():
        raise SystemExit(f"evidence file not found: {target}")
    meta = file_meta(target)
    item = {
        "id": args.id,
        "kind": args.kind,
        "path": Path(args.path).as_posix(),
        "sha256": meta["sha256"],
        "size": meta["size"],
        "mime": meta["mime"],
        "command": args.command or "",
        "exit_code": args.exit_code,
        "captured_at": args.captured_at or now(),
        "git_commit": args.git_commit or git_head(base),
    }
    data.setdefault("evidence", []).append(item)
    save(args.session, data)
    print(f"evidence added: {args.id} {meta['sha256'][:12]}…")
    return 0


def seal(args: argparse.Namespace) -> int:
    data = load(args.session)
    base = Path(args.session).resolve().parent
    for item in data.get("evidence", []):
        target = rel_inside(base, item["path"])
        if not target.is_file():
            raise SystemExit(f"evidence file not found: {target}")
        meta = file_meta(target)
        item.update(meta)
        if not item.get("captured_at"):
            item["captured_at"] = now()
        if not item.get("git_commit"):
            item["git_commit"] = git_head(base)
    save(args.session, data)
    print(f"sealed {len(data.get('evidence', []))} evidence item(s)")
    return 0


def _role_errors(data: dict, tier: str) -> list[str]:
    errors: list[str] = []
    roles = data.get("roles") or []
    cap = ROLE_CAP[tier]
    if len(roles) > cap:
        errors.append(f"roles: {len(roles)} > cap {cap} for tier {tier}")
    names = [r.get("name", "").strip() for r in roles]
    if any(not n for n in names):
        errors.append("roles: every role needs a name")
    if len(set(names)) != len(names):
        errors.append("roles: duplicate role name")
    if tier != "lite" and not roles:
        errors.append("roles: at least one role is required")
    for r in roles:
        name = r.get("name", "?")
        if tier != "lite":
            for field, minimum in (("capability", 8), ("authority", 8), ("why_not_fewer", 10)):
                if len((r.get(field) or "").strip()) < minimum:
                    errors.append(f"role {name}: {field} is too short/vague")
            src = (r.get("expert_source") or "").strip()
            if not (src.startswith(("http://", "https://", "repo:", "standard:", "doc:")) and len(src) >= 10):
                errors.append(f"role {name}: expert_source must be a concrete URL/repo:/standard:/doc:")
    if tier == "strict" and not any(r.get("verifier") for r in roles):
        errors.append("roles: strict tier needs an independent verifier role")
    return errors


def _step_errors(data: dict, tier: str) -> list[str]:
    errors: list[str] = []
    steps = data.get("steps") or []
    roles = {r.get("name") for r in data.get("roles") or []}
    evidence_ids = {e.get("id") for e in data.get("evidence") or []}
    if tier == "lite" and len(steps) > 1:
        errors.append("steps: lite allows at most one step")
    if tier != "lite" and not steps:
        errors.append("steps: at least one step is required")
    if tier == "strict" and len(steps) < 2:
        errors.append("steps: strict needs at least two steps")
    ids = [s.get("id", "") for s in steps]
    if len(set(ids)) != len(ids):
        errors.append("steps: duplicate step id")
    for s in steps:
        sid = s.get("id", "?")
        if not s.get("role") or s.get("role") not in roles:
            errors.append(f"step {sid}: unknown role")
        for field, minimum in (("target", 6), ("expected", 6), ("acceptance", 6)):
            if len((s.get(field) or "").strip()) < minimum:
                errors.append(f"step {sid}: {field} is too short")
        if tier != "lite":
            if s.get("status") != "done":
                errors.append(f"step {sid}: status must be done")
            if len((s.get("result") or "").strip()) < 6:
                errors.append(f"step {sid}: result is too short")
            refs = s.get("evidence_ids") or []
            if not refs:
                errors.append(f"step {sid}: no evidence")
            for ref in refs:
                if ref not in evidence_ids:
                    errors.append(f"step {sid}: evidence {ref} not found")
    return errors


def _evidence_errors(data: dict, session: str, tier: str) -> list[str]:
    errors: list[str] = []
    evidence = data.get("evidence") or []
    if tier != "lite" and not evidence:
        errors.append("evidence: at least one item is required")
    ids = [e.get("id", "") for e in evidence]
    if len(set(ids)) != len(ids):
        errors.append("evidence: duplicate id")
    base = Path(session).resolve().parent
    for e in evidence:
        eid = e.get("id", "?")
        if e.get("kind") not in KINDS:
            errors.append(f"evidence {eid}: kind must be one of {sorted(KINDS)}")
        if not e.get("captured_at") or not ISO_RE.match(str(e.get("captured_at"))):
            errors.append(f"evidence {eid}: captured_at must be ISO-8601")
        try:
            target = rel_inside(base, e.get("path", ""))
        except ValueError as exc:
            errors.append(f"evidence {eid}: {exc}")
            continue
        if not target.is_file():
            errors.append(f"evidence {eid}: file not found: {target}")
            continue
        meta = file_meta(target)
        if e.get("sha256") != meta["sha256"]:
            errors.append(f"evidence {eid}: sha256 mismatch (tampered or not sealed)")
        if e.get("size") != meta["size"]:
            errors.append(f"evidence {eid}: size mismatch")
        if tier == "strict":
            if not (e.get("command") or "").strip():
                errors.append(f"evidence {eid}: strict needs the capture command")
            if not isinstance(e.get("exit_code"), int):
                errors.append(f"evidence {eid}: strict needs an integer exit_code")
            commit = (e.get("git_commit") or "").strip()
            head = git_head(base)
            if head and (not commit or not head.startswith(commit[:7])):
                errors.append(f"evidence {eid}: git_commit does not match HEAD")
    if data.get("meta", {}).get("visual"):
        if not any(e.get("kind") in {"image", "video"} for e in evidence):
            errors.append("evidence: visual task needs at least one image/video item")
    return errors


def _gate_errors(data: dict, tier: str) -> list[str]:
    errors: list[str] = []
    req = data.get("request") or {}
    if len((req.get("text") or "").strip()) < 10:
        errors.append("request: text is too short")
    if req.get("approved_by") not in {"user", "bootstrap"}:
        errors.append("request: approved_by must be user/bootstrap")
    if not ISO_RE.match(str(req.get("approved_at") or "")):
        errors.append("request: approved_at must be ISO-8601")
    if not data.get("gates", {}).get("g0"):
        errors.append("g0: not approved")
    if tier == "lite":
        return errors
    g2 = data.get("gates", {}).get("g2") or {}
    if g2.get("applicable"):
        for field in ("type", "anchor", "user_choice", "quote", "rewrite", "plain_confirmation"):
            if len((g2.get(field) or "").strip()) < 2:
                errors.append(f"g2: {field} is required for player-visible assets")
    elif tier != "lite" and len((g2.get("reason") or "").strip()) < 4:
        errors.append("g2: reason is required when not applicable")
    g5 = data.get("gates", {}).get("g5") or {}
    if g5.get("goal_conclusion") not in GATE_RESULTS:
        errors.append("g5: invalid goal_conclusion")
    if not g5.get("traceability"):
        errors.append("g5: traceability is false")
    if not g5.get("failure_ledger"):
        errors.append("g5: failure_ledger is false")
    if len((g5.get("reuse_review") or "").strip()) < 4:
        errors.append("g5: reuse_review is too short")
    goal = data.get("goal") or {}
    if goal.get("id") and g5.get("goal_conclusion") in {"na", "pending"}:
        errors.append("g5: active goal needs achieved/partial/not_achieved")
    return errors


def _load_errors(data: dict, session: str, tier: str) -> list[str]:
    if tier == "lite":
        return []
    le = data.get("load_evidence") or {}
    path = (le.get("path") or "").strip()
    if not path:
        return ["load_evidence: required for standard/strict (path/sha256/read_at/tool)"]
    errors: list[str] = []
    base = Path(session).resolve().parent
    p = Path(path)
    if not p.is_absolute():
        p = (base / p).resolve()
    if not p.is_file():
        errors.append(f"load_evidence: file not found: {p}")
    elif le.get("sha256") != sha256_file(p):
        errors.append("load_evidence: sha256 mismatch; reload the skill and update the proof")
    if not ISO_RE.match(str(le.get("read_at") or "")):
        errors.append("load_evidence: read_at must be ISO-8601")
    if not (le.get("tool") or "").strip():
        errors.append("load_evidence: tool is required")
    if not path.endswith("SKILL.md"):
        errors.append("load_evidence: path should point to a SKILL.md")
    return errors


def check(data: dict, session: str, strict: bool = False) -> list[str]:
    errors: list[str] = []
    if data.get("schema") != SCHEMA:
        errors.append(f"schema: expected {SCHEMA}")
    tier = data.get("tier")
    if tier not in TIERS:
        errors.append(f"tier: must be one of {TIERS}")
        return errors
    if strict and tier != "strict":
        errors.append("tier: --strict requires tier=strict")
    if not (data.get("task_id") or "").strip():
        errors.append("task_id: empty")
    errors.extend(_load_errors(data, session, tier))
    errors.extend(_gate_errors(data, tier))
    errors.extend(_role_errors(data, tier))
    errors.extend(_step_errors(data, tier))
    errors.extend(_evidence_errors(data, session, tier))
    return errors


def report(data: dict) -> str:
    lines = [
        f"# {data.get('task_id', 'session')}",
        "",
        f"- Schema: `{data.get('schema')}`",
        f"- Tier: `{data.get('tier')}`",
        f"- Request: {data.get('request', {}).get('text', '')}",
        f"- Approved: {data.get('request', {}).get('approved_by')} @ {data.get('request', {}).get('approved_at')}",
    ]
    le = data.get("load_evidence") or {}
    if le:
        lines.append(f"- Load proof: `{le.get('path')}` sha256 `{(le.get('sha256') or '')[:12]}…` @ {le.get('read_at')}")
    if data.get("roles"):
        lines += ["", "## Roles", "", "| Role | Capability | Expert source | Verifier |", "|---|---|---|---|"]
        for r in data["roles"]:
            lines.append(f"| {r.get('name')} | {r.get('capability')} | {r.get('expert_source')} | {r.get('verifier')} |")
    if data.get("steps"):
        lines += ["", "## Steps", "", "| Step | Role | Result | Evidence |", "|---|---|---|---|"]
        for s in data["steps"]:
            lines.append(f"| {s.get('id')} | {s.get('role')} | {s.get('result')} | {', '.join(s.get('evidence_ids') or [])} |")
    if data.get("evidence"):
        lines += ["", "## Evidence", "", "| ID | Kind | File | SHA-256 | Command / exit |", "|---|---|---|---|---|"]
        for e in data["evidence"]:
            lines.append(
                f"| {e.get('id')} | {e.get('kind')} | `{e.get('path')}` | `{(e.get('sha256') or '')[:12]}…` | "
                f"`{e.get('command') or '—'}` / {e.get('exit_code')} |"
            )
    g5 = data.get("gates", {}).get("g5") or {}
    lines += ["", "## Verdict", "", f"- Goal: {g5.get('goal_conclusion')}", f"- Traceability: {g5.get('traceability')}", f"- Reuse review: {g5.get('reuse_review')}"]
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Planner Agent Protocol v2.3 machine session")
    sub = p.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("init")
    q.add_argument("--out", required=True)
    q.add_argument("--task-id", required=True)
    q.add_argument("--tier", default="auto", choices=("auto",) + TIERS)
    q.add_argument("--request", required=True)
    q.add_argument("--approved-by", default="user")
    q.add_argument("--approved-at", default="")
    q.add_argument("--approval-message", default="")
    q.add_argument("--goal-id", default="")
    q.add_argument("--goal-objective", default="")
    q.add_argument("--visual", action="store_true")
    q.add_argument("--risk", default="normal", choices=("low", "normal", "high"))
    q.add_argument("--mutates", action="store_true")
    q.add_argument("--steps", type=int, default=1)
    q.add_argument("--goal", action="store_true")
    q.add_argument("--load-path", default="")
    q.add_argument("--loaded-at", default="")
    q.add_argument("--load-tool", default="read")

    q = sub.add_parser("role-add")
    q.add_argument("--session", required=True)
    q.add_argument("--name", required=True)
    q.add_argument("--capability", required=True)
    q.add_argument("--authority", required=True)
    q.add_argument("--expert-source", required=True)
    q.add_argument("--why-not-fewer", required=True)
    q.add_argument("--verifier", action="store_true")

    q = sub.add_parser("step-add")
    q.add_argument("--session", required=True)
    q.add_argument("--id", required=True)
    q.add_argument("--role", required=True)
    q.add_argument("--target", required=True)
    q.add_argument("--expected", required=True)
    q.add_argument("--acceptance", required=True)

    q = sub.add_parser("step-done")
    q.add_argument("--session", required=True)
    q.add_argument("--id", required=True)
    q.add_argument("--result", required=True)
    q.add_argument("--evidence", nargs="*", default=[])

    q = sub.add_parser("evidence-add")
    q.add_argument("--session", required=True)
    q.add_argument("--id", required=True)
    q.add_argument("--kind", required=True, choices=sorted(KINDS))
    q.add_argument("--path", required=True)
    q.add_argument("--command", default="")
    q.add_argument("--exit-code", type=int, default=None)
    q.add_argument("--captured-at", default="")
    q.add_argument("--git-commit", default="")

    q = sub.add_parser("seal")
    q.add_argument("--session", required=True)

    q = sub.add_parser("check")
    q.add_argument("--session", required=True)
    q.add_argument("--strict", action="store_true")

    q = sub.add_parser("report")
    q.add_argument("--session", required=True)
    q.add_argument("--out", default="")

    q = sub.add_parser("classify")
    q.add_argument("--mutates", action="store_true")
    q.add_argument("--steps", type=int, default=1)
    q.add_argument("--visual", action="store_true")
    q.add_argument("--risk", default="normal", choices=("low", "normal", "high"))
    q.add_argument("--goal", action="store_true")

    sub.add_parser("selftest")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "init":
        return init_session(args)
    if args.cmd == "role-add":
        return add_role(args)
    if args.cmd == "step-add":
        return add_step(args)
    if args.cmd == "step-done":
        return finish_step(args)
    if args.cmd == "evidence-add":
        return add_evidence(args)
    if args.cmd == "seal":
        return seal(args)
    if args.cmd == "classify":
        print(classify(args.mutates, args.steps, args.visual, args.risk, args.goal))
        return 0
    if args.cmd == "report":
        data = load(args.session)
        text = report(data)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"wrote {args.out}")
        else:
            print(text)
        return 0
    if args.cmd == "selftest":
        import unittest
        suite = unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parent), pattern="test_protocol.py")
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1
    if args.cmd == "check":
        data = load(args.session)
        errors = check(data, args.session, args.strict)
        if errors:
            print(f"FAIL: {len(errors)} issue(s)")
            for err in errors:
                print(f"- {err}")
            return 1
        print(f"PASS: {data.get('task_id')} tier={data.get('tier')} roles={len(data.get('roles', []))} steps={len(data.get('steps', []))} evidence={len(data.get('evidence', []))}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
