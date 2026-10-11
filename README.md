# MyConfig

这是个人软件配置存储仓库，用于集中保存和管理自己使用的配置文件。

配置内容主要服务于个人使用习惯，不保证适用于其他人的环境。

## 项目路径

仓库按使用平台和工具类别组织配置。目前的目录结构如下：

```text
MyConfig/
├── README.md       # 仓库说明
├── AI/
│   └── skill/      # AI skills 及安装、使用和维护说明
└── Linux/
    └── .vimrc      # Linux 环境下的 Vim 配置
```

`Linux/.vimrc` 是仓库内的相对路径，不要求仓库克隆到固定位置。需要在 Linux 上使用时，可将它复制到用户主目录的 `~/.vimrc`，或创建指向该文件的符号链接。

AI skills 保存在 `AI/skill/`，目前包含用于分轮追问和理清想法的 `grill`。安装、使用示例和最佳实践见 [AI Skills 说明](AI/skill/README.md)。
