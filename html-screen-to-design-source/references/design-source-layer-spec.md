# 设计源 SVG 图层规范

用于 HTML 转分层设计稿的输出。整屏按模块组织，单个组件可直接保留其必要子层。

## 图层与对象

建议绘制顺序为页面背景、模块背景、卡底、照片/图表、图标、文字。真实层叠以原稿为准。

```xml
<svg xmlns="http://www.w3.org/2000/svg" width="1236" height="144" viewBox="0 0 1236 144">
  <g id="section-metrics" data-name="核心指标">
    <g id="metric-backgrounds" data-layer="card-backgrounds">
      <image id="member-card" data-name="card__member" data-export="PNG"
             href="data:image/png;base64,..." x="0" y="0" width="400" height="144"/>
    </g>
    <g id="metric-icons" data-layer="icons">
      <!-- 独立图标 -->
    </g>
    <g id="metric-text" data-layer="text">
      <text id="member-label" data-name="panel-header__member"
            x="80" y="40" fill="#c8dfec" font-size="24">会员总数</text>
    </g>
  </g>
</svg>
```

示例中的图片 payload 需替换为实际 PNG。每个 ID 唯一，同类实例名称使用稳定后缀。

整屏按需要包含 module-background、card-backgrounds、photos、charts、icons、text 子层，有筛选栏时补 filter-bar 子层（`filter-bar-bg__*` 框 + `filter-bar__*` 文字）。缺少的类别可省略。分组保留业务含义，并确保用户能在目标工具选中资产与文字。

## 交付形式

- 最终图片直接用 image 和一个内嵌 href。迭代中使用过 defs/use 时，在交付前展开引用。
- 文字保留真实 text，记录字体及必要替换。
- 卡底层包含背景、边框和装饰，采集时隐藏该卡的文字、图标、照片及图表。
- 每个需要独立下载的资产声明 data-name 与 data-export。父层和子层同时声明时检查是否重复。
- 纯色背景保留 rect，其他可靠矢量可保留 path 等节点。
- data-role 描述 page-background、card-background、chart-reference、photo 或 icon，只在元素自身生效、不继承祖先组。
- 转 FVS（本站 svg2fvs 服务）时：data-name 前缀用双下划线（`panel-header__x`，单下划线不归组），且 data-name 必须写在元素自身上——只在组上写 data-role、子图没有 data-name，子图 name 会为空并丢出背景层。

## 图表

chartref__* 节点提供位置和视觉参考。需要后续转换成可编辑图表时，携带与业务对象对应的 data-chart-option，并核对实际转换引擎支持。

图片像素本身无法恢复真实数据。图表参考切图、内嵌 option 和实际 FVS 原生组件在报告中分别说明。

## 兼容处理

目标工具对滤镜、遮罩、渐变文字和字体的支持需实际验证。需要烘焙效果时保留独立可编辑对象及视觉预览，并说明差异。默认模块结构与扁平结构均可使用，以可选择、可替换、可导出为验收依据。
