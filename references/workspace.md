# 苔溪谷工作区适配层

本文件只写本工作区的权威源、决策基线、证据配方与边界；通用流程在 `SKILL.md`。两者冲突时，`AGENTS.md` 与用户当轮指令优先。

## 1. 权威源（从新到旧）

1. 用户当轮明确指令（含「通过 / 可以 / 先不做」等原话）。
2. 根目录 `AGENTS.md`（会随会话更新，以最新注入版本为准）。
3. `.agents/skills/mossbrook-*` 领域技能：`mossbrook-lan-feature`、`mossbrook-versioning`、`mossbrook-showcase-sync`、`mossbrook-weapon-fx`。
4. 设计与美术基线：`docs/01-风格与玩法总纲.md`、`art/01-主视觉-清晨概念图.png`、`art/02-主视觉-夜晚概念图.png`、`art/03-素材规范-体素方块.png`。
5. 工程事实：`README.md`、`game/project.godot`、`game/scripts/`、`game/tests/`、`tools/`。
6. 历史运行记录：`docs/agent-runs/`、`game/shots/`、`art/`；只作参考，不覆盖当前指令。

冲突时按上述顺序取上；仍拿不准 → G-Ask，不猜。

## 2. 决策基线（用户通常怎么取舍）

从本工作区长期约束提炼，未覆盖的写 G-Ask：

- **玩家可见效果优先**：能上实机图/视频的，不用文档和口头描述代替。
- **不伪造完成**：没跑、没拍、没验证的，写「未验证 / 未完成」，不写「已完成」。
- **不擅自扩大交付**：没让打包就不导出 exe/压缩包；没让发布就不上传；没让改版本就不动前两位。
- **最小扰动**：优先改现有结构，不顺手重构无关文件，不清理用户既有未跟踪文件。
- **证据先于声明**：报告里的每个「通过」都要有命令、文件或截图对应。
- **兼容现有玩家路径**：玩法/UI 改动要过 LAN 与旧客户端兼容检查；界面沿用现有机器面板风格。
- **美术先对齐**：沿用既有风格是默认推荐；重新包装必须让用户选，并给影响面与迁移成本。

## 3. 非程序优化的锚点与接口

- **视觉锚点**：16 色板、1px 深色描边、2:1 等距、禁抗锯齿与写实材质；以 `docs/01-风格与玩法总纲.md` 和 `art/01–03` 为准。
- **UI 锚点**：`UiSkin.machine_shell` / `machine_plate` / `machine_surface` / `machine_button` / `machine_slot`；字体 `SystemFont`（Microsoft YaHei UI 等）并调用 `UiSkin.pixelate`；遮罩 `UiSkin.SOFT_SCRIM`；标题栏「图标井 + 大标题 + 灰色副标题 + 右上角杏色 ×」。参考 `game/scripts/storage_ui.gd`、`game/scripts/logistics_ui.gd`。
- **音频锚点**：现有音乐/音效资产与 `Music_and_SFX_Guide.md`；新音色先给参考与试听方案，不直接替换全局音床。
- **提示词接口**：生图/生视频/音频生成或素材检索是唯一手段；agent 不手绘、不手搓音频冒充生成结果。先按 G2 给「行话 + 人话」选项，用户选定后重写提示词/规格，再执行。
- **临时占位**：必须标「临时」并写回滚点；交付前替换或经用户明确保留。

## 4. 实机证据配方

### 4.1 Godot 运行与截图

- 引擎：`C:\Users\tudou\Desktop\Godot_v4.7.2-stable_win64.exe`（以实际安装为准）。
- 无头测试：`--headless --path game --script res://tests/<test>.gd`。
- 实机截图：`--path game -- --shot=game/shots/<name>.png --tod=<0..3> --zoom=<n> --hud=<0|1> --shot-delay=<sec>`（0=清晨、1=正午、2=黄昏、3=夜晚）；UI 截图脚本在 `game/tests/*_shot.gd`，用真实窗口跑，不用 `--headless`。
- 采集后必须打开图片确认不是黑屏/空场景/旧图；必要时补局部特写。

### 4.2 展示页

- 构建：`python tools/build_showcase.py`；校验：`python tools/build_showcase.py --check`。
- 产物：根目录 `Mossbrook.html`；证据截渲染后的页面，不截源文件。
- 只改展示页不涉及游戏包体；仍要写版本日志（按 `mossbrook-showcase-sync`）。

### 4.3 通用工具链

- Python：`C:\Users\tudou\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`；系统 `python` 指向 Microsoft Store 时用这个。
- 图片校验：Pillow 12.3.0；PNG 尺寸/非空校验可用 Pillow。
- 浏览器截图：Chrome 在 `C:\Program Files\Google\Chrome\Application\chrome.exe`；headless 在受限沙箱下可能因命名管道失败，需完整访问权限；命令加 `--no-sandbox --disable-gpu --hide-scrollbars`，用独立 `--user-data-dir`。
- 视频：本机无 ffmpeg 时，用现有 Python 合成脚本或 GIF；没有视频就交截图 + 动作说明，并标「未覆盖动态」。

## 5. 版本、打包、发布边界

- 版本号前两位只由用户决定；末位随每次**实际更新**加一（`mossbrook-versioning`）。
- **只有用户当轮明确说「打包 / 出包 / 发版 / 出交付包」**，才导出游戏本体、生成 `build/` 下 exe 或压缩包；没下令就停在工作区改动。
- 展示页 `Mossbrook.html` 可随时构建；上传服务器按 `mossbrook-deploy`，未让发布不传。
- 交付包文件名必须带完整版本号；不重复打包制造大体积冗余。

## 6. 玩法/UI 改动的额外门

- 新增或修改玩法、规则、房间状态、游戏 UI：先加载 `mossbrook-lan-feature`；除非用户明确限定单机，否则核对房主权威、持久化、客户端同步、旧客户端兼容。
- 新界面必须沿用机器面板风格；不要自造配色、圆角卡片或另一套阴影。
- 面向玩家的功能/界面/操作/内容/修复：完成后按 `mossbrook-showcase-sync` 写更新日志并构建/校验展示页。

## 7. 工作区边界

- 不 `git clean`、不批量删未跟踪文件；工作区有大量用户既有产物。
- 不把调试端口公开到公网；证据不含 API Key/令牌。
- 不擅自启动/聚焦用户桌面窗口；浏览器页面操作优先后台，截图除外。
- 运行产物放 `docs/agent-runs/<run>/`、`game/shots/` 或 `art/` 的明确子目录；临时文件交付前清理，并在 G5 说明。
