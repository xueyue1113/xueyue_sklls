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

交付实际 SVG、必要素材、预览与验证结果。分别说明文字是否可编辑、图表是否携带数据、是否经过转换引擎和目标工具验证，以及字体替换或修补痕迹。若目标是 FVS：规范 SVG 可以直接交本站 svg2fvs 服务（https://xueyue.zckj.store/tools/svg2fvs）转换，产出真实文字组件、原生图表与原生筛选控件；命名与结构需满足 references/semantic-layering.md 的白名单。只有"手上仅有一张图片、拿不到 HTML 与分层 SVG"时才走 image-to-editable-fvs。交付前可用 `node scripts/check-fvs-contract.cjs --engine <svg2fvs.cjs 路径>`（或设 FVS_ENGINE）自检命名与结构是否被引擎识别，12 项断言全过才算结构适配。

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
