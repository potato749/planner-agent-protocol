#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""策划制 Agent 会话记录校验器。

用途：交付前机械检查 docs/agent-runs/<run>/session.md 是否把门禁、开工复述、
美术决策、实机证据与预估对比真正落到了纸面。

用法：
    python check_session.py <session.md> [--json] [--strict]
    python check_session.py --selftest

退出码：0 = 通过（可带警告）；1 = 有缺口；2 = 用法/读取错误。

这是阈值检查，不替代策划判断：证据是否真的证明了改动，仍要人看。
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import struct
import sys
import zlib
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

PLACEHOLDERS = {"", "…", "...", "待填", "TODO", "todo", "TBD", "N/A", "待定"}
PLACEHOLDER_PATTERNS = (
    re.compile(r"^__.+__$"),
    re.compile(r"^\{\{.*\}\}$"),
)
FIELD_RE = re.compile(r"^\s*[-*]\s*(?P<key>[^:：]+?)\s*[:：]\s*(?P<val>.*)$")
HEADING_RE = re.compile(r"^##\s+(?P<name>.+?)\s*$")
STEP_RE = re.compile(r"^###\s+(?P<name>.+?)\s*$")
TAG_RE = re.compile(r"<[^>]*>")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
VIDEO_EXTS = {".mp4", ".webm", ".avi", ".mov"}
OTHER_EVIDENCE_EXTS = {
    ".log", ".txt", ".json", ".csv", ".pdf", ".html", ".htm", ".zip",
}
EVIDENCE_EXTS = IMAGE_EXTS | VIDEO_EXTS | OTHER_EVIDENCE_EXTS

APPROVAL_ACCEPT = (
    "通过", "可以", "开始", "就这么做", "批准", "同意", "确认",
    "go", "ok", "行", "开工", "按这个来",
)
APPROVAL_REJECT = (
    "不通过", "未通过", "不同意", "否决", "驳回", "打回", "拒绝",
    "暂停", "先不做", "取消", "不批准", "未批准", "别做",
)
REVIEW_REJECT = (
    "不通过", "未通过", "待审核", "待审批", "打回", "驳回", "否决",
    "不同意", "拒绝",
)
REVIEW_ACCEPT_RE = re.compile(r"^(通过|批准|同意)")
COMPLETION_NEGATIVE = (
    "未完成", "未通过", "未达标", "未验收", "部分完成", "部分通过",
    "失败", "受阻", "未交付", "未取得",
)


class Report:
    def __init__(self) -> None:
        self.fails: list[str] = []
        self.warns: list[str] = []
        self.oks: list[str] = []

    def fail(self, msg: str) -> None:
        self.fails.append(msg)

    def warn(self, msg: str) -> None:
        self.warns.append(msg)

    def ok(self, msg: str) -> None:
        self.oks.append(msg)

    def summary(self) -> str:
        lines = [f"[FAIL] {item}" for item in self.fails]
        lines += [f"[WARN] {item}" for item in self.warns]
        lines.append(
            f"\n检查结果：{len(self.oks)} 项通过，{len(self.fails)} 项失败，"
            f"{len(self.warns)} 项警告。"
        )
        return "\n".join(lines)


def is_placeholder(value: str) -> bool:
    text = (value or "").strip()
    if text in PLACEHOLDERS:
        return True
    if TAG_RE.fullmatch(text):
        return True
    if any(pattern.fullmatch(text) for pattern in PLACEHOLDER_PATTERNS):
        return True
    if text.startswith("待") and len(text) <= 6 and "待决策" not in text:
        return True
    return False


def approval_quote_ok(value: str) -> bool:
    """用户批准原话必须真的含批准词，且不能被否定词带偏。"""
    text = (value or "").strip().lower()
    if not text or is_placeholder(text):
        return False
    if any(word in text for word in APPROVAL_REJECT):
        return False
    return any(word in text for word in APPROVAL_ACCEPT)


def review_verdict_ok(value: str) -> bool:
    """审核结论只认「通过/批准/同意」开头，且不含否定/待审词。"""
    text = (value or "").strip()
    if not text or is_placeholder(text):
        return False
    if any(word in text for word in REVIEW_REJECT):
        return False
    return bool(REVIEW_ACCEPT_RE.match(text))


def claims_completion(value: str) -> bool:
    """区分「完成」与「未完成/部分完成」，避免诚实写未完成反被罚。"""
    text = value or ""
    if any(word in text for word in COMPLETION_NEGATIVE):
        return False
    return any(word in text for word in ("已完成", "完成", "通过", "达标", "已交付"))


def step_number(label: str) -> int | None:
    match = re.search(r"步骤\s*(\d+)", label or "")
    return int(match.group(1)) if match else None


def png_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        with path.open("rb") as handle:
            head = handle.read(24)
    except OSError:
        return None
    if len(head) >= 24 and head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        return struct.unpack(">II", head[16:24])
    return None


def visual_evidence_ok(paths: list[Path]) -> bool:
    """视觉/交互证据：真实图片或视频，拒绝 1×1 / 纯占位小图。"""
    for path in paths:
        suffix = path.suffix.lower()
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if suffix in IMAGE_EXTS and size >= 2048:
            if suffix == ".png":
                dims = png_dimensions(path)
                if dims and (dims[0] < 480 or dims[1] < 270):
                    continue
            return True
        if suffix in VIDEO_EXTS and size >= 50_000:
            return True
    return False


def strip_md(value: str) -> str:
    return value.strip().strip("`").strip()


class Session:
    def __init__(self, path: Path, text: str) -> None:
        self.path = path
        self.text = text.replace("\r\n", "\n")
        self.sections: dict[str, list[str]] = {}
        self.order: list[str] = []
        current = "_preamble"
        self.sections[current] = []
        self.order.append(current)
        for line in self.text.split("\n"):
            match = HEADING_RE.match(line)
            if match:
                name = match.group("name").strip()
                base = name
                suffix = 2
                while name in self.sections:
                    name = f"{base} #{suffix}"
                    suffix += 1
                self.sections[name] = []
                self.order.append(name)
                current = name
            else:
                self.sections.setdefault(current, []).append(line)

    def find(self, prefix: str) -> tuple[str | None, list[str]]:
        for name in self.order:
            if name.upper().startswith(prefix.upper()):
                return name, self.sections[name]
        return None, []

    def fields(self, name: str | None) -> dict[str, str]:
        result: dict[str, str] = {}
        if name is None:
            return result
        for line in self.sections.get(name, []):
            match = FIELD_RE.match(line)
            if match:
                result[match.group("key").strip()] = match.group("val").strip()
        return result

    def steps(self, name: str | None) -> list[tuple[str, dict[str, str]]]:
        if name is None:
            return []
        steps: list[tuple[str, dict[str, str]]] = []
        current: tuple[str, dict[str, str]] | None = None
        for line in self.sections.get(name, []):
            match = STEP_RE.match(line)
            if match:
                current = (match.group("name").strip(), {})
                steps.append(current)
                continue
            if current is not None:
                field = FIELD_RE.match(line)
                if field:
                    current[1][field.group("key").strip()] = field.group("val").strip()
        return steps


def parse_table(lines: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if not cells:
            continue
        if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells if cell):
            continue
        rows.append(cells)
    return rows


def check_g0(session: Session, report: Report) -> None:
    name, _ = session.find("G0")
    if name is None:
        report.fail("缺少 G0 需求门章节")
        return
    before = len([item for item in report.fails if item.startswith("G0")])
    fields = session.fields(name)
    approval = fields.get("用户批准", "")
    source = fields.get("批准来源", "").strip().lower()
    task_type = fields.get("任务类型", "").strip().lower()
    goal = fields.get("Goal", "").strip()
    if not approval_quote_ok(approval):
        report.fail("G0：用户批准原话为空、是否定或未含明确批准词，不能开工")
    if source not in {"user", "bootstrap"}:
        report.fail("G0：批准来源必须是 user 或 bootstrap")
    if source == "bootstrap":
        report.warn("G0：使用了 bootstrap 例外，仅允许用于创建/修改本规范本身")
    if is_placeholder(task_type):
        report.fail("G0：缺少任务类型（多步 / 活动 goal）")
    elif not any(word in task_type for word in ("多步", "goal", "目标")):
        report.fail("G0：任务类型必须是 多步 / 活动 goal")
    if is_placeholder(goal):
        report.fail("G0：缺少 Goal（活动 goal 写 id；多步无 goal 写 na（多步任务））")
    elif "goal" in task_type and goal.lower() in {"na", "n/a", "无", "none"}:
        report.fail("G0：任务类型是活动 goal，但 Goal 写 na/无")
    for key in ("决策基线", "权威源", "验收深度", "概念校准"):
        if is_placeholder(fields.get(key, "")):
            report.fail(f"G0：缺少 {key}（开工四问/概念校准）")
    calibration = fields.get("概念校准", "")
    if "已质疑" in calibration:
        for part in ("原因", "用户定义"):
            if part not in calibration:
                report.fail(f"G0：概念校准写了已质疑，但缺少「{part}」")
    body = "\n".join(session.sections[name])
    if "目标" not in body or "验收" not in body:
        report.fail("G0：复述缺少「目标」或「验收」")
    if is_placeholder(fields.get("复述", "")):
        report.fail("G0：复述字段为空")
    if len([item for item in report.fails if item.startswith("G0")]) == before:
        report.ok("G0 任务契约、四问与批准存在")


def check_g1(session: Session, report: Report) -> list[str]:
    name, lines = session.find("G1")
    if name is None:
        report.fail("缺少 G1 编制章节")
        return []
    text = "\n".join(lines)
    expert_at = text.find("专家基线")
    role_text = text[:expert_at] if expert_at >= 0 else text
    rows = parse_table(role_text.splitlines())
    if len(rows) < 2:
        report.fail("G1：缺少角色表（至少表头 + 1 行角色）")
        return []
    header, data = rows[0], rows[1:]
    if len(header) < 8:
        report.fail(f"G1：表头需要 8 列（含依赖），当前 {len(header)} 列")
    roles: list[str] = []
    seen: set[str] = set()
    for index, row in enumerate(data, start=1):
        if len(row) < 8:
            report.fail(f"G1：第 {index} 行角色只有 {len(row)} 列")
            continue
        role = row[0].strip()
        if not role:
            report.fail(f"G1：第 {index} 行角色名为空")
            continue
        if role in seen:
            report.fail(f"G1：角色「{role}」重复")
        seen.add(role)
        missing = [header[i] for i in range(1, 8) if is_placeholder(row[i])]
        if missing:
            report.fail(f"G1：角色「{role}」缺少 {', '.join(missing)}")
        roles.append(role)
    if roles:
        report.ok(f"G1 角色卡 {len(roles)} 个")
    else:
        report.fail("G1：没有有效角色行")
    if is_placeholder(session.fields(name).get("顺序", "")):
        report.fail("G1：缺少执行顺序")
    rationale = session.fields(name).get("选角依据", "")
    if is_placeholder(rationale):
        report.fail("G1：缺少「选角依据」（任务解剖/能力清单/未选理由）")
    if expert_at < 0:
        report.fail("G1：缺少「专家基线」表")
    else:
        expert_rows = parse_table(text[expert_at:].splitlines())
        if len(expert_rows) < 2:
            report.fail("G1：专家基线至少表头 + 1 行角色")
        else:
            expert_header, expert_data = expert_rows[0], expert_rows[1:]
            if len(expert_header) < 4:
                report.fail(f"G1：专家基线表头需要 4 列，当前 {len(expert_header)} 列")
            expert_roles = set()
            for row in expert_data:
                if len(row) < 4 or not row[0].strip():
                    continue
                expert_roles.add(row[0].strip())
                missing = [expert_header[i] for i in range(1, 4) if is_placeholder(row[i])]
                if missing:
                    report.fail(f"G1：专家基线「{row[0].strip()}」缺少 {', '.join(missing)}")
            missing_roles = [role for role in roles if role not in expert_roles]
            if missing_roles:
                report.fail(f"G1：以下角色缺专家基线：{', '.join(missing_roles)}")
    return roles


def check_g1_5(session: Session, report: Report) -> list[tuple[str, dict[str, str]]]:
    name, _ = session.find("G1.5")
    if name is None:
        report.fail("缺少 G1.5 开工审核章节")
        return []
    steps = session.steps(name)
    if not steps:
        report.fail("G1.5：没有开工卡")
        return []
    approved = 0
    for label, fields in steps:
        for key in ("角色", "目标", "预期", "判定", "范围", "风险与回退", "变更", "偏差检查", "审核"):
            if is_placeholder(fields.get(key, "")):
                report.fail(f"G1.5「{label}」：缺少 {key}")
        deviation = fields.get("偏差检查", "")
        for part in ("设想", "实际", "偏差", "提问"):
            if part not in deviation:
                report.fail(f"G1.5「{label}」：偏差检查缺少「{part}」")
        change = fields.get("变更", "")
        if "原计划" in change and "已告知" not in change:
            report.fail(f"G1.5「{label}」：计划有变更但未写「已告知」")
        verdict = fields.get("审核", "")
        if not review_verdict_ok(verdict):
            report.fail(f"G1.5「{label}」：审核未通过（{verdict or '空'}）")
        else:
            approved += 1
    if approved:
        report.ok(f"G1.5 开工卡 {approved}/{len(steps)} 通过")
    return steps


def check_g2(session: Session, report: Report) -> None:
    name, _ = session.find("G2")
    if name is None:
        report.fail("缺少 G2 美术章节（不涉及也要写「适用：否」）")
        return
    fields = session.fields(name)
    applicable = fields.get("适用", "").strip().lower()
    if applicable in {"是", "yes", "涉及", "true"}:
        choice = fields.get("用户选择", "").strip()
        if choice.lower() not in {"a", "b"}:
            report.fail("G2：涉及非程序优化，但用户选择不是 A/B")
        for key in ("类型", "锚点", "原话", "行话重写", "人话确认"):
            if is_placeholder(fields.get(key, "")):
                report.fail(f"G2：涉及非程序优化，但缺少 {key}")
        report.ok(f"G2 非程序决策：{choice.upper()}")
    elif applicable in {"否", "no", "不涉及", "false"}:
        if fields.get("用户选择", "").strip().lower() not in {"na", "n/a", "无", "不涉及", ""}:
            report.warn("G2：适用=否 但用户选择不是 na，请确认")
        report.ok("G2 不涉及美术")
    else:
        report.fail("G2：适用字段必须是 是/否")


def check_g3(
    session: Session,
    report: Report,
    gate_steps: list[tuple[str, dict[str, str]]],
) -> list[tuple[str, dict[str, str]]]:
    name, _ = session.find("G3")
    if name is None:
        report.fail("缺少 G3 执行汇报章节")
        return []
    steps = session.steps(name)
    if not steps:
        report.fail("G3：没有执行报告")
        return []
    gate_by_number: dict[int, str] = {}
    for label, _ in gate_steps:
        number = step_number(label)
        if number is not None:
            gate_by_number[number] = label
    for label, fields in steps:
        for key in ("角色", "结果", "证据"):
            if is_placeholder(fields.get(key, "")):
                report.fail(f"G3「{label}」：缺少 {key}")
        status = fields.get("状态改变", "").strip()
        if status not in {"是", "否"}:
            report.fail(f"G3「{label}」：缺少「状态改变：是/否」")
            continue
        number = step_number(label)
        if status == "是" and (number is None or number not in gate_by_number):
            report.fail(f"G3「{label}」：是状态改变批次，但没有对应的 G1.5 开工卡")
    reported = {step_number(label) for label, _ in steps if step_number(label) is not None}
    for number, label in gate_by_number.items():
        if number not in reported:
            report.fail(f"G1.5「{label}」：已批准，但没有对应的 G3 执行报告")
    report.ok(f"G3 执行报告 {len(steps)} 份，状态改变批次均有开工卡")
    return steps


def resolve_evidence(session: Session, raw: str) -> list[Path]:
    paths: list[Path] = []
    for part in re.split(r"[、,;；\n]+", raw):
        text = strip_md(part)
        if not text:
            continue
        candidate = Path(text)
        if not candidate.is_absolute():
            candidate = session.path.parent / candidate
        paths.append(candidate)
    return paths


def check_g4(session: Session, report: Report, require_visual: bool = False) -> str:
    name, lines = session.find("G4")
    if name is None:
        report.fail("缺少 G4 实机证据章节")
        return ""
    fields = session.fields(name)
    for key in ("采集命令", "采集时间", "版本", "证据形态"):
        if is_placeholder(fields.get(key, "")):
            report.fail(f"G4：缺少 {key}")
    shape = fields.get("证据形态", "").strip().lower()
    visual = require_visual or any(word in shape for word in ("视觉", "交互"))
    raw = fields.get("证据文件", "")
    if is_placeholder(raw):
        report.fail("G4：证据文件为空")
    evidence = resolve_evidence(session, raw) if raw else []
    existing: list[Path] = []
    for path in evidence:
        if path.is_file():
            existing.append(path)
        else:
            report.fail(f"G4：证据文件不存在：{path}")
    if not evidence:
        report.fail("G4：没有列出任何证据文件")
    if existing:
        report.ok(f"G4 证据文件存在 {len(existing)} 个")
    if visual:
        if not existing:
            report.fail("G4：多步/Goal 任务没有任何有效证据文件")
        elif not visual_evidence_ok(existing):
            report.fail("G4：多步/Goal 任务缺少实机图/视频（图片需 ≥480×270，视频需 ≥50KB）")

    rows = parse_table(lines)
    data_rows = rows[1:] if rows else []
    if not data_rows:
        report.fail("G4：缺少「预估 vs 实测」对比表")
    bad_rows = 0
    for row in data_rows:
        metric = row[0].strip() if row else "?"
        if len(row) < 5:
            report.fail(f"G4：对比表行「{metric}」少于 5 列")
            bad_rows += 1
            continue
        verdict = row[4].strip()
        if verdict not in {"通过", "不通过"}:
            report.fail(f"G4：「{metric}」判定必须是 通过/不通过，当前「{verdict}」")
            bad_rows += 1
        if is_placeholder(row[2]):
            report.fail(f"G4：「{metric}」缺少实测值")
            bad_rows += 1
        if verdict == "不通过":
            bad_rows += 1
    conclusion = fields.get("结论", "").strip()
    if conclusion not in {"通过", "不通过"}:
        report.fail("G4：结论必须是 通过/不通过")
    if conclusion == "通过" and bad_rows:
        report.fail("G4：结论=通过，但对比表存在不通过行或缺实测值")
    if conclusion == "不通过" and not is_placeholder(fields.get("说明", "")):
        report.ok("G4 如实标记不通过并说明")
    return conclusion


def check_g5(session: Session, report: Report, g4_conclusion: str, is_goal: bool = False) -> None:
    name, lines = session.find("G5")
    if name is None:
        report.fail("缺少 G5 总报告章节")
        return
    fields = session.fields(name)
    for key in (
        "Goal", "结论", "交付", "证据", "目标校准", "待决策", "删半演练",
        "预算双档", "失败账本", "复用审查", "G-Ask",
    ):
        if is_placeholder(fields.get(key, "")):
            report.fail(f"G5：缺少 {key}")
    calibration = fields.get("目标校准", "")
    for part in ("设想", "实际", "偏差", "提问"):
        if part not in calibration:
            report.fail(f"G5：目标校准缺少「{part}」")
    goal_value = fields.get("Goal", "").strip()
    goal_conclusion = fields.get("Goal 结论", "").strip()
    if is_goal:
        if is_placeholder(goal_conclusion):
            report.fail("G5：活动 goal 缺少「Goal 结论」")
        elif not any(word in goal_conclusion for word in ("达成", "未达成", "部分")):
            report.fail("G5：Goal 结论必须是 达成/未达成/部分")
    elif goal_value.lower() not in {"na", "n/a", "无", "na（多步任务）"}:
        report.fail("G5：无活动 goal 时 Goal 应写 na（多步任务）")
    conclusion = fields.get("结论", "")
    if g4_conclusion == "不通过" and claims_completion(conclusion):
        report.fail("G5：G4 未通过，但总报告宣称完成/通过")
    if goal_conclusion and any(word in goal_conclusion for word in ("未达成", "部分")):
        if claims_completion(conclusion):
            report.fail("G5：Goal 未达成/部分，但总报告宣称完成/通过")
    drill = fields.get("删半演练", "").strip()
    if drill:
        if "不适用" in drill:
            if "原因" not in drill:
                report.fail("G5：删半演练写不适用但没给原因")
        elif "未做" in drill:
            report.fail("G5：删半演练未做，不能交付")
        elif "通过" not in drill:
            report.fail("G5：删半演练需写 通过/不适用（原因）")
    budget = fields.get("预算双档", "")
    if budget and not all(word in budget for word in ("幻想档", "实机档", "差异")):
        report.fail("G5：预算双档需同时写 幻想档/实机档/差异")
    ledger = fields.get("失败账本", "").strip()
    if "第 2" in ledger or "第2" in ledger:
        if "固化" not in ledger or not any(word in ledger for word in ("skill", "check", "检查", "技能")):
            report.fail("G5：同一问题第 2 次，失败账本必须写固化路径（skill/check）")
    reuse = fields.get("复用审查", "").strip()
    if ("第 3" in reuse or "第3" in reuse) and "不适用" in reuse:
        report.fail("G5：第 3 次复用不能写「不适用」，必须先审工作流")
    if ("第 3" in reuse or "第3" in reuse) and not any(
        word in reuse for word in ("workflow", "工作流", "不封装")
    ):
        report.fail("G5：第 3 次复用需写 workflow 路径或「不封装」原因")
    trace_rows = parse_table(lines)
    trace_header = None
    trace_body: list[list[str]] = []
    for index, row in enumerate(trace_rows):
        if any(cell == "断言" for cell in row):
            trace_header = row
            trace_body = trace_rows[index + 1:]
            break
    if trace_header is None:
        report.fail("G5：缺少可溯源表（表头需含「断言」）")
    elif not trace_body:
        report.fail("G5：可溯源表没有数据行")
    else:
        bad = 0
        for row in trace_body:
            if len(row) < 4 or any(is_placeholder(cell) for cell in row[:4]):
                bad += 1
        if bad:
            report.fail(f"G5：可溯源表有 {bad} 行缺列或占位")
        else:
            report.ok(f"G5 可溯源表 {len(trace_body)} 行")
    if not fields.get("G-Ask", "").strip():
        report.fail("G5：G-Ask 字段为空")
    report.ok("G5 总报告字段齐全")


def check_session(path: Path) -> Report:
    report = Report()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        report.fail(f"找不到会话记录：{path}")
        return report
    except UnicodeDecodeError:
        report.fail("会话记录不是 UTF-8，无法校验")
        return report
    if not text.strip():
        report.fail("会话记录为空")
        return report
    session = Session(path, text)
    check_g0(session, report)
    roles = check_g1(session, report)
    gate_steps = check_g1_5(session, report)
    check_g2(session, report)
    check_g3(session, report, gate_steps)
    if roles and gate_steps:
        role_set = set(roles)
        for label, fields in gate_steps:
            role = fields.get("角色", "").strip()
            if role and role not in role_set:
                report.warn(f"G1.5「{label}」的角色「{role}」不在 G1 角色表")
    g0_name, _ = session.find("G0")
    g0_fields = session.fields(g0_name)
    task_type = g0_fields.get("任务类型", "")
    is_goal = "goal" in task_type.lower()
    require_visual = is_goal or "多步" in task_type
    conclusion = check_g4(session, report, require_visual=require_visual)
    check_g5(session, report, conclusion, is_goal=is_goal)
    return report


GOOD_SESSION = """# 会话记录：自测会话

- Run ID: 20260101-0000-selftest
- 日期：2026-01-01 00:00
- 工作区：C:/workspace
- 模式：多 agent（2）
- 任务类型：多步
- 规模：100× 规划

## G0 任务契约

- 复述：见下方
- 任务类型：多步
- Goal：na（多步任务）
- 决策基线：证据优先，不伪造完成
- 权威源：skills/planner-agent-protocol/SKILL.md（v2.2）
- 验收深度：full；合格=自测通过；不合格=只有日志
- 用户批准：「通过」
- 批准来源：user
- 批准时间：2026-01-01 00:00
- 概念校准：无
- 待确认：无

```text
1. 目标：验证校验器
2. 验收：自测用例
```

## G1 编制

- 顺序：A → B
- 汇合点：B 等 A
- 选角依据：任务解剖=写规范并独立验收｜必须能力=技术写作、验收｜未选角色：领域工程（不改业务代码）

| 角色 | 职业 | 工作范围 | 不负责 | 交付物 | 预估结果 | 验收 | 依赖 |
|---|---|---|---|---|---|---|---|
| A | 文档工程 | 写 SKILL.md | 不改代码 | SKILL.md | 读完可执行 | 目检 | — |
| B | 验收 | 只读检查 | 不写功能 | 证据 | 7/7 通过 | 复跑 | A |

### 专家基线

| 角色 | 领域标准/权威源 | 交付结构 | 禁止的业余做法 |
|---|---|---|---|
| A | 技术写作规范；仓库内 SKILL.md | 结论→依据→产物→验收 | 空泛形容词、无来源断言 |
| B | 校验器协议；命令退出码 | 冻结→复跑→对比→结论 | 只看日志、不复跑 |

## G1.5 开工审核

### 步骤 1：写规范

- 角色：A
- 目标：写 SKILL.md
- 预期：文件齐全
- 判定：读回
- 范围：skills/**
- 风险与回退：可整目录删除
- 变更：无
- 偏差检查：设想目标=验证门禁；实际工作=写规范；偏差=一致；提问=无
- 审核：通过（对照 G0 第 2 条）

### 步骤 2：验收

- 角色：B
- 目标：复跑校验
- 预期：0 失败
- 判定：退出码
- 范围：只读
- 风险与回退：无
- 变更：无
- 偏差检查：设想目标=0 失败；实际工作=复跑校验；偏差=一致；提问=无
- 审核：通过（对照 G0 第 2 条）

## G2 美术

- 适用：否
- 用户选择：na
- 锚点：无
- 原话：无

## G3 执行汇报

### 步骤 1：写规范

- 角色：A
- 状态改变：是
- 结果：文件已写
- 证据：evidence/01-check.png

### 步骤 2：验收

- 角色：B
- 状态改变：否
- 结果：校验 0 失败
- 证据：evidence/02-log.txt

## G4 实机证据

- 采集命令：python check_session.py selftest
- 采集时间：2026-01-01 00:00
- 版本：selftest
- 证据形态：视觉/交互
- 证据文件：evidence/01-check.png、evidence/02-log.txt

| 指标 | 预估 | 实测 | 差异 | 判定 |
|---|---|---|---|---|
| 文件齐全 | 是 | 是 | 0 | 通过 |

- 结论：通过
- 说明：自测

## G5 总报告

- Goal：na（多步任务）
- Goal 结论：不适用（多步任务）
- 结论：完成
- 交付：SKILL.md
- 证据：evidence/01-check.png
- 目标校准：设想=可执行门禁；实际=字段与自测；偏差=一致；提问=无
- 删半演练：不适用（原因：自测无运行时代码）
- 预算双档：幻想档 2 个用例；实机档 1 个用例；差异 1 个
- 失败账本：无
- 复用审查：第 1 次；不适用
- G-Ask：无
- 待决策：无
- 下一步：无

### 可溯源

| 断言 | 证据 | 命令/文件 | 时间 |
|---|---|---|---|
| 自测通过 | evidence/01-check.png | python check_session.py --selftest | 2026-01-01 00:00 |
"""

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Zq1cAAAAASUVORK5CYII="
)


def make_test_png(width: int = 640, height: int = 360) -> bytes:
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw.extend(((x * 7 + y * 3) % 256, (x * 11 + y * 5) % 256, (x * 13 + y * 7) % 256))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )


def extra_unapproved_step(text: str) -> str:
    block = (
        "### 步骤 3：未审写入\n\n"
        "- 角色：A\n"
        "- 状态改变：是\n"
        "- 结果：写了\n"
        "- 证据：evidence/02-log.txt\n\n"
    )
    return text.replace("## G4 实机证据", block + "## G4 实机证据")


def honest_incomplete(text: str) -> str:
    text = text.replace("- 结论：通过\n- 说明：自测", "- 结论：不通过\n- 说明：自测未完成")
    return text.replace("- 结论：完成", "- 结论：未完成")


def art_without_rewrite(text: str) -> str:
    text = text.replace("- 适用：否", "- 适用：是")
    text = text.replace("- 用户选择：na", "- 用户选择：A")
    text = text.replace("- 锚点：\n", "- 锚点：既有锚点\n")
    text = text.replace("- 原话：\n", "- 原话：按既有风格\n")
    return text.replace("- 行话重写：不适用\n", "")


def goal_without_conclusion(text: str) -> str:
    text = text.replace("任务类型：多步", "任务类型：活动 goal")
    text = text.replace("Goal：na（多步任务）", "Goal：g-selftest")
    return text.replace("- Goal 结论：不适用（多步任务）\n", "")


def selftest() -> int:
    png = make_test_png()
    cases = [
        ("good", lambda t: t, 0, "", None),
        ("missing-approval", lambda t: t.replace("「通过」", "「待填」"), 1, "G0", None),
        ("negative-approval", lambda t: t.replace("「通过」", "「不通过」"), 1, "G0", None),
        ("missing-evidence", lambda t: t.replace("evidence/01-check.png", "evidence/missing.png"), 1, "证据文件不存在", None),
        (
            "contradiction",
            lambda t: t.replace("| 文件齐全 | 是 | 是 | 0 | 通过 |", "| 文件齐全 | 是 | 否 | 1 | 不通过 |"),
            1,
            "结论=通过",
            None,
        ),
        ("art-without-choice", lambda t: t.replace("- 适用：否", "- 适用：是"), 1, "G2", None),
        (
            "unapproved-step",
            lambda t: t.replace("- 审核：通过（对照 G0 第 2 条）", "- 审核：不通过", 1),
            1,
            "审核未通过",
            None,
        ),
        ("placeholder-token", lambda t: t.replace("- 结果：文件已写", "- 结果：__TODO__"), 1, "G3", None),
        (
            "missing-card",
            extra_unapproved_step,
            1,
            "没有对应的 G1.5 开工卡",
            None,
        ),
        (
            "visual-without-image",
            lambda t: t.replace(
                "证据文件：evidence/01-check.png、evidence/02-log.txt",
                "证据文件：evidence/02-log.txt",
            ),
            1,
            "缺少实机图/视频",
            None,
        ),
        ("tiny-image", lambda t: t, 1, "缺少实机图/视频", TINY_PNG),
        ("honest-incomplete", honest_incomplete, 0, "", None),
        (
            "missing-task-type",
            lambda t: t.replace("- 任务类型：多步\n- Goal", "- Goal", 1),
            1,
            "任务类型",
            None,
        ),
        (
            "missing-baseline",
            lambda t: t.replace("- 决策基线：证据优先，不伪造完成\n", ""),
            1,
            "决策基线",
            None,
        ),
        (
            "missing-change",
            lambda t: t.replace("- 变更：无\n", "", 1),
            1,
            "变更",
            None,
        ),
        ("art-without-rewrite", art_without_rewrite, 1, "行话重写", None),
        ("goal-without-conclusion", goal_without_conclusion, 1, "Goal 结论", None),
        (
            "missing-traceability",
            lambda t: t.split("### 可溯源")[0],
            1,
            "可溯源",
            None,
        ),
        (
            "missing-failure-ledger",
            lambda t: t.replace("- 失败账本：无\n", ""),
            1,
            "失败账本",
            None,
        ),
        (
            "missing-reuse-review",
            lambda t: t.replace("- 复用审查：第 1 次；不适用\n", ""),
            1,
            "复用审查",
            None,
        ),
        (
            "third-reuse-not-reviewed",
            lambda t: t.replace(
                "- 复用审查：第 1 次；不适用",
                "- 复用审查：第 3 次；不适用",
            ),
            1,
            "第 3 次复用",
            None,
        ),
        (
            "two-strikes-no-fix",
            lambda t: t.replace(
                "- 失败账本：无",
                "- 失败账本：同一问题第 2 次；固化：无",
            ),
            1,
            "固化路径",
            None,
        ),
        (
            "missing-concept-calibration",
            lambda t: t.replace("- 概念校准：无\n", ""),
            1,
            "概念校准",
            None,
        ),
        (
            "missing-deviation-check",
            lambda t: t.replace("- 偏差检查：设想目标=验证门禁；实际工作=写规范；偏差=一致；提问=无\n", ""),
            1,
            "偏差检查",
            None,
        ),
        (
            "missing-target-calibration",
            lambda t: t.replace("- 目标校准：设想=可执行门禁；实际=字段与自测；偏差=一致；提问=无\n", ""),
            1,
            "目标校准",
            None,
        ),
        (
            "missing-role-rationale",
            lambda t: t.replace("- 选角依据：任务解剖=写规范并独立验收｜必须能力=技术写作、验收｜未选角色：领域工程（不改业务代码）\n", ""),
            1,
            "选角依据",
            None,
        ),
        (
            "missing-expert-baseline",
            lambda t: t.replace(
                "| A | 技术写作规范；仓库内 SKILL.md | 结论→依据→产物→验收 | 空泛形容词、无来源断言 |\n"
                "| B | 校验器协议；命令退出码 | 冻结→复跑→对比→结论 | 只看日志、不复跑 |\n",
                "",
            ),
            1,
            "专家基线",
            None,
        ),
    ]
    failures = 0
    # 注意：Windows 沙箱下 tempfile.mkdtemp(0o700) 创建的目录会拒绝后续写入，
    # 因此自测用技能目录内的普通临时目录，并显式清理。
    base = Path(__file__).resolve().parent / ".selftest-tmp"
    if base.exists():
        shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True, exist_ok=True)
    try:
        for name, mutate, expected, needle, image in cases:
            directory = base / name
            ev = directory / "evidence"
            ev.mkdir(parents=True, exist_ok=True)
            (ev / "01-check.png").write_bytes(image if image is not None else png)
            (ev / "02-log.txt").write_text("SELFTEST_OK\n", encoding="utf-8")
            path = directory / "session.md"
            path.write_text(mutate(GOOD_SESSION), encoding="utf-8")
            report = check_session(path)
            code = 0 if not report.fails else 1
            ok = code == expected and (needle in report.summary() if needle else True)
            print(f"[{'PASS' if ok else 'FAIL'}] selftest:{name} exit={code} expected={expected}")
            if not ok:
                failures += 1
                print(report.summary())
    finally:
        shutil.rmtree(base, ignore_errors=True)
    if failures:
        print(f"自测失败：{failures} 个用例不符合预期")
        return 1
    print(f"自测通过：{len(cases)}/{len(cases)}")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="校验策划制 Agent 会话记录")
    parser.add_argument("session", nargs="?", help="session.md 路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--strict", action="store_true", help="把警告也视为失败")
    parser.add_argument("--selftest", action="store_true", help="运行内置自测")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.session:
        parser.print_help()
        return 2
    path = Path(args.session)
    report = check_session(path)
    if args.json:
        print(
            json.dumps(
                {
                    "session": str(path),
                    "ok": not report.fails and not (args.strict and report.warns),
                    "passed": report.oks,
                    "failed": report.fails,
                    "warnings": report.warns,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(report.summary())
    if report.fails:
        return 1
    if args.strict and report.warns:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
