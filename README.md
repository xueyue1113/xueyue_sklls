# Agent Skills — Design Hand-off · FineReport FVS · Data Quality

**7 skills, three tracks:** turn design work into deliverable files · turn a dashboard image into a
FineReport FVS you can still edit · keep SQL and spreadsheet results auditable.

**7 个技能，三条链路：** 设计稿交付 / 帆软 FVS 还原与反推 / 数据质量与 SQL。
面向 Claude Code、Alma、WorkBuddy 或任何能读文件的助手——每个技能都是一个文件夹，装法见 [Install](#install)。

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Skills](https://img.shields.io/badge/skills-7-brightgreen.svg)](#whats-in-here)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](issues)

> Online tools & notes — [xueyue.zckj.store](https://xueyue.zckj.store)

---

## What's in here

| Track | Skill | What it does | Reach for it when |
| --- | --- | --- | --- |
| **Design hand-off** | **[big-screen-design-brief](big-screen-design-brief/)** | Dashboard briefs, reference decomposition, and scoped edits to existing KPI cards, icons and frames | A new screen needs planning, or an existing screen needs a specific visual change |
| **Design hand-off** | **[html-screen-to-design-source](html-screen-to-design-source/)** | Freezes the page, measures the DOM, slices by element type, assembles a layered SVG, verifies pixel by pixel, audits design-tool compatibility | You have the HTML and need a design source + downloadable slices |
| **Design hand-off** | **[figma-lanhu-export-marker](figma-lanhu-export-marker/)** | Figma plugin + manifest generator: batch-organize layers and mark **every instance** of every asset for export before uploading to Lanhu | Imports land in Figma, but only a handful of images are downloadable |
| **FineReport FVS** | **[image-to-editable-fvs](image-to-editable-fvs/)** | Screenshot + external FVS engine/template → visual background with native editable charts; other editable objects require separate components | A dashboard screenshot must become an FVS with explicitly defined editable objects |
| **FineReport FVS** | **[fvs-to-design-source](fvs-to-design-source/)** | Existing FVS + current runtime → offline HTML, layered SVG, current assets and text audit | FVS text or effects changed and the Figma/Lanhu delivery needs updating |
| **Data quality** | **[sql-standard](sql-standard/)** | Data-governance-grade SQL standard plus a zero-dependency gate: 17 database-agnostic rules + a Doris profile (21 total), dialect cheat-sheet, delivery contract, three templates | Any SQL is about to ship — report datasets, drill-downs, batch jobs, ad-hoc queries |
| **Data quality** | **[agent-table-dedup](agent-table-dedup/)** | Makes an agent find duplicate keys across many Excel/CSV files reliably: copy-paste prompt, 60-second verification checklist, trap fixtures | "Find duplicate invoice numbers across these sheets" — and the result must be auditable |

Two of them (`sql-standard`, `agent-table-dedup`) are independent; the five visual skills support the design and FVS pipelines below.

---

## Start here

**A. A reference image or a text brief → a deliverable design source**

```
big-screen-design-brief → (agent writes HTML) → html-screen-to-design-source → figma-lanhu-export-marker
```

**B. A dashboard picture → a FineReport FVS whose numbers you can still change**

```
(optional) big-screen-design-brief → image-to-editable-fvs → FineReport designer
```

**C. Data you can defend in a review**

```
sql-standard (gate before delivery)      agent-table-dedup (auditable duplicate list)
```

**D. Updated FVS → current design materials**

```
FVS + actual FineReport preview → fvs-to-design-source → HTML / layered SVG / assets → figma-lanhu-export-marker
```

For a local visual edit, use the design skill directly. For an FVS output, also verify the external engine, template and runtime dependencies described in that skill.

---

## Install

Everything is a plain folder with a `SKILL.md`. Pick your agent:

| Agent | Where skills live | How |
| --- | --- | --- |
| **Alma** | `~/.config/alma/skills/` | `./install.ps1` (Windows) or `./install.sh` (macOS/Linux) — syncs every skill; add `-Only <name>` / `./install.sh <name>` for one |
| **Claude Code** | `~/.claude/skills/` | `cp -R html-screen-to-design-source ~/.claude/skills/` (one folder per skill, `SKILL.md` at its root) |
| **WorkBuddy** | its own skill library | create a skill and upload/import that folder's `SKILL.md` (keep the folder's `scripts/`, `references/` next to it) |
| **Any other assistant** | its skills directory | copy the folder in; if it has no skill system, paste the `SKILL.md` into the chat and keep the referenced files at hand |

```bash
git clone https://github.com/xueyue1113/xueyue_sklls ~/skills-src
cd ~/skills-src && ./install.sh          # Alma: all skills
```

Or through a skills registry:

```bash
npx skills add xueyue1113/xueyue_sklls@html-screen-to-design-source
```

### Requirements

| Skill | Needs |
| --- | --- |
| `html-screen-to-design-source` | Python with Playwright, NumPy, Pillow + a Chromium/Edge binary; image reconstruction also needs OpenCV |
| `big-screen-design-brief` | vision/OCR for image input; Pillow, NumPy and scikit-image only when using the reference-comparison script |
| `image-to-editable-fvs` | vision/OCR + Node.js + an external FVS engine/template providing jszip and sharp; FineReport for actual runtime verification |
| `fvs-to-design-source` | Python 3 + Pillow for original-size PNG conversion, Node.js, Playwright, an installed browser and the corresponding FineReport preview |
| `figma-lanhu-export-marker` | Figma desktop (to run the plugin) + Python 3 for the manifest script |
| `sql-standard` | Python 3.8+ only — `bin/sqlguard.py` has zero third-party dependencies |
| `agent-table-dedup` | nothing beyond the agent itself |

---

## 30-second check (one line per skill)

| Skill | Paste this to your agent |
| --- | --- |
| `html-screen-to-design-source` | "Use **html-screen-to-design-source** on this screen: HTML at `page/index.html`, assets at `assets/`, canvas `2752×1204`." |
| `big-screen-design-brief` | "Use **big-screen-design-brief** on this reference image and give me the element inventory and four-way split first." |
| `figma-lanhu-export-marker` | "Use **figma-lanhu-export-marker** to mark every asset instance in this SVG for export." |
| `image-to-editable-fvs` | "Use **image-to-editable-fvs**: keep this picture's look, but charts must be native and data-editable." |
| `fvs-to-design-source` | "Use **fvs-to-design-source** on this updated FVS and synchronize its current text, visuals and assets into HTML and SVG for Lanhu." |
| `sql-standard` | `python bin/sqlguard.py check your.sql` (add `--profile doris` for Doris) — or ask the agent to run the gate |
| `agent-table-dedup` | "Use **agent-table-dedup** to find duplicate invoice numbers in these files and give me the auditable list." |

---

## Pipeline (design hand-off)

```mermaid
flowchart LR
  A["reference image<br/>or text brief"] --> B[big-screen-design-brief]
  B --> C["agent writes HTML<br/>fixed canvas · static mode · data-el names"]
  C --> D[html-screen-to-design-source]
  D --> E["layered SVG<br/>+ PNG asset set"]
  E --> F[figma-lanhu-export-marker]
  F --> G["Figma / Lanhu<br/>every asset downloadable"]
  G --> H["BI / FVS developer<br/>charts rebuilt natively"]
```

> **Model requirement**: the skills that take a reference image — `big-screen-design-brief`,
> `html-screen-to-design-source` (image entry) and `image-to-editable-fvs` — must be driven by a
> **multimodal model with vision + OCR**. The pure HTML → design-source path has no such requirement.

---

## Choose the requested deliverable

An existing HTML component can be edited directly. A design-source request continues through SVG and asset export. An actual FVS request requires an available engine/template and verification of the specific editable components. Existing suitable source files can be reused at each stage.

| Requested output | Route |
| --- | --- |
| KPI card/icon/frame refinement | Edit the selected component, render locally and in dashboard context |
| Figma/Lanhu design handoff | HTML → layered SVG + assets → export marking |
| Editable FVS | Verify engine/template → build native components → inspect the FVS in FineReport |
| Updated FVS design handoff | Extract the selected FVS revision → capture its runtime → verify HTML/SVG and current assets |

For the design-handoff route:

| Stage | Owner | Output |
| --- | --- | --- |
| Design | agent writes HTML | `index.html` (fixed canvas, static mode) |
| Slicing / specs | `html-screen-to-design-source` | layered SVG + PNG asset set |
| Review | Lanhu / Figma | selectable, annotatable design source |
| Build | FVS / BI developer | panels rebuilt; charts native |

---

## Historical delivery measurements

The following values describe earlier inputs and environments. Validate the current deliverable against its requested visual and editing requirements.

| Metric | Value |
| --- | --- |
| Pixel diff vs HTML (same font baseline) | **1.91%** overall · **0.59%** outside text |
| Text placement | median < 2px, most runs at (0, 0) |
| Exportable assets | **94 instances** across **61 classes** (16 identical cards reused one slice) |
| File size | 24.3 MB → **12.2 MB** after dropping duplicate `xlink:href` payloads |
| Asset traceability | 104 image layers → 79 unique files, **0 unmatched** |

The biggest wins came from *not* doing things: skipping 16 redundant slices, skipping hand-placed
coordinates, skipping a mask that would have made Figma drop the background entirely.

---

## Repo layout

```
.
├── big-screen-design-brief/          SKILL.md + references/
├── html-screen-to-design-source/     SKILL.md + scripts/ + references/ + examples/
├── figma-lanhu-export-marker/        SKILL.md + plugin/ + scripts/
├── image-to-editable-fvs/            SKILL.md + scripts/ + references/
├── fvs-to-design-source/             SKILL.md + scripts/ + references/ + agents/
├── sql-standard/                     SKILL.md + bin/ + rules/ + cases/ + templates/
├── agent-table-dedup/                SKILL.md + references/
├── install.ps1 / install.sh          sync skills into the local Alma directory
├── LICENSE                           Apache License 2.0
└── NOTICE                            required creator attribution notice
```

Each skill is self-contained: read its own `SKILL.md` first, then the files it references.

---

## Roadmap

- [ ] Screenshots / before-after pairs for the four visual skills (no client data)
- [ ] A minimal public fixture for `html-screen-to-design-source` (one HTML + its assets)
- [ ] English descriptions for the Chinese-written skills
- [ ] `sqlguard` rules for more dialects (Hive, ClickHouse)

## Contributing

Issues and PRs welcome. If a skill failed you, say **which step** broke and **what you saw** —
that is worth more than a star, and it lands in the next revision.

## License & Attribution

Licensed under the **Apache License, Version 2.0** — see [LICENSE](LICENSE) and [NOTICE](NOTICE).

- **Original author / creator**: **xueyue** ([github.com/xueyue1113](https://github.com/xueyue1113) · [xueyue.zckj.store](https://xueyue.zckj.store))
- **Required attribution (Apache-2.0 Section 4(d))**: Any redistribution, fork, bundled package, integration, or derivative work (including individual skill folders, `SKILL.md` files, scripts, plugins, or templates) must retain both [LICENSE](LICENSE) and [NOTICE](NOTICE), and keep clear attribution to **xueyue** with a link to `https://github.com/xueyue1113/xueyue_sklls` wherever attribution notices normally appear.

---

<details>
<summary><b>中文速览（点击展开）</b></summary>

**这个仓库是什么**：7 个技能，装到你的 agent 里就能用，可按交付需要衔接。

| 链路 | 技能 | 一句话 |
| --- | --- | --- |
| 设计交付 | `big-screen-design-brief` | 参考图 → 元素清单 + 四分类（CSS / 矢量 / AI 出图 / 数据图表）+ 任务书 |
| 设计交付 | `html-screen-to-design-source` | HTML → 分层 SVG + 整套切图，逐像素验收 |
| 设计交付 | `figma-lanhu-export-marker` | Figma 插件：把每个素材实例都标上可导出，再传蓝湖 |
| 帆软 FVS | `image-to-editable-fvs` | 参考图做视觉底、擦除图表区、叠加原生图表，数据能改 |
| 帆软 FVS | `fvs-to-design-source` | 已修改 FVS → 当前 HTML、分层 SVG、素材与实际文案核对 |
| 数据质量 | `sql-standard` | 17 条通用 SQL 规则 + Doris 方言，`sqlguard` 零依赖拦截 |
| 数据质量 | `agent-table-dedup` | 让 agent 跨表查重不出静默错误，产出可交审计的清单 |

**怎么装**：Alma 跑 `./install.ps1` 或 `./install.sh`；Claude Code 把技能文件夹复制进 `~/.claude/skills/`；
WorkBuddy 建技能后导入该文件夹的 `SKILL.md`；其他助手把文件夹放进它的 skills 目录，或直接贴 `SKILL.md`。

**模型要求**：吃参考图的三条路（`big-screen-design-brief`、`html-screen-to-design-source` 的图片入口、
`image-to-editable-fvs`）必须用能看图、能读图中文字的多模态模型，纯文本模型会编文案和坐标。

**按交付选择流程**：局部改卡片直接修改并预览；需要设计源再导出 SVG；需要实际 FVS 时先确认外部引擎和模板。素材分类按当前内容判断。

**许可证与署名**：本项目采用 **Apache-2.0** 协议（见 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)），原作者为 **xueyue**（[github.com/xueyue1113](https://github.com/xueyue1113) · [xueyue.zckj.store](https://xueyue.zckj.store)）。再分发、二开、整合或引用任意子技能时，请按 Apache-2.0 第 4(d) 条保留 `LICENSE` 与 `NOTICE` 并显式署名原作者及来源仓库链接。

</details>
