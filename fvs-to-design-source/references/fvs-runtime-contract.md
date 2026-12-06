# FVS 格式与运行核对

## 可复用命令

在本技能目录执行，替换为当前源文件、输出目录、已安装 Playwright 的工程及用户可访问的预览 URL。Python 路径包含中文时可加 `-X utf8`。

```powershell
python -X utf8 scripts/fvs_to_design.py "D:\screens\screen.fvs" --out "D:\delivery\screen" --story 0 --prepare
node scripts/capture_runtime.cjs --model "D:\delivery\screen\model.json" --url "http://localhost:8075/webroot/decision/view/duchamp?viewlet=screen.fvs&page_number=1" --out "D:\delivery\screen" --runtime-root "D:\tools\fvs-engine" --storage-state "C:\private-temp\preview-auth.json"
python -X utf8 scripts/fvs_to_design.py "D:\screens\screen.fvs" --out "D:\delivery\screen" --story 0 --runtime "D:\delivery\screen\runtime.json"
```

端口、部署路径、账号和依赖目录由当前环境决定。先检查现有服务和浏览器。认证应使用用户已授权的会话，认证文件随任务清理。采集默认只加载预览同源资源，出现外部 iframe 或素材时查看阻断警告，并根据用户授权调整访问范围。

构建会重新读取源文件。其 SHA256 必须与采集绑定的哈希一致。采集还会独立读取 `/duchamp/store` 响应，将服务实际加载的完整 store 与从源文件提取的 `source-store.json` 进行规范化比较，匹配结果与双方 SHA256 写入报告。服务结构不一致时需刷新对应模板。构建后再次确认当前文件哈希。页面组件 ID、数量、边界、实际文字也需核对。

## 结构读取

| 内容 | 核对方式 |
| --- | --- |
| 页面结构 | ZIP 中的 `editor.tpl`，解析 XML 后读取 `DuchampTemplateAttr@store` JSON |
| 缓存结构 | 若有 `store.json`，做语义比较并报告差异 |
| 图片 | `props.asset.value` → `resources[id].name` → ZIP 成员，也兼容 `value.imageSource` |
| 报表块 | `props.configFile` → 资源索引 → `.ec` |
| 原生图表 | `props.configFile` → 资源索引 → `.chart`，按实际 XML 类型判断 |
| 分组 | 记录父子关系、祖先隐藏状态、源矩阵与 DOM 页面绝对边界 |
| iframe | 归档外依赖，以实际已加载运行效果采集 |

`.ec` 包含静态文本、富文本、公式、数据列、样式和动态扩展。`.chart` 可能是 FineReport VanChart XML。按对应运行组件采集结果，保留源配置供追溯。源码提取不执行模板里的 SQL，交付目录不复制 `TableDataMap` 或连接凭据。

当前采集器面向含有 `[data-id][data-type]` 包装层的预览版本。每个可见叶组件需能唯一匹配源模型。运行版 DOM 结构改变时，先更新定位与核对逻辑。

## 文字与图层

标题可能同时存在不同的 `props.value` 和 `props.values`。记录两者，并采集组件实际 DOM 文案。组件名称仅用于素材语义命名。

采集每段真实文字的字体、大小、颜色、字重、透明度、基线与可识别渐变。表格文字按当前显示位置保存。检查缺字、字体替换、换行、截断和数字单位。图片内文字和 canvas 图表内文字随视觉快照保留。

图片组件直接使用归档原素材，按 FVS 的位置、尺寸、透明度和填充方式放置。WebP 等文件转 PNG 时保持原分辨率并记录映射。`auto` 在当前格式对应居中 contain，`stretch` 对应拉伸，其他模式需核对后支持。

标题按运行 DOM 重建为真实文字。原生图表、报表块和 iframe 按当前运行结果截图烘焙，截图作为独立图片层参与合成。DOM 和可识别的 canvas `fillText` 文案保存在 `texts.csv`，`editable` 区分 SVG 文字与已烘焙的文案。

页面加载稳定后暂停本次预览会话的定时器与动画，以固定滚动表格和数值。截图时保留组件的原 DOM、父组和 canvas 尺寸，仅将完整 FVS 绘制平面平移到截图起点，并临时隐藏其他组件与页面底色。每张截图完成后恢复样式。这样可避免克隆节点或重新布局导致图表偏移，也便于避开预览页面外部提示条。最终画面需与运行截图核对，检查图层边界、裁切、渐变和阴影。

自动处理使用后台无界面浏览器。设计器中的环境切换、鼠标键盘操作由用户安排，后台流程读取指定文件和可用的预览服务即可继续。

SVG 每个组件保留语义名、FVS ID 与原父组 ID。按运行 DOM 绘制顺序排列。源矩阵非纯平移、复杂 CSS 混合、透视、循环轮播、视频等需逐项确认支持范围，必要时保留当前视觉并标注。

## 验收与蓝湖交接

1. 在源画布尺寸保存运行截图、HTML 截图和 SVG 截图，视觉检查并计算差异。记录动态刷新和浏览器抗锯齿等差异的具体位置。
2. `verification.json` 中 `missing_widgets` 为空，每个素材有对应文件。记录 0 尺寸、裁切、未加载组件及未支持效果。
3. 检查 `texts.csv`，用标题、主指标、表格单位和存在字段冲突的组件核对实际显示文字。
4. 用相邻技能的素材追溯脚本检查全部嵌入图片，再生成导出清单。

```powershell
python -X utf8 ../html-screen-to-design-source/scripts/asset_index.py --svg "D:\delivery\screen\design.svg" --assets "D:\delivery\screen\assets" -o "D:\delivery\screen\asset_usage.csv"
python -X utf8 ../figma-lanhu-export-marker/scripts/build_manifest.py "D:\delivery\screen\design.svg" -o "D:\delivery\screen\export-manifest.csv"
```

显式导出清单可包含本次图表视觉快照。Figma 插件自动扫描默认跳过 `chartref__`，交接图表参考图时使用显式清单并核对导出数量。导入后的图层名称可能取 SVG `id`，应使 `id` 与语义名一致或在导入后核对映射。

确认 Figma 或目标设计工具的实际导入情况后再填写该项通过。脚本完成、SVG 可渲染、插件模拟通过、实际导入通过和蓝湖上传成功各自记录。交付包保留素材、文案、映射、核对报告与预览，原 FVS 保留在源目录。
