# v2.3 分级门禁与机器会话

v2.3 的目标不是增加口号，而是把「加载、角色、证据」变成可校验的数据。

## 1. 三档

| 档 | 适用 | 必须有 | 不要求 |
|---|---|---|---|
| **Lite** | 单步、只读、低风险问答/查看 | G0 批准、请求原话、批准时间 | 角色卡、步骤证据、加载证明 |
| **Standard** | 改文件、多步、玩家可见、一般交付 | 加载证明、1–4 角色、每步 target/expected/acceptance/result、每条证据哈希、G2/G5 | 独立验收角色、采集命令 |
| **Strict** | 发布、高风险、活动 goal、跨 agent 交付 | Standard 全部 + 2–6 角色、独立验收角色、≥2 步、每条证据带 command/exit_code/git_commit | — |

`classify` 的默认规则：

- 高风险、或「改文件 + 活动 goal」、或「改文件 + ≥3 步」→ Strict。
- 改文件、多步、或玩家可见 → Standard。
- 其余 → Lite。

## 2. 加载证明

Standard / Strict 必须写 `load_evidence`：

```json
{
  "path": "C:/.../.agents/skills/planner-agent-protocol/SKILL.md",
  "sha256": "…",
  "read_at": "2026-12-12T19:45:00+08:00",
  "tool": "read"
}
```

- `sha256` 由 `protocol.py init` 自动算；技能文件一改，哈希就变，旧证明立即失效。
- 校验器会重新算当前文件哈希；不匹配 =「没读当前版本」，不是「大概读过」。
- 路径应指向某个 `SKILL.md`；不要用 README 或聊天记录冒充。

## 3. 证据清单

每条证据必须能回答：**哪个文件、什么内容、怎么产生、是否成功、何时产生、对应哪个版本。**

| 字段 | 说明 |
|---|---|
| `id` | `E1`、`E2`；步骤通过 `evidence_ids` 引用 |
| `kind` | `image/video/log/doc/build/data/audio` |
| `path` | 相对会话目录；不得 `..` 逃逸 |
| `sha256` | 文件内容哈希；`seal` 重算，篡改后 `check` 必失败 |
| `size` | 字节数；与哈希一起防替换 |
| `mime` | 采集时推断，便于报告分类 |
| `command` | 实际执行命令（Strict 必填） |
| `exit_code` | 实际退出码（Strict 必填，整数） |
| `captured_at` | ISO-8601 时间 |
| `git_commit` | 证据对应 commit；Strict 与 HEAD 比对 |

## 4. 角色卡

Standard 起，每个角色必须有：

```json
{
  "name": "流程工程",
  "capability": "协议设计、校验器、回归测试",
  "authority": "Python 官方文档 + 仓库测试",
  "expert_source": "https://docs.python.org/3/library/json.html",
  "why_not_fewer": "规则与校验器必须分开改，避免自证",
  "verifier": false
}
```

- `expert_source` 只认具体来源：`https://`、`repo:`、`standard:`、`doc:`；写「经验/行业标准/官方文档」会被打回。
- `why_not_fewer` 回答「为什么不能更少角色」，不是「这个角色做什么」。
- Strict 至少一个 `verifier: true`，且验收角色不能同时是唯一实现者。

## 5. 常用命令

```powershell
python tools/protocol.py init --out <run>/session.json --task-id <id> --tier auto `
  --request "<原话>" --load-path .agents/skills/planner-agent-protocol/SKILL.md
python tools/protocol.py role-add --session <run>/session.json --name "..." ...
python tools/protocol.py step-add --session <run>/session.json --id S1 --role "..." ...
python tools/protocol.py evidence-add --session <run>/session.json --id E1 --kind image `
  --path evidence/01.png --command "..." --exit-code 0
python tools/protocol.py step-done --session <run>/session.json --id S1 --result "..." --evidence E1
python tools/protocol.py seal --session <run>/session.json
python tools/protocol.py check --session <run>/session.json
python tools/protocol.py report --session <run>/session.json --out report.md
```

`seal` 只重算文件元数据，不会替你编造命令或退出码；没有真实采集记录，就老实留空，让 `check` 失败。
