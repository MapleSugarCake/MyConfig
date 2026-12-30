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
| [grill](grill/SKILL.md) | 分轮追问计划、决定或想法，检查目标、约束、取舍、隐含假设和遗漏；适用于技术与非技术问题 | `$grill 用细问强度帮我理清这个计划：……` | 无额外工具或软件依赖 |

这里只列出本目录维护的 skills，不包含本机其他位置或插件安装的 skills。

```text
AI/skill/
├── workspace-init/        # SKILL.md、agents/、scripts/、assets/templates/
├── workspace-assistant/   # SKILL.md、agents/
├── README.md
└── grill/
    ├── SKILL.md           # 名称、触发条件和执行流程
    ├── LICENSE            # 原始 MIT 许可证
    └── agents/
        └── openai.yaml    # 显示名称、简短描述和默认提示词
```

`grill` 从本机 `~/.agents/skills/grill` 完整复制，保留原始内容和许可证。许可证署名为 Matt Pocock；本仓库保存的是复制时的本地版本。

## 安装

Windows、Linux 和 macOS 使用同一条命令，需要先安装 Node.js（包含 `npx`）：

```sh
npx skills@latest add MapleSugarCake/MyConfig -g --skill grill
```

`-g` 表示安装到当前用户，`--skill grill` 指定安装 `grill`。按提示选择要使用的 AI 工具；只安装到当前项目时，去掉 `-g`。命令格式参考 [skills CLI 文档](https://github.com/vercel-labs/skills#install-a-skill)。

GitHub 命令安装已推送的版本。使用尚未推送的本地版本时，在本仓库根目录运行：

```sh
npx skills@latest add ./AI/skill -g --skill grill
```

安装后即可在 AI 工具中选择 `grill` 使用。

## 使用 grill

建议明确写出 `$grill`，同时提供想法、已有决定、限制和希望的强度：

```text
$grill 用细问强度帮我理清这个计划：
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

未指定强度时，skill 会先询问；过程中可以随时调整。问题按轮次推进，有依赖的问题等前提明确后再问。重要未知不再明显影响下一步时停止，最后总结“已确定 / 暂未确定 / 下一步”，等待用户确认后开始重要执行。

## 最佳实践

- 提供真实上下文：说明目标、时间、资源、已确定事项和可调整事项，帮助追问集中在关键取舍上。
- 根据任务选强度：小决定从浅问或常规开始；影响较大的方案可用细问、深挖或拷打。
- 逐轮回答：明确区分事实、猜测和偏好；不知道的内容直接说不知道。
- 已经明确的简单执行任务直接执行；需要理清思路或检查方案时再调用 `grill`。
- 把一个 skill 聚焦在一个流程上，触发条件与适用范围写清楚，避免多个 skill 职责重复。
- 将稳定流程放进 `SKILL.md`，将安装方式、清单和示例放在本 README；不要把某次对话的临时结论写进通用流程。

## 维护约定

1. 以仓库中的版本作为后续维护来源。修改后重新安装；从 GitHub 安装前，先将更新提交并推送到仓库。
2. 新增 skill 时，建立 `<skill-name>/SKILL.md`，保留 `name` 和 `description` 元数据；按需加入辅助文件，并同步更新上面的清单、目录结构、依赖和示例。
3. 更新第三方 skill 时保留许可证与署名，记录来源和有意义的本地改动；避免只复制主文件而丢失引用的资源。
4. 发布更新后，可运行 `npx skills@latest update grill -g` 更新全局安装的 `grill`；本地版本使用上面的本地安装命令重新安装。
5. 修改后执行 `git diff --check`，检查 Markdown 链接、文件结构、元数据和 README 清单是否一致。
6. 修改 `grill` 的行为后，实际试用：指定强度应直接开始；未指定应先询问；多轮应遵守问题依赖；结束应有三项总结并等待确认。至少覆盖一个技术场景和一个非技术场景。
