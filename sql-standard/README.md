# sql-standard

**SQL 交付规范 + 零依赖门禁。** 管住那些「不报错、但算出来是错的」SQL，交付前 3 秒跑一遍。

English: a data-governance-grade SQL standard with a zero-dependency checker (`bin/sqlguard.py`, Python 3.8+, no pip install needed). 17 database-agnostic rules + 4 Doris-specific rules. Exit code doubles as a commit hook.

---

## 它解决什么问题

SQL 最贵的错误不是跑不起来，是**跑通了、数字是错的、没人发现**：

- `SUM(hit) * 100.0 / COUNT(*)` 分母为 0 → 占比指标整列空白，页面上看着像"没数据"
- 字符串里混进零宽字符，`WHERE region <> '__ALL__'` 永远成立 → 过滤条件形同虚设
- `NOT IN (子查询)` 里只要有一个 NULL，整个条件恒为假 → 明细少了几千行
- 报表拉数没带日期/分区条件 → 全表扫，慢十倍，还可能是几年前的数
- `GROUP_CONCAT(x SEPARATOR ',')` 在 Doris 上直接报错（它在 MySQL 上是对的）

这些坑的共同点：**语法合法、执行成功、结果错误**。人眼审不出来，代码评审也未必看得出。

`sqlguard` 把其中 21 条能机械判断的规则做成检查，P0 未清零时退出码为 1，可以直接挂在交付流程里。

---

## 安装

技能就是一个文件夹，把它放到你的 agent 能读到的位置：

```bash
# 任意 agent：复制文件夹即可
cp -R sql-standard ~/.claude/skills/          # Claude Code
cp -R sql-standard ~/.config/alma/skills/     # Alma
# WorkBuddy：新建技能后导入本文件夹的 SKILL.md（bin/、rules/、cases/ 一起带上）

# 或者用本仓库的同步脚本（Alma）
./install.sh sql-standard                # 在仓库根目录执行
```

只需要 Python 3.8+，**不需要 pip 安装任何依赖**：

```bash
python --version        # 3.8 以上即可
```

---

## 最小可运行示例

一段有问题的 SQL（`cases/must_fail/S03_divzero.sql`）：

```sql
-- 用途：测试除零
SELECT SUM(hit) * 100.0 / COUNT(*) AS rate FROM t GROUP BY dept
```

跑检查：

```bash
python bin/sqlguard.py check cases/must_fail/S03_divzero.sql
```

输出（真实运行结果）：

```
检查 S03_divzero.sql  方言 (通用)  规则 17 条
────────────────────────────────────────────────────────────────────
✗ P0 S03  除法分母没有 NULLIF 保护  第 2 行
      SELECT SUM(hit) * 100.0 / COUNT(*) AS rate FROM t GROUP BY dept
      修：分母包一层 NULLIF(分母, 0)
! P1 S12  交付头注释缺：口径、对账  第 1 行
      -- 用途：测试除零
      修：按 references/delivery.md 补头注释
────────────────────────────────────────────────────────────────────
风格  结构 2/5  命名 4/4  可读 7/7  正确 7/8   综合 82/100（仅供观察，判定只看 P0）
结论：不通过（P0 1 条，P1 1 条，P2 0 条）
```

退出码 **1**（P0 未清零）。改好之后：

```bash
python bin/sqlguard.py check cases/must_pass/good_kpi.sql
```

```
检查 good_kpi.sql  方言 (通用)  规则 17 条
────────────────────────────────────────────────────────────────────
✓ 没有问题
────────────────────────────────────────────────────────────────────
风格  结构 3/5  命名 4/4  可读 7/7  正确 8/8   综合 90/100（仅供观察，判定只看 P0）
结论：通过（P0 0 条，P1 0 条，P2 0 条）
```

退出码 **0**。每条问题都带「修：」，照抄就能改，不用回头查文档。

Doris 方言：

```bash
python bin/sqlguard.py check sql/x.sql --profile doris    # 17 + 4 条
pbpaste | python bin/sqlguard.py check - --profile doris  # macOS 直接查剪贴板
python bin/sqlguard.py check sql/x.sql --json             # 给 CI 解析
```

---

## 三个典型场景

**1. 报表数据集交付前自检**

> "Use **sql-standard** to review `datasets/dau.sql` and fix every P0 before I hand it to BI."

检查器跑一遍，P0 清零再交。头注释缺口径/对账也会被点出来（P1），这类问题以前是上线后被业务问"这个数怎么跟另一个表对不上"才发现的。

**2. 评审 AI 生成的 SQL**

AI 写的 SQL 通常语法通、逻辑看着顺，但高频踩同几个坑：`SELECT *`、逗号隐式连表、`GROUP BY 1`、日期硬编码。
把它交给 `sqlguard` 过一遍，比人工逐行读快得多，而且判断标准稳定。

**3. 当提交钩子 / CI 门禁**

```bash
# .git/hooks/pre-commit
for f in $(git diff --cached --name-only --diff-filter=ACM | grep '\.sql
```

P0 未清零时退出码 1，提交被拦住。

---

## 规则清单（21 条：通用 17 + Doris 4）

**通用（不绑库表）**

| 级别 | ID | 规则 | 为什么危险 |
| --- | --- | --- | --- |
| P0 | S01 | 代码区出现全角标点 | 直接语法错误，或字面量匹配不到 |
| P0 | S02 | 字符串里含零宽字符或弯引号 | 哨兵值 `'__ALL__'` 含隐藏字符 = 没过滤，肉眼看不出来 |
| P0 | S03 | 除法没有 NULLIF 保护 | 分母为 0，占比列整列空白 |
| P0 | S04 | NOT IN 子查询可能踩 NULL | 子查询有 NULL 时条件恒假，明细少几千行 |
| P1 | S11 | SELECT * | 加字段就崩、传输放大、口径不清 |
| P1 | S12 | 缺交付头注释（用途/口径/对账） | 三天后没人说得清这份数是怎么算的 |
| P1 | S13 | 单字母或无意义表别名 | 多表关联时指错列 |
| P1 | S14 | 制表符缩进 | 不同工具里排版炸开 |
| P1 | S15 | 单行超过 120 字符 | 评审看不出结构 |
| P1 | S16 | 关键字大小写混用 | 可读性、风格统一 |
| P1 | S17 | 硬编码完整日期 | 时间一过就查不到数据，也没人发现 |
| P1 | S18 | GROUP BY / ORDER BY 用列序号 | 改列顺序后结果错位 |
| P1 | S19 | 逗号隐式连表 | 漏写条件时变成笛卡尔积 |
| P2 | S21 | 查数仓表缺日期/分区条件 | 全表扫，慢且贵 |
| P2 | S22 | 窗口函数取最新但排序键单薄 | 并列时取到哪条不确定 |
| P2 | S23 | 用了 DISTINCT 掩盖重复 | 把根源问题盖住 |
| P2 | S24 | 字符串与数字直接比较 | 隐式转换，可能走不到索引 |

**Doris 方言（`--profile doris`）**

| 级别 | ID | 规则 |
| --- | --- | --- |
| P0 | D01 | `GROUP_CONCAT` 写了 `SEPARATOR`（Doris 不支持） |
| P1 | D02 | `LIMIT` 用逗号写法 |
| P1 | D03 | 用 `ISNULL(x)` 当谓词 |
| P2 | D04 | 对分区字段套函数 |

判定只看 P0：P1/P2 是建议，不挡交付。综合分仅供横向比较，不做门禁。

---

## 目录结构

```
sql-standard/
├── SKILL.md                 技能说明（agent 读这个，含五条铁律与标准流程）
├── bin/
│   ├── sqlguard.py          检查器：零依赖，Python 3.8+
│   └── selftest.py          自检：22 个用例，跑一遍确认改规则没改坏
├── rules/
│   ├── common.json          17 条通用规则
│   └── doris.json           4 条 Doris 规则
├── references/
│   ├── standard.md          SQL 规范正文（该写成什么样）
│   ├── delivery.md          交付契约：头注释六项、对账要求
│   └── dialects.md          方言对照（MySQL / Postgres / Doris）
├── templates/
│   ├── kpi_summary.sql      KPI 汇总
│   ├── detail_drill.sql     明细下钻
│   └── latest_record.sql    取最新一条
└── cases/                   回归用例（must_fail 21 个 / must_pass 1 个）
```

改完规则后跑一次自检，确认没有误伤：

```bash
python bin/selftest.py     # 期望：22 通过 · 失败 0
```

---

## 常见问题

**它会不会误报？**
P0 的四条几乎不会：全角标点、零宽字符、未保护除法、`NOT IN` + NULL 都是确定性问题。
P1/P2 里有风格类规则（缩进、大小写、行宽），如果你团队已有自己的风格，改 `rules/common.json` 里的 `level` 把它降级或删掉即可，不影响 P0 门禁。

**能加自己的规则吗？**
能。`rules/*.json` 里 `type: regex` 的规则只需要 `pattern` + `fix`，照现有格式加一条即可；复杂逻辑写在 `bin/sqlguard.py` 里，然后用 `type: custom` 挂上去。

**规则和模板可以分开用吗？**
可以。模板（`templates/`）是给 agent 照抄的起点，检查器是给交付把关的，两者没有依赖关系。

---

## 许可

Apache-2.0 — 见本目录 [LICENSE](LICENSE) 与仓库根 [NOTICE](../NOTICE)（再分发与衍生作品须保留原作者 **xueyue** 署名及来源链接 `https://github.com/xueyue1113/xueyue_sklls`）。
); do python bin/sqlguard.py check "$f" || exit 1; done
```

P0 未清零时退出码 1，提交被拦住。

---

## 规则清单（21 条：通用 17 + Doris 4）

**通用（不绑库表）**

| 级别 | ID | 规则 | 为什么危险 |
| --- | --- | --- | --- |
| P0 | S01 | 代码区出现全角标点 | 直接语法错误，或字面量匹配不到 |
| P0 | S02 | 字符串里含零宽字符或弯引号 | 哨兵值 `'__ALL__'` 含隐藏字符 = 没过滤，肉眼看不出来 |
| P0 | S03 | 除法没有 NULLIF 保护 | 分母为 0，占比列整列空白 |
| P0 | S04 | NOT IN 子查询可能踩 NULL | 子查询有 NULL 时条件恒假，明细少几千行 |
| P1 | S11 | SELECT * | 加字段就崩、传输放大、口径不清 |
| P1 | S12 | 缺交付头注释（用途/口径/对账） | 三天后没人说得清这份数是怎么算的 |
| P1 | S13 | 单字母或无意义表别名 | 多表关联时指错列 |
| P1 | S14 | 制表符缩进 | 不同工具里排版炸开 |
| P1 | S15 | 单行超过 120 字符 | 评审看不出结构 |
| P1 | S16 | 关键字大小写混用 | 可读性、风格统一 |
| P1 | S17 | 硬编码完整日期 | 时间一过就查不到数据，也没人发现 |
| P1 | S18 | GROUP BY / ORDER BY 用列序号 | 改列顺序后结果错位 |
| P1 | S19 | 逗号隐式连表 | 漏写条件时变成笛卡尔积 |
| P2 | S21 | 查数仓表缺日期/分区条件 | 全表扫，慢且贵 |
| P2 | S22 | 窗口函数取最新但排序键单薄 | 并列时取到哪条不确定 |
| P2 | S23 | 用了 DISTINCT 掩盖重复 | 把根源问题盖住 |
| P2 | S24 | 字符串与数字直接比较 | 隐式转换，可能走不到索引 |

**Doris 方言（`--profile doris`）**

| 级别 | ID | 规则 |
| --- | --- | --- |
| P0 | D01 | `GROUP_CONCAT` 写了 `SEPARATOR`（Doris 不支持） |
| P1 | D02 | `LIMIT` 用逗号写法 |
| P1 | D03 | 用 `ISNULL(x)` 当谓词 |
| P2 | D04 | 对分区字段套函数 |

判定只看 P0：P1/P2 是建议，不挡交付。综合分仅供横向比较，不做门禁。

---

## 目录结构

```
sql-standard/
├── SKILL.md                 技能说明（agent 读这个，含五条铁律与标准流程）
├── bin/
│   ├── sqlguard.py          检查器：零依赖，Python 3.8+
│   └── selftest.py          自检：22 个用例，跑一遍确认改规则没改坏
├── rules/
│   ├── common.json          17 条通用规则
│   └── doris.json           4 条 Doris 规则
├── references/
│   ├── standard.md          SQL 规范正文（该写成什么样）
│   ├── delivery.md          交付契约：头注释六项、对账要求
│   └── dialects.md          方言对照（MySQL / Postgres / Doris）
├── templates/
│   ├── kpi_summary.sql      KPI 汇总
│   ├── detail_drill.sql     明细下钻
│   └── latest_record.sql    取最新一条
└── cases/                   回归用例（must_fail 21 个 / must_pass 1 个）
```

改完规则后跑一次自检，确认没有误伤：

```bash
python bin/selftest.py     # 期望：22 通过 · 失败 0
```

---

## 常见问题

**它会不会误报？**
P0 的四条几乎不会：全角标点、零宽字符、未保护除法、`NOT IN` + NULL 都是确定性问题。
P1/P2 里有风格类规则（缩进、大小写、行宽），如果你团队已有自己的风格，改 `rules/common.json` 里的 `level` 把它降级或删掉即可，不影响 P0 门禁。

**能加自己的规则吗？**
能。`rules/*.json` 里 `type: regex` 的规则只需要 `pattern` + `fix`，照现有格式加一条即可；复杂逻辑写在 `bin/sqlguard.py` 里，然后用 `type: custom` 挂上去。

**规则和模板可以分开用吗？**
可以。模板（`templates/`）是给 agent 照抄的起点，检查器是给交付把关的，两者没有依赖关系。

---

## 许可

Apache-2.0 — 见本目录 [LICENSE](LICENSE) 与仓库根 [NOTICE](../NOTICE)（再分发与衍生作品须保留原作者 **xueyue** 署名及来源链接 `https://github.com/xueyue1113/xueyue_sklls`）。
