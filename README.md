# planner-agent-protocol（通用版）

一套可移植的「策划制多 agent」运行规范。核心不是多派几个 agent，而是把**需求批准、开工复述、非程序决策、实机证据、可溯源报告、失败固化、复用审查、子 agent 提示词优化**变成硬门禁。

> 当前版本 **v2.4**（v2.4.0 tag）。v2.4 起与 [system-prompt-authoring](https://github.com/potato749/system-prompt-authoring) 联动：策划派发子 agent 前，先用它把派发提示词改写成自包含版本。

## 安装

把本目录复制到目标项目的技能目录，保持文件夹名：

```text
<project>/.agents/skills/planner-agent-protocol/
  SKILL.md
  references/
    gates.md            门禁 G0–G5 细则
    roles.md            角色卡字段、职业库、派发提示词模板（§6）
    evidence.md         实机证据与采集口径
    tiers.md            验收深度分级
    workspace.md        工作区适配
    fantasy-budget.md   预算双档
  templates/
    session.md          会话记录模板
    session.json        结构化会话记录示例
  tools/
    check_session.py    会话记录校验器
    protocol.py         记录读写工具
    test_protocol.py    工具自测
  assets/
    protocol-board.png  流程板图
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
4. 需要派子 agent 时，先按 `system-prompt-authoring` 改写派发提示词（见下节），G1 记一行「提示词优化」，再调用 `subagent` / `subagent_fork`。
5. 交付前采集 G4 实机图/视频，填预估 vs 实测表。
6. 跑校验器：

```bash
python tools/check_session.py docs/agent-runs/<run>/session.md
python tools/check_session.py --selftest
```

退出码 0 = 字段齐全、证据存在、对比表与溯源表不矛盾；1 = 有缺口。

## 与 system-prompt-authoring 联动

`SKILL.md` §2 规则 7 要求：**派发前优化提示词**。做法是装好 [system-prompt-authoring](https://github.com/potato749/system-prompt-authoring)，按它的六原则把角色卡 + G1.5 开工卡整理成一份自包含的派发提示词：

- 只给子 agent 必需的事实：工作区绝对路径、关键文件、用户原话/硬约束，不带无关会话历史；
- 保住契约：角色卡 8 字段、专家基线、交付物与验收命令、证据形态；
- 写明门禁状态（「未批准」或「已批准」）与写作用域唯一性；
- 给质疑权：可要求用户澄清、【待决策】上报，不得自拟规则或扩大范围；
- 写闭环：换方法继续、换结果前先确认、部分受阻说明未完成项与原因；
- 写汇报：分点 ≤6 条、带证据路径、方向偏差立即上报；
- 写明对外内容受众，动作/动画类说明运动规律与物理真实性。

模板在 `references/roles.md` §6（单一事实源，SKILL.md 与 README 不复制）；G1 编制卡记一行「提示词优化：删了什么 / 保留什么 / 补了什么」，子 agent 偏离角色卡超过 20% 时重写提示词或重发角色卡。

## 设计口径

- **多步任务和活动 goal 都算**：都要 Goal/任务类型、四问、实机图、可溯源报告。
- **先盘点职业，再派专家**：角色库只是词表；G1 写 `选角依据` 与每个角色的 `专家基线`（领域标准、交付结构、禁止的业余做法）。子 agent 交付按结论→依据→方案→风险→验收组织，引用到文件/命令/版本。
- **派发前先优化提示词**：提示词不是角色卡的复印件；删笼统指令、保契约与验收、补质疑权与闭环，详见 `references/roles.md` §6。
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

## 版本

- **v2.4**：新增「派发前优化提示词」规则 7、§5 派发段落、§15 检查项、§16 第 17 行，重写 `references/roles.md` §6 为六原则派发模板；联动 system-prompt-authoring。
- **v2.3**：证据链与分级门禁（`references/tiers.md`、`references/evidence.md`）。
- **v2.2**：子 agent 提示词加入专家基线；开工自动加载、动态职业盘点、行业专家交付。
- **v2.1**：概念质疑与目标偏差校准。

## License

MIT。见 [LICENSE](LICENSE)。
