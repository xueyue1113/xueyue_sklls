---
name: image-to-editable-fvs
description: Use when a user has a dashboard screenshot and wants a FineReport/FineVis/FVS 大屏文件 with editable chart data, KPI text, or other explicitly named components.
---

# 参考图转可编辑 FVS

以参考图保留场景视觉，将用户需要修改的内容替换为实际 FVS 组件。先定义可编辑对象，再核对转换工程和运行环境。

## 明确可编辑范围

| 用户需要编辑 | 必须具备 |
| --- | --- |
| 图表数据 | 原生图表组件、有效数据集 |
| KPI 数字、标签、单位 | 独立文本或数据组件，背景去除原文字 |
| 筛选与联动 | 实际控件、参数和交互绑定 |
| 面板、照片、品牌图 | 独立图层或素材，而非整屏烘焙图片 |

本 skill 自带的擦除与合并脚本实现“底图 + 原生图表”。合并只保留第一场景中的底图和原生图表，截图里的 KPI、标题、表格、筛选器仍是图片。用户需要这些对象可编辑时，使用项目支持的组件转换路径并逐项验收。

## 核对可用输入

先在用户给出的路径和当前工程中寻找以下材料。

- 原始参考图及目标画布尺寸。
- 可复用的 FVS 模板、已有原生图表 FVS，或能生成这些组件的转换工程。
- 图表数据与口径。只有截图时可提取可见值用于示意，来源标记清楚。
- 可选 HTML/ECharts 原型，用于提供图表 option、配色和静态数据。
- 需要实机验收时使用的 FineReport 服务和授权范围。

引擎依赖是外部工程提供的 packages/engine/fvs.cjs，需导出 readXML、writeXML、imageWidget、loadBases，并可从该工程加载 jszip、sharp。本仓库没有提供该引擎、模板或 tools/svg-to-fvs.cjs、tools/fvs-shot-named.cjs。

先核实文件与脚本帮助，再使用工程命令。服务端口和目录由当前项目决定。

## 输入不足时的推进

只有 PNG 时，先完成可编辑对象清单、坐标和数据来源整理。无法从图片恢复真实数据集。缺引擎或模板会阻止生成有效 FVS，此时说明具体缺项，并请求对应工程路径或模板。

用户只要求咨询或规划时，完成方案即可。用户要求实际 FVS 时，持续推进可执行步骤，最终列出仍缺少的生成或验证条件。

## 混合底图路线

适用于用户接受场景/普通文本烘焙在底图、只要求图表数据可编辑的情况。

1. 准备已经包含原生图表和有效数据集的 NATIVE_FVS。已有合格 FVS 可直接使用。
2. 核对第一场景、画布宽高、原生图表数和坐标。HTML 图表采集按实际实例计数，兼容 ECharts 的 canvas/SVG 渲染方式。
3. 在参考图上逐个测量需替换图表的区域，和原生 widget 一一对应，生成坐标表。
4. 在副本中擦除原图表区，生成底图，再与原生图表合并。

**只平移不缩放图表**：缩放图表 widget 会裁掉内部文字（65% 变「65...」）。用坐标表时只把图表中心平移到目标区，保留原始 width/height。确实需要改图表尺寸时，改内部 stringChartCollection 的 radius 等参数，不要拉 widget 外框。
5. 检查包结构、组件、数据集与定位，最后在 FineReport 中打开和修改数据验证。

坐标格式与一个历史案例见 [measured-case.md](references/measured-case.md)。案例得分仅描述当时输入与环境。

## 脚本调用

在外部转换工程根目录设置引擎路径，输入输出均用绝对路径。下面使用 PowerShell。

```powershell
$env:FVS_ENGINE = (Resolve-Path -LiteralPath ".\packages\engine\fvs.cjs").Path
node "<skill目录>/scripts/erase-chart-regions.cjs" "<参考图.png>" "<原生图表.fvs>" "<擦除底图.png>" "<chart-coords.json>" 1920 1080
node "<skill目录>/scripts/merge-editable-fvs.cjs" "<擦除底图.png>" "<原生图表.fvs>" "<输出.fvs>" "<chart-coords.json>" 1920 1080
```

宽高使用实际画布。坐标表可省略，后面的画布参数也随之省略，脚本从 FVS 读取尺寸。已有坐标表时保证 refW/refH 与原图一致，每个 match 唯一对应一个图表。避免一个子串匹配多张图。

当前脚本有以下限制，执行前按实际输入检查。

- 仅处理 stories[0] 的顶层 d-chart 组件，多场景和嵌套图表需先适配。
- 擦除脚本按原图像素坐标做矩形填色，渐变/纹理背景可能留下矩形痕迹。
- 合并脚本按坐标表平移图表中心，保留原图表尺寸。目标区域更小时仍可能超框。
- 合并会清空图表 parent，将组件挂根。嵌套组件应先确认绝对坐标。
- 保留原 ZIP 资源与 TableDataMap 数据段，输出另存文件。

## XML 与数据完整性

修改 editor.tpl 的 store 时，使用引擎 readXML 解码、修改对象后 writeXML 写回。手工替换实体容易双重转义。

TableDataMap 的 RowData 可能包含私有编码，合并脚本保留该段原始文本。验收时实际比较数据集数量与内容，检查图表读取结果。原数据集为空时，原样保留也无法提供真实数据。

## 验收与交付

包结构检查、浏览器预览和 FVS 实机验证分别记录。能生成 ZIP 文件只证明写出了文件。

- 在设计器中打开并逐个选中用户要求可编辑的对象。
- 修改一组图表/KPI 测试数据，预览数值随之变化。
- 检查空值、长标签、图表边界、底图残影、双影和表格完整性。
- 在相同画布下截图核对原图，按需用 big-screen-design-brief 的相似度脚本定位差异。文字与数据另行核验。
- 授权水印或环境遮挡需单独说明。当前相似度脚本没有自动遮罩，处理过的比较必须注明范围。

提供实际 FVS、预览与已验证的可编辑范围。若没有实机环境，明确标注“已生成，未经过 FineReport 实机验证”；若无法生成则写明所缺的引擎、模板或数据，列出已完成的准备工作。
