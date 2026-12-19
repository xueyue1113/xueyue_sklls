---
name: fvs-screen-html
description: 写/改「帆软 FVS 大屏 HTML」的专用规范。任何要经 HTML → 设计源 SVG → FVS 转换的大屏 HTML，都按本规范标注结构和 data-fvs-* 属性；转换器只认规范，不为单个 HTML 改引擎。
---

# 帆软 FVS 大屏 HTML 规范

目标：大屏 HTML 按这份规范写，`html_spa_pages_to_design_svg.py` → `svg-to-fvs.cjs` 就能**照着结构转**（模块独立切图、真文字、真表格、原生筛选、原生图表、导出、跳转），不再需要为某个 HTML 改引擎。
已有的大屏 HTML 想接入，就让 agent 按本规范改一份**合规副本**（别动原始文件）。

## 一、页面骨架（硬性）

```html
<div id="stage-scaler">
  <div id="screen-canvas" data-page="home" style="width:1920px;height:1080px">
    <div data-fvs-bg class="page-bg">…纯背景装饰（渐变/波纹/网格），不放任何内容模块…</div>

    <header data-fvs-module data-fvs-title="页头">…</header>
    <nav data-fvs-tabbar data-fvs-title="页签栏">…</nav>        <!-- 有就写，没有就省 -->

    <section data-fvs-module data-fvs-title="一、在职">…</section>
    <section data-fvs-module data-fvs-title="四、关键岗位调动">…<table>…</table></section>
    …
    <footer data-fvs-module data-fvs-title="页脚">…</footer>
  </div>
</div>
```

- 画布宽固定 1920；每页高度随意（1080 / 2208 / 1487…都行，一页一个 `.fvs`）。
- 多页用 SPA：全局 `PAGES = [{id,title,height}]` + `function navigateTo(id)`（或 `switchPage`）。
- 转换器会把 `#stage-scaler` 的 transform 清掉，所以缩放必须挂在它身上、内容在 `#screen-canvas` 里。

## 二、模块：最小可切图单元

- **每个模块一个 `data-fvs-module`，并带 `data-fvs-title="四、关键岗位调动"`（≤16 字，可读）**——切图、FVS 组件命名、d-group 分组都用它。
- **最细粒度、不许嵌套**：一个 panel 里的小卡（如「在职总人数」这种子卡）如果应该单独切图/单独维护，就给它自己的 `data-fvs-module`；`data-fvs-module` 里面不能再套 `data-fvs-module`。
- 模块之外的装饰/文字不要散落在 `#screen-canvas` 里——要么进模块，要么进 `data-fvs-bg`。**底图 = 除了模块以外的全部**，所以背景要干净。
- 页头 `header`、页签栏 `data-fvs-tabbar`、页脚 `footer` 也各是一个模块（整块切图，标题文字烘进图里）。

## 三、文字

- 文字用真 DOM 文本（`<span>/<h2>/…`），转换器按实测字形框生成可编辑 `<text>` / FVS 文本控件。
- 不要用 canvas / SVG `<text>` / 图片拼文字（转换器只量 DOM 文本）。
- 标题用 `h2`（`data-fvs-title` 与之一致）。

## 四、表格

- 必须是真 `<table>`：`<thead>/<tbody>`、合并用 `colspan`/`rowspan`、单元格里直接写文字。
- 滚动容器加 `.fvs-scroll`（或 `.tech-table-scroll`）+ `max-height`：转换器**只取可视区里看得见的行**，所以表高对得上。
- 表格放在所属模块容器内；单元格背景别用半透明（FVS 表格不认 alpha，半透明会画成实色）——斑马纹让模块图去烘，单元格背景留透明或实色。

## 五、筛选（原生控件 + 绑定变量）

```html
<select data-fvs-param="hud_org_select" aria-label="机构树筛选">
  <option value="机构树：全部机构">机构树：全部机构</option>
  …
</select>
<select data-fvs-param="hud_month_select" aria-label="统计月份筛选">…</select>
```

- 参数名优先级：`data-fvs-param` > `name` > `id`（清洗成合法标识符，如 `hud_org_select`）；显示名取 `aria-label`/`placeholder`。
- 转换后是 FVS 原生下拉框（`d-controller-combo`），选项写进字典，**并绑定到同名参数**（`parameterConfigs` + 控件 `relatedParams.valueConfig`）——之后在设计器把数据集条件写成 `${hud_org_select}` 即可。
- 日期/月份用 `<input type="date|month">` 或 `<select>`；区间用两个 input。
- 注意：**HTML 的 `<select>` 不会烘进切图**（转换时隐藏），显示的是 FVS 原生控件。

## 六、导出 Excel

```html
<button data-fvs-export data-fvs-title="导出Excel" class="table-export-btn">导出Excel</button>
```

- 放在所属模块的标题栏里；转换后按钮进图并叠透明热区，点击 `exportReportToExcel('simple')` **导出它所在模块的那张表**。
- 一个模块一张表 → 一个导出按钮；按钮文案含「导出」。

## 七、跳转

```html
<button data-fvs-nav="ry_key">进入</button>
<a data-fvs-nav="home">返回目录</a>
```

- 转换后是跨 FVS 超链接（`webPagePopover`，同窗口 `_self`），目标 URL 由转换时的 `--page-urls` 决定。
- 页签栏里的 tab 也各带 `data-fvs-nav="<pageId>"`。

## 八、图表：用 ECharts，才会是 FVS 原生图表

- **只用 ECharts**（`echarts.init(dom)` + `setOption(option)`，容器有明确宽高）。转换器从 `echarts.getInstanceByDom(el).getOption()` 读 option → SVG 里写 `chartref__` → FVS **原生图表**（可改数据）。
- **不要 Chart.js / canvas 自绘**：那些只能被烘成切图（FVS 里改不了数据）。
- option 写全：`xAxis.data`（类目）、`series[].{name,type,data}`、堆叠 `stack`、双轴 `yAxisIndex`、颜色 `itemStyle.color` / `lineStyle.color`；图例 `legend`（要显示就 `legend.show:true`，否则 `false`）。
- 图表容器不放进切图：转换时隐藏 canvas/图表 DOM，由原生图表接管（图表的标题用 DOM `h2` 写在外面）。
- 图表类型要落在引擎支持列表里（`fvs.CHART_TYPES`）：line / bar / stacked bar / pie / 柱线组合 等。

## 九、转化链路（写完后自检）

```bash
# 1) HTML → 每页 design.svg + tables.json（含 modules / tables / charts）
python skills/html-screen-to-design-source/scripts/html_spa_pages_to_design_svg.py \
  --html <大屏.html> --out <outdir> --pages <页面清单.json>

# 2) 每页 → FVS
ADAPTIVE=WIDTH_FILL NO_INSTALL=1 node tools/svg-to-fvs.cjs <outdir>/<slug>/design.svg "<页面名>" 1920 <高度> \
  --interactions-from <HTML所在目录> --html-file <文件名.html> --html-page <pageId> \
  --page-urls <pageurls.json> --out <输出目录>
```

自检：① 底图只剩背景装饰；② 每个模块一张独立图、标题就是 `data-fvs-title`；③ 表格在 FVS 里是报表块、有斑马纹/边框；④ 筛选是原生下拉且选项能点开；⑤ 图表是原生图表；⑥ 导出按钮点了能下载所属表的 xlsx；⑦ 页面互跳正常。

## 十、已有 HTML 怎么接（改源文件，不改引擎）

1. 复制一份合规副本（如 `*_fvs.html`），按第一～八节补 `data-fvs-*` 标注；
2. Chart.js 图改成 ECharts（同一份数据、同一套配色/堆叠/双轴）；
3. 按第九节跑转换 + 实机自检；
4. 转换器报错或不认的结构 → 先按本规范改 HTML，**不要为这一个文件改引擎**；确实是通用需求，才回写进转换器和本 skill。
