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

- `.ec` 的 RowHeight/ColumnWidth 单位 ÷ **95250** ≈ px（÷9525 会大 10 倍导致字被缩没）；FRFont `size` ÷ **8** = px；`style` 位 1 = 加粗；颜色为 FineColor 有符号整数 & 0xFFFFFF。
- 报表块 fit 到组件矩形：scaleX=rect.w/gridW、scaleY=rect.h/gridH，字号用 style.size/8×scaleY。
- 组件 rect 为画布绝对坐标；契约 HTML 用固定 stage 内绝对定位但每元素显式 left/top/width/height，避免父容器塌陷使 measure 坐标错。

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

## 7. 闭环命令链（已验证）

```
fvs_to_design.py <fvs> --out <dir> --story 0 --prepare
capture_runtime_page.cjs --url <预览URL> --out <dir>          # 可选增强
fvs_to_contract_html.py --dir <dir> --out <dir>/loop --echarts <echarts.min.js> [--fvs <fvs>] [--dom <dir>/dom.json] [--values <json>]
preflight_html.py --html loop/index.html --charts-dir loop     # 0 失败
html_to_design_svg.py --html loop/index.html --out loop/svg --width W --height H --charts-dir loop --project-root <工程>
check-fvs-contract.cjs / parseSvg                              # 契约
svg-to-fvs.cjs loop/svg/design-layered.svg out.fvs             # 回转换
```

实测（全景屏）：preflight 0 失败；SVG images 83 / texts 241 / groups 85 / chart-options 10/10；parseSvg images 73 / texts 241 / chartRefs 10；回转换 FVS 1 页 / images 71 / texts 147 / charts 10 / chartBlank 0 / warnings 0。

## 8. 通用性（用户硬规则）

- 技能对**任意 FVS** 成立：卡片/图表/数值/类目/配色全部从归档与数据集推导，不得为单份大屏写死。
- per-file 的运行态 DOM、转录值只作**可选输入**（--dom/--values），不是内置假设。
- 离线退路 `build_offline_svg.py` 同样数据驱动；无运行态时数值留「—」并标来源。
