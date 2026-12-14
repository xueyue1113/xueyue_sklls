---
name: fvs-to-design-source
description: "Use when an existing FineReport FVS must be reflected in HTML, SVG, Figma or Lanhu design materials, especially after text, KPI values, layout or effects changed in FVS and the delivered design assets are stale. 用户提到 FVS 反推、FVS 转 HTML/SVG、帆软改字后同步设计稿、蓝湖素材与大屏不一致时使用。"
---

# FVS 反推 HTML 与 SVG

以用户指定的 FVS 修订和对应的运行预览为依据，交付可离线打开的 HTML、分层 SVG、当前素材和文案核对表。设计交付中的数值和图表保留采集时状态。

## 开始工作

1. 确认源 FVS 路径、页面、画布和输出目录。多页面用 `--story` 指定从 0 开始的页序号，并打开对应运行页面。保留源文件及其 SHA256。
2. 读取 [格式与验收参考](references/fvs-runtime-contract.md)。对照 `editor.tpl`、`store.json`、资源索引和当前运行预览，确认实际显示内容。
3. 运行 `scripts/fvs_to_design.py "screen.fvs" --out "<输出目录>" --story 0 --prepare` 提取结构与素材，再用 `scripts/capture_runtime.cjs` 采集对应 FineReport 页面，最后构建设计源。命令见参考文件。
4. 用相同画布渲染 HTML 和 SVG，与本次 FVS 预览核对。检查标题、数字、表格、渐变方向、描边、图表、地图、遮挡关系及边缘裁切。
5. 输出素材清单与交付说明。需要蓝湖切图时，衔接同目录的 `figma-lanhu-export-marker`，标记导出后再按用户授权上传。

## 处理依据

- `editor.tpl` 内 `DuchampTemplateAttr@store` 提供页面结构，`resources` 将组件资源 ID 映射到归档成员。现成图片直接从归档提取并复用，保留原始哈希、分辨率与透明度。WebP 等格式可按原尺寸无损解码为 PNG，记录原文件与转换文件映射。
- 检查缓存 `store.json` 是否一致，并独立比对预览接口 `/duchamp/store` 返回的结构与源 store。服务返回旧版本时应刷新对应模板再继续。
- 按当前格式判断坐标系。遇到本技能已覆盖的页面绝对矩阵时，子组件坐标直接使用。用 DOM 实测核对分组、旋转和缩放后的边界。
- 实际显示文字取自对应组件的运行 DOM。`name`、`props.value`、`props.values` 可能各不相同，冲突写入核对表。图片内部文字应连同原图片保留，并在需要编辑时单独重建。
- 保留运行时绘制顺序和隐藏状态。标题导出为 SVG `<text>`，记录字体与基线。原生图表、报表块、地图与 iframe 采用对应运行组件的截图烘焙，作为独立图层放回原坐标。实际文案保存在 `texts.csv`，其中 `editable` 标明是否仍为可编辑文字。
- 默认使用后台无界面浏览器。保持组件在原 DOM 中，通过平移完整绘制平面和临时隔离其他组件完成截图，保留原布局、canvas 尺寸与裁切。用户要求独占电脑时，文件处理与无界面渲染继续在后台完成。
- 无法访问预览时，先完成资源与结构提取，清楚列出仍需运行核对的组件。只有可见组件覆盖完整且视觉核对通过，才称为已验证交付。

## 环境与交付

Python 3 解析使用标准库，原尺寸 PNG 转换使用 Pillow。运行核对脚本依赖 Node.js、Playwright 和已有浏览器。可用 `--runtime-root` 指向已安装 Playwright 的工程，`--browser` 指定浏览器。登录状态通过外部 `--storage-state` 提供，临时认证文件存放在交付目录外，采集完成后清理。

交付至少包含 `index.html`、`design.svg`、`assets/`、`texts.csv`、`asset-manifest.json`、`verification.json`、运行与还原预览、交付说明。写明来源哈希、采集时间、页面、缺失项、文案冲突、字体依赖以及设计工具导入的实际验证状态。原始 FVS 中的数据库连接和查询定义应留在源文件内。

复用同目录 `html-screen-to-design-source/scripts/asset_index.py` 验证 SVG 图片均能对应磁盘素材，复用 `figma-lanhu-export-marker/scripts/build_manifest.py` 生成导出清单。根据画面差异继续修正，完成后运行 `scripts/test_fvs_to_design.py` 和仓库校验。


## 闭环：FVS ↔ 契约HTML ↔ 分层SVG ↔ Figma/蓝湖 & FVS

用户要「反推大屏做改版/调版 → 同步 Figma/蓝湖切图 或 转回可编辑 FVS」时走这条统一闭环，使 `fvs-to-design-source`、`html-screen-to-design-source`、`figma-lanhu-export-marker` 三者共享同一份 `design-layered.svg` 枢纽产物：

1. `scripts/fvs_to_design.py <fvs> --out <dir> --story 0 --prepare` 提取 `model.json`、`source-store.json`、原图（静态 WebP/GIF 自动无损转 PNG 到 `render_asset`；动图 WebP/GIF 自动标 `is_animated: true` 保留动画源文件）以及 `.ec`/`.chart` 配置。
2. 可选增强：`scripts/capture_runtime_page.cjs --url <预览URL> --out <dir> --model <dir>/model.json --runtime-root <含playwright的工程> [--user <账号> --pass <密码> | --storage-state <auth.json>]` 采集运行态 `runtime.png` + `dom.json`（含 `themeVars`、`byWidget` 精确样式、基于 Canvas2D 裁切栈跟踪与 Range 字形测量的 `workbooks` 文本坐标、实采 `VanCharts.instances` 图表真实数据、以及每个可见 `d-iframe` 的透明隔离图 `assets/baked/iframe_<id8>.png`；截图前自动等待可见图表/报表块就绪并注入持久 CSS 隐藏水印与调试钮）。离线无服务时可跳过。
3. `scripts/fvs_to_contract_html.py --dir <dir> --out <dir>/loop --echarts <本地echarts.min.js> [--fvs <源fvs>] [--dom <dir>/dom.json] [--values <转录值json>] [--overrides <改版覆盖json>]` 生成契约 HTML。**通用、数据驱动**：
   - `d-image` 对 `is_animated` 动图直接引用并拷贝原始动画源文件（`.webp`/`.gif`）进 HTML `assets/`，静态非 PNG 图引用无损 `render_asset`，保留 `opacity`/`object-fit`，并按 `asset_sha256` 把相同素材归一到同一语义基名（`base`、`base-2`…）供下游蓝湖多实例合并；
   - `d-text-title`/`d-text` 离线即可直接读取 `props.values`（含 `styleConfig` 主题色变量与渐变停靠色），传 `--dom` 时按 `widgetId` 精确融合；
   - `d-workbook-x` 优先采用运行态实采 `dom.workbooks`（含 DOM 富文本与 Canvas 单元格精确坐标/字号/配色），离线按 `38100 EMU/px`、FRFont `size/8`、`.//foreground` 与 `horizontal_alignment`（`2=左/0=中/4=右`）解析可见已用网格，识别 `ColWidthHighlightAction`/`RowHeightHighlightAction` 隐藏辅助列并在公式（`${=A2}`、`FORMAT`、`IF`、`value()`）中求值，保留每个 `<RichChar styleIndex>` 独立字号颜色与 `<Format>` 百分比格式，跳过 `<O t="Image">` 二进制节点；
   - `d-chart-*` 读取落盘 `.chart`（`source_asset`）并融合实采 `dom.charts`（含横向条形图 `d.x` 为值 / `d.y` 为类目、`DefinitionMap` 组合图、`GradientStyle` 渐变、`ConditionAttr` 条件配色、`AxisRange` 范围与步长、`AttrLabel` 后缀及小数位数、`GaugeDetailStyleAttr` 仪表盘与几何自适应 X 轴标签间隔），生成纯 JSON 可序列化的本地 ECharts；
   - `d-iframe` 自动复用隔离透明截图（或裁切 `runtime.png` 兜底）；
   - `--overrides` 支持通用改版叠加：`{fontScale, textReplace:{old:new}, cards:{name:{label,number,unit,rows}}, charts:{name:{...}}}`。
4. `html-screen-to-design-source/scripts/preflight_html.py --html loop/index.html --charts-dir loop` 必须 0 失败。
5. `html-screen-to-design-source/scripts/html_to_design_svg.py --html loop/index.html --out loop/svg --width <W> --height <H> --charts-dir loop --project-root <含playwright的工程>` 产出分层 SVG（含唯一 `id`、`data-name`、`data-export`、`data-chart-option` 与 `letter-spacing`）。再用 `asset_index.py`（0 unmatched）与 `figma_compat.py`（0 issues）验收。
6. **双出口收口**：
   - **设计交付出口（Figma / 蓝湖）**：`figma-lanhu-export-marker/scripts/build_manifest.py loop/svg/design-layered.svg -o loop/svg/manifest.csv` → `node figma-lanhu-export-marker/plugin/sim_test.cjs loop/svg/design-layered.svg loop/svg/manifest.csv` 验证 100% 图层可标 → Figma 插件标记后上传蓝湖。
   - **FVS 回流出口**：`html-screen-to-design-source/scripts/check-fvs-contract.cjs`（或引擎 `parseSvg`）契约自检 → `tools/svg-to-fvs.cjs loop/svg/design-layered.svg out.fvs` 回转可编辑 FVS，报 `images/texts/charts/chartBlank/warnings`。

高保真视图（非闭环编辑用）另走 `scripts/capture_runtime_page.cjs` + `scripts/build_runtime_source.cjs`：原始素材引用原文件、仅烘焙引用不到的渲染面、文字用运行态 DOM 真实样式。无运行态时退路为 `scripts/build_offline_svg.py`。

## 经验与坑（复用清单）

详见 [反推经验与坑](references/fvs-reverse-lessons.md)。每条都是实测踩过的，改代码前先读：

- 显示文字取 `props.values`；`props.value` 可能是旧值。数据集绑定的 `d-text` 其 `values` 是 dict（source/formatter）不是字符串，离线无值时用数据集常量、运行态 DOM 或转录值补，不得跳过也不得用宽松坐标误吞邻近单位。
- `.ec`=报表块、`.chart`=VanChart，落盘路径在 `model.json` 的 `source_asset`（`assets/native-configs/*.ec|.chart`）；切勿把 ZIP 内部 `configFile` 当磁盘路径读取。
- `.ec` 精确网格单位为 **38100 EMU = 1px**，FRFont `size / 8.0 = px`，前景颜色位于嵌套节点 `.//foreground`，`horizontal_alignment` 为 `2=left / 0=center / 4=right`；且 `RowHeight`/`ColumnWidth` 常带尾部空行空列与 `ColWidthHighlightAction` 隐藏辅助列（如 `A2`）；必须只计可见已用行列、剥离 `<text>` 内 XML 换行符、跳过 `<O t="Image">` 二进制内容。
- 能引用的原始素材一律引用原文件（**动图 WebP/GIF 必须直接保留并拷贝原动画文件到 HTML `assets/`**，静态 WebP/GIF 用无损 PNG `render_asset`），**不准烘焙**；只烘焙引用不到的渲染面（图表 canvas / 透明隔离 `d-iframe` / 报表块 canvas），且数据库未连接时的红叉报错面板不得当正常画面烘焙。
- 水印 id 前缀 `c2VydmVyLXdhdGVybWFyaw` 会反复重挂、调试悬浮钮 `#data-sentinel-button` 也要去：截图前注入持久 CSS 隐藏；**禁止事后盖色块**（会切到图表）。
- 渐变标题是 `background-clip:text`：高保真视图读渐变 stops 用 `linearGradient`/背景裁剪还原；但契约 HTML 禁用该 CSS，改用最亮停靠色近似。
- 契约 HTML 硬要求：STATIC_MODE、固定 px 画布、`data-name` 双下划线写在元素自身、真实文本节点、无 `background-clip:text`/`backdrop-filter`/`mask`、本地 `echarts.init`。
- 技能必须通用：不得为单份大屏写死类目/数值/卡片/配色；per-file 数据只作可选输入（`--dom`/`--values`/`--overrides`）。
- 回转 FVS 时图表必须是**原生可编辑**的；内嵌 option 要带设计配色（默认调色板会让回转偏色），坐标轴/柱宽由引擎按 option 推导，母版里的 `customText` 标签函数与多余副轴由引擎剔除。
- 文字位置以浏览器实测字形实框为准；`fill="url(#…)"` 的渐变文字在 FVS 里不支持，由引擎自动烘焙为图片。闭环核对用 `html-screen-to-design-source/scripts/check_fidelity.cjs`。
