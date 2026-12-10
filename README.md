# planner-agent-protocol（通用版）

一套可移植的「策划制多 agent」运行规范。核心不是多派几个 agent，而是把**需求批准、开工复述、非程序决策、实机证据、可溯源报告、失败固化、复用审查**变成硬门禁。

## 安装

把本目录复制到目标项目的技能目录，保持文件夹名：

```text
<project>/.agents/skills/planner-agent-protocol/
  SKILL.md
  references/
    gates.md
    roles.md
    evidence.md
    fantasy-budget.md
  templates/session.md
  tools/check_session.py
  LICENSE
  README.md
```

Agent 的技能目录若不同，按宿主的技能规范放置；关键是 `SKILL.md` 与同目录 `references/`、`templates/`、`tools/` 的相对路径不变。

## 自动启动

技能本身不能强制宿主注入。安装后在项目 `AGENTS.md` 加一行：

```text
任何多步任务、活动 goal，或改文件/跑构建/多 agent 协作前，先加载 .agents/skills/planner-agent-protocol/SKILL.md；技能列表没显示时直接读文件。
```

宿主支持技能自动发现时，`description` 的触发词作为第二层兜底；不要只依赖描述。

## 快速开始

1. 新任务先填 `templates/session.md` 的 G0，发给用户批准。
2. 批准后先做任务解剖 + 能力清单 + 选角依据，再填 G1 角色表与专家基线；每个状态改变批次填 G1.5。
3. 涉及画面/音乐/音效/动效/文案/素材时，按 G2 给用户 A/B（行话 + 人话），用户选定后写行话提示词。
4. 交付前采集 G4 实机图/视频，填预估 vs 实测表。
5. 跑校验器：

```bash
python tools/check_session.py docs/agent-runs/<run>/session.md
python tools/check_session.py --selftest
```

退出码 0 = 字段齐全、证据存在、对比表与溯源表不矛盾；1 = 有缺口。

## 设计口径

- **多步任务和活动 goal 都算**：都要 Goal/任务类型、四问、实机图、可溯源报告。
- **先盘点职业，再派专家**：角色库只是词表；G1 写 `选角依据` 与每个角色的 `专家基线`（领域标准、交付结构、禁止的业余做法）。子 agent 交付按结论→依据→方案→风险→验收组织，引用到文件/命令/版本。
- **同一问题第二次出现就固化**：封装 skill 或硬检查，不允许第三次再试。
- **同一流程第三次复用前先审**：有留存价值就封装 workflow，没有就写不封装原因。
- **概念不是命令**：用户说出的名词、机制、因果解释都可能是假设；模糊或与权威源冲突时先质疑并给原因，确认后再落成 用户定义。
- **经常问上司并校准偏差**：每个 G1.5 写「设想 / 实际 / 偏差 / 提问」；G5 再收口一次，方向不对先问。
- **非程序优化只能通过提示词**：先问用户，行话选项 + 人话翻译，选定后行话重写。
- **交付必须实机**：设计稿、旧图、纯日志不算；多步/Goal 至少 1 张实机图/视频。

## 适配项目

`SKILL.md` 不绑定任何项目路径。复制后按项目补三处：

1. G0 的「权威源」：项目规则、领域技能、版本文件路径。
2. G4 的采集命令：项目启动/截图/测试命令。
3. G5 的交付门：项目的版本、发布、联机、文档/页面等检查项。

不要把某个项目的路径、版本号、打包规则写进通用版；那些属于项目适配层。

## License

MIT。见 [LICENSE](LICENSE)。


