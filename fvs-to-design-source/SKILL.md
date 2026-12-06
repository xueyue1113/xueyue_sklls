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
