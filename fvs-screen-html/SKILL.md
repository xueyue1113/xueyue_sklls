---
name: fvs-screen-html
description: 大屏 HTML 设计约束 → 蓝湖就绪分层 SVG → 帆软 FVS 一体化制作与转换的日常主入口 Skill（v1.2）。凡需产出「既能传蓝湖切图、又能 0-Chrome 转帆软 FVS」的大屏 HTML/SVG，平时仅需安装本 Skill，按规范标注并经统一引擎转换。
---

# 大屏 HTML → 蓝湖 SVG → 帆软 FVS 一体化规范（v1.2）

> **日常唯一主入口 · 纯文本零脚本**：本 Skill 目录仅含 `.md` 与 `.html` 模板（严禁放入 `.cjs`/`.js`/`.py` 或二进制文件），确保网页端 Gemini 及任何云端 Agent 均可零障碍安装。转换器只认规范，绝不为单个 HTML 改引擎。

**两种运行环境工作流**：

- **网页端 / 云端 Agent（无本地终端）**：只按本规范 6 条克制原则、最小粒度切图约束与 `data-fvs-*` 契约输出单页/SPA 合规 HTML，**不要尝试执行本地命令**；交付前逐项静态自检：无嵌套 `data-fvs-module`、模块标题 ≤16 字且无 `${...}`、ECharts 属 8 类白名单且 `animation: false`（Chart.js/复杂图写 `data-fvs-chart="image"`）、真 `<table>` 单元格无半透明背景、`<select data-fvs-param>` 含静态 `<option>`、`infinite` 动效已标 `data-fvs-anim`（或已移除）、**页头竖线用独立 `1px` 元素不绑在 logo 容器 `border-r` 上、小圆点/信号条/装饰斜条加 `data-fvs-icon`、导出/查询按钮优先空胶囊+图标+真文本、Tab/口径切换外框与按钮及文字分离**。由用户下载 HTML 后在本地跑转换。
- **本地 Agent（有本机终端）**：写完 HTML 后调用 `E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs --lint-only --json` 循环修至 0 Error，再一键输出蓝湖/Figma 就绪 SVG + 轻量 `.fvs`（多帧 `.webp` 动效自动额外校验静态首帧版 `design-figma.svg` 供 Figma 导入）。

**一次产出双交付（本地引擎）**：单次 Playwright 会话产出：

1. **蓝湖 / Figma 就绪 SVG 设计源包**：`design.svg`（已内置 `data-export="PNG"`，`id === data-name`；`page-bg__001`、`chartref__*` 与 `<text>` 均不标 `data-export`；内置三类扁平双轨预览层：`tab-preview`、`table-preview`、`control-preview`，浏览器/Figma 打开完整还原 Tab 栏、表格样式与筛选控件，转 FVS 自动跳过零叠影）+ `assets/`（全 RGBA PNG）+ `tables.json` + `interactions.json` +（如有动图）`animated-assets.json`（及可供 Figma 零警告导入的静态首帧 `design-figma.svg`）
2. **帆软大屏工程**：`*.fvs`（多页不同高度一页一个 `.fvs`，`ADAPTIVE=WIDTH_FILL`，默认方案 A PNG8 调色板瘦身 85%+，0 JPEG）

## 一、FVS 友好设计 6 条克制原则（防过量设计）

1. **静态壳 + 原生数据分层**：背景、边框、角标走切图；标题数值、图表、表格、筛选控件走原生组件，严禁把正文和数据画进背景图。
2. **适度颗粒（8–15 模块）**：每屏平级 `data-fvs-module` 控制在 8–15 个，严禁嵌套；小图标/静态 `<img>` 自动拆出（`icon__*`/`photo__*`），KPI 子卡按需显式标 `data-fvs-card`。
3. **图表 8 类白名单 + 显式降级**：原生优先用 `LINE`/`AREA`/`COLUMN`/`BAR`/`STACK_COLUMN`/`COLUMN_LINE`/`STACK_COLUMN_LINE`/`PIE`；雷达、词云、关系图、地图等复杂图显式标 `data-fvs-chart="image"` 走 2x 切图。
4. **点睛动效 1–3 处**：仅保留核心视觉焦点动效，单动图尽量 **≤300KB**，CSS/SVG/Canvas 动效务必标 `data-fvs-anim`；其余保持静态以免拖慢大屏首屏与包体积。
5. **15 类高频交互按需克制使用**：优先选用下表标准 `data-fvs-*` 契约；**明确克制不做**：3D 场景/漫游、地图逐级下钻、填报录入回写、复杂 `:hover` 悬浮提示态重构（保持大屏展示与轻量联动定位）。
6. **按内容自然分屏**：不同业务视角拆为独立页（SPA 多页或独立 HTML），按实际内容定高，不把超长信息强行塞进 1920×1080 单屏。

## 二、页面骨架与三种形态

画布宽高一律以 DOM 实测为准，不再硬编码高度：

- **单页 HTML**：`<div data-fvs-canvas>`（兼容 `#screen-canvas`），采集前引擎自动清除祖先缩放 `transform`（兼容 `#stage-scaler`）。
- **单文件多页 SPA**：挂载 `window.__FVS_PAGES__ = [{ id, title, height }]` 与 `window.__FVS_NAV__ = function (pageId) { ... }`。
- **多文件列表**：直接向 CLI 传入多个文件（如 `a.html b.html`），逐文件独立产出设计源目录与 `.fvs`。

```html
<div class="stage-scaler">
  <div data-fvs-canvas style="width:1920px;height:1080px">
    <div class="page-bg">…纯背景装饰（天然归入底图 page-bg__001）…</div>
    <header data-fvs-module="页头">…</header>
    <section data-fvs-module="筛选栏">
      <select data-fvs-param="org_id"><option value="all" selected>全部</option></select>
      <button data-fvs-query>查询</button>
      <button data-fvs-reset>重置</button>
    </section>
    <section data-fvs-module="月度经营趋势" data-fvs-refresh="30">
      <h2>月度经营趋势</h2>
      <div data-fvs-chart data-fvs-link="关键岗位调动:dept" style="width:100%;height:320px"></div>
    </section>
    <section data-fvs-module="关键岗位调动">
      <h2>关键岗位调动</h2>
      <button data-fvs-export>导出Excel</button>
      <div style="max-height:260px;overflow-y:auto">
        <table data-fvs-freeze="1" data-fvs-marquee="row,2s" data-fvs-link="月度经营趋势:dept:0">…</table>
      </div>
    </section>
  </div>
</div>
```

## 三、语义标注契约（核心结构 + 15 类标准交互全量速查）

### 3.1 结构、图表与双模式动图

| 分类 | 属性 | 写法示例 | 转换行为 |
| --- | --- | --- | --- |
| **模块** | `data-fvs-module="标题"` | `<section data-fvs-module="关键岗位调动">` | 最小切图与 `d-group` 分组单元（**≤16 字、严禁嵌套**）；`<header>`/`<footer>`/`<nav>` 默认烘图，其他标签按需加 `data-fvs-bake` |
| **子卡（可选）** | `data-fvs-card="标题"` | `<div data-fvs-card="在职总人数">` | 允许放于模块内；独立透明切出 `card__*`（`data-export="PNG"`）并归入所属分组 |
| **图标/图片（自动）** | 可选 `data-fvs-icon` | `<svg>…</svg>` / `<img src="…">` | 非烘图模块内 8–180px `<svg>` 与静态 `<img>` 自动拆出为 `icon__*`/`photo__*` |
| **图表** | `data-fvs-chart` | `<div data-fvs-chart>` / `="image"` | 默认读 ECharts 5.x `getOption()` 生成原生图表（`chartref__*`，无 `data-export`）；`"image"` 降级为 2x 切图 |
| **动图（原图）** | 自动识别多帧 `.gif`/`.webp` | `<img src="assets/glow.webp">` | 自动探测帧数：原字节直通进 `assets/` + `animated-assets.json`，FVS 设 `animated: true` |
| **动图（录帧）** | `data-fvs-anim` | `<div data-fvs-anim="2s,12fps">` | CSS/SVG/Canvas 动效（默认 `2s,10fps`）：透明连拍合成动态 `.webp`，`design.svg` 输出 `anim__*` |
| **辅助** | `data-fvs-ignore` | `<div data-fvs-ignore>` | 调试条/演示浮层，校验与采集自动忽略 |

### 3.2 15 类标准交互速查表

| 分组 | # | 交互能力 | 属性与写法示例 | FVS 落盘行为 |
| --- | --- | --- | --- | --- |
| **筛选与按钮** | 1 | 参数筛选控件 | `<select data-fvs-param="org_id">`（须含静态 `<option>`） | 原生控件 + 同名参数登记 `store.parameterConfigs` |
| | 2 | 查询按钮 | `<button data-fvs-query>`（可选 `="模块1,模块2"`） | 独立 `icon__query_NN.png` (`d-image`) + 点击 JS 收集参数并 `refresh()` 目标 |
| | 3 | 重置按钮 | `<button data-fvs-reset>`（可选 `="模块1,模块2"`） | 独立 `icon__reset_NN.png` (`d-image`) + 点击 JS `setValue(默认值)` 并 `refresh()` |
| **表格增强** | 4 | 导出 Excel | `<button data-fvs-export>` | 独立 `icon__export_NN.png` (`d-image`) + `exportReportToExcel("simple")` |
| | 5 | 折叠树表 | `<table data-fvs-tree="multi">` + `<tr data-tree-id data-tree-parent data-tree-expanded>` | 内置 `ds_tree_*` + 2 行动态模板行；支持 `"multi"`/`"accordion"` 及 `data-tree-col="0"` |
| | 6 | 表格跑马灯 | `<table data-fvs-marquee="row,2s">`（空值默认逐条向上 2s 悬停暂停） | `d-workbook-x` `props.marquee`（支持 `row`/`page`、`up`/`down`/`left`/`right`、`speed=N`、`nohover`），零 JS |
| | 7 | 表格表头冻结 | `<table data-fvs-freeze="1">`（`thead` + `overflow:auto` 默认自动冻结，`"0"` 关闭） | `.ec` 写入 `<HR F="0" T="N-1"/>` + `<UPFCR COLUMN="false" ROW="true"/>` + `<USE REPEAT="true" PAGE="true"/>` |
| **跳转与弹层** | 8 | 页面跳转 / 新窗 | `<a data-fvs-nav="home">` / `<a data-fvs-nav="home,_blank">` | 顶层 1×1 透明 `d-image` + `webPagePopover`（默认 `_self`，第二段 `_blank` 新窗）+ `store.computes` URL 公式 |
| | 9 | 网页弹窗 | `<button data-fvs-popup="https://…/detail,1000x700">`（支持 `pageId`） | `d-image` 热区 + `webPagePopover`（`actionType: "_dialog"`, `dialogType: "center"`, 默认 `960x640`）+ URL 公式 |
| | 10 | 显隐切换 | `<button data-fvs-toggle="目标id">` | `d-image` 热区 + `setVisible()` 切换目标模块或弹窗层 |
| **页签与状态** | 11 | 页内 Tab | 容器标 `data-fvs-tabs`，子项标 `data-tab-target` | 原生 `d-slideshow` + 双态 `ImageBackground` Tab 栏（`showCardByIndex`） |
| | 12 | Tab 自动轮播 | `<div data-fvs-tabs="焦点" data-fvs-autoplay="4">`（秒，≥2s） | 仅默认可见主 `d-slideshow` 开启 `carousel: { autoplay: true, autoplaySpeed: ms, type: 'single' }` |
| | 13 | 状态芯片组 | `<div data-fvs-chips="status_filter">` | `chipGroupEC` + 参数切换 |
| **联动与刷新** | 14 | 图表点击联动 | `<div data-fvs-chart data-fvs-link="明细表,趋势图:dept">`（默认 `chart_category`） | 图表 `triggers` (`CATEGORY`/`SERIES`/`VALUE`) + `widgetLink` 指向目标数据组件并登记参数 |
| | 15 | 表格联动 / 定时刷新 | `<table data-fvs-link="趋势图:dept:0">`；`data-fvs-refresh="30"`（可挂模块/图表/表） | 表格数据行挂 `<NameJavaScriptGroup>` 传行值局部刷新（表头不挂，树表避开树干列）；定时刷新写 `w.refresh = { open: true, interval }` |

> **明确克制不做**：3D 场景/漫游、地图逐级下钻、填报录入回写、复杂 `:hover` 悬浮提示态重构。已废弃手写旧属性：`data-fvs-scroll`、`data-fvs-bg`、`data-fvs-scaler`（均已自动识别）。

## 四、最小粒度切片、蓝湖 / Figma 就绪 SVG、字体与表格安全规范

- **最小粒度原子切片（防文字/图标/边框粘连，网页端写 HTML 必守）**：
  1. **页头竖分割线**：禁止挂在 Logo 容器的 `border-r` 上（会切出包住 Logo 的大空框），改用独立 `<span class="block w-[1px] h-[28px] ..."></span>`。
  2. **小装饰与状态件**：面板标题左侧圆点、状态圆点、信号条、右侧斜条统一标 `data-fvs-icon`，确保模块底框 `mod_*.png` 零杂点。
  3. **胶囊/按钮拆分**：返回/导出/查询按钮优先采用「空胶囊框 + 独立图标 `<svg data-fvs-icon>` + 真实 `<text>`」（导出/查询/重置推荐保留 `data-action="export-table"|"query"|"reset"`，由引擎切出空底框 `icon__export_*.png` 并挂原生事件）。
  4. **Tab / 分段开关双轨与去重**：外层槽容器（如 `.hud-scope-group`、`[role="tablist"]`、`[role="group"][aria-label]`）只切空槽底框，严禁把按钮文字或激活蓝框烘进容器底图；无论点击是否触发像素变化，引擎均以扁平兄弟 `data-role="tab-preview"` 输出原子选中态胶囊（`card__tab_*`，`itemActiveShots` 缺失时自动回退透明补采）+ 独立可编辑 `<text>`（浏览器/Figma 打开完整显示文字与激活态），`svg2fvs` 自动跳过该层交由原生 `d-slideshow` 接管交互，零叠影。同时避免声明式 `[data-fvs-tab]` 与启发式探测重复落库导致重影。
  5. **自身小框文字防烘死**：KPI 底部 `border-t` 副标题与 `.badge-*` 预警/红线胶囊等“自身即框且含文本”的元素，必须将底框与 `<text>` 分离（引擎 `h2f-isolate-box` 已同时透明化 `.h2f-box-only[data-h2f-text]` 与后代文字），交付前确认 `card__b*` 零烘死文字与零烘死选中蓝钮。
  6. **Chart.js 环形图/饼图图例避坑**：自定义 `plugins.legend.labels.generateLabels(chart)` 时，严禁一刀切调用 `Chart.defaults.plugins.legend.labels.generateLabels(chart)`（单 dataset 无 `label` 会烘成 `■ undefined`）；对 `doughnut` / `pie` 须改用 `Chart.overrides[type].plugins.legend.labels.generateLabels(chart)`。
  7. **子卡与图表**：KPI 子卡标 `data-fvs-card`（拆出 `card__mXX_YY.png`），非 ECharts 图表（如 Chart.js）外容器标 `data-fvs-chart="image"`（拆出 `image__chart_*.png`）。
  8. **表格与筛选控件纯矢量双轨预览（`table-preview` / `control-preview`）**：底图切图刻意隐藏 `table` 与表单控件（防止烘死与 FVS 原生组件叠影）；为保证 Figma 还原度，引擎额外在 `<text>` 下方扁平输出 `data-role="table-preview"`（`<rect>` alpha 合成单元格/表头/板块高亮/告警底色 + 共线去重 `<line>` 边框，按滚动容器裁切）以及 `data-role="control-preview"`（`<select>`/`<input>`/`<textarea>` 圆角框 + 下拉箭头/日历图标 + 当前值 `<text>`）。**均无外层 `<g>`、不带 `data-export`**，转 FVS 时自动跳过零叠影。
- **蓝湖 / Figma 契约与多视图批量上传**：`design.svg` 所有静态切图组（`image__*`、`card__*`、`icon__*`、`photo__*`、`anim__*`）均满足 `id === data-name` 且带 `data-export="PNG"`；`page-bg__001`、`chartref__*` 与 `<text>` 绝不带 `data-export`，可直接喂给 `figma-lanhu-export-marker/scripts/build_manifest.py` 零报错生成切图清单。导入 Figma 时所有 PNG 须为 RGBA（若含动态 `.webp`，使用静态首帧 `design-figma.svg` 导入 Figma，动态 `design.svg` 留给 FVS）。SPA 目录页若有多个业务口径（如 `总体`/`ECC`/`RT`）或重点子 Tab，建议分别导出扁平命名的独立视图 SVG 放入 `figma_upload/` 并附清单。
- **ECharts 5.x**：推荐 `animation: false`，写全 `xAxis.data`、`series[].{name,type,data}`、堆叠 `stack`、双轴 `yAxisIndex` 与显式配色；CDN 外链会被 `localize.cjs` 自动替换成随包本地脚本。
- **字体与文字**：优先 `"Microsoft YaHei", "PingFang SC", Arial, sans-serif`；标题与数值用真 DOM 节点，运行态禁留 `${...}`。
- **真 `<table>`**：使用 `<thead>`/`<tbody>`；**单元格禁止半透明背景**（FVS 会画成实色），斑马纹交由底图或实色承担，滚动直接写 CSS `max-height` + `overflow`。

## 五、转换命令与门禁速查（7 Error + 8 Warning · 含导出自检 `selfCheck`）

```powershell
# 1) 门禁预检：输出 JSON 修复清单，修至 0 Error
node "E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs" "<file.html>" --lint-only --json

# 2) 一键双交付（默认方案 A PNG8 调色板瘦身 85%+，零 JPEG，动图原字节直通）
node "E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs" "<file.html>" --out "<outdir>"

# 3) 生产接真实 SQL（--auto-axis 防数据超演示上限被截断） / 纯无损输出（--lossless）
node "E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs" "<file.html>" --out "<outdir>" --auto-axis --lossless
```

- **`--lossless`**（或 `FVS_LOSSLESS=1`）：关闭默认 PNG8 调色板压缩，改为纯无损 truecolor PNG 输出。
- **2G 低内存服务器**：仅上传完整 SVG 设计源包即可 0-Chrome 转 `.fvs`（可配 `LOW_MEM=1`）。
- 其他参数：`--page <id>`、`--design-out <dir>`、`--page-urls <json|path>`、`--page-url-base <prefix>`、`--install`。

| 级别 | 规则 | 判定条件 | 修复指引 |
| --- | --- | --- | --- |
| **Error** | `E1_NO_CANVAS` | 缺 `data-fvs-canvas` / `#screen-canvas` | 给根容器加 `data-fvs-canvas` |
| **Error** | `E2_NESTED_MODULE` | `data-fvs-module` 嵌套 | 拆成平级或改为子卡 `data-fvs-card` |
| **Error** | `E3_BAD_TITLE` | 缺标题、为空、>24 字或含 `${...}` | 补可读标题或完成动态渲染 |
| **Error** | `E4_INVALID_CHART` | 非 `"image"` 图无 ECharts 实例或 `series` 为空 | 检查初始化时机或改 `data-fvs-chart="image"` |
| **Error** | `E5_INVALID_PARAM` | 参数名非法、重名或 `<select>` 无选项 | 规范标识并补齐静态 `<option>` |
| **Error** | `E6_RUNTIME_ERROR` | 加载/切页发生未捕获 JS 异常 | 修复脚本报错 |
| **Error** | `E7_INVALID_TREE` | `table[data-fvs-tree]` 缺/重复 `data-tree-id`、悬空父 ID 或存在环 | 补齐唯一 ID、修正父引用并断开环 |
| **Warn** | `W1_UNGROUPED_CONTENT` | 模块外存在非装饰大块文本或卡片 | 确认是否漏标 `data-fvs-module` |
| **Warn** | `W2_UNVERIFIED_CHART` | ECharts 类型不在 8 类白名单，退回切图 | 改白名单或显式标 `data-fvs-chart="image"` |
| **Warn** | `W3_BROKEN_INTERACTION` | 导出模块无表、跳转未知页或显隐目标缺失 | 核对绑定关系与目标 ID |
| **Warn** | `W4_UNTAGGED_ANIMATION` | 检测到未标 `data-fvs-anim` 的 `infinite` 动效 | 补标 `data-fvs-anim` 录帧，或去掉常驻动效 |
| **Warn** | `W4_CHART_UNDEFINED_LEGEND` | Chart.js `doughnut`/`pie` 图例含 `undefined`/`NaN` 或 `generateLabels` 未区分类型 | 改用 `Chart.overrides[type].plugins.legend.labels.generateLabels` |
| **Warn** | `W5_OVERLAPPING_TEXT` | 导出 SVG 存在 4px 内同名重叠 `<text>`（`selfCheck.overlappingTexts`） | 排查重复 TabBar 或重复采集路径 |
| **Warn** | `W6_DUPLICATE_TABBAR` | `interactions.tabs` 存在 IoU ≥ 0.6 的重复 `tabBar`（`selfCheck.duplicateTabBars`） | 合并去重声明式与启发式 TabBar |
| **Warn** | `W7_BAD_TEXT_TOKEN` | 导出 SVG `<text>` 含 `undefined`/`NaN`（`selfCheck.badTexts`） | 检查模板插值与图表标签数据源 |

## 六、参考脚手架与 Skill 按需搭配

**参考文件**：单页脚手架 [references/starter-single.html](references/starter-single.html) ｜ 多页 SPA 骨架 [references/starter-spa.html](references/starter-spa.html) ｜ 存量改造 SOP [references/legacy-migration-sop.md](references/legacy-migration-sop.md)

| 场景 | 安装 / 搭配 Skill | 说明 |
| --- | --- | --- |
| 日常制作大屏 HTML + 蓝湖 SVG + FVS | **仅 `fvs-screen-html`** | 覆盖编写、脚手架、蓝湖标记、15 类交互与一键转 FVS |
| 从参考图按 SSIM 还原视觉稿 | + `big-screen-design-brief` | 视觉设计规范与参考图还原工作流 |
| 需进 Figma 插件批量打标并上传蓝湖 | + `figma-lanhu-export-marker` | 提供 `build_manifest.py` 与 Figma 开发插件 |
| 老 `.fvs` 反向拆回 HTML/设计源 | `fvs-to-design-source`（独立） | 逆向还原工具，日常正向制作不需要 |
| 纯位图/截图直转可编辑 FVS | `image-to-editable-fvs`（独立） | 无 HTML 源码时的图像拆解链路 |
| 旧版 Python HTML→SVG 脚本 | `html-screen-to-design-source`（独立） | 历史备用/参考脚本，优先使用统一 JS 引擎 |
| 数据口径与 SQL 编写规范 | `sql-standard` / `agent-table-dedup`（独立） | 数据开发阶段按需加载 |

## 七、防返工红线

1. **绝不为单个 HTML 改引擎**：先按本规范修 HTML 副本；确属通用引擎缺陷再走引擎修复与 Golden 回归。
2. **严守历史底线**：不整屏烘一张大图；严禁静态 PNG 转 JPEG；动态 `.gif`/`.webp` 原字节直通并标 `animated: true`；透明热区与按钮用 `d-image` 不用 `d-workbook-x`；弹窗 `actionType` 必须为 `"_dialog"`；多页不同高度一页一个 `.fvs` + `WIDTH_FILL`。
3. **格式合规 ≠ 视觉正确**：批量交付 Figma/FVS 前必须通过 `selfCheck`（`overlappingTexts` / `duplicateTabBars` / `badTexts` 全空）并抽检/拼图核验切片（`card__b*` 无文字或激活蓝钮烘死、图表无 `undefined` 图例）。
