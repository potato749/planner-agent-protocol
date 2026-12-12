# 实机证据采集配方

配套 `SKILL.md` 第 8 节。原则：**真实运行、能证明改动、可复现**。没有证据就写「未取得实机证据」，不要拿设计稿凑。

> 多步任务和活动 goal 至少 1 张实机图/视频；日志、JSON、构建输出只能补充，不能单独交差。纯文档任务交「成品渲染图 + 生成命令」。

## 1. 证据目录与命名

```text
docs/agent-runs/<run>/
  session.md
  evidence/
    01-<what>.png
    02-<what>.png
    03-command.txt        # 命令、时间、版本/提交、退出码
    04-log.txt
```

- 编号按报告引用顺序；文件名写「拍的是什么」，不写 `screenshot1.png`。
- 每次采集把命令、时间、版本/提交、退出码写进 `session.md` 或 `03-command.txt`。
- 版本来源：`game/project.godot` 的 `config/version`；没有版本的文件改动可写 git 短哈希或时间。
- 截图/视频里不得出现 API Key、令牌、私钥；必要处打码并在报告说明。

## 2. 按交付类型选证据

| 交付 | 最低证据 | 推荐命令/方式 |
|---|---|---|
| 多步 / 活动 goal | 实机图/视频至少 1 件 + 可溯源表 | 按下面各类型选，不能用「纯日志」替代 |
| Godot 主场景/世界观感 | 1280×720 实机截图 1 张 + 局部特写 | `--shot=... --tod=... --zoom=... --hud=...` |
| UI 面板 | 真实窗口截图 1–2 张（默认态 + 边界态） | `--script res://tests/*_ui_shot.gd` |
| 音频/环境声 | 带声视频 1 段，或音频文件 + 触发日志 + 试听记录 | 录制开关前后与起停瞬间 |
| 交互/动画/战斗/手感 | ≤15 秒视频或 GIF，覆盖关键动作 | 见 §5 |
| 纯逻辑/数据 | 可复现命令 + 退出码 + 关键日志行 | `--headless --script res://tests/xxx_test.gd` |
| 展示页/网页 | 构建校验 + 浏览器截图 | `python tools/build_showcase.py --check` + Chrome |
| Blender 资产 | 多视角渲染图 + 导出校验 | `blender_render` / `blender_validate_export` |
| Office/PDF | 渲染图 + 可打开的文件 | `office-render` |
| 发布/部署 | 部署命令输出 + 线上页面截图 | 领域技能（如 `mossbrook-deploy`） |

## 3. Godot 实机截图（本工作区已验证路径）

Godot 可执行文件（本机）：

```text
C:\Users\tudou\Desktop\Godot_v4.7.2-stable_win64.exe
```

主场景截图（真实渲染窗口，不要 `--headless`）：

```powershell
& "C:\Users\tudou\Desktop\Godot_v4.7.2-stable_win64.exe" `
  --path "C:\Users\tudou\Desktop\VibeCoding\game" `
  -- --shot=C:/Users/tudou/Desktop/VibeCoding/docs/agent-runs/<run>/evidence/01-world.png `
     --tod=0.06 --zoom=21 --hud=0 --shot-delay=20
```

- `--tod`：0=清晨、1=正午、2=黄昏、3=夜晚（按 README，实测以现有截图脚本为准）。
- `--zoom`：镜头缩放；`--hud=0` 隐藏 HUD；`--shot-delay` 等加载稳定后再截。
- F2 手动截图也可以，但要记录按 F2 时的场景状态。
- UI 面板截图：用真实窗口 + 对应 `game/tests/*_shot.gd`，例如：

```powershell
& $godot --path "C:\Users\tudou\Desktop\VibeCoding\game" --resolution 1280x720 `
  --script res://tests/furnace_ui_shot.gd
```

输出位置以脚本内为准（常见 `game/shots/`），采集后复制或引用到 `evidence/`。不要只引用会被下次运行覆盖的路径。

## 4. 测试与日志

```powershell
& $godot --path "C:\Users\tudou\Desktop\VibeCoding\game" --headless `
  --script res://tests/<name>_test.gd
```

- 成功行通常形如 `<name>_OK`；同时检查 `SCRIPT ERROR`、`Parse Error`、`Failed`。
- 退出码 0 不等于通过；把关键结果行贴进报告。
- 需要复现时保存完整 stdout/stderr 到 `evidence/04-log.txt`。

### 4.1 多人/LAN 证据矩阵

房间/同步/持久化改动至少覆盖：单机默认值 → 单机修改并重进 → 房主开房 → 客机进房与房主一致 → 房主修改 ≤1s 同步到客机 → 断线重连恢复 → 旧版本端不崩（忽略未知字段）。证据用双实例截图或录屏 + 房间日志；同时按 `mossbrook-lan-feature` 的验收项核对。没有明确规格时，延迟类指标默认容差 ±20%，并在对比表里写清口径。

## 5. 视频/GIF

本机 PATH 中没有 ffmpeg。可选路径按可靠性排序：

1. **窗口帧序列 + GIF**：PowerShell 定时 `CopyFromScreen` 截取窗口区域为 PNG 序列，再用 Pillow 合成 GIF（依赖已装）。适合 UI/短交互。
2. **Godot Movie Maker**：`--write-movie <out.avi> --fixed-fps 30 --quit-after <frames>`，适合能自动跑的演示场景；需要真实渲染。
3. **浏览器录屏**（展示页）：Chrome DevTools Protocol 的 `Page.startScreencast`，或 wincu 截图逐帧。
4. 外部录屏工具（OBS 等）：如果用户本机有，优先用它，报告写明工具与时间。

无论哪种：≤15 秒、覆盖关键动作与前后状态、能看出是新改动；不能只录静态画面。

## 6. 展示页/网页截图

```powershell
python tools/build_showcase.py
python tools/build_showcase.py --check
```

- 用本机 Python 不可用时，换工作区运行时的 `python.exe`。
- 截图：

```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --headless=new --no-sandbox --disable-gpu --disable-breakpad `
  --disable-crash-reporter --hide-scrollbars `
  --user-data-dir="C:\Users\tudou\Desktop\VibeCoding\.chrome-tmp" `
  --screenshot="C:\...\evidence\05-showcase.png" `
  --window-size=1440,2400 "file:///C:/Users/tudou/Desktop/VibeCoding/Mossbrook.html"
```

- DSH 的 Windows 沙箱可能拒绝 Chrome 的命名管道（表现为 `mojo platform_channel` 或 crashpad `OpenProcess: 拒绝访问`）。先加 `--no-sandbox` 和 `--user-data-dir` 重试；当前会话若已是 `danger-full-access` 可直接跑。仍失败就改用宿主截图工具或如实写「未取得网页截图」，不要为了截图绕过发布门，也不要反复重试同一命令。
- 截图后检查：页面是否完整加载、是否有横向滚动条、文字是否被裁、离线页是否真的更新。

- 离线页与源页都要看：源页改了但离线页没重建，是常见假完成。

## 7. Blender

- 预览/渲染：`blender_render`（指定相机/帧/分辨率）或 `blender_preview`；产物直接进 `evidence/`。
- 交付资产：`blender_validate_export` 校验 GLB/GLB 结构；报告里给面数、材质、UV、包围盒。
- 对比图：同一视角的前后两张，或参考图与成品的并排图（可用 Pillow 拼接）。

## 8. Office/PDF

- 用 `office-render` 把 docx/xlsx/pptx 渲染成 PNG/PDF，截图检查版面、分页、字体。
- 校验：重新打开文件、检查页数/工作表/幻灯片数，不只看出生成了文件。

## 9. 对比表与结论

| 指标 | 预估 | 实测 | 差异 | 判定 |
|---|---|---|---|---|
| 分辨率与裁切 | 1280×720 无裁切 | 是 | 0 | 通过 |
| 新面板可见 | 是 | 是 | 0 | 通过 |
| 自测 | 0 失败 | 2 失败 | +2 | 不通过 |
| 视频覆盖关键动作 | 1 段 | 未采集 | 缺 | 不通过 |

- 判定只写 `通过` / `不通过`；实测缺数据不能判通过。
- 不通过必须写原因与修复计划；修复后重采，不复用旧证据。
- 总报告引用证据编号，不重复贴大段日志。

### 9.1 可溯源表

G5 必须有一张「断言 → 证据 → 命令/文件 → 时间」表；每一行对应报告里的一条「完成/通过/已修复」。

```text
| 断言 | 证据 | 命令/文件 | 时间 |
|---|---|---|---|
| 自测 20/20 | evidence/01-selftest.log | python check_session.py --selftest | 2026-12-10 01:00 |
| 面板无裁切 | evidence/02-panel.png | Godot --script res://tests/panel_ui_shot.gd | 2026-12-10 01:05 |
```

- 证据路径必须存在；命令必须能重跑；时间用采集时间。
- 「我认为通过」「目检没问题」不算证据；要么给路径/命令，要么写未验证。
- 同一断言多个证据时全列；不要把多条断言塞进一行。

## 10. 自检清单

- [ ] 多步/Goal 有至少 1 张实机图/视频，不是只有日志。
- [ ] G5 可溯源表每行有断言、证据、命令/文件、时间，路径都能打开。
- [ ] 证据是本轮真实运行产生的，时间/版本/命令齐全。
- [ ] 截图能看出改动（新 UI、新行为、新内容），不是只截了标题栏。
- [ ] 视频/GIF 覆盖关键动作与前后状态。
- [ ] 测试日志含关键结果行与退出码。
- [ ] 文件在 `evidence/`，路径可点开，命名可读。
- [ ] 无密钥、无个人信息、无不该公开的服务器信息。
- [ ] 对比表每行都有实测值，结论与实测一致。

## 11. v2.3 证据清单（机器可校验）

`session.json` 的 `evidence[]` 是唯一事实源；`session.md` 里的表格由 `protocol.py report` 生成，不手抄。

| 字段 | 必填 | 校验 |
|---|---|---|
| `id` | 是 | 唯一，被 step 引用 |
| `kind` | 是 | image/video/log/doc/build/data/audio |
| `path` | 是 | 相对会话目录，不得逃出 |
| `sha256` | 是 | `seal` 计算；`check` 重算，不一致即失败 |
| `size` | 是 | 与文件实际大小一致 |
| `mime` | 是 | 采集时推断 |
| `command` | Strict 必填 | 实际命令，不是「跑了一下」 |
| `exit_code` | Strict 必填 | 实际整数退出码 |
| `captured_at` | 是 | ISO-8601 |
| `git_commit` | Strict 必填 | 与 HEAD 比对 |

```powershell
python tools/protocol.py evidence-add --session <run>/session.json `
  --id E1 --kind image --path evidence/01.png `
  --command "python tools/capture.py" --exit-code 0
python tools/protocol.py seal --session <run>/session.json
python tools/protocol.py check --session <run>/session.json
```

- 证据文件名带序号与含义（`01-selftest.log`、`02-board.png`），不要 `tmp.png`。
- 同一断言多个证据时，step 的 `evidence_ids` 全列。
- 截图必须能看出改动；日志只作补充。1×1 占位图即使哈希通过也不算实机证据。
