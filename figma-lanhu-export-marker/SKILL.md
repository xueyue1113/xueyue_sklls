---
name: figma-lanhu-export-marker
description: Use when a design-source SVG needs Figma asset export marking, 蓝湖切图清单、多个素材实例漏导出排查，或需要核对每张设计稿的导出设置。
---

# Figma 素材导出标记与蓝湖交接

为每个可导出素材实例生成清单并设置 Export，按设计稿统计预期与实际实例数。先区分“已生成清单”“已在 Figma 标记”和“蓝湖已可下载”三个完成状态。

## 输入与执行范围

检查 SVG、现有 manifest 和目标 Figma 页面。使用用户提供的素材类别与导出格式。

当前插件的整理操作覆盖**当前 Page 中被识别为 screen 的全部顶层稿件**，与选中哪个帧无关，并会清理这些稿件的旧导出标记。自动分类主要依据名称和尺寸。先通过诊断与全页预览核对范围。

用户只允许处理一稿时，将目标稿放到单独的工作页面或副本中再操作。上传蓝湖是独立的外部操作，根据用户授权执行。缺少 Figma 操作能力时，交付清单及插件文件，并说明实际标记仍需在 Figma 完成。

## 第一步生成并核对清单

所有脚本路径相对于本 skill 目录。

```powershell
python scripts/build_manifest.py "<设计源.svg>" --stats
python scripts/build_manifest.py "<设计源.svg>" -o "<manifest.csv>"
```

生成器读取带 data-name 与 data-export 的 SVG 元素，包括直接声明的矢量节点。同类实例的 -12、空格加数字后缀会归一为基名。格式为每行 name,PNG 或 name,SVG。

同一基名出现格式冲突时，生成器告警并采用首次格式，交付前按实际资产意图处理冲突。若节点同时给父组和子节点声明导出，检查是否有重复切图。

没有导出属性时，可使用插件“按命名自动推断”，也可先补足明确的导出属性。自动推断主要识别 panelbg__、card__、icon__、image__、photo__、bg-top、table-bg、china-map-。`page-bg`（含 `page-bg__*`）与 `chartref__` 默认排除，用户需要图表参考切图时在清单显式声明，或上游 `html_to_design_svg.py` 传 `--export-charts`。

## 第二步载入插件与检查范围

在 Figma 桌面版的开发插件入口导入 plugin/manifest.json。实际版本以 plugin/code.js 的 PLUGIN_VERSION 和运行面板为准。

推荐操作顺序如下。

1. 载入本次清单，或按名称自动推断。
2. 运行诊断，核对当前 Page 的 screen、lib、legacy 分类与目标稿件数。
3. 导出预览 CSV，核对每张稿的素材、数量和格式。预览覆盖整理操作会处理的全部 screen。
4. 执行“整理并标记”，逐帧核对写入结果。
5. 导出实际结果 CSV，按稿件和图层核对匹配实例。
6. 用户已授权上传时，在蓝湖插件中上传目标稿，再到标注页实际下载抽查。

自动推断汇总所有目标稿件，后续稿独有的素材也应进入清单。结果里区分素材类别数和实例数，同一基名的每个实例都要设置 Export。

“清空旧标记”会清理当前 Page 所有顶层节点内的标记。“移除旧板”会按名称匹配删除旧板。普通标记任务使用整理操作即可，按用户具体清理需求决定是否调用额外按钮。

## 图层约定

| 名称 | 用途 | 通常格式 |
| --- | --- | --- |
| panelbg__* | 模块背景与边框 | PNG |
| card__* | 卡框与分隔 | PNG |
| icon__* | 图标 | SVG 或 PNG |
| image__*、photo__* | 品牌图、场景图、照片 | PNG |
| china-map-* | 地图底、流向、点位 | 按素材类型 |
| chartref__* | 图表位置参考 | 默认跳过 |

素材总板单独识别。只有用户需要时才用“也标素材总板”，并核对额外下载项。

## 回归与验收

修改插件后，用本次 SVG 和清单运行现有模拟测试。

```powershell
node plugin/sim_test.cjs "<设计源.svg>" "<manifest.csv>"
```

模拟测试核对多帧标记行为，不能证明 Figma 实际导入或蓝湖下载成功。仓库的 .github/scripts/test_visual_skill_scripts.py 还覆盖不同稿件独有素材的自动推断与全页预览。

最终报告列出目标稿件、素材类别数、实例数、格式冲突、未匹配项、实际标记数和验证状态。诊断日志中的“可以上传”只作操作提示，实际导出仍按清单逐项核对。

## 与上游闭环衔接

与 `fvs-to-design-source` 和 `html-screen-to-design-source` 形成闭环时，上游生成的 `design-layered.svg` 已满足三项前置对齐：①每个可导出 `<g>` 的 `id` 与 `data-name` 一致（Figma 导入后图层名可直接匹配清单）；②相同哈希素材已按 `<base>`、`<base>-2`… 命名（经 `build_manifest.py` 归一为 1 类 × N 实例）；③`page-bg` 与默认 `chartref__` 不带 `data-export`，且纯文字层不带 `data-export`。先跑 `build_manifest.py` 再跑 `node plugin/sim_test.cjs <SVG> <manifest.csv>`，全部命中后再进 Figma 桌面端操作。

## 常见问题

| 现象 | 检查 |
| --- | --- |
| 同名素材只有一个可下载 | 基名归一和每个实例的 Export |
| 某张新稿漏标 | 全页清单是否包含它独有的名称 |
| 预览数量与标记数量不同 | 顶层范围、重复导出父子层、素材总板和未登记标记 |
| 清单无法匹配 | 导入后图层名是否被拍平或重命名 |
| 已标记但蓝湖无法下载 | 实际上传的稿件、标注页和下载验证 |
| 选中一帧后其他稿也变化 | 当前插件按全部 screen 执行，先核对页面范围 |
