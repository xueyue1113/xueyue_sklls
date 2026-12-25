# html-screen-to-design-source

An agent skill that turns a **rendered** HTML dashboard (fixed-canvas "big screen") into a
**layered SVG design source** with real text and independent assets. Pixel comparison,
asset tracing and actual target-tool import are separate verification steps described in SKILL.md.

Built from a real delivery: a 2752×1204 production dashboard with 40 cards, 35 icons,
11 charts, a layered China map and 191 live text runs, handed off to BI developers.

```
HTML + cut assets  →  static HTML  →  measured geometry  →  slices
                   →  layered SVG  →  pixel diff  →  design-tool audit  →  delivery
```

## Why this exists

Converting an HTML screen to a design source looks like "export an SVG". In practice the
failure modes are all silent:

- text layers land on top of each other because the page was measured mid-animation
- images come out with white boxes because the PNG had no alpha
- card borders and glows disappear because the slice was taken from a detached clone
- the whole background image vanishes in Figma because the layer carried a `mask`
- the headline turns black because it used gradient text
- only 1 of 16 identical cards is exportable because the exporter dedupes by name

This skill encodes the method that fixes all of them, plus the numbers used to accept the
result.

## Install

**As an Alma / Claude-style skill** (folder contains `SKILL.md`):

```bash
# this skill lives in a monorepo: one repo, one folder per skill
git clone https://github.com/xueyue1113/xueyue_sklls ~/skills-src
cp -R ~/skills-src/html-screen-to-design-source ~/.claude/skills/

# or install just this one
npx skills add xueyue1113/xueyue_sklls@html-screen-to-design-source
```

**Requirements**

```bash
pip install playwright numpy pillow
python -m playwright install chromium    # or point --browser at Edge/Chrome
```

## Use

Just ask in natural language:

> Use **html-screen-to-design-source** on this screen: HTML at `page/index.html`,
> cut assets at `assets/`, canvas `2752×1204`.

The workflow measures the page, slices by element type and assembles an SVG. The
orchestrator runs a compatibility audit; pixel comparison and asset tracing are
run separately. Historical results from one delivery were:

```
overall strong diff       1.91%
non-text strong diff      0.59%
export layers             94 (61 asset families)
file size                 12.5 MB
asset match rate         104/104 layers → 79 files, 0 unmatched
```

## Scripts

| Script | Purpose |
| --- | --- |
| `scripts/measure_dom.py` | dump rendered geometry of every img / background-image / block / text run |
| `scripts/slice_cards.py` | in-place card-chrome slices (text+icons removed, box expanded 1px) |
| `scripts/slice_charts.py` | split an ECharts canvas into base / connectors / markers + label JSON |
| `scripts/build_svg.py` | template assembler: clips, text-glow buckets, asset swap, dedupe, size fix |
| `scripts/verify_diff.py` | baseline-vs-candidate diff: overall / text / non-text strong%, worst regions |
| `scripts/figma_compat.py` | audits the six import-breaking features, non-zero exit for CI |
| `scripts/asset_index.py` | proves every embedded image exists on disk; writes the usage list |
| `scripts/check-fvs-contract.cjs` | 12-assert check that a sample SVG maps correctly through a given svg2fvs engine |

## Method in one screen

1. **Freeze** — one `STATIC_MODE` flag kills timers, chart animations and self-animating
   effects; verify with two hashed renders.
2. **Measure** — Playwright at canvas size, DPR 1. Never hand-place from CSS.
3. **Slice by type** — in-place + 1px expansion for anything with an outer glow; bake
   `backdrop-filter`; empty chart `data` to split layers; photos as RGBA PNG.
4. **Assemble** — one idempotent build script from a clean base; preserve measured fonts or explicitly override them; glows from
   style buckets; one `href` per image.
5. **Verify** — compare against the same page rendered with the same font; targets:
   overall strong < 2.5%, non-text < 1%, text placement median < 2px.
6. **Adapt** — bake masks / CSS filters / gradient text, expand `<use>`, flatten wrapper
   groups, RGBA everything, mark every export instance.
7. **Package** — asset folders, usage list, hash traceability, self-check report.

## Hand-off to FVS (svg2fvs service)

The same layered SVG also converts **directly into a FineReport FVS file** through our
`svg2fvs` service — [xueyue.zckj.store/tools/svg2fvs](https://xueyue.zckj.store/tools/svg2fvs).
You get real text components, native charts when a chart option is embedded, and native
filter controls when the filter layer is named. The service reads `data-name` / `data-role`
against a fixed whitelist, so the SVG has to use it.

We ship a 12-point contract check that runs a sample SVG through the production parser
(`packages/engine/svg2fvs.cjs`) and asserts every mapping below. Run it on your own engine:

```bash
node scripts/check-fvs-contract.cjs --engine <path/to/svg2fvs.cjs>
# or set FVS_ENGINE and drop --engine
```

**What the service reads**

| In the SVG | Service behaviour |
| --- | --- |
| `data-role="page-background / card-background / chart-reference / photo / icon"` | mapped to `page-bg__ / panelbg__ / chartref__ / photo__ / icon__` |
| `data-name="page-bg__* · panelbg__* · card__* · bg-top*"` | background / card layer |
| `data-name="panel-header__* · title-bar-bg__* · table-bg__* · table-header__* · table-rows__* · filter-bar__* · filter-bar-bg__*"` | real text component / table / filter region |
| `chartref__*` + `data-chart-option="<base64 ECharts option>"` | native chart with data; unsupported chart types fall back to a slice |
| `<image href="data:image/...;base64,...">` | only inline base64 is accepted; relative paths are dropped |

**Four hard rules (each one bites if skipped)**

1. Whitelist prefixes need a **double underscore** — `panel-header__x` groups; `panel-header_x` does not.
2. `data-name` must sit on the **element itself**. `data-role` is read per element and is **not inherited from a parent group**; a child image with no `data-name` gets an empty name and drops out of the background layer.
3. Name the filter region explicitly: `filter-bar-bg__*` (the box) plus `filter-bar__*` (the labels), or the filter turns into a flat image with no controls.
4. Inject chart data with `inject_chart_options.py` — it writes a double-quoted `data-chart-option` holding base64. Raw JSON in a single-quoted attribute is not parsed.

**What still needs checking in FVS** — text stays editable and charts stay native only when the
engine supports the chart type; unsupported types degrade to a slice. `formatter` and other
functions do not survive JSON and must be re-verified in the real FVS. Fonts may be substituted.
Full boundary notes: `references/pipeline-gaps-and-guide.md`; naming whitelist:
`references/semantic-layering.md`.

## Repository layout

```
SKILL.md                      the skill itself (agent-facing instructions)
references/pitfalls.md        ranked failure modes with symptom → cause → fix
references/compat-matrix.md   SVG feature × design tool support table
scripts/                      runnable starting points
examples/config.example.json  config for build_svg.py
```

## Limitations

- Built and validated on **Chromium/Edge**; Firefox/Safari sub-pixel rounding differs.
- The chart splitter assumes **ECharts** (`echarts.getInstanceByDom`). For Chart.js or
  canvas-based charts, adapt the "empty the data" idea to that library's API.
- Font substitution always leaves glyph-shape differences; the verifier separates those
  from real layout errors instead of pretending they are zero.
- `backdrop-filter` cannot be reproduced in SVG — that slice must be baked.

## License & Attribution

Apache-2.0 — see [LICENSE](../LICENSE) and [NOTICE](../NOTICE). Any redistribution or derivative work must retain [NOTICE](../NOTICE) and credit the original author **xueyue** (`https://github.com/xueyue1113/xueyue_sklls`).

Contributions welcome, especially: adapters for other chart libraries, a MasterGo/Pixso
compat table, and CI recipes that run `figma_compat.py` on every build.
