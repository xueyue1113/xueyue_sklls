---
name: html-screen-to-design-source
description: Use when an existing HTML dashboard or component needs a layered SVG 设计源、真实文字、独立切图、Figma/蓝湖交付，或需要排查 SVG 导入后的图片、图层与字体问题。
---

# HTML 转分层设计源

从浏览器实际渲染中测量布局，输出真实文字、独立资产和具名图层组成的 SVG。输入可以是整屏或单个组件，导出范围以用户指定为准。

## 输入与范围

先确认已有 HTML 入口、导出区域和画布尺寸，以及目标工具。复用已有字体和资源，检查当前环境的 Python、Playwright、Pillow、NumPy 和可用 Chromium 浏览器。

- 用户只要截图时，直接渲染其指定范围。
- 用户要求可编辑文字时，保留真实 text 节点并检查目标工具字体。
- 用户要求图表数据可编辑时，额外确认图表 option 和下游转换引擎。
- 用户只有图片时，进入下文的图片入口。

用户已提供的信息直接沿用。转换所需的命名和静态模式在导出副本中补齐，或按用户已有的实现约定处理。

所有命令中的 scripts 路径相对于本 skill 目录。可切换到该目录运行，也可写完整脚本路径。输入和输出路径包含空格时加引号。

## 推荐入口与脚本边界

先运行输入检查，再运行转换。例中尺寸按当前交付替换。

```powershell
python scripts/preflight_html.py --html "<index.html>" --charts-dir "<HTML资源目录>"
python scripts/html_to_design_svg.py --html "<index.html>" --out "<输出目录>" --width 1236 --height 144 --charts-dir "<主HTML所在目录>"
```

**`--charts-dir` 必传（页面有图表时）**：不传就不会导出图表数据，产出的 SVG 图表只有占位图、没有 `data-chart-option`，转成 FVS 后图表不可编辑（只能切图）。只有纯文字无图表的大屏才能省。这是实测踩过的坑。

独立图表页面用 export_chart_options.py 的 `--html` 单独采集后注入。

常用选项可通过 --help 查看。

| 选项 | 用途 |
| --- | --- |
| --browser "<浏览器路径>" | 明确指定 Chromium/Chrome/Edge |
| --project-root "<工程目录>" | 使用已有工程的环境和工具 |
| --dry-run | 通过浏览器发现节点，预览切图任务与配置 |
| --layer-structure module 或 flat | 模块分组或扁平结构 |
| --filters auto、yes 或 no | 按实际表单控件生成筛选语义 |
| --export-charts | 额外给 `chartref__*` 打 `data-export="PNG"`（默认跳过，与 Figma/蓝湖插件一致） |
| --fvs-out "<目录>" | 一键联动 `svg2fvs.cjs` 试转换并校验 `chartBlank=0`、`warnings=0`，输出 `.fvs` 闭环产物 |
| --fvs-engine "<svg2fvs.cjs>" | 指定 `svg2fvs.cjs` 路径（默认读取 `FVS_ENGINE` 或 `E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\packages\engine\svg2fvs.cjs`） |

dry-run 仍会打开页面并运行页面脚本。对本地副本使用，先处理自动刷新或其他副作用。

流水线会测量 DOM、切图、组装 SVG、生成语义图层、按需注入图表数据，并运行兼容检查。它目前**不会自动执行 preflight_html.py、像素差校验和素材哈希追溯**。校验结果.txt 记录的是兼容检查。必须阅读日志与报告，退出码 0 本身无法证明视觉通过或图表数据完整。

输出包括 design-layered.svg、assets/、图层清单.md、校验结果.txt 和 _work/ 中间文件。可交付文件逐项检查后再打包。

## 转换前准备

1. 记录实际画布和导出范围。等待字体、图片和图表就绪。
2. 页面本来静态时直接使用。存在轮播、随机数据、时钟或动画时，使用项目支持的冻结方式，保留正常入口行为。
3. 给需要独立交付的节点稳定命名。data-name 优先，已有 data-el 可作为输入。小组件可只包含一类图层。
4. 拆开卡底、图标、图片、文字和图表。保持原本的字体、渐变与布局。
5. 渲染两次同一状态，检查动态内容是否稳定。截图尺寸、缩放、字体环境在比较中一致。

默认保留测量到的各段字体，--font 仅在用户接受统一替换时指定。SVG 记录 font-family 后，目标工具仍需具备对应字体，Web 字体文件不会由此自动嵌入。

静态 preflight 是启发式检查，识别不到外部 CSS、运行时文本或图表初始化时，需要结合浏览器实际状态判断。兼容处理针对导出结果，设计原稿中的视觉要求仍需保留。

## 命名与可编辑性

| 角色 | 常用名称 | 交付行为 |
| --- | --- | --- |
| 页面/模块底 | page-bg、panelbg__sales | 底层资产 |
| 卡框 | card__member | 独立卡底 |
| 图标/照片 | icon__member、photo__factory | 独立资产 |
| 文字 | panel-header__member | 真实 text |
| 图表 | chartref__sales | 位置参考；按需携带真实 option |

同类实例名称加稳定后缀。文字类别按真实用途设置，现有页面没有筛选器时保留其原有语义。

交给 svg2fvs 服务转 FVS 时，有四条实测核对过的硬规则：①白名单前缀必须双下划线（`panel-header__x` 归组，`panel-header_x` 不归组）；②`data-name` 写在元素自身上，`data-role` 不继承祖先组；③筛选控件显式标 `filter-bar-bg__*`（框）与 `filter-bar__*`（文字），否则转出来是死图；④图表数据用 `inject_chart_options.py` 注入（双引号属性 + base64），不要手写裸 JSON。

数据注入命令如下。

```powershell
python scripts/export_chart_options.py --html "<index.html>" --out "<工作目录>"
python scripts/inject_chart_options.py --svg "<设计.svg>" --options "<chart-options.json>" --out "<含数据.svg>"
```

option 的键优先与 chartref 的 data-name 完全一致。注入器先匹配精确名称，再匹配唯一的规范化名称或子串，保留中文区别。歧义或缺失匹配会失败，按业务对应关系修正键名后重跑。按文档顺序猜配数据会把销售与订单等不同图表互换。

图表 option 随 SVG 携带数据。下游仍需支持对应图表类型和参数映射，并在实际 FVS 中检查数据集与组件。JSON 无法保留 formatter 等函数，需要单独核对这些功能。

## 切图与组装要点

- 几何坐标来自当前渲染，CSS 或字体发生变化后重新测量。
- 卡底截图时隐藏文字、图标、照片和图表内容，保留边框及其必要背景。含背景混合效果时按原位置捕获。
- 半透明卡底若已烘焙周围背景，只用于对应位置。需要可复用透明卡底时另做透明捕获并复核视觉。
- 图表截图作为视觉参考，明确标注数据可编辑范围。
- 需要透明的资产保存为 RGBA PNG。转换颜色模式只增加 alpha 通道，白底去除需独立处理。
- 交付 SVG 每张图片使用一个内嵌 href，文字保留 text（含 `letter-spacing` 与 `Range` 实测坐标），`<g>` 同步写入与 `data-name` 对齐的唯一 `id`（保障 Figma 导入后图层名不丢失），`<image>` 自身携带 `data-name` 与 `data-role`（满足 `svg2fvs` 不继承祖先组的硬规则）。
- 可导出切图只在 `<g>` 上标记 `data-export="PNG"`：`page-bg` 不标记，`chartref__` 默认不标记（需要图表参考切图时传 `--export-charts`），避免与 `figma-lanhu-export-marker` 冲突或重复计数。
- 默认保留有意义的模块分组和子层，展开 use 引用，移除影响选中的多余包装层；`label_svg_semantics.py` 保留 `image__`/`table-bg`/`bg-top`/`china-map-` 语义并保持 `<defs>` 位于根级。

图层规范见 [design-source-layer-spec.md](references/design-source-layer-spec.md)。

## 分别验证四项结果

1. **视觉**。用相同字体环境渲染 HTML 与 SVG，查看实际截图和差异区域。
2. **结构**。统计文字、图片、图表与唯一 ID，检查文字遮挡、重复文本、层序和选中粒度。
3. **资源**。逐一追溯内嵌图片到交付目录。
4. **目标工具**。实际导入 Figma/蓝湖后才能确认该工具中的显示、编辑和导出效果。

```powershell
python scripts/verify_diff.py --baseline "<HTML截图.png>" --candidate "<SVG截图.png>" --text "<geometry.json>"
python scripts/figma_compat.py --svg "<设计.svg>" --assets "<素材目录>"
python scripts/asset_index.py --svg "<设计.svg>" --assets "<素材目录>" -o "<asset_usage.csv>"
```

verify_diff 输出强差异像素比例、文字区与非文字区差异、最差区域和文字墨迹检测。它**没有逐文字位移统计，也不会按某个整体差异百分比自动阻断**。--threshold 60 指每像素通道差阈值。结合本次验收目标解释结果。

字体缺失先解决字体环境。用户要求的渐变文字等效果如果在目标工具中不稳定，可保留视觉预览并给出可编辑的替代交付方案，将差异明确交给用户选择。

常见故障见 [pitfalls.md](references/pitfalls.md)，目标工具兼容注意事项见 [compat-matrix.md](references/compat-matrix.md)。

## 只有图片时

图片中的坐标与文案需人工或视觉识别核对，不能从截图恢复隐藏对象、真实数据和原始字体。

```powershell
python scripts/detect_layout.py --help
python scripts/build_layers_from_image.py --help
```

按帮助准备 layout、text 和可选 charts 数据，去除底图中的相应文字/图表像素后再叠真实对象。该路线还需要 OpenCV。复杂纹理可能产生修补痕迹，整屏背景仍可能包含多个视觉对象。仅按用户要求拆需要编辑的部分，并在交付中说明粒度。

## 收尾

交付实际 SVG、必要素材、预览与验证结果。分别说明文字是否可编辑、图表是否携带数据、是否经过转换引擎和目标工具验证，以及字体替换、渐变动图保留或修补痕迹。若目标是 FVS：传 `--charts-dir <HTML目录>`（确保注入 `data-chart-option` 生成原生图表）和 `--fvs-out <目录>` 即可在 `html_to_design_svg.py` 中自动联动 `figma_compat.py --target fvs`、`check-fvs-contract.cjs` 与本地 `svg2fvs.cjs`（默认探测 `FVS_ENGINE` 或 `E:\统一AI工具\HTML转FVS软件\HTML转FVS应用\packages\engine\svg2fvs.cjs`）完成闭环转换与零警告校验；多帧 `.webp`/`.gif` 会自动保留原始字节并在 FVS `info.json` 标记 `animated: true`。也可单独用 `node scripts/check-fvs-contract.cjs --engine <svg2fvs.cjs 路径>` 自检命名契约。只有"手上仅有一张图片、拿不到 HTML 与分层 SVG"时才走 image-to-editable-fvs。

## 闭环保真度核对（FVS → HTML → SVG → FVS）

回转后的 FVS 必须和设计源逐像素核对，不能凭"统计条数一致"就交付。

```bash
node scripts/render_design_reference.cjs --svg design.svg --out design-ref.png --echarts <echarts.min.js>
node scripts/measure_svg_text.cjs --svg design.svg --out design-text.json
node scripts/check_fidelity.cjs --a design-ref.png --b <FVS运行态截图.png> [--ignore chartrects.json] [--tolerance 12] [--blur 1]
```

- `render_design_reference.cjs` 把 SVG 里的 `chartref` 占位按内嵌 option 用 echarts 画出来，作为含图表的基准图。
- `check_fidelity.cjs` 输出还原度（容差内像素占比）与平均色差；图表区可用 `--ignore` 单独排除后另算。
- FVS 运行态截图用 `fvs-to-design-source/scripts/capture_runtime_page.cjs`（已输出每个文字的 `ink` 字形实框）。
- 文字垂直偏移用 `design-text.json` 与运行态 `dom.json` 的 `ink` 逐条比对定位，差值应 < 1px。

### 引擎侧已固化的通用规则（svg2fvs）

- 文字按浏览器实测字形实框摆放（`settings.measureText`，默认开；无浏览器时回退估算框）。
- `fill="url(#…)"` 的渐变文字自动烘焙为图片（`settings.bakeGradientText`），因为 FVS 文字不支持渐变。
- 图表 option 必须自带设计配色与轴参数：默认 ECharts 调色板（`#5470c6` 那套）会让回转图表整体偏色；用 `inject_chart_options.py` 注入。
- 原生图表按 option 的数据范围推导轴范围，去掉母版自定义标签函数与多余副轴，柱宽自适应。

## 多页 SPA · 多文件 FVS · 表格/筛选/导出（2026-12 实测，温州一鸣二期）

**多页/多画布**：一份 FVS 只有一个画布尺寸、多个 story 共用。页面高度不同就一页一个 `.fvs`（不要多 story 共画布，短页面会被裁/长页面被非等比压扁）；页间用超链接跳转：`widgetEvents` 里 `webPagePopover`，`body.url.value = /webroot/decision/view/duchamp?viewlet=<urlencoded viewlet>`，`actionType: "_self"`（同窗口）。`adaptiveMode` 用 `WIDTH_FILL`（高页面 1:1 可滚动）；默认 `WIDTH_HEIGHT_FILL` 会把 2208 高页面纵向压扁。

**表格**：不要让引擎从散文字猜表格（并排两张表会被拼成一张巨表、行高拉飞）。直接从 DOM 的真 `<table>` 采集：行/列、合并单元格（colspan/rowspan）、行高列宽、每格背景/字色/字号/字重/对齐/边框 → 与 `design.svg` 同目录的 `tables.json`，由 svg2fvs 按它生成 d-workbook-x 表格 EC。

- FVS 表格单元格**不认半透明背景**：`rgba(...,0.22)` 会被画成不透明。半透明底色用 `NullBackground`（透出模块图里烘好的斑马纹）；只有不透明底色才写进单元格。
- 带滚动条的表（如 `.tech-table-scroll`，max-height）只采**可视区里看得见的行**（按 overflow 裁剪框过滤），否则表格高度对不上。
- 行高/列宽单位 1px = 9525（EMU）。
- 采样/裁图要 clamp 到 canvas 边界，并把视口高按 `canvas.top + height + 余量` 设，否则底部会被视口截掉。
- 工具：`scripts/html_spa_pages_to_design_svg.py`（`--html` `--out` `--pages <JSON 清单>`）可批量出每页 `design.svg` + `tables.json`。

**点击交互（新版 FVS 11）**：

- 点击事件要写 `widgetEvents`：`[{target:"",events:[{trigger:"CLICK",mode:"selective",actions:[{type:"webPagePopover",body:{url:{value,pathType},actionType:"_self",...}}]}]}]`。旧的 `actions` 挂在文本/图片上**不触发**（只有图表类组件还认）。
- 透明热区不能用 d-workbook-x（点击会被单元格吞掉），改用 **1×1 透明 `d-image`** + `widgetEvents`。
- 卡片上的文字控件会盖住图片 → 链接统一放到**顶层透明图片热区**（最后加，点卡片任何位置都能进）。
- 透明图片热区 = 1×1 透明 PNG 资源 + d-image，不产生额外大图，性能开销可忽略。

**筛选控件绑定变量**：

- 下拉：`d-controller-combo`；选项必须同时写 `props.dataConfig`（CustomDictionary XML：`<Dict key="实际值" value="显示值"/>`）+ `props.dataDictionaryConfig`（`{type:"customData",value:[{text,value}]}`），否则下拉是空的。
- 参数名：`props.relatedParams.valueConfig = <param>`，`props.valueConfig = {type:"string",payload:{value:初始值}}`；store 里写 `parameterConfigs: [[{name,type:"string",value:初始值}]]`。之后在设计器把数据集参数/过滤条件绑到这个参数即可。
- 联动：`widgetLink` 动作指向页面里的表格/图表组件，`parameters:[{name:param,type:"formula",value:"=$param"}]`。
- 日期类：`d-controller-datetime` / `d-controller-date-interval`；树形选择需绑定数据集，源是平铺 `<select>` 时用 combo 即忠实。

**导出 Excel**：HTML 导出按钮保留在模块图里（不要隐藏），另在按钮位置加顶层透明图片热区，`widgetEvents` 的 `javascript` 动作：

```js
duchamp.getWidgetByName('表格 · t0').exportReportToExcel('simple');
```

（`extype`: `page` / `simple`；FVS 不支持 `sheet`。把 `表格 · t0` 换成与该导出按钮最近的表格控件名。）

**性能**：只采可视行；模块图 2x；热区用 1×1 透明 PNG 薄控件；不要把整屏/整表重复烤进多张图。


## HTML 侧约定（做 HTML 时照着写，转换才稳；HTML / SVG / FVS 三环共用）

同一串链路的三环：**写 HTML → `html_spa_pages_to_design_svg.py` / `html_to_design_svg.py` 出设计源 → `svg2fvs.cjs` 出 FVS**。转换器不读设计意图，只读下面这些结构、class 和属性。做 HTML 的人按这份约定打名字、放结构，后两环就不用猜。

**画布与页面切换**

- 画布唯一入口 `#screen-canvas`：所有测量、切图、表格采集都从它取 `getBoundingClientRect()`。外面再套一层 `#stage-scaler`，转换器会把它的 `transform` 置 `none` 关掉自动缩放（**缺这个 id 会直接报错**）；`.stage-toolbar` 这类调试工具条会被自动隐藏。
- 页间切换用全局函数 `navigateTo(pageId)`（或 `switchPage`），页面清单放全局 `PAGES = [{id, title, height, …}]`。转换器靠 `navigateTo(id)` 逐页翻页采集；`PAGES` 里有 `id:"home"` 时还能自动认出「返回目录 / 返回首页」按钮。
- 每页高度各自独立（`PAGES[i].height` 多高都行，1080 / 2208 / 1487 实测混排没问题）→ 转换后是**一页一个 `.fvs`**（多文件 FVS），不要硬塞进同一个画布。

**模块**

- 每个模块一个容器 class，只用这几个：`.hud-panel`、`.mod-card`、`.exec-kpi-card`，外加整块切图的 `header` 和 `#hud-footer`。转换器按这些选择器逐模块截图成独立图片（`image__mNN`）。
- 模块容器**不要同 class 嵌套**（内层也会被当成一个模块，多切一张、位置重叠）。
- 模块标题用 `h2`，≤16 字、可读中文。转换链路靠它拿模块名（示例页 `panel.querySelector("h2, h3")`），用它给导出按钮、表格、热区配对命名；`panel-header__*` 分组名同样来自这一行标题。
- `<header>` / `#hud-footer` 是 `chrome` 模块，**整块切图**：里面的文字不再生成 `<text>`，转出来是一张图片，别指望它可编辑。

**表格**

- 必须是真 `<table>`（`thead` / `tbody` / `tr` / `th` / `td`，合并用 `colspan` / `rowspan`）。转换器只认 `<table>`，`div` 拼的假表格识别不到，只能整块烘焙进模块图，FVS 里就是死图。
- 滚动容器用 `.tech-table-scroll`（`max-height` + `overflow`）。转换器按 overflow 裁剪框过滤，**只采可视区里看得见的行**；被滚走的行不会进 FVS。
- 表格放在所属模块容器内，一个模块一张表最稳（两张同模块会让「导出热区找最近表格」有歧义）。
- 单元格别用半透明背景（FVS 单元格不认 `rgba(...,0.x)`），斑马纹交给模块图烘。

**筛选**

- `<select id="hud-org-select" aria-label="机构树筛选"><option value="全部">全部</option>…</select>`。`option` 文字会被采成 FVS 自定义字典选项，**选项要静态写死在 HTML 里**（JS 后填的，采集时是空的）。
- 参数名取 `data-param` > `name` > `id`，再清洗成合法标识符（非字母数字下划线一律变 `_`）；控件显示名取 `aria-label` / `placeholder` / `title` / `label[for]` / `id`。所以 `id` 和 `aria-label` 都要写成人能读懂的，别用 `s1`。
- 月份 / 日期 / 区间也用 `<select>` 或 `<input type="date">` / `type="month"`，同样标 `aria-label`。值形如 `2026-01-01` 会认成日期控件，`01-01 ~ 01-31` 会认成日期区间控件。

**导出**

- 模块标题栏里放 `<button class="table-export-btn" data-action="export-table">导出Excel</button>`。
- 转换器行为：`.table-export-btn` / `.table-export-bar` 里的文字**不生成 `<text>`**（按钮随模块图烘焙），另按按钮矩形叠 1×1 透明图片热区，点击执行 `exportReportToExcel('simple')`，导出**离它最近的表格控件**。
- 按钮文案必须含「导出Excel」/「导出 Excel」（热区按这个名字匹配）；按钮位置尽量贴近它要导的那张表。

**跳转**

- 可点的卡片 / 按钮加 `data-nav="目标pageId"`（或 `onclick="navigateTo('pageId')"`）→ 转换后是跨 FVS 的超链接（`webPagePopover` + `_self`）。
- 只写 `data-action="query"` / `"reset"`、`data-disabled-name` 的会进「未迁移清单」，不生成任何交互。

**图表**

- 要**可编辑图表**就用 ECharts：容器写 `data-name="chartref__xxx"` 或 `id`，页面上存在 `window.echarts` 才能被 `export_chart_options.py` 采到真实 option。
- Chart.js 的 `<canvas>` 只会被烘焙成图片（进模块图或底图），FVS 里改不了数据。
- CDN 脚本要能被本地化：转换时按 URL 片段用 `vendor/` 本地副本拦截（tailwind / chart.js / lucide 已实测）；页面里最好同时留本地兜底路径。

**一句话**：写 HTML 时就把「模块 class、h2 标题、真 table、带 `aria-label` 的 select、导出按钮、`data-nav`」这些语义结构打上去。只用无语义 `div` 堆文案，转换器就只能靠猜——猜出来的表格会拼错、图表会变死图、交互会全进未迁移清单。

## 组件命名 / 分组 / 素材压缩 / 设计器报错（2026-12-19 实测补充）

**命名与分组（让人能维护）**：
- 模块清单（`tables.json.modules`，带 `title` = HTML 里的 h2/标题）→ 图片「图片 · 四、关键岗位调动」、表格「表格 · 四、关键岗位调动」、导出热区「导出热区 · 表格 · 四、关键岗位调动」。
- 文本控件不要留 `text__0001`：按内容命名「文本 · 6,956」（重名加序号）。
- 最后按模块装进 d-group：`模块 · 四、关键岗位调动`；顺序＝页面底色 → 其他顶层组件 → 各组（子件在数组里、组在后面）。**分组要放在交互落盘之后**做，热区/控件才会进组。实测分组前后画面 0% 差，点击/导出全正常。
- 导出按钮 → 导出它所属模块的那张表（`duchamp.getWidgetByName('表格 · 四、关键岗位调动').exportReportToExcel('simple')`），按“离按钮最近的表格控件”配对。

**设计器预览报错的一个坑**：`widgetEvents` 里的 `webPagePopover` 要在 `store.computes` 里登记 `<widgetId>-<actionId>.url = {type:'formula',columns:[{formula: url}]}`；缺了设计器预览报 `create compute attribute with id: …url, but return null`（网页预览不一定报，看 `logs/fanruan.log`）。

**烘焙素材压缩**：`packFVS` 里只对 PNG 素材做**无损重压**（sharp `png({compressionLevel:9, effort:10, adaptiveFiltering:true, palette:false})`，变小才替换），**不转 JPEG**（用户要求：换不同尺寸屏幕/缩放不能失真）。实测：5 个 FVS 21.4MB → 18.1MB（-15%），像素逐字节一致（lossless 验证）。
