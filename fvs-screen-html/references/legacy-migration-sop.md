# 存量 / 外部 HTML 改造成合规副本 `*_fvs.html` 标准作业流程（5 步）

> 适用场景：客户交付或历史沉淀的大屏 HTML 未按 `fvs-screen-html` v1.0 规范标注，需要接入 `E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs` 统一引擎。**原则：只改合规副本，绝不动原件，绝不为单个 HTML 改引擎。**

## 第 1 步：复制副本，保护原件

在原 HTML 同目录创建 `*_fvs.html` 副本（保证相对路径图片/CSS/JS 资源可继续解析），后续全部修改仅作用于副本。

```powershell
Copy-Item "index.html" "index_fvs.html"
```

## 第 2 步：打骨架与平级模块标注，消除嵌套

1. 给大屏根容器加 `data-fvs-canvas`（已有 `#screen-canvas` 可保留并补齐）；外层缩放无需手写 `data-fvs-scaler`，引擎自动清除祖先缩放 `transform`。
2. 逐个检查业务面板/KPI 卡片，加上 `data-fvs-module="可读标题"`（**≤16 字**）：
   - **严禁嵌套**：外层大面板若包了多个要独立维护的子卡，移除外层标注或拆成平级；
   - `<header>`/`<footer>`/`<nav>` 默认整块烘图，其他非文本卡片如需整块烘图加 `data-fvs-bake`；
   - 调试工具条/演示浮层加 `data-fvs-ignore`。
3. 标题检查：确保没有空标题、超长标题（>24 字直接报错 `E3_BAD_TITLE`），也没有运行态未渲染的 `${...}` 字面量。
4. 多页 SPA 暴露 `window.__FVS_PAGES__` + `window.__FVS_NAV__`（已有 `PAGES` + `navigateTo`/`switchPage` 可直接兼容），无需强行统一页面高度。
5. 字体检查：字体栈优先补齐 `"Microsoft YaHei", "PingFang SC", Arial, sans-serif`。

## 第 3 步：图表与动图合规化

1. **图表处理**：
   - 目标为 FVS 原生可改数据图表时，将 Chart.js / Canvas 自绘图迁至 ECharts 5.x（保留同份数据、配色、堆叠与双轴），加 `data-fvs-chart` 并设 `animation: false`；
   - 确认类型落在 8 类已验证白名单内：`LINE`、`AREA`、`COLUMN`、`BAR`、`STACK_COLUMN`、`COLUMN_LINE`、`STACK_COLUMN_LINE`、`PIE`；
   - 复杂/非白名单图表不想迁移时，显式标 `data-fvs-chart="image"` 走 2x 高清切图降级，消除 `W2_UNVERIFIED_CHART`；
   - 确认 ECharts CDN 链接可被 `localize.cjs` 拦截本地化（例如 `https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js`）。
2. **动图处理**：
   - 现有多帧 `.gif`/`.webp` 直接保留 `<img>`，引擎会自动原字节直通并写 `animated: true`；
   - 纯 CSS / SVG / Canvas 装饰动效按需加 `data-fvs-anim`（如 `data-fvs-anim="2s,12fps"`），引擎会自动透明连拍合成动态 WebP。

## 第 4 步：补齐 6 类标准交互标注 & 清理表格半透明底色

1. **筛选**：给 `<select>`/`<input>` 补 `data-fvs-param="合法标识符"`（同页不重名）和可读 `aria-label`；`<select>` 必须有静态 `<option>`。
2. **导出**：导出按钮加 `data-fvs-export`，并确保位于目标 `<table>` 所属的同一个 `data-fvs-module` 内。
3. **跨页跳转**：页签与入口按钮加 `data-fvs-nav="目标pageId"`，确认目标 ID 存在于页面清单中。
4. **页内 Tab**：Tab 容器加 `data-fvs-tabs`，各触发按钮加 `data-tab-target="#面板id"`。
5. **状态芯片**：芯片按钮组加 `data-fvs-chips="参数名"`。
6. **显隐弹窗**：触发按钮加 `data-fvs-toggle="目标元素id"`，确认目标元素存在于 DOM 且不与其它模块错误嵌套。
7. **真表格清理**：确保表格是真 `<table>`（`thead`/`tbody`、`colspan`/`rowspan`），**把 `<td>`/`<th>` 的 `rgba(...)` 半透明背景改成 `transparent` 或实色**（斑马纹交给模块图或实色），无需手写 `data-fvs-scroll`。

## 第 5 步：门禁循环修复与改前后视觉对比

```powershell
# 1) 循环跑门禁直到 0 Error，同时逐条审视 Warning
node "E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs" "index_fvs.html" --lint-only --json

# 2) 一键生成 SVG 设计源 + .fvs 双产物（生产接真实 SQL 时追加 --auto-axis）
node "E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\tools\html-to-fvs.cjs" "index_fvs.html" --out "<outdir>"
```

1. 优先清零全部 Error（`E1`–`E6`）：

   | 错误码 | 高频原因与直接修法 |
   | --- | --- |
   | `E1_NO_CANVAS` | 根容器漏标 `data-fvs-canvas` → 补属性 |
   | `E2_NESTED_MODULE` | 卡片套面板 → 拆平级或移除外层 `data-fvs-module` |
   | `E3_BAD_TITLE` | 标题为空、超 24 字或含 `${...}` → 补静态/实测渲染短标题 |
   | `E4_INVALID_CHART` | ECharts 未就绪或 `series` 为空 → 修初始化，或改 `data-fvs-chart="image"` |
   | `E5_INVALID_PARAM` | 参数名含非法字符、重复或 `<select>` 无 `<option>` → 规范命名并补选项 |
   | `E6_RUNTIME_ERROR` | 脚本加载或切页报错 → 修复 console 异常 |

2. 核查 Warning（`W1_UNGROUPED_CONTENT`、`W2_UNVERIFIED_CHART`、`W3_BROKEN_INTERACTION`），确认无遗漏模块、误降级图表或断链交互。
3. **改前后视觉对比**：将原 `index.html` 与合规副本 `index_fvs.html` 同尺寸截图比对，确认布局、字号、配色、边框与图表数据未走样，再进入 FineReport 实机验收。
