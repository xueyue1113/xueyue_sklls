# FVS 反推经验与坑（实测复用清单）

来源：2026-12-12 对「一鸣食品全产业链数智化全景.fvs」（画布 2752×1204）的反推与闭环实测。
每条都踩过或验证过；改反推/闭环代码前先读本文件，避免重复返工。

## 1. 结构与取值

- `editor.tpl` 按 **UTF-8** 读（控制台若显示乱码先查控制台编码，别误判文件为 GBK；GBK 解码会产生双重乱码）。
- 显示文字取 `props.values`；`props.value` 可能是旧值（实例：模块名 value=「牧业」而 values=「未来牧场」）。
- 数据集绑定的 `d-text-title`/`d-text`，其 `props.values` 是 **dict**（`source:{type:dataset,dataSet,field}, formatter`），不是字符串。离线无值时若直接跳过会导致「顶部指标卡消失」。处理：运行态 DOM 取值，或用转录值 overlay 补，并标明来源。
- `.ec` = 报表块（指标卡/表格），`.chart` = VanChart 图表；组件经 `props.configFile` → `source-store.resources[id].name` 映射到归档成员（`assets/native-configs/*.ec|.chart`）。
- 报表块与图表在运行态渲染为 **canvas**，DOM 文本采集拿不到卡内标签/数字/表格行；这些要么从 `.ec` 解析（静态文字+StyleList+网格），要么烘焙该 canvas 区域。
- 数据集在 `editor.tpl` 的 `TableDataMap`，多为 `DBTableData` + SQL。字面常量（`4 AS 自有牧场`）可离线取真值；`a+FLOOR(RAND()*n)` 取中值；真查库（含 FROM 实表）离线取不到 → 「—」或转录值，**不冒充真实数据**。

## 2. 坐标与字体

- `.ec` 的 `RowHeight`/`ColumnWidth` 精确单位为 **38100 EMU = 1px**（`RowHeight`/`ColumnWidth` 数组往往包含大量尾部空行空列，以及带无条件 `ColWidthHighlightAction`/`RowHeightHighlightAction` 的隐藏辅助列，如 `A2`；必须先剔除隐藏列与尾部空行列，再按可见已用网格缩放，否则 KPI 卡文字会被缩到 6px）。FRFont `size` ÷ **8** = 精确 CSS px（实测 112→14px、176→22px、104→13px）；`style` 位 1 = 加粗；颜色位于嵌套节点 `.//foreground` 的 FineColor 有符号整数 `& 0xFFFFFF`；`horizontal_alignment` 映射为 **`2=left`、`0=center`、`4=right`**（非 0=左/2=中）；单元格 `<Format>`（如 `#0.00%`）需应用到 `DSColumn` 数值；`<RichChar><text>` 内的 XML 换行符必须剥离；`<O t="Image">` 二进制内容禁止当文本渲染。
- 运行态 `d-workbook-x` 既含 DOM 富文本 `<span>`（测量带前导空格的单位如 `' 万元'`/`' 个'` 时需用 `Range.getBoundingClientRect()` 裁去前导空格，否则单位会左移紧贴数字），又含 `<canvas>` `fillText`（滚动跑马灯带冻结表头 `<HR>` 会通过 `save/rect/clip/clearRect(0,0,W,H)/restore` 分区域清屏重绘，拦截 `clearRect` 时必须同步跟踪 Canvas2D 裁切栈 `clip` 边界，才能既去重影又不误清正文行）。
- 运行态 `window.VanCharts.instances` 可直取图表真实类目与序列值，注意横向 `bar` 图中 `d.x` 是数值、`d.y` 是类目字符串；`.chart` XML 的 `AttrLabel//Format`（如 `#0.00万元`）需通过纯 JSON 逐项 `label.formatter` 保留固定小数位以兼容 `data-chart-option` 的 `JSON.parse()` 契约。
- `d-image` 动图（WebP/GIF 多帧，Pillow `is_animated`）在 HTML 还原中必须直接使用并拷贝原始动画文件到 `assets/`，不可替换成静态首帧 PNG。
- `d-text-title`/`d-text` 支持 `var(--fvs-theme-color-*)` 主题变量（运行态从 `dom.themeVars` 读，离线从 `styleConfig.theme_config.colors` 推导）、`letterSpacing`、渐变色对象与 `props.values` 数据集绑定。
- 组件 rect 为画布绝对坐标；契约 HTML 用固定 stage 内绝对定位但每元素显式 left/top/width/height，避免父容器塌陷使 measure 坐标错；`measure_dom.py` 用 `Range.getBoundingClientRect()` 测量字形实框并透传 `letter-spacing` 到 SVG `<text>`。

## 3. 烘焙边界（用户硬规则）

- **能引用的原始素材（页面底图/面板/照片/图标）一律引用原文件，不准烘焙进截图。**
- 只烘焙引用不到的渲染面：图表 canvas、iframe 地图、报表块 canvas。
- 高保真视图 = 引用素材 + 烘焙渲染面 + 运行态 DOM 真实文字（`build_runtime_source.cjs`）。
- 闭环编辑视图 = 契约 HTML（`fvs_to_contract_html.py`），文字/图表均为可编辑对象。

## 4. 水印与调试钮

- 未注册水印节点 id 前缀 `c2VydmVyLXdhdGVybWFyaw`（base64 "server-watermark"），FineReport 会**反复重挂**：一次性 display:none 或 MutationObserver 全树扫描都不可靠（后者还会拖死页面）。
- 调试悬浮钮 `#data-sentinel-button`（sentinel float btn）也属界面控件，非设计内容。
- 正确做法：**截图前**注入持久 CSS `[id^="c2VydmVyLXdhdGVybWFyaw"],#data-sentinel-button{display:none!important}`。
- **禁止事后盖色块去水印**——会切到下方图表，用户明确反对。

## 5. 渐变文字

- 大标题常用 `background-clip:text` + 渐变，computed `color` 为透明/黑 → 直接取 color 会还原成黑字。
- 高保真视图：读 `backgroundImage` 的渐变 stops → SVG `linearGradient` / HTML `background-clip:text`。
- 契约 HTML：**禁用** background-clip:text（preflight 会拦），改用纯色近似（如 #CFE9FF）。

## 6. 契约 HTML（html-screen-to-design-source 输入）

preflight 硬要求，生成器必须满足：
- STATIC_MODE 声明、无 setInterval/@keyframes/animation/transition。
- 固定 px 画布（不响应式）。
- data-name 稳定命名、语义前缀**双下划线**（page-bg__/card__/panelbg__/photo__/icon__/panel-header__/chartref__/table-rows__…），且写在**元素自身**（只写组上会丢背景层）。
- 真实 DOM 文本节点。
- 无 background-clip:text / backdrop-filter / mask。
- 图表用**本地** echarts.min.js + echarts.init（不引 CDN）。

## 7. 三技能双闭环命令链（已验证）

```
fvs_to_design.py <fvs> --out <dir> --story 0 --prepare
capture_runtime_page.cjs --url <预览URL> --out <dir> --model <dir>/model.json --runtime-root <工程>   # 可选增强（含 themeVars/byWidget/透明 iframe）
fvs_to_contract_html.py --dir <dir> --out <dir>/loop --echarts <echarts.min.js> [--fvs <fvs>] [--dom <dir>/dom.json] [--values <json>] [--overrides <json>]
preflight_html.py --html loop/index.html --charts-dir loop                                              # 0 失败
html_to_design_svg.py --html loop/index.html --out loop/svg --width W --height H --charts-dir loop --project-root <工程>
asset_index.py --svg loop/svg/design-layered.svg --assets loop/svg/assets -o loop/svg/asset_usage.csv   # 0 unmatched
figma_compat.py --svg loop/svg/design-layered.svg --assets loop/svg/assets                              # 0 issues
build_manifest.py loop/svg/design-layered.svg -o loop/svg/manifest.csv                                  # 蓝湖导出清单
node figma-lanhu-export-marker/plugin/sim_test.cjs loop/svg/design-layered.svg loop/svg/manifest.csv    # 全实例 100% 标记
check-fvs-contract.cjs --engine <svg2fvs.cjs>                                                           # FVS 契约 12/12
svg-to-fvs.cjs loop/svg/design-layered.svg out.fvs                                                      # FVS 回转换
```

2026-12-13 全景屏（2752×1204）端到端实测：
- 动图还原：多帧动图 `01bde8ca8b30be94.webp`（297 KB）在运行态增强版与纯离线版 HTML 的 `assets/` 中均完整保留原动画文件
- `preflight_html.py`：0 失败（11 类语义前缀、10 个 ECharts、49 组去重素材基名；纯离线不传 `--dom` 同样 0 失败）
- `html_to_design_svg.py`：images 85（base64 85 / relative 0）/ texts 108 / groups 96（`other` 0）/ chart-options 10/10 精确匹配
- `asset_index.py`：85 图层 / 0 unmatched；`figma_compat.py`：0 hazards
- `build_manifest.py` + `sim_test.cjs`：49 类 / 73 可导出实例（`card__mini-metric ×16` 等自动归一），选/不选帧均 73/73 通过
- `verify_diff.py`（HTML vs SVG 同字体）：全局强差异 **0.84%**，非文字区 **0.20%**，文字墨迹比 **1.01**
- `verify_reference_match.py`（vs 登录态 FineReport 实景 `runtime.png`）：HTML 全局 SSIM **0.880**（灰度 0.900 / 边缘 0.859），SVG 全局 SSIM **0.879**（灰度 0.900 / 边缘 0.859）
- `svg-to-fvs.cjs` 回转：pages 1 / images 73 / texts 108 / charts 10 / chartBlank 0 / warnings 0

## 8. 通用性（用户硬规则）

- 技能对**任意 FVS** 成立：卡片/图表/数值/类目/配色全部从归档与数据集推导，不得为单份大屏写死。
- per-file 的运行态 DOM、转录值只作**可选输入**（--dom/--values），不是内置假设。
- 离线退路 `build_offline_svg.py` 同样数据驱动；无运行态时数值留「—」并标来源。
