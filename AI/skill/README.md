# AI Skills

这里集中保存可复用的 AI skill，作为版本管理和跨机器安装的来源。每个 skill 单独一个目录，使用时将整个目录安装到对应 AI 工具的 skill 搜索路径。

## 现有 skills

### AI 项目办公室 V1.1.1

| 技能 | 场景 | 调用示例 | 环境 |
| ---- | ---- | ---- | ---- |
| [workspace-init](workspace-init/SKILL.md) | 新建或首次接管，可只读预览 [AI 项目办公室](../office/README.md) | `$workspace-init 预览接入当前仓库的变化，不写文件。` | Python 3.12+、Git |
| [workspace-assistant](workspace-assistant/SKILL.md) | 直接阅读外部办公桌和决定原文，核对授权、接任、派工与验收 | `$workspace-assistant 接任并继续上次工作。` | Git worktree |

### 其他技能

| Skill | 用途 | 使用示例 | 依赖 |
| --- | --- | --- | --- |
| [grill](grill/SKILL.md) | 用日常语言分轮追问，从实际场景梳理目标、取舍和风险，在聊天中总结 | `$grill 用细问强度帮我理清这个计划。` | 无额外工具或软件依赖 |
| [architect](architect/SKILL.md) | 技术选型时按实际约束给建议，优先沿用现有方案 | `$architect 这个服务怎么部署最省维护？` | 核实价格或支持情况时需要联网 |
| [prove-it](prove-it/SKILL.md) | 按风险验证改动，优先复用已有测试，按需补测 | `$prove-it 验证这次修复，说明结果。` | 优先使用项目已有测试工具，按需使用浏览器 |
| [de-slop](de-slop/SKILL.md) | 手动审查界面层级、交互、可访问性和响应式布局 | `$de-slop 检查这个页面，先给建议。` | 实测需要可访问的界面 |
| [tidy](tidy/SKILL.md) | 手动整理文件、重复逻辑和过时文档，默认只读 | `$tidy 检查 src 目录，列出建议和依据。` | 按项目选择验证工具 |
| [geo-sleuth（地图侦探）](geo-sleuth/SKILL.md) | 结合照片元数据、OCR、以图搜图、地图几何、地形和街景查找拍摄地点或时间，输出证据与误差范围 | `$geo-sleuth 帮我定位这张照片，说明证据和误差范围。` | Python 3.10+、uv、curl；联网查询；反向搜图需 Chrome 或 Playwright Chromium，机器学习模型首次使用时按需下载 |

这里只列出本目录维护的 skills，不包含本机其他位置或插件安装的 skills。

```text
AI/skill/
├── workspace-init/        # SKILL.md、agents/、scripts/、assets/templates/
├── workspace-assistant/   # SKILL.md、agents/
├── README.md
├── grill/
│   ├── SKILL.md           # 名称、触发条件和执行流程
│   ├── LICENSE            # 上游保留的 Matt Pocock MIT 许可证
│   ├── LICENSE.nagi-studio # 上游仓库的 Nagi Studio MIT 许可证
│   └── agents/
│       └── openai.yaml    # 显示名称、简短描述和默认提示词
├── architect/
│   ├── SKILL.md
│   ├── LICENSE            # 上游仓库的 Nagi Studio MIT 许可证
│   └── agents/
│       └── openai.yaml
├── prove-it/
│   ├── references/measure-text.md
│   ├── SKILL.md
│   ├── LICENSE            # 上游仓库的 Nagi Studio MIT 许可证
│   └── agents/
│       └── openai.yaml
├── de-slop/
│   ├── SKILL.md
│   ├── LICENSE            # 上游仓库的 Nagi Studio MIT 许可证
│   └── agents/
│       └── openai.yaml
├── tidy/
│   ├── SKILL.md
│   ├── LICENSE            # 上游仓库的 Nagi Studio MIT 许可证
│   └── agents/
│       └── openai.yaml
└── geo-sleuth/
    ├── SKILL.md
    ├── LICENSE            # 上游根目录的 MIT 许可证
    ├── scripts/           # 定位、环境诊断与数据维护脚本
    ├── references/        # 推理流程、线索与数据源说明
    ├── data/              # 全球电话区号、国家名称、行驶方向等查表数据
    ├── regions/           # 各地区的线索、规则与数据包
    └── tests/             # 上游回归测试
```

## Nagi Studio 定制与来源

基于 2026-12-28 同步的 [nagi-studio/skills 版本 b56f1f0](https://github.com/nagi-studio/skills/tree/b56f1f0801078b13b669ecd4c1c989570c06e9f2)。`grill` 来自 `skills/pondering/`，其余四项来自 `skills/rookie/`。五个技能均以本仓库的定制版为准。

| 技能 | 触发方式 | 本地改动 |
| --- | --- | --- |
| `grill` | 梳理想法或要求追问时可自动触发 | 保留五档强度，仅在聊天中总结。用日常场景解释选项与后果，按用户熟悉程度调整表达，自行判断不影响用户取舍的技术细节。 |
| `architect` | 技术选型时可自动触发 | 优先现有技术栈，无固定提问格式或方案数量。只有明确要求才写决策记录。 |
| `prove-it` | 功能开发、修复、重构和测试时可自动触发 | 优先复用已有测试。新核心功能和高风险变更默认补齐关键缺口，验证充分即停止。区分本次失败与历史问题。文字测量附录也已定制。纠错不自动写入 `AGENTS.md`。 |
| `tidy` | 仅显式调用 `$tidy` | 按职责和引用关系整理，默认只读。没有文件大小或行数门槛，不安装钩子，不主动改 `AGENTS.md`，不顺带清理工作树。 |
| `de-slop` | 仅显式调用 `$de-slop` | 尊重现有风格，可补必要的提示和反馈。按任务检查桌面和手机布局，不强制视觉模板，不自动改 `DESIGN.md`。 |

两个手动技能通过各自 `agents/openai.yaml` 的 `policy.allow_implicit_invocation: false` 限制触发。五个定制版的说明和默认提示词与本地行为一致。

`grill/LICENSE` 保留 Matt Pocock 的署名。上游根目录的 Nagi Studio MIT 许可证保存在 `grill/LICENSE.nagi-studio` 和其余四个技能目录的 `LICENSE` 中。

`geo-sleuth` 来自 [Oldcircle/geo-sleuth](https://github.com/Oldcircle/geo-sleuth) 的 `skills/geo-sleuth`，同步日期为 2026-11-02，上游提交为 [`1a9ecee153b02e2db2e62352002fa5b17bbd819d`](https://github.com/Oldcircle/geo-sleuth/tree/1a9ecee153b02e2db2e62352002fa5b17bbd819d/skills/geo-sleuth)，技能目录树为 `cfb13adfe5707cc5e956978d118ac2795a9bcd54`。完整保留上游 91 个文件，并将同一提交的根目录 MIT 许可证补充为 `geo-sleuth/LICENSE`，共 92 个文件；未修改技能行为。本机原有安装已与该提交内容一致（仅换行符不同），此次补齐许可证并新增项目副本。

## 安装

### 安装或更新 Nagi 技能

**五个定制版统一从本仓库安装，包括 `grill`。** 本机已解除这五项的 Nagi 上游更新登记。迁移已有安装时，先备份并核对全局差异和 `~/.agents/.skill-lock.json` 中的 `skills`。直接复制不会清除旧登记。若仍有这五项指向 `nagi-studio/skills`，仅移除对应的来源登记，保留其他条目和技能目录。

在本仓库根目录运行以下 PowerShell 命令。目标目录应为普通目录，先核对本机独有的改动。复制会覆盖同名文件，额外文件需另行核对。

```powershell
$destination = Join-Path $HOME '.agents/skills'
New-Item -ItemType Directory -Force -Path $destination | Out-Null
foreach ($name in 'grill', 'architect', 'prove-it', 'tidy', 'de-slop') {
    Copy-Item -LiteralPath "AI/skill/$name" -Destination $destination -Recurse -Force
}
```

Linux 和 macOS 下也可以从仓库根目录复制整个目录。

```sh
mkdir -p ~/.agents/skills
cp -R AI/skill/grill AI/skill/architect AI/skill/prove-it AI/skill/tidy AI/skill/de-slop ~/.agents/skills/
```

同步后核对两处文件并在新会话中检查技能清单。若仍显示旧版，重启 Codex。

### 安装或更新地图侦探

从 geo-sleuth 上游安装或更新到 Codex 当前用户目录：

```sh
npx skills@latest add Oldcircle/geo-sleuth -g -y -a codex --skill geo-sleuth
```

本机安装位置为 `~/.agents/skills/geo-sleuth`，已有的 skills CLI 来源登记保持不变。要安装此仓库中的完整副本，在仓库根目录运行：

```sh
npx skills@latest add ./AI/skill -g -a codex --skill geo-sleuth
```

这会将更新来源改为本地副本；继续跟随上游时重新运行上面的上游命令。安装后下一轮即可使用 `$geo-sleuth`，若清单未刷新则重启会话。

## 使用 geo-sleuth（地图侦探）

附上照片并说明已知线索、照片来源和定位用途，例如：

```text
$geo-sleuth 帮我定位这张我拍的照片。
已知在中国，请给出候选地点、证据、坐标和误差范围；无法确认的部分请明确说明。
```

首次使用或遇到运行问题时，先诊断本地环境。Windows PowerShell 可运行：

```powershell
$geoSkillDir = Join-Path $HOME '.agents/skills/geo-sleuth'
uv run "$geoSkillDir/scripts/doctor.py"
# 可选：检查外部服务连通性，不上传照片、不加载机器学习模型
uv run "$geoSkillDir/scripts/doctor.py" --network
```

在 Linux/macOS 中使用 `uv run ~/.agents/skills/geo-sleuth/scripts/doctor.py`。脚本通过内嵌依赖声明由 `uv run` 按需创建环境，不需要向系统 Python 安装全部依赖。诊断不会执行 OCR 或下载模型；反向搜图优先使用 Chrome，缺少浏览器时可运行 `uvx playwright install chromium`，也可在定位时使用 `intake.py --no-rev` 跳过反向搜图。实际定位仍取决于地图、街景、搜索服务和模型资源的可用性。

若 Python 镜像返回依赖 404，可临时使用官方 PyPI，例如 `uv --no-config run --default-index https://pypi.org/simple "$geoSkillDir/scripts/doctor.py"`，不必修改持久配置。`intake.py` 会启动 uv 子进程，此时应在当前 PowerShell 进程设置 `$env:UV_DEFAULT_INDEX='https://pypi.org/simple'` 和 `$env:UV_NO_CONFIG='1'`，让子脚本也使用该配置。

安装校验中，本地诊断和 69 项上游离线测试通过，两处副本的 92 个文件内容一致（忽略 CRLF/LF 差异）。后续运行验证已覆盖真实 OCR、百度/Yandex 反向搜图、卫星/街景/高程下载、Overpass 查询、CLIP/DINOv2 推理和 SIFT；缓存补齐后，默认 `uv run` 的诊断、双模型匹配和 `intake.py --no-rev` 均通过。Overpass 主站查询较慢、两个备用节点超时，OCR 有一个分块重复字符。详见 [运行验证报告](GEO-SLEUTH-VALIDATION.md)，其中记录复现命令、截图、原始证据和验证边界；未完成未知真实照片的端到端定位或全量上游测试。

上游命令中的 `${CLAUDE_SKILL_DIR}` 表示 skill 的绝对路径。在 Codex 中先解析为实际安装目录；PowerShell 中可用上面的 `$geoSkillDir`，项目副本则是 `AI/skill/geo-sleuth`。运行定位时使用单独的可写工作目录保存报告和 `.geo-cache`，不要写入本仓库的 skill 副本。

## 使用 grill

建议明确写出 `$grill`，同时提供想法、已有决定、限制和希望的强度：

```text
$grill 用细问强度帮我理清下面的计划。
我想在两周内整理个人配置仓库，只供自己使用。
已确定：保留 Vim 配置，新增 AI skills。
约束：不引入构建工具，安装步骤要能在 Windows 和 Linux 上复现。
请先追问，最后整理已确定、暂未确定和下一步。
```

也可以自然表达“拷打我这个想法”“帮我想清楚”“挑挑毛病”或 `stress-test this`。这些都是 `grill` 描述中的触发语；要确保选中它，优先使用显式调用。

| 强度 | 适用情况 |
| --- | --- |
| 浅问 | 快速补齐会卡住下一步的关键缺口 |
| 常规 | 把明显没想清楚的地方问明白 |
| 细问 | 检查目标、约束、取舍和默认假设 |
| 深挖 | 主动寻找风险、遗漏和边界情况 |
| 拷打 | 严格挑战前提、模糊回答和冲突要求 |

五档都默认用日常语言，强度只影响追问深度。先说实际场景和选择的后果，遇到必要术语时简短解释。比如讨论多人编辑，先问「两个人同时改同一段文字时，你更希望等对方改完，还是一起改、最后处理冲突？」用户决定可接受的体验，具体实现由助手判断。

已指定强度时直接开始讨论，未指定时先问强度，过程中可以随时调整。问题按轮次推进，有依赖的问题等前提明确后再问。剩余疑问不再明显影响下一步时，停止追问，仅在聊天中简短总结“已确定 / 暂未确定 / 下一步”。重要行动等用户确认后再开始。

`grill` 不询问是否保存决定，不创建或更新决策文件，也不定期输出完整记录。已接入 AI 项目办公室的项目由当班助理按原有流程维护决定，`grill` 不直接读写办公桌或调用助理。

## 使用 architect

```text
$architect 这个已有 SQLite 的个人工具需要跨设备同步。请结合维护成本推荐方案。
```

有实质取舍时再比较备选。需要保存结论时，明确指定记录位置。

## 使用 prove-it

```text
$prove-it 验证新增的导出功能，重点检查正常导出和空数据，已有测试能覆盖的直接复用。
```

先看现有断言能否发现本次可能引入的问题。已有覆盖就运行相关测试。值得长期保护的行为缺少覆盖时，优先扩展相关用例，再考虑新增。权衡出错后果、复发可能性、检查稳定性和维护成本。

- 新增核心功能、数据读写或权限变更，重点验证关键路径和实际风险。可稳定复现且值得长期防范的缺陷补回归测试。
- 重构优先跑已有测试。低风险的配置或样式微调可通过加载检查、实际操作或临时脚本验证。截图和临时检查默认不写入仓库。
- 关键风险已验证、项目要求的检查已完成后就停止。不给用例数量设配额，不为覆盖率数字堆测试，不顺带补历史缺口。未能验证的部分如实说明。

## 使用 de-slop

```text
$de-slop 保留现有风格，修复手机端图表标签重叠，并复查桌面布局。
```

只要求评审时不动代码。图表可参考 [文字测量方法](prove-it/references/measure-text.md)。

## 使用 tidy

```text
$tidy 检查重复逻辑、未引用的代码和过时文档，先列出依据。
```

可以直接指定允许修改的目录和操作。移除工作树需要明确指定并授权，先核对本地文件和独有提交。

## 最佳实践

- 提供真实上下文：说明目标、时间、资源、已确定事项和可调整事项，帮助追问集中在关键取舍上。
- 根据任务选强度：小决定从浅问或常规开始；影响较大的方案可用细问、深挖或拷打。
- 逐轮回答：明确区分事实、猜测和偏好；不知道的内容直接说不知道。
- 已经明确的简单执行任务直接执行；需要理清思路或检查方案时再调用 `grill`。
- 把一个 skill 聚焦在一个流程上，触发条件与适用范围写清楚，避免多个 skill 职责重复。
- 将稳定流程放进 `SKILL.md`，将安装方式、清单和示例放在本 README；不要把某次对话的临时结论写进通用流程。

## 维护约定

1. **五个 Nagi 定制版都不从上游直接更新。** 不整包安装，也不单独从上游重装 `grill`。已卸载的 `checkup`、`team`、`setup-team` 不安装、不登记、不复制到项目。上游新增技能先介绍用途和影响，等用户决定是否加入。
2. **定制版以项目为准。** 将上游新版放入独立临时目录，对照上次来源提交审查差异，只手动移植适用变化。先改 `AI/skill`，再同步到全局。不要恢复五项的 Nagi 更新登记。解除登记无法防止手动覆盖安装。
3. 保留来源、署名、许可证和资源。更新时记录各技能的来源提交、日期和本地差异。检查 `SKILL.md`、`agents/openai.yaml`、附录、README 清单和链接，比较全局与项目文件并运行 `git diff --check`。
4. 核对触发方式和上表的行为边界。检查 `prove-it` 是否为核心功能补齐关键缺口、在已有覆盖或低风险改动时避免重复补测。确认日常开发不会主动整理或改设计规范，纠错不会自动写入长期规则。更新 `grill` 时保留五档强度、通俗表达和聊天总结，避免重新引入保存询问、决策文件或定期输出完整记录的流程。
5. 更新 `geo-sleuth` 时，检查上游最新提交，完整同步 `skills/geo-sleuth/` 并补充同一提交的根目录 `LICENSE`；核对全局安装和项目副本，记录提交、日期及本地差异。全局更新前备份已有自定义内容；同步时排除运行产生的缓存和报告。不要将 Nagi Studio 的来源或许可证用于此技能。至少运行 `doctor.py`、适用的上游离线测试和 `git diff --check`；环境诊断与离线测试不能替代真实照片定位、在线服务和模型推理的验证。
