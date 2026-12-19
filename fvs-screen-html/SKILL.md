---
name: fvs-screen-html
description: 大屏 HTML 设计约束 → 蓝湖就绪分层 SVG → 帆软 FVS 一体化制作与转换的日常主入口 Skill（v1.1）。凡需产出「既能传蓝湖切图、又能 0-Chrome 转帆软 FVS」的大屏 HTML/SVG，平时仅需安装本 Skill，按规范标注并经统一引擎转换。
---

# 大屏 HTML → 蓝湖 SVG → 帆软 FVS 一体化规范（v1.1）

> **日常唯一主入口 · 纯文本零脚本**：本 Skill 目录仅含 `.md` 与 `.html` 模板（严禁放入 `.cjs`/`.js`/`.py` 或二进制文件），确保网页端 Gemini 及任何云端 Agent 均可零障碍安装。转换器只认规范，绝不为单个 HTML 改引擎。

**两种运行环境工作流**：

- **网页端 / 云端 Agent（无本地终端）**：只按本规范 6 条克制原则与 `data-fvs-*` 契约输出单页/SPA 合规 HTML，**不要尝试执行本地命令**；交付前逐项完成静态自检：无嵌套 `data-fvs-module`、模块标题 ≤16 字且无 `${...}`、ECharts 属 8 类白名单且 `animation: false`（复杂图写 `data-fvs-chart="image"`）、真 `<table>` 单元格无半透明背景、`<select data-fvs-param>` 含静态 `<option>`、`infinite` 动效已标 `data-fvs-anim`（或已移除）。由用户下载 HTML 后在本地跑转换。
- **本地 Agent（有本机终端）**：写完 HTML 后调用 `E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs --lint-only --json` 循环修至 0 Error，再一键输出蓝湖就绪 SVG + 轻量 `.fvs`。

**一次产出双交付（本地引擎）**：单次 Playwright 会话产出：

1. **蓝湖就绪 SVG 设计源包**：`design.svg`（已内置 `data-export="PNG"`，`id === data-name`；`page-bg__001`、`chartref__*` 与 `<text>` 均不标 `data-export`）+ `assets/` + `tables.json` + `interactions.json` +（如有动图）`animated-assets.json`
2. **帆软大屏工程**：`*.fvs`（多页不同高度一页一个 `.fvs`，`ADAPTIVE=WIDTH_FILL`，默认方案 A PNG8 调色板瘦身 85%+）

## 一、FVS 友好设计 6 条克制原则（防过量设计）

1. **静态壳 + 原生数据分层**：背景、边框、角标走切图；标题数值、图表、表格、筛选控件走原生组件，严禁把正文和数据画进背景图。
2. **适度颗粒（8–15 模块）**：每屏平级 `data-fvs-module` 控制在 8–15 个，严禁嵌套；小图标/静态 `<img>` 自动拆出（`icon__*`/`photo__*`），KPI 子卡按需显式标 `data-fvs-card`。
3. **图表 8 类白名单 + 显式降级**：原生优先用 `LINE`/`AREA`/`COLUMN`/`BAR`/`STACK_COLUMN`/`COLUMN_LINE`/`STACK_COLUMN_LINE`/`PIE`；雷达、词云、关系图、地图等复杂图显式标 `data-fvs-chart="image"` 走 2x 切图。
4. **点睛动效 1–3 处**：仅保留核心视觉焦点动效，单动图尽量 **≤300KB**，CSS/SVG/Canvas 动效务必标 `data-fvs-anim`；其余保持静态以免拖慢大屏首屏与包体积。
5. **6 类原生交互克制使用**：只使用标准筛选、导出、跳转、页内 Tab、状态芯片、显隐弹窗；顶部导航 Tab 若要保持视觉还原又可点击，交由引擎输出表格双态 `ImageBackground` + 真文字 + 点击 JS（`webPagePopover` / 切页）。
6. **按内容自然分屏**：不同业务视角拆为独立页（SPA 多页或独立 HTML），按实际内容定高，不把超长信息强行塞进 1920×1080 单屏。

## 二、页面骨架与三种形态

画布宽高一律以 DOM 实测为准，不再硬编码高度：

- **单页 HTML**：`<div data-fvs-canvas>`（兼容 `#screen-canvas`），采集前引擎自动清除祖先缩放 `transform`（兼容 `#stage-scaler`）。
- **单文件多页 SPA**：挂载 `window.__FVS_PAGES__ = [{ id, title, height }]` 与 `window.__FVS_NAV__ = function (pageId) { ... }`（兼容旧 `PAGES` + `navigateTo`/`switchPage`）。
- **多文件列表**：直接向 CLI 传入多个文件（如 `a.html b.html`），逐文件独立产出设计源目录与 `.fvs`。

```html
<div class="stage-scaler">
  <div data-fvs-canvas style="width:1920px;height:1080px">
    <div class="page-bg">…纯背景装饰（天然归入底图 page-bg__001）…</div>
    <header data-fvs-module="页头">…</header>
    <nav data-fvs-module="页签栏">…</nav><!-- 顶部 Tab 自动双态表格/真文字+点击 JS -->
    <section data-fvs-module="核心指标">…</section>
    <section data-fvs-module="月度经营趋势">
      <h2>月度经营趋势</h2>
      <div data-fvs-chart style="width:100%;height:320px"></div>
    </section>
    <section data-fvs-module="关键岗位调动">
      <h2>关键岗位调动</h2>
      <button data-fvs-export>导出Excel</button>
      <div style="max-height:260px;overflow-y:auto"><table>…</table></div>
    </section>
    <footer data-fvs-module="页脚">…</footer>
  </div>
</div>
```

## 三、语义标注契约（核心结构 + 双模式动图 + 6 类标准交互）

| 分类 | 属性 | 写法示例 | 转换行为 |
| --- | --- | --- | --- |
| **模块** | `data-fvs-module="标题"` | `<section data-fvs-module="关键岗位调动">` | 最小切图与 `d-group` 分组单元（`模块 · 标题`，**≤16 字、严禁嵌套**）；`design.svg` 自动标 `image__m*` + `data-export="PNG"`。`<header>`/`<footer>`/`<nav>` 默认烘图，其他标签按需加 `data-fvs-bake` |
| **子卡（可选）** | `data-fvs-card="标题"` | `<div data-fvs-card="在职总人数">` | 允许放于模块内；切外层底框时隐藏，独立透明切出 `card__*`（`data-export="PNG"`）并归入所属分组 |
| **图标/图片（自动）** | 可选 `data-fvs-icon` | `<svg>…</svg>` / `<img src="…">` | 非烘图模块内 8–180px `<svg>` 与静态 `<img>` 自动拆出为 `icon__*`/`photo__*`（`data-export="PNG"`） |
| **图表** | `data-fvs-chart` | `<div data-fvs-chart>` / `="image"` | 默认从 ECharts 5.x 实例读 `getOption()` 生成原生图表（`chartref__*`，**无 `data-export`**）；`"image"` 降级为 2x 切图（`image__chart_*`，`data-export="PNG"`） |
| **动图（原图）** | 自动识别多帧 `.gif`/`.webp` | `<img src="assets/glow.webp">` | 自动探测帧数：切模块时隐藏，原字节直通进 `assets/` + `animated-assets.json`，FVS 设 `animated: true` |
| **动图（录帧）** | `data-fvs-anim` | `<div data-fvs-anim="2s,12fps">` | CSS/SVG/Canvas 动效（默认 `2s,10fps`）：透明连拍合成动态 `.webp`，`design.svg` 输出 `anim__*`（`data-export="PNG"` 供蓝湖占位） |
| **交互 1 · 筛选** | `data-fvs-param="名"` | `<select data-fvs-param="org_id">` | 转 FVS 原生控件并绑定同名参数；静态 `<option>` 必写，切图时隐藏避免重影 |
| **交互 2 · 导出** | `data-fvs-export` | `<button data-fvs-export>导出Excel</button>` | 按钮烘图 + 顶层 1×1 透明 `d-image` 热区，导出所属模块内 `<table>` |
| **交互 3 · 跳转** | `data-fvs-nav="pageId"` | `<a data-fvs-nav="home">返回总览</a>` | 顶层 1×1 透明 `d-image` 热区 + `webPagePopover`（`_self`）+ 自动写 `store.computes` URL 公式；顶部导航 Tab 支持表格双态 `ImageBackground` + 真文字 + 点击 JS |
| **交互 4 · 页内 Tab** | `data-fvs-tabs` | 容器标 `data-fvs-tabs`，子项 `data-tab-target` | 转 FVS 原生 `tabSlideshowWidget` / `tabPaneWidget` |
| **交互 5 · 状态芯片** | `data-fvs-chips` | 按钮组标 `data-fvs-chips="status_filter"` | 转 `chipGroupEC` + 参数/联动 |
| **交互 6 · 显隐弹窗** | `data-fvs-toggle="目标id"` | `<button data-fvs-toggle="drawer">详情</button>` | 转 FVS `visibleControl` 显示/隐藏目标模块或弹窗层 |
| **辅助** | `data-fvs-ignore` | `<div data-fvs-ignore>` | 调试条/演示浮层，校验与采集自动忽略 |

> 已废弃手写旧属性：`data-fvs-scroll`、`data-fvs-bg`、`data-fvs-scaler`（均已自动识别）。

## 四、蓝湖就绪 SVG、字体与表格安全规范

- **蓝湖/Figma 契约开箱即用**：`design.svg` 所有静态切图组（`image__*`、`card__*`、`icon__*`、`photo__*`、`anim__*`）均满足 `id === data-name` 且带 `data-export="PNG"`；`page-bg__001`、`chartref__*` 与 `<text>` 绝不带 `data-export`，可直接喂给 `figma-lanhu-export-marker/scripts/build_manifest.py` 零报错生成切图清单。
- **ECharts 5.x**：推荐 `animation: false`，写全 `xAxis.data`、`series[].{name,type,data}`、堆叠 `stack`、双轴 `yAxisIndex` 与显式配色；CDN 外链会被 `localize.cjs` 自动替换成随包本地脚本。
- **字体与文字**：优先 `"Microsoft YaHei", "PingFang SC", Arial, sans-serif`；标题与数值用真 DOM 节点，运行态禁留 `${...}`。
- **真 `<table>`**：使用 `<thead>`/`<tbody>`；**单元格禁止半透明背景**（FVS 会画成实色），斑马纹交由底图或实色承担，滚动直接写 CSS `max-height` + `overflow`。

## 五、转换命令与门禁速查（6 Error + 4 Warning）

```powershell
# 1) 门禁预检：输出 JSON 修复清单，修至 0 Error
node "E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs" "<file.html>" --lint-only --json

# 2) 一键双交付（默认方案 A PNG8 调色板瘦身 85%+，零 JPEG，动图原字节直通）
node "E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs" "<file.html>" --out "<outdir>"

# 3) 生产接真实 SQL（--auto-axis 防数据超演示上限被截断） / 纯无损输出（--lossless）
node "E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs" "<file.html>" --out "<outdir>" --auto-axis --lossless
```

- **`--lossless`**（或环境变量 `FVS_LOSSLESS=1`）：关闭默认方案 A PNG8 调色板压缩，改为纯无损 truecolor PNG 输出（体积更大，适合极高精度对比归档）。
- **2G 低内存服务器**：仅上传完整 SVG 设计源包即可 0-Chrome 转 `.fvs`（即使目录含 `.html` 也自动跳过 Chromium，可配 `LOW_MEM=1`）。
- 其他参数：`--page <id>`、`--design-out <dir>`、`--page-urls <json|path>`、`--page-url-base <prefix>`、`--install`。

| 级别 | 规则 | 判定条件 | 修复指引 |
| --- | --- | --- | --- |
| **Error** | `E1_NO_CANVAS` | 缺 `data-fvs-canvas` / `#screen-canvas` | 给根容器加 `data-fvs-canvas` |
| **Error** | `E2_NESTED_MODULE` | `data-fvs-module` 嵌套 | 拆成平级或改为子卡 `data-fvs-card` |
| **Error** | `E3_BAD_TITLE` | 缺标题、为空、>24 字或含 `${...}` | 补可读标题或完成动态渲染 |
| **Error** | `E4_INVALID_CHART` | 非 `"image"` 图无 ECharts 实例或 `series` 为空 | 检查初始化时机或改 `data-fvs-chart="image"` |
| **Error** | `E5_INVALID_PARAM` | 参数名非法、重名或 `<select>` 无选项 | 规范标识并补齐静态 `<option>` |
| **Error** | `E6_RUNTIME_ERROR` | 加载/切页发生未捕获 JS 异常 | 修复脚本报错 |
| **Warn** | `W1_UNGROUPED_CONTENT` | 模块外存在非装饰大块文本或卡片 | 确认是否漏标 `data-fvs-module` |
| **Warn** | `W2_UNVERIFIED_CHART` | ECharts 类型不在 8 类白名单，退回切图 | 改白名单或显式标 `data-fvs-chart="image"` |
| **Warn** | `W3_BROKEN_INTERACTION` | 导出模块无表、跳转未知页或显隐目标缺失 | 核对绑定关系与目标 ID |
| **Warn** | `W4_UNTAGGED_ANIMATION` | 检测到未标 `data-fvs-anim` 的 `infinite` 动效 | 补标 `data-fvs-anim` 录帧，或去掉无意义常驻动效 |

## 六、参考脚手架与 Skill 按需搭配

**参考文件**：单页脚手架 [references/starter-single.html](references/starter-single.html) ｜ 多页 SPA 骨架 [references/starter-spa.html](references/starter-spa.html) ｜ 存量改造 SOP [references/legacy-migration-sop.md](references/legacy-migration-sop.md)

**为什么不硬合并所有 Skill**：保持日常上下文精简，工具型 Skill 按场景外挂：

| 场景 | 安装 / 搭配 Skill | 说明 |
| --- | --- | --- |
| 日常制作大屏 HTML + 蓝湖 SVG + FVS | **仅 `fvs-screen-html`** | 覆盖编写、脚手架、蓝湖就绪标记与一键转 FVS |
| 从参考图按 SSIM 还原视觉稿 | + `big-screen-design-brief` | 视觉设计规范与参考图还原工作流 |
| 需进 Figma 插件批量打标并上传蓝湖 | + `figma-lanhu-export-marker` | 提供 `build_manifest.py` 与 Figma 开发插件 |
| 老 `.fvs` 反向拆回 HTML/设计源 | `fvs-to-design-source`（独立） | 逆向还原工具，日常正向制作不需要 |
| 纯位图/截图直转可编辑 FVS | `image-to-editable-fvs`（独立） | 无 HTML 源码时的图像拆解链路 |
| 旧版 Python HTML→SVG 脚本 | `html-screen-to-design-source`（独立） | 历史备用/参考脚本，优先使用统一 JS 引擎 |
| 数据口径与 SQL 编写规范 | `sql-standard` / `agent-table-dedup`（独立） | 数据开发阶段按需加载 |

## 七、防返工红线

1. **绝不为单个 HTML 改引擎**：先按本规范修 HTML 副本；确属通用引擎缺陷再走引擎修复与 Golden 回归。
2. **严守历史底线**：不整屏烘一张大图；严禁静态 PNG 转 JPEG；动态 `.gif`/`.webp` 原字节直通并标 `animated: true`；透明热区用 1×1 `d-image` 不用 `d-workbook-x`；多页不同高度一页一个 `.fvs` + `WIDTH_FILL`。
