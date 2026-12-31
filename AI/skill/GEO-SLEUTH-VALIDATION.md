# geo-sleuth 运行验证

验证日期：2026-11-02（Asia/Shanghai）。

结论：当前 Windows 用户环境已能运行已安装 geo-sleuth 的 OCR、CLIP、DINOv2、SIFT、卫星瓦片、高程、街景及反向搜图路线。依赖和模型缓存补齐后，在新进程中使用默认 `uv run` 的本地诊断、模型匹配和 `intake.py --no-rev` 均成功。在线服务存在速度和节点可用性差异，不能据此承诺每张照片都能定位或所有服务始终可用。

## 范围与环境

- 安装目录：`C:\Users\maple\.agents\skills\geo-sleuth`。
- 上游提交：`1a9ecee153b02e2db2e62352002fa5b17bbd819d`；项目副本在 `AI/skill/geo-sleuth/`。本次未修改两处技能代码、数据或许可证。
- 实际模型环境：Python 3.12.14、torch 2.15.0+cpu、transformers 5.22.1、huggingface_hub 2.4.0、OpenCV 5.0.0、Pillow 13.0.0；本次使用 CPU，未验证 CUDA。
- DINOv2：`facebook/dinov2-small`，缓存 main revision `ed25f3a31f01632728cabb09d1542f84ab7b0056`。
- CLIP：`openai/clip-vit-base-patch32`，缓存 main revision `3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268`。
- 依赖安装在 uv 的脚本隔离环境，模型下载到用户 Hugging Face 缓存；未配置 API 密钥，未修改持久 uv、代理或系统配置。
- OCR 和反向搜图使用本次生成的中英文测试图；匹配使用自制场景、对比度/JPEG 变体和无关对照。地图、街景使用公开地点，未上传私人照片。

## 已运行验证

| 路线 | 实际结果 | 证据 |
| --- | --- | --- |
| 在线诊断 | 百度识图、百度全景、Yandex、Google 卫星、高程、Hugging Face 的 HTTP 探测通过；Google 街景返回有效全景 ID；Overpass 12 秒状态探测超时，因此该次 doctor 总体 `ok=false` | `doctor-network.json` |
| Overpass 实际查询 | 使用上游 `osm._post` 顺序查询埃菲尔铁塔附近小范围景点；主站约 31.86 秒后返回非空要素。两个备用节点各 40 秒超时，未把它们记为通过 | `overpass-queries.json`、`probe-overpass.py` |
| OCR | RapidOCR 实际识别到“北京路123号”“BEIJING ROAD 123”“地图侦探测试图片”，分别约 1.00、0.961、1.00 置信度。另有一个分块识别产生的重复字符“3”，保留原始结果 | `ocr.json`、`ocr-annotated.png` |
| 百度反向搜图 | 实际上传测试图、打开搜索页面并解析出 30 条相似图片 | `reverse-search/ocr-input_baidu.json` 和同名 PNG |
| Yandex 反向搜图 | 实际上传测试图，返回文字/标签及结果链接。只确认流程和响应，不认可搜索结果的相关性，不访问结果站点 | `reverse-search/ocr-input_yandex.json` 和同名 PNG |
| Google 街景 | 在涩谷测试点查询、下载和渲染成功；已目视检查真实画面。获取到的是车站内全景，未把它称为道路实景 | `streetview.jpg`、`streetview.index.json` |
| 百度全景 | 天安门公开地点返回全景 ID `09002200121707111537351962M`、道路和 WGS84 坐标；未进一步验证百度全景渲染 | `baidu-near.json` |
| 高程 | 在 `37.8978,-122.5808` 实际下载/解码高程瓦片，输出 `142 m`。只验证计算链路，不将此数值作为测绘真值 | `elevation.stdout.log`、`.geo-cache/dem/` |
| CLIP 卫星分类 | 获取桥梁、海面和林地三张真实卫星样本，无空白瓦片。桥梁预设得分依次为 0.9570、0.2001、0.0180，桥梁排第一；分数是排序依据，不是定位置信概率 | `satellite-verified.json`、`satellite-verified.jpg` |
| DINOv2 + CLIP + SIFT | 两种模型真实推理后，已知匹配变体排第一：全局得分 0.9983，461 个 SIFT 内点；两个无关对照均为 0 内点 | `match.json`、`match-top.jpg` |
| 模型缓存与默认命令 | 新进程设置 `HF_HUB_OFFLINE=1`，以默认 `uv run` 重跑两种模型及 SIFT，结果相同；模型加载各约 0.2 秒，确认无须再次联网下载权重 | `match-warm.json`、`match-warm.stderr.log` |
| 默认诊断 | 缓存补齐后，不加官方源覆盖参数的 `uv run doctor.py --json` 返回 `ok=true`，仅检查本地环境 | `doctor-default.json` |
| 集成入口 | `intake.py --no-rev` 成功串联元数据、八张边缘/角落裁图、三张图像变体和 OCR；临时源覆盖与随后不带覆盖的默认新进程均返回 `result=ok`，四个步骤状态均为 `ok` | `intake-verified/intake.json`、`intake-default-warm/intake.json` |

首轮卫星测试中一个标为林地的坐标实际落在海上，目视检查后更换林地坐标并独立重跑。原始 `satellite-ranking.json` 和图片保留；上表使用纠正输入后的 `satellite-verified.*`，不修改原始输出冒充正确输入。

结果校验脚本 `verify-results.py` 检查上述保存的行为输出，13 项通过、0 项失败。这里的计数是结果校验项数，不能代替全量回归测试，也不代表所有备用服务均通过。

## 首次依赖问题与处理

直接运行集成入口时，原有 Python 镜像对 `imgprep.py` 所需的 numpy 元数据返回 404，导致 edges/variants 失败。`intake.py` 此时仍可返回退出码 0，但 `intake/intake.json` 中为 `result=partial`，因此不能只检查命令退出码。

处理方式是仅在本次 PowerShell 进程设置下列变量，让配置也传给 `intake.py` 启动的 uv 子进程；重跑后所有启用步骤均成功。未修改上游脚本或持久配置。

```powershell
$env:UV_DEFAULT_INDEX = 'https://pypi.org/simple'
$env:UV_NO_CONFIG = '1'
```

仅给外层 `uv run` 加 `--default-index` / `--no-config` 参数，不能保证子脚本也使用相同参数。补齐缓存后，默认新进程的诊断、匹配和集成入口已通过；以后新增依赖或清理缓存后若镜像再次 404，可按上述方式临时运行。

## 复现命令

先进入本报告下方链接的证据目录，或运行其 `make-fixtures.py` 在新的可写测试目录生成同名输入。以下 `$geoSkillDir` 指向实际安装目录。首次环境准备使用上一节的临时源设置。

```powershell
$geoSkillDir = Join-Path $HOME '.agents/skills/geo-sleuth'
uv run "$geoSkillDir/scripts/doctor.py" --network --json
uv run ./make-fixtures.py
uv run "$geoSkillDir/scripts/ocr.py" ocr-input.png --out ocr.json --draw ocr-annotated.png
uv run "$geoSkillDir/scripts/revimg.py" ocr-input.png --out-dir reverse-search --similar-pages 0 --similar-sheet 0
uv run ./probe-overpass.py
uv run "$geoSkillDir/scripts/gsv.py" sheet --at 35.6595,139.7005 --heading 0 --limit 1 --out streetview.jpg
uv run "$geoSkillDir/scripts/baidu_pano.py" near 39.9087,116.3975
uv run "$geoSkillDir/scripts/terrain.py" elev --at 37.8978,-122.5808
uv run "$geoSkillDir/scripts/sat_scan.py" points --points sat-points-verified.json --preset bridge --top 3 --cols 3 --out satellite-verified.json --sheet satellite-verified.jpg
uv run "$geoSkillDir/scripts/match.py" rank --query match-query.png --images candidates --method both --refine sift --top 3 --out match.json --sheet match-top.jpg
uv run "$geoSkillDir/scripts/intake.py" ocr-input.png --out-dir intake-verified --no-rev
```

缓存复用检查：新进程设置 `$env:HF_HUB_OFFLINE='1'` 后重跑 `match.py`；此设置用于验证缓存，正常定位需要在线下载新资源时不要启用它。`probe-overpass.py` 有意使用小查询、每节点一次和短超时，验证的是上游实际传输与节点响应，没有运行整套长重试逻辑。

## 本机证据

原始 JSON、日志、测试输入、截图和校验脚本保存在独立目录，不放进上游技能目录：

- [行为结果校验汇总](C:/Users/maple/.codex/visualizations/2026/11/02/01a19a7d-19ba-71d1-b674-30db8dcb45ad/geo-sleuth-validation/verification-summary.json)
- [OCR 标注图](C:/Users/maple/.codex/visualizations/2026/11/02/01a19a7d-19ba-71d1-b674-30db8dcb45ad/geo-sleuth-validation/ocr-annotated.png)
- [真实卫星分类图](C:/Users/maple/.codex/visualizations/2026/11/02/01a19a7d-19ba-71d1-b674-30db8dcb45ad/geo-sleuth-validation/satellite-verified.jpg)
- [双模型与 SIFT 排序图](C:/Users/maple/.codex/visualizations/2026/11/02/01a19a7d-19ba-71d1-b674-30db8dcb45ad/geo-sleuth-validation/match-top.jpg)
- [默认入口完整报告](C:/Users/maple/.codex/visualizations/2026/11/02/01a19a7d-19ba-71d1-b674-30db8dcb45ad/geo-sleuth-validation/intake-default-warm/intake.md)

这些绝对链接对应本机验证产物，跨机器或只克隆 Git 仓库时不可用；复现脚本和原始服务结果位于同一证据目录。

## 验证边界

这是安装后的功能冒烟验证，没有用一张未知真实照片完成“发现候选、核实机位、形成定位结论”的端到端任务；不评价复杂街景、模糊小字、其他语言的 OCR 准确率，或跨季节/视角匹配准确率。未运行全部上游测试，未验证 GPU、Google 街景历史批次、百度全景渲染或大范围扫描。Overpass 备用节点超时和 OCR 重复字符属于本次真实观察，保留为限制，不修改上游或系统配置来隐藏它们。
