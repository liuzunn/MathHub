# MathHub 智能数据分析：统计方法矩阵、变量资格与 LLM 契约（MVP 设计稿）

| 项目 | 内容 |
|---|---|
| 文档定位 | 「AI 智能数据分析（类 SPSS 自动分析）」模块的**方法学契约**：变量资格、方法注册表、选法矩阵、结果 AST、Word 报告、LLM 提示词、护栏与接口 |
| 适用范围 | 毕设教学场景：问卷/量表数据分析 + 通用统计分析（CSV/Excel 上传，n 通常在 20–2000） |
| 版本 | design `stat-method-matrix/0.1.0`；MVP 方法引擎 `mathhub-stats/1.0.0` |
| 依赖与关联 | 架构与库表以 [MathHub-实施文档.md](../../MathHub-实施文档.md) 为准；集成勘察见 task-1，竞品调研见 task-2，POC 见 `prototype/ai-analysis-poc`（task-4） |
| 不在范围 | 代码实现、界面视觉、图表库选型、因子分析/中介效应的完整算法；这些在 P1 单独立项 |
| 数值示例说明 | 全文标【真实】的数字均由附录 A 的合成数据集（种子 20241130，n=120）实际计算得出，**任何实现都必须复现附录 A 的金标准值**；标注「模板」「非真实数据」的为格式演示，不是真实结果 |

---

## 0. 设计公理与总览

### 0.1 八条不可妥协的公理（A1–A8）

| # | 公理 | 可检验的落地约束 |
|---|---|---|
| A1 | **计算与语言彻底分离** | 所有统计量由确定性引擎计算；LLM 不接触原始行、不做任何算术；LLM 只接收聚合结果并输出文字/枚举 |
| A2 | **方法封闭枚举** | `method_id` 只能来自注册表；LLM 输出不在候选集内的 id 一律判为无效（硬失败，非警告） |
| A3 | **变量类型是声明，不是猜测** | 引擎给「推断 + 置信度 + 证据」，用户最终确认；`ordinal` 未经用户确认时按 `nominal` 保守处理 |
| A4 | **假设先检、结论后写** | 每个方法必须输出 `assumptions[]`；检查未通过时不允许沿用同一方法的默认结论措辞，必须走降级链或标注 |
| A5 | **每个数字都可回查** | AST 中每个数字有唯一 JSON 路径；叙述中每个数字必须绑定 `source` 路径，否则被拦截 |
| A6 | **失败必须显式** | 任何降级、跳过、模板回退都写入 `warnings[]` 与报告「方法与局限」；不允许静默改变方法 |
| A7 | **可复现优先于丰富** | 同一 AST + 同一引擎版本必须产出逐字节一致的结果表；报告模板版本单独固定 |
| A8 | **学术诚信内建** | 报告固定包含方法、局限、AI 使用说明与可复现信息；禁止因果化、绝对化、伪造引用 |

### 0.2 四段式流水线与信任边界

```
用户上传 CSV/Excel
      │
[Spring] 授权 + 归属 + 落盘 + 建 analysis_dataset
      │  ① profile        ② plan            ③ compute         ④ narrate
      ↓                     ↓                    ↓                  ↓
  确定性引擎           规则引擎出候选 → LLM   确定性引擎         LLM（仅数字→文字）
  变量画像/缺失/量表    只做「排序 + 解释」    统计量/表格        三段：解读/摘要
  （无 LLM）           （LLM 不计算）         （无 LLM）         （数字回查校验）
      ↓                     ↓                    ↓                  ↓
   profile.json         plan.json           results.json       narrative.json
      └────────────── Spring 持久化 + 审计 + 版本固化 ──────────────┘
                                    ↓
                        确定性渲染器 → Word（三线表）/ 预览
```

**信任边界（必须写进代码评审清单）**

- LLM **永远不接收原始数据行**，只接收：聚合后 profile、候选方法块、results 数值块。开放题文本只以「长度/非空/字符数」出现，杜绝提示词注入与隐私外泄。
- `compute` 阶段禁止任何网络/模型调用；`narrate` 阶段的输出不得回写 `results`。
- Spring 是唯一授权事实源：数据集归属、课程范围、报告可见性、教师查看学生报告的边界，全在业务 API 判定；AI 服务不自行决定权限。

### 0.3 ID 空间（全文统一）

| 命名 | 形态 | 示例 | 说明 |
|---|---|---|---|
| `method_id` | `族.方法` | `ttest.independent` | 封闭枚举，见 §2 |
| `variable.key` | ASCII 小写蛇形 | `anxiety_total` | 规范化列键；中文原列名进 `label` |
| `result_id` | `r_{step}` | `r_2` | 一次分析步骤唯一 |
| `table_id` | `tbl_{章}-{序}` | `tbl_3-2` | 与 Word 表号一致 |
| `warning.code` | `W_*` / `E_*` | `W_SMALL_N` | `E_` 阻断，`W_` 放行并标注 |
| `purpose` | 枚举 | `compare_two` | 见 §3.1 |

---

## 1. 变量类型体系与识别规则

### 1.1 type 与 role 是正交的两个维度

需求里把「名义/有序/连续/量表总分」与「分组变量/因变量/ID/文本」并列，但二者性质不同：**type 是测量尺度**（数据本身的性质），**role 是分析角色**（本次分析中怎么用）。同一个连续变量既可能是因变量（回归）也可能是预测变量；同一个名义变量既可能是分组变量也可能只是描述对象。混为一谈会导致「性别是分组变量所以不能做因变量」这类错误。故：

**`type` 枚举（7 类，封闭）**

| type | 中文 | 可参与推断 | 合法 role | 判定要点 |
|---|---|---|---|---|
| `nominal` | 名义 | 是（分组/交叉表） | group, dv(仅卡方), predictor(仅哑变量 P1), none | 无内在顺序的分类 |
| `ordinal` | 有序 | 是（非参数/秩相关优先） | group, dv(非参数), predictor(仅秩相关 P1), none | 顺序必须**由人确认** |
| `continuous` | 连续 | 是 | dv, predictor, none | 近似等距、取值稠密 |
| `scale_total` | 量表总分/维度分 | 是（按连续处理，需在局限声明） | dv, predictor, none | 由 ≥2 个同尺度条目聚合，带计分元数据 |
| `id` | 标识 | 否 | id | 唯一标识，禁止进入任何分析 |
| `text` | 文本 | 否（MVP） | none | 开放题/备注 |
| `datetime` | 日期时间 | 否（MVP） | none | 可用于时间窗描述（P1 时间序列） |

**`role` 枚举**：`dv`（因变量/结果）、`group`（分组/自变量）、`predictor`（预测变量）、`id`、`none`；P1 增加 `covariate`、`weight`、`strata`。role 默认 `none`，由用户在「变量确认」步骤指定；系统可按列名提示但不自动生效。

### 1.2 类型识别流水线（优先级从高到低）

```
P0 用户覆盖（最高）      → 写入 variable_dict，type_source="user"，记录 override_id 与操作者
P1 数据集元数据/量表配置  → 问卷模板、量表配置、编码本（若平台有）
P2 显式规则（下 1.3 节）  → type_source="rule"，附 evidence
P3 启发式提示             → type_source="hint"，必须 confirm_required=true
P4 兜底                   → 全部不匹配时 nominal（字符串）/ continuous（数值），并标低置信度
```

**硬规则**

1. `id` 与 `text` 在 P2 即可确定，无需确认（但用户可改；改成 `continuous` 需二次确认并提示「唯一标识列参与分析通常无意义」）。
2. `ordinal` **不允许**由规则单独确定（数据无法证明顺序）；只允许 P0/P1 确定，或 P3 提示后由用户确认。未确认前一律按 `nominal` 分析，并输出 `W_ORDINAL_UNCONFIRMED`。
3. 任何一列改型后，所有既有 `analysis_plan` 失效，必须重跑 plan（版本号 +1）。

### 1.3 识别规则表（可机器判定）

记号：`n`=行数，`u`=不同值个数，`r=u/n`，`miss`=缺失比例，`S`=逗号/分号分隔字符串集合。

| 目标类型 | 判定条件（按顺序短路） | 证据字段 | 典型误判与纠正 |
|---|---|---|---|
| `id` | ① 列名匹配 `^(id\|no\|编号\|学号\|工号\|序号\|index\|key)$`（忽略大小写、尾缀）**且** ② `r ≥ 0.98` **且** ③ 非日期 | `unique_ratio, name_match` | 若列名像 id 但 r<0.98 → 只提示不判定；姓名列（r=1）不可判为 id，需 P3 提示后确认 |
| `text` | ① 存储为字符串 **且** ② (平均字符长度 > 15 或 `r > 0.5`) **且** ③ 非 id | `avg_len, unique_ratio` | 短开放题（<15 字）可能误判为 nominal；`r>0.5` 优先 |
| `datetime` | ① 可被 2 种以上日期格式解析的比例 ≥ 0.9 **且** ② 非连续数值伪装 | `parse_rate, formats_tried` | Excel 日期序列号需先用文件元数据识别 |
| `constant`（标志，非 type） | `u == 1` | — | 常量列在 §2 各方法中统一 `E_CONSTANT` |
| `ordinal` | 仅 P0/P1；P3 提示条件：`u ∈ [3,7]` 且（列名含 年级/等级/程度/阶段/频率/态度 或 取值 ⊆ 已知有序集合，如「非常不同意…非常同意」「从未…总是」「小学/初中/高中/大学」） | `ordered_lexicon_hit` | **不得**仅凭 `u=3` 判有序 |
| `nominal` | ① `u ≤ min(20, max(2, 0.2n))` **且** ② (`r ≤ 0.2` 或 `u ≤ 7`) **且** ③ 非 id/text/datetime | `unique_count, unique_ratio` | 数值编码（1=男,2=女）也能正确判为名义；多选列（`S` 含分隔符）MVP 判 text 并提示拆分 |
| `continuous` | ① 数值存储 **且** ② `u ≥ 10` **且** ③ `r > 0.2` **且** ④ 非 id | `unique_count, unique_ratio, decimals` | 整数计分总分（5–25）会满足；若同时是量表聚合结果，优先标 `scale_total` |
| `scale_total` | ① 用户声明条目组（≥2 条）**或** ② 规则检测：≥3 个整数列，取值集合 ⊆ {1..5} 或 {1..7} 或 {0..4}，列名共享前缀/连续排列，两两 r ≥ 0.2 | `battery_items, response_scale` | 检测仅到「建议量表」层，必须确认；总分列（如 焦虑总分）先按 continuous，确认量表后改判 `scale_total` |
| `dichotomous`（`nominal` 子标志） | `u == 2` 且两类均有 ≥5 例 | `levels` | 只有 1 例的类别 → 分析直接失败 |

**唯一值比例的两个用途要分开**：`r` 用于区分「标识/文本/类别」（高 r → 非类别）；`u` 用于判断「类别数是否适合分析」。二者都不能判断有序性。

### 1.4 量表体系与计分（问卷场景的核心）

**量表定义对象 `battery`**

```json
{
  "battery_id": "sc_anxiety",
  "label": "数学焦虑量表",
  "items": ["a1", "a2", "a3", "a4", "a5"],
  "reverse_items": ["a5"],
  "response_scale": {"min": 1, "max": 5, "points": 5, "labels": ["完全不同意","不同意","一般","同意","完全同意"]},
  "aggregation": "sum",
  "score_variable": "anxiety_total",
  "missing_rule": "proration_80",
  "dimensions": [],
  "alpha_reported": 0.717,
  "source": "user_confirmed"
}
```

**计分规则（引擎固定实现）**

| 规则 | 内容 |
|---|---|
| 反向计分 | `x' = (min + max) - x`；仅当 `reverse_items` 显式声明才反转；未声明但题总相关为负 → `W_REVERSE_SUSPECT`，提示用户确认后反转（不自动反转） |
| 聚合 | `sum`（默认，便于与文献对照）或 `mean`（保留原尺度，便于跨维度比较）；由用户选，写入 `aggregation` |
| 缺失处理 | `proration_80`：条目缺失 ≤ ⌊0.2k⌋ 时用已答条目均值补足（仅派生总分，不写回原始数据）；超过则个体总分缺失；必须在 `n_used` 与报告中体现 |
| 合法值域检查 | 条目值 ∉ [min,max] → 该单元格按缺失处理并 `W_OUT_OF_RANGE`；若 >5% 单元格越界 → `E_SCALE_MISMATCH`（多半是量表配置错） |
| 总分类型 | 标 `scale_total`，`decimals` 继承聚合方式（sum→0 或 1，mean→2） |
| 禁止 | 同一 battery 内混用不同 `response_scale`；对 k=2 的「量表」报 α 并称之为信度（k=2 时 α 等价于相关系数，必须标注） |

### 1.5 缺失值策略

**A. 缺失值识别（先于类型识别）**

| 来源 | 处理 |
|---|---|
| 空单元格 / 空白串 | 缺失 |
| 字面量 `NA / N/A / NULL / null / - / -- / — / 无 / 未填 / 未知 / 不详` | 缺失（可配置） |
| 数值哨兵 `-99 / -9 / 999 / 9999 / 99` | **不自动**转缺失；仅当用户声明或该值超出量表合法域时提示；确认后写入 `sentinel_values` |
| Excel 公式错误 `#N/A` 等 | 缺失 + `W_CELL_ERROR` |
| 重复行 | 不自动去重，只报告 `duplicate_rows`，由用户确认 |

**B. 策略枚举与默认值**

| 策略 | 适用 | 默认用于 | 报告义务 |
|---|---|---|---|
| `listwise` | 推断性分析 | t/ANOVA/回归/相关（单对） | 报告 `n_used` 与剔除数 |
| `pairwise` | 相关矩阵、α 的条目协方差 | 多变量相关矩阵（P1）、α | 报告每对有效 n 与最小 n |
| `category_null` | 名义变量描述 | 频数表仅 | 仅描述阶段，禁止用于卡方前静默替代 |
| `proration_80` | 量表条目 | 量表总分派生 | 报告补足人数 |
| `none` | 不允许缺失 | 描述统计逐列 | — |
| 均值/中位数插补 | **禁止用于推断** | — | 若用户坚持，标 `W_IMPUTED` 且报告必须声明 |

**C. 阈值与阻断**

| 条件 | 级别 | 处理 |
|---|---|---|
| 列缺失 > 50% | `E_HIGH_MISSING` | 该列禁止进入推断；仍可描述（标明） |
| 列缺失 20%–50% | `W_MISSING_HIGH` | 放行 + 报告必须说明可能偏倚 |
| 整列缺失（100%） | `E_MISSING_ALL` | 该列不可用 |
| 剔除后 `n_used < 方法最小 n` | `E_SAMPLE_MIN` | 阻断，提示改用描述或补数据 |
| 缺失机制 | 只做提示，**禁止**声称 MCAR/MAR 已满足 | 报告写「未检验缺失机制」 |

### 1.6 变量字典字段（`variable_dict[]`，报告附录与可复现）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `key` | string | 是 | ASCII 键 |
| `name` | string | 是 | 原始列名 |
| `label` | string | 是 | 报告用中文显示名（默认 = name） |
| `type` / `role` | enum | 是 | 见 §1.1 |
| `type_source` | enum | 是 | `user / metadata / rule / hint / default` |
| `confirm_required` | bool | 是 | 为 true 时必须人工确认后才能 compute |
| `storage` | enum | 是 | `string / integer / decimal / date / bool` |
| `units` | string? | 否 | 单位（分/次/人） |
| `decimals` | int | 是 | 报告小数位（默认 2；总分按聚合方式） |
| `levels` | array | 条件 | 名义/有序的 `{value,n,pct}`，排序依据由 `sort_basis` 标明 |
| `valid_range` | [min,max]? | 否 | 合法值域 |
| `battery_id` | string? | 否 | 所属量表 |
| `reverse_coded` | bool | 是 | 是否反向条目 |
| `missing` | object | 是 | `{n, pct, strategy, sentinels[]}` |
| `flags` | array | 是 | 如 `id_like / constant / high_missing / outlier_heavy / unconfirmed_ordinal` |
| `notes` | string? | 否 | 教师/学生备注（报告附录展示） |

### 1.7 数据集画像（profile）契约

`profile` 是 **profile 阶段唯一产物**，也是 §4 AST 的 `dataset` 节点；同时是 LLM 契约 A 的唯一数据输入（经裁剪）。字段：

| 字段 | 说明 |
|---|---|
| `dataset.dataset_id / name` | 标识 |
| `source` | `{kind:"upload", file_name, sha256, sheet, rows, columns, uploaded_at}` |
| `quality` | `{n_rows, n_columns, n_analysable, missing_cells, missing_rate, duplicate_rows, constant_columns, high_missing_columns}` |
| `variables[]` | §1.6 变量字典 |
| `scale_batteries[]` | §1.4 battery 列表 |
| `grouping_candidates[]` | 可作分组变量的列及水平数（`u ∈ [2,8]` 且非 id/text） |
| `dv_candidates[]` | 可作因变量的列（continuous/scale_total） |
| `pairing_info` | 若存在同一 ID 的 pre/post 列或同一 ID 重复行（长表）→ 提示配对结构 |
| `readiness` | `{can_plan: bool, blockers:[...], questions_for_user:[...]}` |

**profile 禁止包含**：原始单元格样本值（开放题只给 `avg_len/unique`）、姓名、学号明文（存 sha256 前缀或掩码）。**profile 裁剪版**（给 LLM）只保留：列名+label、type/role、n、缺失率、水平数、量表 k、关键检查布尔值；不提供频数明细与原始值。

---

## 2. 方法注册表（MVP 13 个方法 + 1 个事后检验子能力）

### 2.0 注册表约定

**方法对象字段**

| 字段 | 说明 |
|---|---|
| `method_id` | 封闭枚举，命名 `族.方法`；一经发布不得改名（只能新增版本） |
| `name_zh` / `name_en` | 报告与界面显示名 |
| `family` | `descriptive / reliability / validity / mean_diff / association / prediction` |
| `version` | 语义化版本；公式、阈值、舍入规则任一变化必须升 minor |
| `mvp` | 是否 MVP；P1 方法在 plan 中不可选，仅用于提示「可升级」 |
| `roles` | 角色规格：如 `{dv:"continuous\|scale_total", group:"nominal\|ordinal(2)"}` |
| `table_templates[]` | 关联 §2.4 的表格模板 ID |
| `statistics_schema` | §4.4 中该方法的 `statistics` 载荷结构 |
| `fallback[]` | 降级目标（有序列表），必须是注册表内方法或 `"describe_only"` |
| `interpretation_mode` | `difference / association / prediction / stochastic_dominance / describe_only`；决定解读模板分支 |

**13 个 MVP 方法一览**

| ID | 方法 | 族 | 因变量/目标 | 自变量/分组 | 最小 n | 主效应量 | 降级目标 |
|---|---|---|---|---|---|---|---|
| M01 | `desc.freq` 频数与描述统计 | descriptive | 任意可分析列 | — | 1 | — | — |
| M02 | `reliability.cronbach` Cronbach's α | reliability | 量表条目 ≥3 | — | 10（推荐 50） | α | 仅报告条目描述 |
| M03 | `validity.kmo_bartlett` KMO+Bartlett | validity | 量表条目 ≥3 | — | 5×k | KMO | 仅报告 α |
| M04 | `ttest.onesample` 单样本 t | mean_diff | continuous/scale_total | 参照值 μ0 | 10 | d | 仅描述 |
| M05 | `ttest.independent` 独立样本 t | mean_diff | continuous/scale_total | nominal/ordinal 二分类 | 每组 5 | d, g | M08 |
| M06 | `ttest.paired` 配对样本 t | mean_diff | 同量纲前后测 | 时点（2） | 5 对 | dz | 仅描述 |
| M07 | `anova.oneway` 单因素 ANOVA（+事后） | mean_diff | continuous/scale_total | nominal/ordinal 3–8 类 | 每组 5 | η², d(两两) | M09 / Welch |
| M08 | `nparam.mannwhitney` Mann-Whitney U | mean_diff | ordinal/非正态连续 | 二分类 | 每组 3 | 秩二列 r | 仅描述 |
| M09 | `nparam.kruskal` Kruskal-Wallis | mean_diff | ordinal/非正态连续 | 3–8 类 | 每组 5 | ε² | 仅描述 |
| M10 | `crosstab.chisq` 卡方独立性 | association | nominal/ordinal | nominal/ordinal | 期望频数规则 | Cramér's V, φ | Fisher（内嵌）/仅描述 |
| M11 | `corr.pearson` Pearson 相关 | association | continuous/scale_total | continuous/scale_total | 10 | r, r² | M12 |
| M12 | `corr.spearman` Spearman 相关 | association | ordinal/非正态连续 | 同左 | 10 | ρ | 仅描述 |
| M13 | `regression.linear` 一元线性回归 | prediction | continuous/scale_total | continuous/scale_total | 15 | R², β | M11 |

### 2.1 公共假设检查库（AC-*，全方法复用）

| check_id | 检查 | 判定方法 | 通过标准 | 不通过默认处理 |
|---|---|---|---|---|
| `AC-SAMPLE` | 样本量 | 与 §2.2 阈值表比较；同时算最小可检测效应 `d_min` | n ≥ 推荐值；`d_min ≤ 0.5` 为充足 | 低于硬阈值 → `E_SAMPLE_MIN`；低于推荐 → `W_SMALL_N`（不阻断） |
| `AC-LEVELS` | 分组水平数 | 计数 | 2（t/MWU）或 3–8（ANOVA/KW） | `E_LEVELS`：提示改用另一方法 |
| `AC-NORM` | 正态性 | n≤50：Shapiro-Wilk（α=.05）；50<n≤2000：偏度/峰度 z（**主判据**，｜z｜≤1.96）+ K-S 参考；n>2000：z + 直方图/QQ 提示 | 全部组通过 | 参数方法：`W_NORMALITY`。小样本 → 降级非参数；大样本 → Welch/稳健性说明，不得仅凭 K-S 显著性改用非参数 |
| `AC-NORM-RES` | 残差正态 | 残差的 Shapiro（n≤50）/ 偏峰度 z | 通过 | `W_RESID_NORMAL`：回归结果照报但须限定 |
| `AC-LEV` | 方差齐性 | Levene（中心=中位数，α=.05） | p ≥ .05 | `W_VAR_UNEQUAL`：t 以 Welch 为主；ANOVA 以 Welch ANOVA + Games-Howell 为主 |
| `AC-IND` | 观测独立 | 设计层确认（用户勾选「独立样本」）+ 配对结构检测 | 独立 | `E_NOT_INDEPENDENT`：配对/重复测量数据禁止用独立样本方法 |
| `AC-SHAPE` | 分布形状相似 | 各组偏度差、IQR 比 | 近似相似 | 非参数解释切换为「随机优势」模式（禁止说中位数差异） |
| `AC-TIES` | 结（同分）比例 | 结的比例 | < 25% | `W_TIES`：使用结校正 z |
| `AC-OUT` | 异常值与影响点 | 1.5×IQR（标记）/3×IQR（极端）；回归 Cook's D > 4/n | 无极端值/强影响点 | `W_OUTLIER`：做剔除前后敏感性分析并报告 |
| `AC-LIN` | 线性 | 散点图 + 残差 vs 拟合 | 无系统弯曲 | `W_NONLINEAR`：相关转 Spearman；回归提示 P1 变换/多项式 |
| `AC-EXP` | 期望频数 | 计算全部格子 E | E≥5 的格子 ≥80% 且 min E ≥1 | `W_EXPECTED_LOW` → 2×2 用 Fisher；r×c 合并类别或仅描述；min E<1 → `E_EXPECTED_ZERO` |
| `AC-MULTI` | 多重共线性 | VIF / tolerance（P1 多元回归） | VIF<5，tolerance>0.1 | `W_MULTICOLLINEAR` |
| `AC-HOMO` | 残差同方差 | 残差 vs 拟合；Breusch-Pagan（P1） | 无喇叭形/无显著 | `W_HETEROSCEDASTIC` |
| `AC-DW` | 残差独立 | Durbin-Watson | 1.5 ≤ DW ≤ 2.5 | `W_AUTOCORR` |
| `AC-PAIR` | 配对完整 | 配对键唯一、两侧均非缺失 | 通过 | `E_PAIRING`（键冲突）/ listwise 并报对数 |
| `AC-SCALE` | 量表尺度一致 | 同 battery、同 response_scale、反向声明 | 通过 | `E_SCALE_MISMATCH` / `W_REVERSE_SUSPECT` |
| `AC-MONO` | 单调性 | 秩散点 + ｜ρ｜ 与 ｜r｜ 差异 | 单调 | `W_NONMONOTONIC` |
| `AC-POWER` | 功效提示 | 最小可检测效应 d_min = (t_crit + z_0.80) × sqrt(1/n1 + 1/n2)（近似） | d_min ≤ 0.5 | `W_LOW_POWER`：报告写明「本样本对小于 d_min 的效应不敏感」 |

> `AC-NORM` 的设计意图：**不要把样本量当作正态性的证明**。n 越大，正态性检验越容易显著，但参数检验越稳健。因此 n>50 时以偏度/峰度 z 为判据，p 值检验只作参考；这条必须写在实现注释里。

### 2.2 样本量与分组阈值（唯一事实来源）

| 方法 | 硬最小（低于则 E） | 警告区间（W） | 推荐 | 附加约束 |
|---|---|---|---|---|
| M01 描述 | 1 | — | n ≥ 20 | 常量列只描述不推断 |
| M02 α | 10，且 k ≥ 3 | 10–29 | n ≥ 50 | k=3 时警告（α 不稳定） |
| M03 KMO | 总 n ≥ 5k | 5k–10k | n ≥ 10k，k ≥ 5 | k=3–4 警告 |
| M04 单样本 t | 10 | 10–29 | ≥30 或正态 | μ0 必填 |
| M05 独立 t | 每组 5 | 每组 5–9 | 每组 ≥30 | 组大小比 >1.5 时强制 Welch |
| M06 配对 t | 5 对 | 5–9 对 | ≥30 对 | 差值正态 |
| M07 ANOVA | 每组 5 且 N ≥ 3k | 每组 5–9 | 每组 ≥30 | 3 ≤ k ≤ 8（k>8 警告，k>10 阻断） |
| M08 MWU | 每组 3 | 每组 3–7 | 每组 ≥8 | 结比例 <25% |
| M09 KW | 每组 5 | — | 每组 ≥10（功效比 ANOVA 低，n 建议 +15%） | 3 ≤ k ≤ 8 |
| M10 卡方 | 见 AC-EXP | — | 2×2 时 n ≥ 40 | 类别数 >6 警告合并 |
| M11 Pearson | 10 | 10–29 | ≥30 | 线性 + 无双变量极端值 |
| M12 Spearman | 10 | — | ≥30 | 单调 |
| M13 一元回归 | 15 | 15–29 | ≥30 | 残差诊断可做 |
| P1 多元回归 | 50 + 8m（m=预测变量数） | — | 10m 以上 | VIF<5 |

**功效提示规范**：所有均值比较方法都要输出 `AC-POWER` 的 `d_min`。示例【真实】：n1=58、n2=62、α=.05 双尾、power=.80 时，可检测的最小效应 d_min ≈ 0.52 —— 报告须写「本样本对 d<0.52 的组间差异不敏感」。

### 2.3 效应量基准（唯一事实来源）

| 指标 | 字段 | 小 / 中 / 大 | 公式 | 必报场景 | 小数位 |
|---|---|---|---|---|---|
| Cohen's d | `cohens_d` | 0.20 / 0.50 / 0.80 | (M1−M2)/s_pooled | 独立 t | 2 |
| Hedges' g | `hedges_g` | 同 d（n<20 时用 g） | d×(1−3/(4(n1+n2)−9)) | 独立 t（小样本） | 2 |
| Cohen's dz | `cohens_dz` | 0.20 / 0.50 / 0.80 | M_diff/sd_diff | 配对 t | 2 |
| η² | `eta_sq` | 0.01 / 0.06 / 0.14 | SS_between/SS_total | ANOVA | 3 |
| Cramér's V | `cramers_v` | 按 df* 表：df*=1 → 0.10/0.30/0.50；df*=2 → 0.07/0.21/0.35；df*=3 → 0.06/0.17/0.29；df*≥4 → 0.05/0.15/0.25 | sqrt(χ²/(n·df*))，df*=min(r−1,c−1) | 卡方 | 3 |
| φ | `phi` | 0.10 / 0.30 / 0.50 | sqrt(χ²/n) | 2×2 卡方 | 3 |
| Pearson r | `r` | 0.10 / 0.30 / 0.50 | — | 相关 | 2–3 |
| Spearman ρ | `rho` | 0.10 / 0.30 / 0.50 | — | 秩相关 | 2–3 |
| r² | `r_squared` | 描述性（共享方差比例） | r² | 相关/回归 | 3 |
| 秩二列 r | `rank_biserial` | 0.10 / 0.30 / 0.50 | 1 − 2U/(n1n2)（带方向） | MWU | 2 |
| ε² | `epsilon_sq` | 0.01 / 0.06 / 0.14 | (H−k+1)/(n−k)，下限截 0 | KW | 3 |
| f² | `cohens_f2` | 0.02 / 0.15 / 0.35 | R²/(1−R²) | P1 多元回归 | 2 |

### 2.4 表格模板清单（T01–T13，与 Word 表号一一对应）

| 模板 | 表名 | 列定义 | 必备表注要素 |
|---|---|---|---|
| T01a | 连续变量描述统计 | 变量、N、缺失、M、SD、中位数、最小值、最大值、偏度、峰度 | 小数位、总分取值范围 |
| T01b | 分类变量频数分布 | 变量、类别、频数、百分比(%)、有效百分比(%)、累计百分比(%) | 缺失处理、百分比基数 |
| T02 | 量表信度分析 | 条目、M、SD、校正后题总相关、删除该项后 α | α、k、n、判定标准、反向条目 |
| T03 | KMO 与 Bartlett 检验 | 检验、统计量、值、df、p、判定 | KMO 判定带、样本量、k |
| T04 | 单样本 t 检验 | 变量、N、M、SD、参照值、t、df、p、差值(95%CI)、d | 双尾、参照值来源 |
| T05a | 分组描述统计 | 组别、N、M、SD、中位数、IQR | 分组变量定义 |
| T05b | 独立样本 t 检验 | 变量、组别、t、df、p、均值差(95%CI)、d | 方差齐性结果、Welch 敏感性、差值方向 |
| T06 | 配对样本 t 检验 | 时点、N、M、SD、差值 M±SD、t、df、p、95%CI、dz | 配对数、缺失配对 |
| T07a | ANOVA 分组描述 | 同 T05a | — |
| T07b | 方差分析摘要 | 变异来源、SS、df、MS、F、p、η² | 因变量、方差齐性 |
| T07c | 事后多重比较 | 对比、均值差、SE、p(校正)、95%CI、d | 校正方法、是否显著 |
| T08 | Mann-Whitney U 检验 | 组别、N、中位数、IQR、秩均值、U、Z、p、r | 结校正、解释模式 |
| T09 | Kruskal-Wallis 检验 | 组别、N、中位数、IQR、秩均值、H、df、p、ε² | 结校正、事后（若做） |
| T10a | 交叉表 | 行变量 × 列变量（每格 n 与行百分比） | 百分比基数、期望频数说明 |
| T10b | 卡方检验 | χ²、df、p、n、Cramér's V、最小期望频数 | Yates/Fisher 说明 |
| T11a | 相关变量描述 | 变量、N、M、SD | — |
| T11b | 相关矩阵（Pearson） | 变量与编号（单元格 r + 星号，下方 p） | 星号约定、n、双尾 |
| T12 | 相关矩阵（Spearman） | 同 T11b（ρ） | 结处理 |
| T13 | 一元线性回归 | 变量、B、SE、β、t、p、95%CI；模型摘要 R²、adj R²、F、p、DW | 因变量、残差诊断 |

### 2.5 全局解读表述规范（先读这一节，再看各方法模板）

1. **句式**：结论 → 统计量（含 df 与 p）→ 效应量 → 限定语。禁止先罗列数字再下结论。
2. **p 值**：`p<0.001`（永不出现 `p=0.000`）；其余保留三位小数（`p=0.032`）。默认双尾、α=.05，改变时必须声明。
3. **显著性措辞**：p<α → 「差异有统计学意义」「存在统计学关联」；p≥α → 「差异无统计学意义」「未发现统计学关联」。**禁止**「证明」「验证了」「显著提升」「显著影响」「必然」；「显著」一词只能用于替换「有统计学意义」，且必须与 p 值同句出现。
4. **效应量**：必须给指标名 + 数值 + 大小判定；d/g/dz 2 位小数，η²/ε²/V/φ 3 位，r/ρ 2–3 位。
5. **方向**：必须写明「哪组高于哪组」或「r 的符号含义」，且与 AST 的 `direction` 字段一致；差值顺序固定为「前者−后者」，在表注写明。
6. **样本**：首次出现写 n；有剔除时写 n_used 与原因。
7. **相关**：首次出现必须带「相关不等于因果」限定；横断面数据不得暗示方向。
8. **不显著**：不得写「两组相同/无差异」，写「未发现统计学差异，不能排除小幅差异」。
9. **多重比较**：k>1 次推断且未校正时，必须写「共进行 k 次检验，未对 α 进行校正」。
10. **量表**：Likert 总分按连续处理必须在局限中声明；有序变量用参数方法必须声明。

---

### 2.6 逐方法详细契约

> 每个方法都按「适用 → 角色 → 假设检查 → 输出 → 表格 → 解读模板 → 失败/降级」七项固定结构定义。解读模板中的 {{占位符}} 由确定性渲染器填充；标【真实】的示例数字来自附录 A，实现必须复现。

#### M01 `desc.freq` 频数与描述统计（descriptive）

| 维度 | 内容 |
|---|---|
| 适用条件 | 任何可分析列；所有分析的固定第一步；连续变量给集中/离散/形态，分类变量给频数与百分比；开放题只给非空数与长度 |
| 输入变量角色 | `targets[]`：任意非 id/text/constant 列（text 仅在描述模式接受） |
| 前提假设与检查 | 无推断假设；常量列 → `E_CONSTANT`（仍输出但标注）；缺失 >50% → 仅描述并标注；异常值按 1.5/3 倍 IQR 计数但**不剔除** |
| 输出统计量 | 连续：`n, missing, mean, sd, se, median, q1, q3, iqr, min, max, range, skew, kurt, skew_se, kurt_se, z_skew, z_kurt, outliers_15iqr, outliers_3iqr`；分类：`levels[]{value,label,n,pct_total,pct_valid,cum_pct}, n_levels, mode`；文本：`n_nonempty, avg_len, max_len, n_unique` |
| 表格字段 | T01a / T01b（列定义见 §2.4） |
| 解读模板 | 「{{变量名}} *M* = {{m}}，*SD* = {{sd}}，中位数 = {{med}}，取值范围 {{min}}–{{max}}，偏度 {{skew}}（*z* = {{z_skew}}）、峰度 {{kurt}}（*z* = {{z_kurt}}）。」分类：「{{变量名}}：{{level}} {{n}} 人（{{pct}}%）……」 |
| 失败与降级 | `E_MISSING_ALL`（整列缺失）；无降级路径——描述本身即终点。常量列照报但禁止进入后续推断 |

**真实示例**：焦虑总分 *M* = 15.00，*SD* = 3.64，中位数 = 15.00，取值范围 7–24，偏度 0.03（*z* = 0.14）、峰度 −0.37（*z* = −0.84），分布接近对称。数学成绩（*n* = 118，缺失 2 人，1.7%）*M* = 79.90，*SD* = 7.36，取值范围 61.2–97.1。男生 58 人（48.3%）、女生 62 人（51.7%）；大一 40 人（33.3%）、大二 42 人（35.0%）、大三 38 人（31.7%）。

---

#### M02 `reliability.cronbach` Cronbach's α 信度（reliability）

| 维度 | 内容 |
|---|---|
| 适用条件 | 同一量表的 k ≥ 3 个同尺度条目；报告内部一致性信度；维度分同理 |
| 输入变量角色 | `items[]`（ordinal/continuous，同 `response_scale`）、`reverse_items[]`、可选 `dimension_label` |
| 前提假设与检查 | `AC-SCALE`；`AC-SAMPLE`（n≥50 推荐，≥10 硬最小）；反向声明一致性：题总相关为负 → `W_REVERSE_SUSPECT`；α>0.95 → `W_ITEM_REDUNDANT`（条目冗余）；条目方差为 0 → `E_CONSTANT_ITEM`；k=3 → `W_K3_UNSTABLE` |
| 输出统计量 | `alpha, k, n_used, item_stats[]{key, mean, sd, citc, alpha_if_deleted}, total{mean, sd, min_possible, max_possible}, band, block_downstream` |
| 表格字段 | T02：条目、M、SD、校正后题总相关、删除该项后 α；表注含 α、k、n、判定带 |
| 解读模板 | 「Cronbach's α = {{alpha}}（k = {{k}}，*n* = {{n}}），{{band_desc}}。k 个条目校正后题总相关为 {{citc_min}}–{{citc_max}}，删除任一题后的 α 为 {{aifd_min}}–{{aifd_max}}，{{均低于/有高于}}整体 α。量表总分 *M* = {{total_m}}，*SD* = {{total_sd}}，可能取值范围 {{min_possible}}–{{max_possible}}。」 |
| 失败与降级 | k<3 → `E_ITEMS_MIN`；尺度不一致 → `E_SCALE_MISMATCH`；α<0.60 → `W_ALPHA_LOW`（照报，但禁止写「信度良好」）；α<0.50 → `W_ALPHA_UNACCEPTABLE` 且 `block_downstream=true`（该量表不得作为后续因变量，直到用户确认） |

**判定带**：α ≥ 0.90 优秀｜0.80–0.90 良好｜0.70–0.80 可接受｜0.60–0.70 勉强（须在局限说明）｜< 0.60 不可接受。

**真实示例**：Cronbach's α = 0.717（k = 5，*n* = 120），达到可接受水平（0.70 ≤ α < 0.80）。5 个条目校正后题总相关为 0.445–0.509（均 > 0.30），删除任一题后的 α 为 0.657–0.682，均低于整体 α，故保留全部条目。量表总分 *M* = 15.00，*SD* = 3.64，可能取值范围 5–25。

**必须同时写出的限定**（引擎强制拼接）：α 反映内部一致性，**不是**单维性证据；α 随条目数增加而升高；方便样本的信度结果不外推。

---

#### M03 `validity.kmo_bartlett` KMO + Bartlett 效度前置检查（validity）

| 维度 | 内容 |
|---|---|
| 适用条件 | 量表条目 k ≥ 3（推荐 ≥5）；判断数据是否适合因子分析，作为结构效度前置证据；MVP **不输出因子载荷**，只报适切性 |
| 输入变量角色 | `items[]` |
| 前提假设与检查 | `AC-SCALE`；`AC-SAMPLE`（总 n ≥ 5k 硬最小，≥10k 推荐）；相关矩阵奇异（det R ≈ 0）→ `E_SINGULAR`；条目间 ｜r｜ > 0.90 → `W_MULTICOLLINEAR_ITEMS` |
| 输出统计量 | `kmo_overall, kmo_per_item[], bartlett{chi2, df, p}, det_r, n, k, band, suitability(suitable/marginal/unsuitable)` |
| 表格字段 | T03：检验、统计量、值、df、p、判定；逐条 MSA 放表注或附表 |
| 解读模板 | 「KMO = {{kmo}}（k = {{k}}，*n* = {{n}}），{{band_desc}}；Bartlett 球形检验 χ²({{df}}) = {{chi2}}，{{p_display}}，{{拒绝/不拒绝}}相关矩阵为单位阵的原假设。k 个条目的取样适切性 MSA 为 {{msa_min}}–{{msa_max}}，{{均高于/有低于}}0.60。需注意 Bartlett 检验在大样本下极易显著，判断应以 KMO 为主；本模块不输出因子载荷，故不据此宣称结构效度成立。」 |
| 失败与降级 | k<3 → `E_ITEMS_MIN`；KMO<0.50 → `W_KMO_UNACCEPTABLE` 且 `suitability="unsuitable"`；Bartlett 不显著 → `W_BARTLETT_NS`。以上均不阻断，但报告必须写明结论措辞受限 |

**KMO 判定带**（Kaiser）：≥0.90 极佳｜0.80–0.90 良好｜0.70–0.80 中等｜0.60–0.70 勉强｜<0.60 不可接受。

**真实示例**：KMO = 0.784（k = 5，*n* = 120），属中等可接受水平（0.70–0.80）；Bartlett 球形检验 χ²(10) = 95.52，*p* < 0.001，拒绝「相关矩阵为单位阵」的原假设，说明条目间存在共同变异，数据基本适合进行因子分析。5 个条目的取样适切性 MSA 为 0.772–0.810，均高于 0.60。

---

#### M04 `ttest.onesample` 单样本 t 检验（mean_diff）

| 维度 | 内容 |
|---|---|
| 适用条件 | 单一连续/量表总分与已知参照值 μ0 比较（文献常模、理论中点、满分期望） |
| 输入变量角色 | `dv`（continuous/scale_total）、`mu0`（用户必填，量纲必须与变量一致） |
| 前提假设与检查 | `AC-SAMPLE`（≥10）；`AC-NORM`；`AC-OUT`；μ0 合理性：μ0 超出 [min−3SD, max+3SD] → `W_MU0_SUSPECT` |
| 输出统计量 | `n, mean, sd, se, mu0, mean_diff, t, df, p, ci95_diff, cohens_d, d_ci95, magnitude` |
| 表格字段 | T04：变量、N、M、SD、参照值、t、df、p、差值(95%CI)、d |
| 解读模板 | 「单样本 *t* 检验显示，{{变量}}（*M* = {{m}}，*SD* = {{sd}}，*n* = {{n}}）与参照值 {{mu0}} 分的差异{{有/无}}统计学意义，*t*({{df}}) = {{t}}，*p* = {{p}}，均值差 {{diff}}（95%CI [{{lo}}, {{hi}}]），Cohen's *d* = {{d}}（{{magnitude}}）。参照值 {{mu0}} 的来源与可比性需在讨论中说明。」 |
| 失败与降级 | 非正态且 n<30 → 降级「仅描述 + 提示」（P1 提供 Wilcoxon 符号秩）；μ0 缺失 → `E_PARAM_MISSING`；n<10 → `E_SAMPLE_MIN` |

**特别警示**：「与量表中点比较」在问卷论文中常见但有争议（中点未必有实质意义）。引擎**不自动设 μ0**，必须用户填写并在局限中说明。

**真实示例**（μ0 = 14.5）：单样本 *t* 检验显示，数学焦虑总分（*M* = 15.00，*SD* = 3.64，*n* = 120）与参照值 14.5 分的差异无统计学意义，*t*(119) = 1.51，*p* = 0.135，均值差 0.50（95%CI [−0.16, 1.16]），Cohen's *d* = 0.14，属微小效应。

---

#### M05 `ttest.independent` 独立样本 t 检验（mean_diff）

| 维度 | 内容 |
|---|---|
| 适用条件 | 两组独立样本的均值比较；DV 连续或量表总分；分组变量恰好 2 个水平 |
| 输入变量角色 | `dv`（continuous/scale_total）、`group`（nominal/ordinal，**恰好 2 水平**） |
| 前提假设与检查 | `AC-LEVELS`=2；`AC-IND`（若检出前后测/同 ID 重复 → 提示改用 M06）；`AC-SAMPLE`（每组 ≥5，推荐 ≥30）；`AC-NORM`（**每组分别**）；`AC-LEV`；`AC-OUT` |
| 输出统计量 | `groups[]{label,n,mean,sd,median,iqr}；test{name,t,df,p,mean_diff,se_diff,ci95,direction}；welch{t,df,p}`（**始终并列**作敏感性）；`effect[]{cohens_d, hedges_g, d_ci95, magnitude}；levene{F,df1,df2,p}；n_used, excluded` |
| 表格字段 | T05a + T05b；表注写方差齐性结论、Welch 敏感性、差值相减方向 |
| 解读模板 | 「独立样本 *t* 检验显示，{{组A}}（*M* = {{mA}}，*SD* = {{sdA}}，*n* = {{nA}}）与{{组B}}（*M* = {{mB}}，*SD* = {{sdB}}，*n* = {{nB}}）的{{变量}}差异{{有/无}}统计学意义，*t*({{df}}) = {{t}}，*p* = {{p}}，均值差（{{组A}}−{{组B}}）= {{diff}}（95%CI [{{lo}}, {{hi}}]），Cohen's *d* = {{d}}，{{magnitude}}。Levene 检验 *F*({{df1}},{{df2}}) = {{lev_F}}，*p* = {{lev_p}}，{{方差齐性成立/不成立，以 Welch 校正（*t* = {{welch_t}}，*df* = {{welch_df}}，*p* = {{welch_p}}）为主}}。本样本在 α=.05、双尾、80% 功效下可检测的最小效应 *d* ≈ {{d_min}}。」 |
| 失败与降级 | 方差不齐或组大小比 >1.5 → **以 Welch 为主**，Student t 仅作对照；非正态且每组 n<30 → 降级 M08；分组 >2 水平 → 改用 M07；分组变量为连续 → **拒绝自动二分**（提示中位数分割会改变抽样分布并损失信息；用户坚持时标 `W_DICHOTOMIZED`）；每组 n<5 → `E_SAMPLE_MIN` |

**真实示例**：独立样本 *t* 检验显示，女生数学焦虑总分（*M* = 16.31，*SD* = 3.32，*n* = 62）高于男生（*M* = 13.60，*SD* = 3.46，*n* = 58），差异有统计学意义，*t*(118) = −4.37，*p* < 0.001，均值差（男−女）= −2.70（95%CI [−3.92, −1.49]），Cohen's *d* = −0.80，属大效应。Levene 检验 *F*(1,118) = 0.001，*p* = 0.972，方差齐性成立；Welch 校正结果一致（*t*(116.65) = −4.36，*p* < 0.001）。本样本在 α=.05、双尾、80% 功效下可检测的最小效应 *d* ≈ 0.52。

**注意**：*d* 的符号必须与「男−女」的差值方向一致；表中必须标明差值相减顺序。

---

#### M06 `ttest.paired` 配对样本 t 检验（mean_diff）

| 维度 | 内容 |
|---|---|
| 适用条件 | 同一批受试的两个时点/两种条件（前后测、两种材料），成对数据 |
| 输入变量角色 | `dv_pre`、`dv_post`（同量纲），或长表（`id + time + dv`），由用户在配对步骤指定 |
| 前提假设与检查 | `AC-PAIR`（配对键唯一且两侧齐备；缺失配对 listwise 并报对数）；`AC-NORM` 判**差值**（不是两组各自）；`AC-SAMPLE`（≥5 对，推荐 ≥30）；`AC-OUT` 差值 |
| 输出统计量 | `n_pairs, pre{mean,sd}, post{mean,sd}, diff{mean,sd,se}, t, df, p, ci95_diff, cohens_dz, r_pair` |
| 表格字段 | T06：时点、N、M、SD、差值 M±SD、t、df、p、95%CI、dz |
| 解读模板 | 「配对样本 *t* 检验显示，{{前测}}（*M* = {{pre_m}}，*SD* = {{pre_sd}}）与{{后测}}（*M* = {{post_m}}，*SD* = {{post_sd}}）的差异{{有/无}}统计学意义，平均{{上升/下降}} {{diff_abs}} 分（95%CI [{{lo}}, {{hi}}]），*t*({{df}}) = {{t}}，*p* = {{p}}，Cohen's *dz* = {{dz}}（{{magnitude}}）。两时点得分相关 *r* = {{r_pair}}。该设计无法排除练习效应与历史效应，不能将差异直接归因于干预。」 |
| 失败与降级 | 差值非正态且 n<30 → 降级「仅描述 + 提示」（P1 Wilcoxon 符号秩）；配对不完整 → listwise 并写明剔除对数；时点 >2 → P1 重复测量 ANOVA；配对键冲突 → `E_PAIRING` |

**特别警示**：配对数据**不得**按独立样本 t 处理（会错误增大自由度、低估 p）；顺序效应属设计问题，必须在局限中说明。

---

#### M07 `anova.oneway` 单因素方差分析（mean_diff；含事后检验子能力）

| 维度 | 内容 |
|---|---|
| 适用条件 | 一个分类分组变量（3–8 个水平）对连续/量表总分的影响；检验各组均值是否全等 |
| 输入变量角色 | `dv`（continuous/scale_total）、`group`（nominal/ordinal，3 ≤ k ≤ 8） |
| 前提假设与检查 | `AC-LEVELS`=k；`AC-IND`；`AC-SAMPLE`（每组 ≥5，推荐 ≥30，总 N ≥ 3k）；`AC-NORM`（各组或残差）；`AC-LEV`；`AC-OUT`；平衡性：组样本量比 >2 → `W_UNBALANCED` |
| 输出统计量 | `anova{SS_between, SS_within, SS_total, df_between, df_within, MS_between, MS_within, F, p}；eta_sq；groups[]{label,n,mean,sd,median,iqr}；levene；welch_anova{F,df1,df2,p}（异方差时）；posthoc{method, pairs[]{a,b,mean_diff,se,p_adj,ci95,cohens_d}}` |
| 表格字段 | T07a + T07b（显著时追加 T07c） |
| 解读模板 | 「单因素方差分析显示，{{group}} 对 {{dv}} 的影响{{有/无}}统计学意义，*F*({{df1}},{{df2}}) = {{F}}，*p* = {{p}}，η² = {{eta}}（{{magnitude}}）。各组 {{g1}} *M* = {{m1}}，*SD* = {{sd1}}；{{g2}} *M* = {{m2}}，*SD* = {{sd2}}；{{g3}} *M* = {{m3}}，*SD* = {{sd3}}。Levene 检验 *p* = {{lev_p}}，{{方差齐性成立/不成立，改用 Welch ANOVA + Games-Howell}}。{{显著时：事后 {{method}} 检验表明，{{组A}} 显著高于 {{组B}}（均值差 = {{md}}，*p* = {{p_adj}}，95%CI [{{lo}}, {{hi}}]，*d* = {{d}}）；不显著时：因整体检验不显著，按预设规则不进行事后多重比较，该结果只表明未发现组间差异，不能断言各组相同。}}」 |
| 失败与降级 | 显著异方差 → **Welch ANOVA + Games-Howell** 为主（保留 F 作参考）；严重非正态或每组 n<10 → 降级 M09；k=2 → 改用 M05；k>10 → `E_LEVELS_TOO_MANY`；每组 n<5 → `E_SAMPLE_MIN` |
| 事后规则 | 仅当整体 *p* < α 且 k ≥ 3 才做事后；方差齐且组大小比 ≤1.5 → Tukey HSD；否则 Games-Howell；**LSD 仅允许探索性**且必须标 `W_POSTHOC_UNCORRECTED`；整体不显著时**不做事后**（避免数据驱动式挑选） |

**真实示例（整体不显著）**：单因素方差分析显示，三个年级组的数学焦虑总分差异无统计学意义，*F*(2,117) = 0.08，*p* = 0.922，η² = 0.001（大一 *M* = 15.18，*SD* = 3.74；大二 *M* = 14.98，*SD* = 3.59；大三 *M* = 14.84，*SD* = 3.67）。Levene 检验 *p* = 0.989，方差齐性成立。因整体检验不显著，按预设规则不进行事后多重比较。

---

#### M08 `nparam.mannwhitney` Mann-Whitney U 检验（mean_diff / 秩）

| 维度 | 内容 |
|---|---|
| 适用条件 | 两组独立样本，DV 为有序变量，或连续但非正态/样本小/存在强异常值 |
| 输入变量角色 | `dv`（ordinal/continuous）、`group`（恰好 2 水平） |
| 前提假设与检查 | `AC-LEVELS`=2；`AC-IND`；`AC-SAMPLE`（每组 ≥3，推荐 ≥8）；`AC-SHAPE`（决定解释模式）；`AC-TIES`（结 >25% → 使用结校正 z 并警告） |
| 输出统计量 | `u, z, p, p_method(asymptotic/exact), n1, n2, groups[]{median,iqr,rank_mean}, rank_biserial, direction, interpretation_mode(difference/stochastic_dominance)` |
| 表格字段 | T08：组别、N、中位数、IQR、秩均值、U、Z、p、r；表注写结校正与解释模式 |
| 解读模板 | 「Mann-Whitney *U* 检验显示，{{组A}} 的 {{dv}} 秩均值（{{rank_a}}）高于{{组B}}（{{rank_b}}），差异{{有/无}}统计学意义，*U* = {{u}}，*Z* = {{z}}，*p* = {{p}}，秩二列相关 *r* = {{r}}（{{magnitude}}）。{{形状相近：两组分布形状相近，可解释为{{组A}}的中位数水平高于{{组B}}；形状不同：两组分布形状存在差异，结果只能解释为{{组A}}的取值整体上倾向于更大，不能解释为中位数差异。}}」 |
| 失败与降级 | 形状/离散度明显不同 → `interpretation_mode="stochastic_dominance"`，禁止说「中位数差异」；不显著 → 不得宣称两组相同；每组 n<3 → `E_SAMPLE_MIN` |

**特别警示**：*U* 检验**不是**中位数检验；只有「分布形状相似、仅位置平移」时才可解释为中位数差异。这一前提必须写进报告表注。

---

#### M09 `nparam.kruskal` Kruskal-Wallis H 检验（mean_diff / 秩）

| 维度 | 内容 |
|---|---|
| 适用条件 | ≥3 组独立样本，DV 有序或非正态连续；ANOVA 假设严重不满足时的替代 |
| 输入变量角色 | `dv`（ordinal/continuous）、`group`（3 ≤ k ≤ 8） |
| 前提假设与检查 | `AC-LEVELS`；`AC-IND`；`AC-SAMPLE`（每组 ≥5，总 N ≥15）；`AC-SHAPE`；`AC-TIES` |
| 输出统计量 | `h, df, p, epsilon_sq, groups[]{n,median,iqr,rank_mean}, posthoc_dunn(P1)` |
| 表格字段 | T09：组别、N、中位数、IQR、秩均值、H、df、p、ε² |
| 解读模板 | 「Kruskal-Wallis 检验显示，{{k}} 组在 {{dv}} 上的分布差异{{有/无}}统计学意义，*H*({{df}}) = {{h}}，*p* = {{p}}，ε² = {{eps}}（{{magnitude}}）；各组中位数分别为 {{medians}}。{{显著且未做 P1 事后：因未进行事后两两比较，尚不能确定具体哪两组存在差异。}}」 |
| 失败与降级 | 不显著 → 不做事后；分布形状差异大 → 只解释随机优势；每组 n<5 → `E_SAMPLE_MIN`；k=2 → 改用 M08 |
| 特别警示 | KW 对分布形状差异敏感（不是纯位置检验）；MVP 无事后检验，报告必须写明无法定位差异来源 |

---

#### M10 `crosstab.chisq` 卡方独立性检验（association）

| 维度 | 内容 |
|---|---|
| 适用条件 | 两个分类变量（名义/有序）之间的关联；2×2 至 6×6；有序 × 有序时提示 P1 趋势检验 |
| 输入变量角色 | `row`、`col`（nominal/ordinal，2–6 类） |
| 前提假设与检查 | `AC-EXP`（**核心**：E≥5 的格子 ≥80%，min E≥1）；`AC-IND`（每观测只计一次）；`AC-SAMPLE`（2×2 建议 n≥40）；类别数 >6 → `W_MANY_LEVELS` |
| 输出统计量 | `crosstab{rows, cols, cells[]{n, row_pct, col_pct, expected}}；chi2, df, p, n；cramers_v, df_star, phi(2×2)；yates{chi2,p}(2×2)；fisher{p}(2×2 且 E<5)；min_expected, expected_lt5_ratio` |
| 表格字段 | T10a 交叉表（每格 n 与行百分比）+ T10b 检验结果；表注写百分比基数与期望频数结论 |
| 解读模板 | 「卡方检验显示，{{行变量}} 与 {{列变量}} {{存在/不存在}}统计学关联，χ²({{df}}) = {{chi2}}，*p* = {{p}}，*n* = {{n}}；{{行1}} 的{{列1}}比例为 {{pct1}}%（{{a}}/{{n1}}），{{行2}} 为 {{pct2}}%（{{b}}/{{n2}}），Cramér's *V* = {{v}}（{{magnitude}}）。{{期望频数结论}}。该结果为横断面关联，不能解释为因果。」 |
| 失败与降级 | E<5 格子 >20% → 2×2 改用 Fisher 精确检验；r×c → 合并相邻类别（必须记录合并映射并提示用户）或仅描述；min E<1 → `E_EXPECTED_ZERO`（阻断，先合并）；有序 × 有序 → 提示改用 Spearman / 趋势检验 |
| 特别警示 | χ² 显著只说「存在关联」，不给方向与强度；强度必须用 V/φ；百分比基数（行%或列%）必须写明；**禁止**用「相关」一词替代「关联」 |

**真实示例**：卡方检验显示，性别与是否参加过数学建模竞赛存在统计学关联，χ²(1) = 8.41，*p* < 0.001，*n* = 120；男生参赛比例为 43.1%（25/58），女生为 69.4%（43/62），Cramér's *V* = 0.265，按 df* = 1 的基准属中等偏弱关联。全部格子的期望频数均 ≥5（最小 25.13），满足卡方检验条件。

---

#### M11 `corr.pearson` Pearson 相关（association）

| 维度 | 内容 |
|---|---|
| 适用条件 | 两个连续变量（或按连续处理的量表总分）之间的**线性**关联；双变量近似正态 |
| 输入变量角色 | `x`、`y`（continuous/scale_total） |
| 前提假设与检查 | `AC-LIN`（散点必出）；`AC-NORM`（双变量；n≤50 用 SW，n>50 用偏峰度 z）；`AC-OUT`（强影响点）；`AC-SAMPLE`（n≥10，推荐 ≥30）；值域截断提示 `W_RANGE_RESTRICTION` |
| 输出统计量 | `n, r, p, ci95, r_squared, direction, influential{max_delta_r, case_count}(P1)`，散点数据供前端绘图 |
| 表格字段 | T11a + T11b（单对相关时 T11b 退化为一行）；表注写星号约定、双尾、n |
| 解读模板 | 「Pearson 相关分析显示，{{变量x}} 与 {{变量y}} 呈{{正/负}}相关，*r*({{df}}) = {{r}}，*p* = {{p}}，95%CI [{{lo}}, {{hi}}]，*r*² = {{r2}}；按 Cohen 基准（0.10/0.30/0.50 为小/中等/大）属{{强度}}。{{r2 解释}}。相关不等于因果：{{设计说明}}，无法判断方向或排除第三变量。」 |
| 失败与降级 | 非正态/有序 → 降级 M12；非线性（`AC-LIN` 不通过）→ 提示散点或改用 Spearman；存在强影响点 → 报告剔除前后 *r* 并标 `W_OUTLIER_INFLUENTIAL`；n<10 → `E_SAMPLE_MIN` |
| 特别警示 | 大样本下 *r* = 0.1 也可能 p<0.05；必须同时报 *r* 与 CI，p 只作辅助；*r*² 只是描述性共享方差，不证明机制 |

**真实示例**：Pearson 相关分析显示，数学焦虑总分与数学成绩呈负相关，*r*(118) = −0.309，*p* < 0.001，95%CI [−0.464, −0.136]，*r*² = 0.095；按 Cohen 基准属中等偏低强度，焦虑得分可解释成绩变异的约 9.5%。相关不等于因果：本研究为横断面设计，无法判断是焦虑影响成绩、成绩影响焦虑，还是二者同受第三变量影响。

---

#### M12 `corr.spearman` Spearman 秩相关（association）

| 维度 | 内容 |
|---|---|
| 适用条件 | 有序变量之间、非正态/含强异常值、单调但非线性的关联 |
| 输入变量角色 | `x`、`y`（ordinal/continuous/scale_total） |
| 前提假设与检查 | `AC-MONO`（散点/秩趋势）；`AC-TIES`（结多时警告，p 用近似法）；`AC-SAMPLE`（n≥10） |
| 输出统计量 | `n, rho, p, ci95, ties_pct, direction` |
| 表格字段 | T12：同 T11b（ρ）；表注写结处理 |
| 解读模板 | 「Spearman 秩相关分析显示，{{变量x}} 与 {{变量y}} 呈{{正/负}}向单调关联，ρ({{df}}) = {{rho}}，*p* = {{p}}，95%CI [{{lo}}, {{hi}}]。{{与 Pearson 比较说明}}」 |
| 失败与降级 | 非单调 → 提示分段/非线性（P1）；结过多 → `W_TIES` 并说明 p 为近似值；n<10 → `E_SAMPLE_MIN` |
| 特别警示 | ρ 显著只说明单调关联；若 ｜ρ｜ 与 ｜r｜ 相差 >0.10，通常提示异常值或非线性，应在报告注明 |

**真实示例**：Spearman 秩相关分析显示，数学焦虑总分与数学成绩呈负向单调关联，ρ(118) = −0.288，*p* = 0.002，95%CI [−0.445, −0.113]。与 Pearson 结果（*r* = −0.309）接近，说明该关联不是由少数极端值驱动的。

---

#### M13 `regression.linear` 一元线性回归（prediction）

| 维度 | 内容 |
|---|---|
| 适用条件 | 用一个连续变量解释/预测另一个连续变量；**解释性**与**预测性**必须区分并写明 |
| 输入变量角色 | `dv`（continuous/scale_total）、`predictor`（continuous/scale_total，**MVP 仅 1 个**；多元为 P1） |
| 前提假设与检查 | `AC-LIN`；`AC-NORM-RES`；`AC-HOMO`；`AC-DW`；`AC-OUT`（Cook's D > 4/n）；`AC-SAMPLE`（n≥15，推荐 ≥30）；预测变量方差 >0；测量误差说明 |
| 输出统计量 | `model{r_squared, adj_r_squared, f, df1, df2, p, dw, mse}；coefficients[]{term,b,se,beta,t,p,ci95}；equation；residual_diagnostics` |
| 表格字段 | T13：系数表（变量、B、SE、β、t、p、95%CI）+ 模型摘要（R²、adj R²、F、p、DW） |
| 解读模板 | 「一元线性回归显示，{{x}} 对 {{y}} 有{{正/负}}向预测作用，*F*({{df1}},{{df2}}) = {{F}}，*p* = {{p}}，*R*² = {{r2}}，调整 *R*² = {{adj_r2}}；回归方程 ŷ = {{b0}} {{sign}} {{b1}} × {{x}}（*B* = {{b1}}，*SE* = {{se}}，95%CI [{{lo}}, {{hi}}]，β = {{beta}}，*t* = {{t}}，*p* = {{p}}）。Durbin-Watson = {{dw}}，{{处于/超出}}可接受范围。*R*² 为 {{r2}}，说明还有其他重要因素未纳入模型；该结果反映预测关系，不能解释为因果效应。」 |
| 失败与降级 | 非线性 → 提示变换/多项式（P1）；异方差 → 报告稳健标准误（P1）或变换；自相关（DW 越界）→ 标注；强影响点 → 敏感性分析（剔除前后）；n<15 → `E_SAMPLE_MIN` |
| 特别警示 | 一元回归 *R*² = *r*²、系数显著性等价于 *r* 的显著性，不必重复叙述两遍；不得用回归系数解释「因果效应」；禁止外推到数据范围之外 |

**真实示例**：一元线性回归显示，数学焦虑对数学成绩有显著的负向预测作用，*F*(1,116) = 12.23，*p* < 0.001，*R*² = 0.095，调整 *R*² = 0.088；回归方程 ŷ = 89.27 − 0.627 × 焦虑（*B* = −0.627，*SE* = 0.179，95%CI [−0.982, −0.272]，β = −0.309，*t* = −3.50，*p* < 0.001）。Durbin-Watson = 1.706，处于可接受范围。*R*² 仅 9.5%，说明还有其他重要因素未纳入模型。

---

### 2.7 P1 路线（MVP 明确不做，但预留接口）

| P1 方法/能力 | 理由与前置条件 | 依赖 |
|---|---|---|
| `regression.linear.multi` 多元线性回归 | 毕设高频需求；需 AC-MULTI/AC-HOMO/AC-DW 与 stepwise 禁令 | MVP AST 已预留多行 `coefficients[]` |
| `factor.efa` 探索性因子分析 | 问卷结构效度核心；需载荷矩阵、旋转、平行分析 | M03 已输出适切性判定 |
| `nparam.wilcoxon_signed` Wilcoxon 符号秩 | 配对 t 的正规降级路径（MVP 仅「仅描述」） | M06 接口 |
| `nparam.dunn` Dunn 事后 | KW 显著后的定位需求 | M09 |
| `corr.kendall` Kendall's τ | 小样本有序数据 | M12 |
| `anova.repeated` 重复测量 ANOVA | 三时点以上；需球形检验（Mauchly） | M06 |
| 多重比较校正（Holm/Bonferroni/FDR） | 跨步骤族错误率控制 | plan 层 |
| 缺失多重插补（MI） | 缺失 20%–50% 的进阶处理 | 数据层 |

**P1 的 UI 规则**：当 plan 判定某需求只能由 P1 方法满足时，输出 `W_P1_UNAVAILABLE` + 建议路径（例如「本数据的因子结构分析将在 P1 版本提供，当前仅报 KMO/Bartlett 适切性」），**不得用近似方法冒充**。

---

## 3. 方法选择资格矩阵

### 3.1 分析目的枚举（`purpose`，封闭）

| purpose | 中文 | 典型问法 | 对应方法族 |
|---|---|---|---|
| `describe` | 描述现状与分布 | 「样本的焦虑水平如何？」 | M01 |
| `frequency` | 频数/构成/比例 | 「男女生各占多少？」 | M01, M10 |
| `compare_two` | 两组比较 | 「男女生焦虑是否有差异？」 | M05, M08 |
| `compare_k` | 多组比较 | 「三个年级焦虑是否不同？」 | M07, M09 |
| `paired_change` | 前后/配对变化 | 「干预前后是否有变化？」 | M06 |
| `associate` | 变量间关联 | 「焦虑和成绩有关系吗？」 | M11, M12, M10 |
| `predict` | 预测/解释 | 「焦虑能预测成绩吗？」 | M13, M11 |
| `reliability` | 量表信度 | 「量表可靠吗？」 | M02 |
| `validity` | 效度/结构适切性 | 「量表适合做因子分析吗？」 | M03 |

### 3.2 变量类型组合 × 目的 → 候选方法（**事实来源**）

| 序号 | purpose | 因变量/目标 | 分组/自变量 | 候选（按优先级） | 硬门槛（不满足即 E） |
|---|---|---|---|---|---|
| P-01 | describe | 任意可分析列 | — | M01 | 列可分析 |
| P-02 | frequency | nominal/ordinal | — | M01（频数表） | 非常量 |
| P-03 | compare_two | continuous/scale_total | nominal/ordinal，2 水平 | **M05 → M08** | 每组 n≥5；2 水平 |
| P-04 | compare_two | ordinal | nominal/ordinal，2 水平 | **M08 → M05**（M05 仅作参考并标注） | 每组 n≥3 |
| P-05 | compare_two | continuous/scale_total | 连续变量（如需分组） | **不允许自动二分** | 用户显式声明确认后 M05 + `W_DICHOTOMIZED` |
| P-06 | compare_two | continuous/scale_total | 参照值 μ0 | M04 | n≥10；μ0 已提供 |
| P-07 | compare_two | nominal（2 类） | nominal/ordinal，2 水平 | M10 | 期望频数规则 |
| P-08 | compare_k | continuous/scale_total | nominal/ordinal，3–8 水平 | **M07 → M09** | 每组 n≥5；N≥3k；3≤k≤8 |
| P-09 | compare_k | ordinal | nominal/ordinal，3–8 水平 | **M09 → M07**（仅参考） | 每组 n≥5 |
| P-10 | compare_k | nominal（r×c） | nominal/ordinal，2–6 类 | M10 | 期望频数规则 |
| P-11 | paired_change | continuous/scale_total（前后测） | 时点 2 | **M06**（P1：Wilcoxon 符号秩） | 配对完整；≥5 对 |
| P-12 | associate | continuous/scale_total | continuous/scale_total | **M11 → M12** | n≥10；线性/单调 |
| P-13 | associate | ordinal | ordinal/continuous | **M12 → M11**（仅参考） | n≥10 |
| P-14 | associate | nominal | nominal | M10 | 期望频数规则 |
| P-15 | predict | continuous/scale_total | continuous/scale_total（1 个） | **M13 → M11** | n≥15；线性 |
| P-16 | predict | continuous/scale_total | 多个预测变量 | **P1 多元回归**，MVP 输出 `W_P1_UNAVAILABLE` | — |
| P-17 | reliability | 量表条目 ≥3 | — | M02 | k≥3；n≥10 |
| P-18 | validity | 量表条目 ≥3 | — | M03 | n≥5k |
| P-19 | describe/frequency | text | — | M01（长度/唯一性） | 不做推断 |
| P-20 | 任意推断 | id / datetime / constant | — | **无候选**：`E_NOT_ANALYSABLE` | — |

**矩阵使用规则**

1. 候选顺序由 §3.4 的确定性算法给出，**不由 LLM 决定**；LLM 只能在候选内选择并解释理由。
2. 若某行所有候选都因硬门槛不满足而不可用，plan 状态为 `blocked`，返回 `E_NO_CANDIDATE` 与 `questions_for_user`，绝不退化为「凑一个方法」。
3. 有序 × 有序且用户目的是 `associate` 时，M12 优先于 M10；若同时想检验行×列关联，需用户在目的中显式说明（一题一方法原则）。
4. 同一数据集允许多个目的（多步骤 plan），但每步独立判定，且必须做多重比较提示。

### 3.3 组合约束（样本量、分组数、缺失）

| 约束 | 阈值 | 触发 |
|---|---|---|
| 分组水平数 | 2（t/MWU/卡方 2×2） | 3 水平误用 M05 → `E_LEVELS` |
| 分组水平数 | 3–8（ANOVA/KW） | k>8 → `W_MANY_LEVELS`；k>10 → `E_LEVELS_TOO_MANY` |
| 每组最小 n | 见 §2.2 | 任一方法低于硬最小 → `E_SAMPLE_MIN` |
| 剔除后样本量 | `n_used` 必须 ≥ 方法硬最小 | listwise 后不足 → `E_SAMPLE_MIN` |
| 缺失率 | >50% 列禁止推断 | `E_HIGH_MISSING` |
| 卡方稀疏 | E<5 格子占比 >20% | `W_EXPECTED_LOW` → Fisher/合并 |
| 相关/回归 | 取值 <10 个唯一值且非量表 | `W_LOW_VARIABILITY` |
| 组大小比 | >1.5 → 强制 Welch；>2 → `W_UNBALANCED` | M05/M07 |

### 3.4 候选排序算法（确定性，无 LLM）

```
输入：profile + 用户目的 + (可能的) 角色分配
S0 硬资格过滤：按 §3.2 的 type/levels 规则剔除不合格方法 → eligible=false，记录 failed_checks
S1 目的映射：按 §3.2 的候选顺序得到初始 rank（1..n）
S2 假设预检：对每个候选在「当前角色分配」下跑 AC-*（正态性/方差齐/期望频数/共线性/异常值）
     ├ 全部通过 → 保持 rank，assumption_state="pass"
     ├ 有可修复违背（如方差齐性） → 保持 rank，但标记 variant（Welch）与 note
     └ 有不可修复违背（如严重非正态且小样本） → 降 rank 到其降级方法之后
S3 样本量：n < 推荐值 → W_SMALL_N；d_min > 0.8 → W_LOW_POWER（不改变 rank）
S4 简化优先：同等条件下优先参数方法、优先单变量方法、优先步骤少的方法
S5 稳定排序：最终按 (S1 rank, S4 偏好, method_id 字典序) 输出，结果可复现
```

**输出**：`candidates[]`，每项含 `method_id, rank, eligible, precheck[], variant, d_min, note`。LLM 契约 A 的输入就是这份数组。

### 3.5 LLM 在选法中的权限边界（硬约束）

| 允许 | 禁止 |
|---|---|
| 在候选内选择 1–4 个方法并给排序 | 新增/改写方法（非候选 method_id → 硬失败） |
| 解释为什么某候选更适合用户目的 | 自行判断假设是否通过（必须引用 precheck 结果） |
| 引用 profile 中已有的 n、缺失率、水平数 | 计算或估算任何新数值（含百分比、差值、均值） |
| 提出最多 3 个澄清问题（如「性别是否只有两类？」） | 自行设定 μ0、α、缺失策略、分组切割点 |
| 指出「当前数据不足以支持某目的」并建议补数据 | 承诺结论（如「焦虑显著影响成绩」） |
| 在有 `downgrade_reason_code` 支撑时选择较低 rank 的候选 | 无理由跳过 rank 更高的合格候选 |

**降级理由码（封闭枚举，且必须由引擎数据支持）**

| code | 允许条件（引擎校验） | 对应动作 |
|---|---|---|
| `ORDINAL_OUTCOME` | dv.type=ordinal | 选 M12/M08/M09 |
| `NORMALITY_VIOLATED_SMALL_N` | precheck 中 AC-NORM fail 且 n<30 | 选非参数方法 |
| `VARIANCE_UNEQUAL` | AC-LEV fail | 选 Welch 变体或非参数 |
| `OUTLIERS_INFLUENTIAL` | AC-OUT 检出强影响点 | 选 Spearman / 敏感性分析 |
| `NONLINEAR_SUSPECTED` | AC-LIN fail | 选 Spearman 或提示变换 |
| `SMALL_SAMPLE` | n 低于推荐值 | 选非参数或仅描述 |
| `USER_DECLARED_GOAL` | 用户目的与该方法更匹配 | 允许降 rank，但需写理由 |

### 3.6 用户覆盖（override）规则

| 覆盖对象 | 何时允许 | 记录 | 后果 |
|---|---|---|---|
| 变量 type/role | 变量确认步骤 | `overrides[]{target,from,to,by,at}` | 所有 plan 失效，plan_version+1 |
| 方法选择 | plan 确认步骤 | 同上 | 记录 `source="user"`，报告「方法选择说明」写明由用户指定 |
| α / 单双尾 / 缺失策略 / 舍入 | 分析设置 | 写入 `reproducibility.parameters` | 影响所有结果，需重算 |
| 分组方式（如二分） | 显式二次确认 | `W_DICHOTOMIZED` | 报告必须写明切割点与理由 |
| 事后校正方法 | 显著后 | 同上 | 表注必须写明校正方式 |

**红线**：用户覆盖不能绕过硬门槛（如每组 n<5 的 t 检验、期望频数 <1 的卡方）；只能改参数与在合法候选间改选。

---

## 4. 结果 JSON AST 契约（`analysis.ast/1.0.0`）

### 4.1 顶层结构

| 字段 | 必填 | 说明 |
|---|---|---|
| `schema_version` | 是 | `"analysis.ast/1.0.0"`；不兼容变更升主版本 |
| `analysis` | 是 | `{analysis_id, run_id, created_at, locale, engine, mode, status}` |
| `dataset` | 是 | profile（§1.7），含 `variables[]、scale_batteries[]、quality` |
| `analysis_plan` | 是 | 选法计划（§4.3） |
| `results[]` | 是 | 每个分析步骤一个结果（§4.4） |
| `narrative` | 是 | LLM 叙述 + 数字回查结论（§4.5） |
| `reproducibility` | 是 | 版本、参数、哈希（§4.6） |
| `warnings[]` | 是 | 全局警告（汇总各结果） |
| `audit` | 是 | `{requested_by, course_id, dataset_owner, trace_id, llm_call_ids[]}` |

**AST 不变量（引擎自检，失败即 `E_AST_INVARIANT`）**

1. `results[].method.id` 必须 ∈ 注册表，且 ∈ `analysis_plan.selected[].method_id`。
2. 每个 `results[].tables[]` 的 `table_id` 全局唯一，且与 Word 表号一致。
3. `statistics` 的每个数值叶子在 AST 中有唯一 JSON Pointer 路径（供数字回查）。
4. `narrative.sections[].cited_numbers[].source` 必须能解析到数值叶子或派生显示串（如 `p_display`）。
5. 全局 `warnings[]` = 各结果 `warnings[]` 的去重并集（superset 关系）。
6. AST 不包含原始数据行；只允许聚合值与显示串。

### 4.2 dataset 节点

见 §1.7。示例见 §4.8 完整 AST（含 11 个变量的 profile）。

### 4.3 analysis_plan 节点

| 字段 | 说明 |
|---|---|
| `plan_id, plan_version` | 版本；变量/方法变更时 +1 |
| `user_goal` | 用户原始目的文本（≤200 字） |
| `purpose[]` | 目的枚举数组（可多目的，按步骤拆解） |
| `candidates[]` | §3.4 输出：`{method_id, rank, eligible, precheck[], variant, d_min, note}` |
| `selected[]` | `{step, method_id, roles{}, variant, source(rule/llm/user), downgrade_reason_code, rationale}` |
| `excluded[]` | `{method_id, reason_code, detail}` |
| `llm` | `{model, provider, temperature, prompt_contract:"A/1.0.0", attempts, validated, call_id}` |
| `user_overrides[]` | §3.6 |
| `status` | `ready / needs_user_confirm / blocked` |
| `questions_for_user[]` | 最多 3 条，含 `blocking: bool` |

### 4.4 results[] 节点（通用 + 方法级载荷）

**通用结构**

| 字段 | 说明 |
|---|---|
| `result_id, step` | `r_1, r_2…` 与步骤号 |
| `method` | `{id, name, family, version, mvp}` |
| `status` | `ok / warned / degraded / blocked` |
| `variables` | 角色→变量键：`{dv, group, predictor, items[], mu0, …}` |
| `n` | `{total, used, excluded_missing, groups{}}` |
| `parameters` | `{alternative, alpha, missing, variant, posthoc, corrections, rounding}` |
| `assumptions[]` | `{check_id, name, method, statistics{}, alpha, result(pass/fail/na), decision, suggested_action, evidence}` |
| `statistics` | 方法级数值载荷（见下表） |
| `tables[]` | `{table_id, template, caption, columns[], rows[][], note, align[]}`；rows 为**已格式化字符串**，原始数值在 statistics |
| `effect_sizes[]` | `{name, value, ci95, magnitude, interpretation}` |
| `warnings[]` | 方法级警告（code/severity/message/evidence） |
| `narrative_ids[]` | 关联的叙述段 |
| `reproducibility_hash` | 该方法输入的哈希（dataset_hash + plan_step + params） |

**方法级 statistics 载荷（MVP 13 个）**

| method_id | statistics 关键路径 |
|---|---|
| `desc.freq` | `continuous[{key,n,missing,mean,sd,se,median,q1,q3,iqr,min,max,skew,kurt,z_skew,z_kurt,outliers_15iqr,outliers_3iqr}], categorical[{key,levels[{value,n,pct_total,pct_valid,cum_pct}],n_levels,mode}]` |
| `reliability.cronbach` | `alpha, k, n_used, item_stats[{key,mean,sd,citc,alpha_if_deleted}], total{mean,sd,min_possible,max_possible}, band, block_downstream` |
| `validity.kmo_bartlett` | `kmo_overall, kmo_per_item[], bartlett{chi2,df,p}, det_r, n, k, band, suitability` |
| `ttest.onesample` | `n, mean, sd, se, mu0, mean_diff, t, df, p, ci95_diff[lo,hi], cohens_d, d_ci95, magnitude` |
| `ttest.independent` | `groups[{label,n,mean,sd,median,iqr}], test{t,df,p,mean_diff,se_diff,ci95[lo,hi],direction}, welch{t,df,p}, effect[{name,value,ci95,magnitude}], levene{F,df1,df2,p}` |
| `ttest.paired` | `n_pairs, pre{mean,sd}, post{mean,sd}, diff{mean,sd,se}, t, df, p, ci95_diff, cohens_dz, r_pair` |
| `anova.oneway` | `anova{SS_between,SS_within,SS_total,df_between,df_within,MS_between,MS_within,F,p}, eta_sq, groups[], levene, welch_anova, posthoc{method,pairs[]}` |
| `nparam.mannwhitney` | `u, z, p, p_method, n1, n2, groups[{median,iqr,rank_mean}], rank_biserial, direction, interpretation_mode` |
| `nparam.kruskal` | `h, df, p, epsilon_sq, groups[{n,median,iqr,rank_mean}], posthoc_dunn` |
| `crosstab.chisq` | `crosstab{rows,cols,cells[]}, chi2, df, p, n, cramers_v, df_star, phi, yates, fisher, min_expected, expected_lt5_ratio` |
| `corr.pearson` | `n, r, p, ci95, r_squared, direction, influential` |
| `corr.spearman` | `n, rho, p, ci95, ties_pct, direction` |
| `regression.linear` | `model{r_squared,adj_r_squared,f,df1,df2,p,dw,mse}, coefficients[{term,b,se,beta,t,p,ci95}], equation` |

### 4.5 narrative 节点

| 字段 | 说明 |
|---|---|
| `schema_version` | `"narrative/1.0.0"` |
| `sections[]` | `{section_id, result_id, heading, text, cited_numbers[], claims[], checks{}, attempts}` |
| `summary` | 报告摘要（契约 C 产物）：`{text, cited_numbers[], keywords[]}` |
| `fallback` | 是否走了模板降级 |
| `validation` | `{level:"V1/V2/V3", attempts, failures[], stripped_sentences}` |

**claims[]（语义断言，供校验器比对）**

| 字段 | 取值 |
|---|---|
| `type` | `difference / association / prediction / reliability / validity / distribution / no_difference` |
| `direction` | `higher / lower / positive / negative / none` |
| `significant` | `true / false / null`（描述段为 null） |
| `test_ref` | `result_id` |

### 4.6 reproducibility 节点

```json
"reproducibility": {
  "input_sha256": "9f2c...c41d",
  "engine": {"name": "mathhub-stats", "version": "1.0.0",
             "python": "3.11.9", "numpy": "1.26.4", "pandas": "2.2.2", "scipy": "1.13.1"},
  "method_versions": {"desc.freq": "1.0.0", "reliability.cronbach": "1.0.0",
                      "ttest.independent": "1.0.0", "corr.pearson": "1.0.0"},
  "parameters": {"alpha": 0.05, "alternative": "two-sided", "missing": "listwise",
                 "multiple_comparison": "none",
                 "p_display": {"style": "cn_thesis", "lower_bound": 0.001},
                 "rounding": {"descriptive": 2, "statistic": 3, "p": 3, "effect": 3}},
  "transformations": [{"variable": "anxiety_total", "op": "sum",
                       "items": ["a1","a2","a3","a4","a5"], "reverse": ["a5"],
                       "missing_rule": "proration_80", "imputed": 0}],
  "steps": ["profile@1.0.0", "plan@1.0.0", "compute@1.0.0", "narrate@1.0.0"],
  "llm": {"model": "qwen2.5-7b-instruct", "provider": "ollama", "temperature": 0.2,
          "prompt_contracts": ["A/1.0.0", "B/1.0.0", "C/1.0.0"]},
  "random_seed": null,
  "recompute_identical": true
}
```

### 4.7 warnings 与 assumptions 枚举

**severity**：`info`（提示）/ `warn`（放行但影响解释）/ `error`（阻断当前方法）。

| code | severity | 含义 | 用户可见处理 |
|---|---|---|---|
| `W_SMALL_N` | warn | 样本量低于推荐值 | 结果照报，报告「局限」必须写 |
| `W_LOW_POWER` | warn | d_min > 0.8 | 提示「对小效应不敏感」 |
| `W_MISSING_HIGH` | warn | 缺失 20%–50% | 报告说明潜在偏倚 |
| `W_IMPUTED` | warn | 使用了插补（默认禁止） | 必须声明插补方法 |
| `W_NORMALITY` | warn | 正态性未通过 | 参数方法结果须加稳健性说明 |
| `W_VAR_UNEQUAL` | warn | 方差齐性未通过 | 切 Welch 为主 |
| `W_OUTLIER` | warn | 存在极端/影响点 | 敏感性分析 |
| `W_NONLINEAR` | warn | 线性假设可疑 | 改 Spearman / 提示变换 |
| `W_EXPECTED_LOW` | warn | 期望频数不足 | Fisher / 合并 |
| `W_TIES` | info | 结比例较高 | 使用校正 z |
| `W_MULTIPLE_TESTS` | warn | 多步骤推断未校正 | 报告「方法与局限」写明 |
| `W_DICHOTOMIZED` | warn | 连续变量被二分 | 报告写明切割点 |
| `W_ORDINAL_UNCONFIRMED` | info | 有序性未确认，按名义处理 | 界面提示确认 |
| `W_REVERSE_SUSPECT` | warn | 疑似反向计分未声明 | 提示确认 |
| `W_ALPHA_LOW` | warn | α<0.60 | 禁止「信度良好」表述 |
| `W_ALPHA_UNACCEPTABLE` | warn | α<0.50 | 阻断该量表进入下游 |
| `W_KMO_UNACCEPTABLE` | warn | KMO<0.50 | 不建议进入 EFA |
| `W_BARTLETT_NS` | warn | Bartlett 不显著 | 适切性结论受限 |
| `W_ITEM_REDUNDANT` | info | α>0.95 | 提示条目冗余 |
| `W_UNBALANCED` | warn | 组大小比 >2 | 改用 Welch/Games-Howell |
| `W_POSTHOC_UNCORRECTED` | warn | 使用 LSD 等未校正方法 | 仅探索性表述 |
| `W_RANGE_RESTRICTION` | warn | 值域截断 | 相关系数被低估 |
| `W_LOW_VARIABILITY` | warn | 变量取值过少 | 相关/回归可靠性低 |
| `W_LLM_FALLBACK` | warn | LLM 不可用/失败，模板降级 | 报告注明「叙述由模板生成」 |
| `W_LLM_NUMBER_MISMATCH` | warn | 数字回查失败并已裁剪 | 报告注明裁剪 |
| `W_P1_UNAVAILABLE` | info | 需求只能由 P1 方法满足 | 提示升级路径 |
| `W_LIKERT_CONTINUOUS` | warn | 量表总分按连续处理 | 局限必须声明 |
| `E_CONSTANT` | error | 常量列 | 不可进入该分析 |
| `E_CONSTANT_ITEM` | error | 条目方差为 0 | 不得计算 α |
| `E_MISSING_ALL` | error | 整列缺失 | 不可用 |
| `E_HIGH_MISSING` | error | 缺失 >50% | 禁止推断 |
| `E_SAMPLE_MIN` | error | 低于硬最小 n | 阻断 |
| `E_LEVELS` | error | 分组水平数不符 | 阻断并建议正确方法 |
| `E_LEVELS_TOO_MANY` | error | k>10 | 阻断，建议合并 |
| `E_NOT_INDEPENDENT` | error | 配对/重复测量误用独立方法 | 阻断 |
| `E_TYPE_MISMATCH` | error | 变量类型不符 | 阻断 |
| `E_EXPECTED_ZERO` | error | 存在期望频数 <1 的格子 | 阻断，先合并 |
| `E_PAIRING` | error | 配对键冲突/无法对齐 | 阻断 |
| `E_SCALE_MISMATCH` | error | 条目尺度不一致 | 阻断 |
| `E_SINGULAR` | error | 相关矩阵奇异 | 阻断 |
| `E_NO_CANDIDATE` | error | 无任何候选方法 | plan=blocked |
| `E_NOT_ANALYSABLE` | error | id/text/常量列被要求推断 | 阻断 |
| `E_AST_INVARIANT` | error | AST 自检失败 | 阻断出报告 |
| `E_LLM_INVALID_JSON` | error | LLM 输出非法 JSON 且修复失败 | 模板降级 |
| `E_LLM_SCHEMA` | error | LLM 输出不符合 schema | 重试/降级 |

---

### 4.8 完整 AST 示例（附录 A 合成数据的**真实**计算结果）

> 说明：本示例由附录 A 数据集（n=120，种子 20241130）实际计算得到，所有统计量已与独立计算核对。JSON 完整可解析（省略了 3 个条目级明细以控制篇幅的地方均以 ... 标出，实际实现不得省略）。
> `excluded[].reason_code` 枚举：`PRIMARY_PASSED / ASSUMPTION_FAILED / PURPOSE_NOT_SELECTED / USER_CHOICE / SAMPLE_TOO_SMALL`。

```json
{
  "schema_version": "analysis.ast/1.0.0",
  "analysis": {
    "analysis_id": "an_01JC8Q7ZK3X9",
    "run_id": "run_01JC8Q7ZK4",
    "created_at": "2026-11-30T14:05:11Z",
    "locale": "zh-CN",
    "engine": {"name": "mathhub-stats", "version": "1.0.0"},
    "mode": "mvp-13",
    "status": "completed"
  },
  "dataset": {
    "dataset_id": "ds_01JC8Q4W2M",
    "name": "数学焦虑调查_2026春.csv",
    "source": {"kind": "upload", "file_name": "math_anxiety_2026.csv",
               "sha256": "9f2c...c41d", "sheet": null,
               "rows": 120, "columns": 11, "uploaded_at": "2026-11-30T13:58:02Z"},
    "quality": {"n_rows": 120, "n_columns": 11, "n_analysable": 10, "missing_cells": 2,
                "missing_rate": 0.0017, "duplicate_rows": 0,
                "constant_columns": 0, "high_missing_columns": 0},
    "variables": [
      {"key":"id","name":"学号","label":"学号","type":"id","role":"id","storage":"string",
       "analysable":false,"type_source":"rule","n":120,"missing":{"n":0,"pct":0.0},
       "unique":{"n":120,"ratio":1.0},"flags":["id_like"]},
      {"key":"sex","name":"性别","label":"性别","type":"nominal","role":"group","storage":"string",
       "analysable":true,"type_source":"rule","n":120,"missing":{"n":0,"pct":0.0},
       "levels":[{"value":"男","n":58,"pct":48.3},{"value":"女","n":62,"pct":51.7}],
       "n_levels":2,"flags":["dichotomous"]},
      {"key":"grade","name":"年级","label":"年级","type":"ordinal","role":"group","storage":"string",
       "analysable":true,"type_source":"user","confirm_required":false,"n":120,
       "missing":{"n":0,"pct":0.0},
       "levels":[{"value":"大一","n":40,"pct":33.3},{"value":"大二","n":42,"pct":35.0},
                 {"value":"大三","n":38,"pct":31.7}],
       "n_levels":3,"note":"阶段顺序由用户确认","flags":[]},
      {"key":"a1","name":"焦虑题1","label":"我担心数学考试发挥失常","type":"ordinal","role":"none",
       "storage":"integer","analysable":true,"type_source":"metadata","battery_id":"sc_anxiety",
       "n":120,"missing":{"n":0,"pct":0.0},
       "stats":{"mean":2.942,"sd":1.071,"min":1,"max":5},"response_scale":{"min":1,"max":5},
       "reverse_coded":false,"flags":[]},
      {"key":"a2","name":"焦虑题2","type":"ordinal","role":"none","storage":"integer",
       "analysable":true,"type_source":"metadata","battery_id":"sc_anxiety","n":120,
       "missing":{"n":0,"pct":0.0},"stats":{"mean":2.983,"sd":1.021,"min":1,"max":5},
       "response_scale":{"min":1,"max":5},"reverse_coded":false,"flags":[]},
      {"key":"a3","name":"焦虑题3","type":"ordinal","role":"none","storage":"integer",
       "analysable":true,"type_source":"metadata","battery_id":"sc_anxiety","n":120,
       "missing":{"n":0,"pct":0.0},"stats":{"mean":3.117,"sd":1.039,"min":1,"max":5},
       "response_scale":{"min":1,"max":5},"reverse_coded":false,"flags":[]},
      {"key":"a4","name":"焦虑题4","type":"ordinal","role":"none","storage":"integer",
       "analysable":true,"type_source":"metadata","battery_id":"sc_anxiety","n":120,
       "missing":{"n":0,"pct":0.0},"stats":{"mean":2.917,"sd":1.104,"min":1,"max":5},
       "response_scale":{"min":1,"max":5},"reverse_coded":false,"flags":[]},
      {"key":"a5","name":"焦虑题5","type":"ordinal","role":"none","storage":"integer",
       "analysable":true,"type_source":"metadata","battery_id":"sc_anxiety","n":120,
       "missing":{"n":0,"pct":0.0},"stats_basis":"raw",
       "stats":{"mean":2.958,"sd":1.072,"min":1,"max":5},
       "response_scale":{"min":1,"max":5},"reverse_coded":true,
       "note":"反向条目；计分时按 x'=6-x 反转","flags":[]},
      {"key":"anxiety_total","name":"焦虑总分","label":"数学焦虑总分","type":"scale_total","role":"dv",
       "storage":"integer","analysable":true,"type_source":"metadata","battery_id":"sc_anxiety",
       "n":120,"missing":{"n":0,"pct":0.0},
       "stats":{"mean":15.0,"sd":3.637,"median":15.0,"q1":12.75,"q3":18.0,"min":7,"max":24,
                "skew":0.032,"kurt":-0.370,"z_skew":0.14,"z_kurt":-0.84},
       "valid_range":[5,25],"decimals":2,"flags":["likert_sum"]},
      {"key":"math_score","name":"数学成绩","label":"数学成绩","type":"continuous","role":"dv",
       "storage":"decimal","analysable":true,"type_source":"rule","n":118,
       "missing":{"n":2,"pct":1.7,"strategy":"listwise"},
       "stats":{"mean":79.898,"sd":7.360,"median":80.3,"q1":74.35,"q3":84.58,"min":61.2,"max":97.1,
                "skew":-0.053,"kurt":-0.387,"z_skew":-0.24,"z_kurt":-0.88},
       "valid_range":[0,100],"decimals":1,"flags":[]},
      {"key":"comp_exp","name":"是否参加过数学建模竞赛","label":"参赛经历","type":"nominal",
       "role":"none","storage":"string","analysable":true,"type_source":"rule","n":120,
       "missing":{"n":0,"pct":0.0},
       "levels":[{"value":"是","n":68,"pct":56.7},{"value":"否","n":52,"pct":43.3}],
       "n_levels":2,"flags":["dichotomous"]}
    ],
    "scale_batteries": [
      {"battery_id":"sc_anxiety","label":"数学焦虑量表","items":["a1","a2","a3","a4","a5"],
       "reverse_items":["a5"],
       "response_scale":{"min":1,"max":5,"points":5,
                         "labels":["完全不同意","不同意","一般","同意","完全同意"]},
       "aggregation":"sum","score_variable":"anxiety_total","missing_rule":"proration_80",
       "alpha_reported":0.717,"source":"user_confirmed","dimensions":[]}
    ],
    "grouping_candidates":[{"key":"sex","n_levels":2},{"key":"grade","n_levels":3},
                           {"key":"comp_exp","n_levels":2}],
    "dv_candidates":[{"key":"anxiety_total","type":"scale_total"},
                     {"key":"math_score","type":"continuous"}],
    "readiness":{"can_plan":true,"blockers":[],"questions_for_user":[]}
  },
  "analysis_plan": {
    "plan_id": "pl_01JC8Q7ZK5",
    "plan_version": 1,
    "user_goal": "比较不同性别与年级的数学焦虑差异，并考察数学焦虑与数学成绩的关系。",
    "purpose": ["describe","reliability","compare_two","compare_k","associate"],
    "candidates": [
      {"purpose":"describe","method_id":"desc.freq","rank":1,"eligible":true,
       "precheck":[],"variant":null,"d_min":null,"note":"所有分析的固定第一步"},
      {"purpose":"reliability","method_id":"reliability.cronbach","rank":1,"eligible":true,
       "precheck":[{"check_id":"AC-SCALE","result":"pass","evidence":"5 个条目同为 1–5 计分"},
                   {"check_id":"AC-SAMPLE","result":"pass","evidence":"n=120 超过推荐值 50"}],
       "variant":null,"d_min":null,"note":"反向条目 a5 已在计分时反转"},
      {"purpose":"compare_two","method_id":"ttest.independent","rank":1,"eligible":true,
       "precheck":[{"check_id":"AC-LEVELS","result":"pass","evidence":"sex 恰有 2 个水平"},
                   {"check_id":"AC-SAMPLE","result":"pass","evidence":"n=58/62，d_min≈0.52"},
                   {"check_id":"AC-NORM","result":"pass","evidence":"两组偏度/峰度 z 均小于 1.96"},
                   {"check_id":"AC-LEV","result":"pass","evidence":"Levene p=0.972"}],
       "variant":"student_t","d_min":0.52,"note":"方差齐性成立，Welch 结果并列报告"},
      {"purpose":"compare_two","method_id":"nparam.mannwhitney","rank":2,"eligible":true,
       "precheck":[],"variant":null,"d_min":null,"note":"非参数备选，未选中"},
      {"purpose":"compare_k","method_id":"anova.oneway","rank":1,"eligible":true,
       "precheck":[{"check_id":"AC-LEVELS","result":"pass","evidence":"grade 有 3 个水平"},
                   {"check_id":"AC-SAMPLE","result":"pass","evidence":"每组 n=40/42/38"},
                   {"check_id":"AC-LEV","result":"pass","evidence":"Levene p=0.989"}],
       "variant":"classic","d_min":null,"note":"本报告未执行，列为可选步骤"},
      {"purpose":"associate","method_id":"corr.pearson","rank":1,"eligible":true,
       "precheck":[{"check_id":"AC-LIN","result":"pass","evidence":"散点无明显弯曲"},
                   {"check_id":"AC-NORM","result":"pass","evidence":"偏度/峰度 z 绝对值小于 1.96"},
                   {"check_id":"AC-OUT","result":"pass","evidence":"无 3 倍 IQR 极端值"}],
       "variant":null,"d_min":0.26,"note":"向量线性关系"},
      {"purpose":"associate","method_id":"corr.spearman","rank":2,"eligible":true,
       "precheck":[],"variant":null,"d_min":null,"note":"单调关联备选，未选中"}
    ],
    "selected": [
      {"step":1,"method_id":"desc.freq","roles":{"targets":["sex","grade","comp_exp",
        "anxiety_total","math_score"]},"variant":null,"source":"rule",
       "downgrade_reason_code":null,"rationale":"先报告样本构成与变量分布"},
      {"step":2,"method_id":"reliability.cronbach","roles":{"items":["a1","a2","a3","a4","a5"],
        "reverse_items":["a5"]},"variant":null,"source":"llm","downgrade_reason_code":null,
       "rationale":"量表需先确认信度，α 是后续使用总分的依据"},
      {"step":3,"method_id":"ttest.independent","roles":{"dv":"anxiety_total","group":"sex"},
       "variant":"student_t","source":"llm","downgrade_reason_code":null,
       "rationale":"性别为二分类、焦虑总分为连续型，两组样本量均超过 30，假设检查通过"},
      {"step":4,"method_id":"corr.pearson","roles":{"x":"anxiety_total","y":"math_score"},
       "variant":null,"source":"llm","downgrade_reason_code":null,
       "rationale":"两变量均为连续型且线性关系成立，用 Pearson 相关"}
    ],
    "excluded": [
      {"method_id":"anova.oneway","reason_code":"PURPOSE_NOT_SELECTED",
       "detail":"年级差异列为可选步骤，经用户确认本次报告不执行"},
      {"method_id":"nparam.mannwhitney","reason_code":"PRIMARY_PASSED",
       "detail":"参数方法假设均满足，非参数方法仅作备选"},
      {"method_id":"corr.spearman","reason_code":"PRIMARY_PASSED",
       "detail":"线性且近似正态，无需降级为秩相关"}
    ],
    "llm": {"model":"qwen2.5-7b-instruct","provider":"ollama","temperature":0.2,
            "prompt_contract":"A/1.0.0","attempts":1,"validated":true,"call_id":"llm_A_01"},
    "user_overrides": [],
    "status": "ready",
    "questions_for_user": []
  },
  "results": [
    {
      "result_id": "r_1",
      "step": 1,
      "method": {"id": "desc.freq", "name": "频数与描述统计", "family": "descriptive",
                 "version": "1.0.0", "mvp": true},
      "status": "ok",
      "variables": {"targets": ["sex","grade","comp_exp","anxiety_total","math_score"]},
      "n": {"total": 120, "used": 120, "excluded_missing": 0, "groups": {}},
      "parameters": {"alpha": 0.05, "missing": "listwise",
                     "rounding": {"descriptive": 2, "statistic": 3, "p": 3, "effect": 3}},
      "assumptions": [],
      "statistics": {
        "continuous": [
          {"key": "anxiety_total", "n": 120, "missing": 0, "mean": 15.0, "sd": 3.637, "se": 0.332,
           "median": 15.0, "q1": 12.75, "q3": 18.0, "iqr": 5.25, "min": 7, "max": 24,
           "skew": 0.032, "kurt": -0.370, "z_skew": 0.14, "z_kurt": -0.84,
           "outliers_15iqr": 0, "outliers_3iqr": 0},
          {"key": "math_score", "n": 118, "missing": 2, "mean": 79.898, "sd": 7.360, "se": 0.677,
           "median": 80.3, "q1": 74.35, "q3": 84.58, "iqr": 10.23, "min": 61.2, "max": 97.1,
           "skew": -0.053, "kurt": -0.387, "z_skew": -0.24, "z_kurt": -0.88,
           "outliers_15iqr": 0, "outliers_3iqr": 0}
        ],
        "categorical": [
          {"key": "sex", "n_levels": 2, "mode": "女",
           "levels": [{"value":"男","n":58,"pct_total":48.3,"pct_valid":48.3,"cum_pct":48.3},
                      {"value":"女","n":62,"pct_total":51.7,"pct_valid":51.7,"cum_pct":100.0}]},
          {"key": "grade", "n_levels": 3, "mode": "大二",
           "levels": [{"value":"大一","n":40,"pct_total":33.3,"pct_valid":33.3,"cum_pct":33.3},
                      {"value":"大二","n":42,"pct_total":35.0,"pct_valid":35.0,"cum_pct":68.3},
                      {"value":"大三","n":38,"pct_total":31.7,"pct_valid":31.7,"cum_pct":100.0}]},
          {"key": "comp_exp", "n_levels": 2, "mode": "是",
           "levels": [{"value":"是","n":68,"pct_total":56.7,"pct_valid":56.7,"cum_pct":56.7},
                      {"value":"否","n":52,"pct_total":43.3,"pct_valid":43.3,"cum_pct":100.0}]}
        ]
      },
      "tables": [
        {"table_id": "tbl_3-1", "template": "T01a", "caption": "表 3-1 连续变量的描述统计",
         "columns": [
           {"key":"var","title":"变量","align":"left"},{"key":"n","title":"N","align":"right"},
           {"key":"missing","title":"缺失","align":"right"},{"key":"mean","title":"M","align":"right"},
           {"key":"sd","title":"SD","align":"right"},{"key":"median","title":"中位数","align":"right"},
           {"key":"min","title":"最小值","align":"right"},{"key":"max","title":"最大值","align":"right"},
           {"key":"skew","title":"偏度","align":"right"},{"key":"kurt","title":"峰度","align":"right"}],
         "rows": [
           ["数学焦虑总分","120","0","15.00","3.64","15.00","7","24","0.03","−0.37"],
           ["数学成绩","118","2","79.90","7.36","80.30","61.2","97.1","−0.05","−0.39"]],
         "note": "注：焦虑总分取值 5–25，分数越高表示焦虑越强；数学成绩为百分制。M 为均值，SD 为标准差。"},
        {"table_id": "tbl_3-2", "template": "T01b", "caption": "表 3-2 样本构成与分类变量频数分布",
         "columns": [
           {"key":"var","title":"变量","align":"left"},{"key":"level","title":"类别","align":"left"},
           {"key":"n","title":"频数","align":"right"},{"key":"pct","title":"百分比(%)","align":"right"},
           {"key":"pct_valid","title":"有效百分比(%)","align":"right"},
           {"key":"cum","title":"累计百分比(%)","align":"right"}],
         "rows": [
           ["性别","男","58","48.3","48.3","48.3"],["性别","女","62","51.7","51.7","100.0"],
           ["年级","大一","40","33.3","33.3","33.3"],["年级","大二","42","35.0","35.0","68.3"],
           ["年级","大三","38","31.7","31.7","100.0"],
           ["参赛经历","是","68","56.7","56.7","56.7"],["参赛经历","否","52","43.3","43.3","100.0"]],
         "note": "注：百分比以有效样本 120 人为基数，缺失 0 人。"}
      ],
      "effect_sizes": [],
      "warnings": [{"code":"W_LIKERT_CONTINUOUS","severity":"warn",
                    "message":"焦虑总分为 5 个 Likert 条目之和，后续按连续变量处理，需在局限中说明"}],
      "narrative_ids": ["n_1"],
      "reproducibility_hash": "h_71a3c9"
    },
    {
      "result_id": "r_2",
      "step": 2,
      "method": {"id": "reliability.cronbach", "name": "Cronbach's α 信度分析",
                 "family": "reliability", "version": "1.0.0", "mvp": true},
      "status": "ok",
      "variables": {"items": ["a1","a2","a3","a4","a5"], "reverse_items": ["a5"]},
      "n": {"total": 120, "used": 120, "excluded_missing": 0, "groups": {}},
      "parameters": {"alpha": 0.05, "missing": "proration_80",
                     "rounding": {"descriptive": 2, "statistic": 3, "p": 3, "effect": 3}},
      "assumptions": [
        {"check_id":"AC-SCALE","name":"量表尺度一致","method":"battery_config",
         "statistics":{"response_min":1,"response_max":5,"k":5},"result":"pass",
         "decision":"5 个条目同为 1–5 计分，反向条目 a5 已反转","suggested_action":null,"evidence":null},
        {"check_id":"AC-SAMPLE","name":"样本量","method":"threshold",
         "statistics":{"n_used":120,"n_min":10,"n_recommended":50},"result":"pass",
         "decision":"满足推荐样本量","suggested_action":null,"evidence":null}
      ],
      "statistics": {
        "alpha": 0.717,
        "k": 5,
        "n_used": 120,
        "item_stats": [
          {"key":"a1","mean":2.942,"sd":1.071,"citc":0.461,"alpha_if_deleted":0.675},
          {"key":"a2","mean":2.983,"sd":1.021,"citc":0.509,"alpha_if_deleted":0.657},
          {"key":"a3","mean":3.117,"sd":1.039,"citc":0.462,"alpha_if_deleted":0.675},
          {"key":"a4","mean":2.917,"sd":1.104,"citc":0.499,"alpha_if_deleted":0.660},
          {"key":"a5","mean":3.042,"sd":1.072,"citc":0.445,"alpha_if_deleted":0.682}
        ],
        "total": {"mean": 15.0, "sd": 3.637, "min_possible": 5, "max_possible": 25},
        "band": "acceptable",
        "block_downstream": false
      },
      "tables": [
        {"table_id": "tbl_3-3", "template": "T02", "caption": "表 3-3 数学焦虑量表的信度分析",
         "columns": [
           {"key":"item","title":"条目","align":"left"},{"key":"mean","title":"M","align":"right"},
           {"key":"sd","title":"SD","align":"right"},
           {"key":"citc","title":"校正后题总相关","align":"right"},
           {"key":"aifd","title":"删除该项后 α","align":"right"}],
         "rows": [
           ["a1 我担心数学考试发挥失常","2.942","1.071","0.461","0.675"],
           ["a2 面对数学题我会紧张","2.983","1.021","0.509","0.657"],
           ["a3 数学考试前我睡不好","3.117","1.039","0.462","0.675"],
           ["a4 我害怕被叫到黑板上做题","2.917","1.104","0.499","0.660"],
           ["a5（反向）我觉得数学很轻松","3.042","1.072","0.445","0.682"]],
         "note": "注：n=120，k=5；Cronbach's α=0.717，标准化 α 同为可接受水平；a5 为反向条目，已按 x'=6−x 反转后计算。α 判定：0.70–0.80 为可接受。"}
      ],
      "effect_sizes": [],
      "warnings": [],
      "narrative_ids": ["n_2"],
      "reproducibility_hash": "h_2f80bd"
    },
    {
      "result_id": "r_3",
      "step": 3,
      "method": {"id": "ttest.independent", "name": "独立样本 t 检验",
                 "family": "mean_diff", "version": "1.0.0", "mvp": true},
      "status": "ok",
      "variables": {"dv": "anxiety_total", "group": "sex"},
      "n": {"total": 120, "used": 120, "excluded_missing": 0, "groups": {"男": 58, "女": 62}},
      "parameters": {"alternative": "two-sided", "alpha": 0.05, "missing": "listwise",
                     "variant": "student_t",
                     "rounding": {"descriptive": 2, "statistic": 3, "p": 3, "effect": 3}},
      "assumptions": [
        {"check_id": "AC-NORM", "name": "正态性（男）", "method": "skew_kurt_z",
         "statistics": {"skew": 0.187, "kurt": -0.161, "z_skew": 0.60, "z_kurt": -0.26},
         "alpha": 0.05, "result": "pass", "decision": "按近似正态处理",
         "suggested_action": null, "evidence": null},
        {"check_id": "AC-NORM", "name": "正态性（女）", "method": "skew_kurt_z",
         "statistics": {"skew": -0.009, "kurt": -0.431, "z_skew": -0.03, "z_kurt": -0.72},
         "alpha": 0.05, "result": "pass", "decision": "按近似正态处理",
         "suggested_action": null, "evidence": null},
        {"check_id": "AC-LEV", "name": "方差齐性", "method": "levene_median",
         "statistics": {"F": 0.0013, "df1": 1, "df2": 118, "p": 0.972},
         "alpha": 0.05, "result": "pass",
         "decision": "方差齐性成立，采用 Student t；Welch 结果并列报告",
         "suggested_action": null, "evidence": null},
        {"check_id": "AC-SAMPLE", "name": "样本量", "method": "threshold",
         "statistics": {"n1": 58, "n2": 62, "d_min": 0.52},
         "alpha": null, "result": "pass",
         "decision": "两组样本量均超过 30，满足功效要求",
         "suggested_action": null, "evidence": null},
        {"check_id": "AC-IND", "name": "观测独立", "method": "design_check",
         "statistics": {"paired_structure_detected": false},
         "alpha": null, "result": "pass", "decision": "用户确认为独立样本",
         "suggested_action": null, "evidence": null}
      ],
      "statistics": {
        "groups": [
          {"label": "男", "n": 58, "mean": 13.603, "sd": 3.459, "median": 14.0, "iqr": [11.0, 16.0]},
          {"label": "女", "n": 62, "mean": 16.306, "sd": 3.322, "median": 16.0, "iqr": [14.0, 19.0]}
        ],
        "test": {"name": "student_t", "t": -4.3664, "df": 118, "p": 0.00002726,
                 "mean_diff": -2.703, "se_diff": 0.619, "ci95": [-3.916, -1.490],
                 "direction": "female_higher"},
        "welch": {"t": -4.3605, "df": 116.652, "p": 0.00002813},
        "effect": [
          {"name": "cohens_d", "value": -0.798, "ci95": [-1.170, -0.426], "magnitude": "large"},
          {"name": "hedges_g", "value": -0.793, "ci95": [-1.170, -0.426], "magnitude": "large"}
        ],
        "levene": {"F": 0.0013, "df1": 1, "df2": 118, "p": 0.972}
      },
      "tables": [
        {"table_id": "tbl_3-4", "template": "T05a",
         "caption": "表 3-4 不同性别学生数学焦虑总分的描述统计",
         "columns": [
           {"key":"group","title":"组别","align":"left"},{"key":"n","title":"N","align":"right"},
           {"key":"mean","title":"M","align":"right"},{"key":"sd","title":"SD","align":"right"},
           {"key":"median","title":"中位数","align":"right"},{"key":"iqr","title":"IQR","align":"right"}],
         "rows": [["男","58","13.60","3.46","14.0","5.00"],
                  ["女","62","16.31","3.32","16.0","5.00"]],
         "note": "注：焦虑总分取值 5–25，分数越高表示焦虑越强；n=120，缺失 0。"},
        {"table_id": "tbl_3-5", "template": "T05b",
         "caption": "表 3-5 不同性别学生数学焦虑总分的独立样本 t 检验",
         "columns": [
           {"key":"var","title":"变量","align":"left"},{"key":"t","title":"t","align":"right"},
           {"key":"df","title":"df","align":"right"},{"key":"p","title":"p","align":"right"},
           {"key":"md","title":"均值差","align":"right"},
           {"key":"ci","title":"95%CI","align":"right"},
           {"key":"d","title":"Cohen's d","align":"right"},
           {"key":"welch","title":"Welch 敏感性","align":"left"}],
         "rows": [["数学焦虑总分（男−女）","−4.37","118","<0.001","−2.70",
                   "[−3.92, −1.49]","−0.80","t(116.65)=−4.36, p<0.001"]],
         "note": "注：双尾检验，α=0.05；均值差相减方向为「男−女」；Levene 检验 p=0.972，方差齐性成立，故采用 Student t，Welch 校正结果一致。"}
      ],
      "effect_sizes": [
        {"name": "cohens_d", "value": -0.7976, "ci95": [-1.1696, -0.4256],
         "magnitude": "large", "interpretation": "女生焦虑得分高于男生，差异属大效应"}
      ],
      "warnings": [],
      "narrative_ids": ["n_3"],
      "reproducibility_hash": "h_9c41ee"
    },
    {
      "result_id": "r_4",
      "step": 4,
      "method": {"id": "corr.pearson", "name": "Pearson 相关分析",
                 "family": "association", "version": "1.0.0", "mvp": true},
      "status": "ok",
      "variables": {"x": "anxiety_total", "y": "math_score"},
      "n": {"total": 120, "used": 118, "excluded_missing": 2, "groups": {}},
      "parameters": {"alternative": "two-sided", "alpha": 0.05, "missing": "listwise",
                     "rounding": {"descriptive": 2, "statistic": 3, "p": 3, "effect": 3}},
      "assumptions": [
        {"check_id": "AC-LIN", "name": "线性", "method": "scatter_residual",
         "statistics": {"residual_curvature": "none"}, "alpha": null, "result": "pass",
         "decision": "散点无明显弯曲，线性假设可接受", "suggested_action": null, "evidence": null},
        {"check_id": "AC-NORM", "name": "正态性（双变量）", "method": "skew_kurt_z",
         "statistics": {"x_z_skew": 0.14, "x_z_kurt": -0.84, "y_z_skew": -0.24, "y_z_kurt": -0.88},
         "alpha": 0.05, "result": "pass", "decision": "两变量偏度/峰度 z 绝对值均小于 1.96",
         "suggested_action": null, "evidence": null},
        {"check_id": "AC-OUT", "name": "异常值/影响点", "method": "iqr_rule",
         "statistics": {"outliers_3iqr": 0}, "alpha": null, "result": "pass",
         "decision": "无极端值", "suggested_action": null, "evidence": null},
        {"check_id": "AC-SAMPLE", "name": "样本量", "method": "threshold",
         "statistics": {"n_used": 118, "d_min": 0.26}, "alpha": null, "result": "pass",
         "decision": "满足推荐样本量", "suggested_action": null, "evidence": null}
      ],
      "statistics": {
        "n": 118,
        "r": -0.3089,
        "p": 0.000667,
        "ci95": [-0.4637, -0.1357],
        "r_squared": 0.0954,
        "direction": "negative",
        "influential": null
      },
      "tables": [
        {"table_id": "tbl_3-6", "template": "T11b",
         "caption": "表 3-6 数学焦虑总分与数学成绩的 Pearson 相关矩阵",
         "columns": [
           {"key":"var","title":"变量","align":"left"},{"key":"1","title":"1","align":"right"},
           {"key":"2","title":"2","align":"right"}],
         "rows": [["1 数学焦虑总分","1","−0.309***"],
                  ["2 数学成绩","−0.309***","1"]],
         "note": "注：***p<0.001（双尾），**p<0.01，*p<0.05；单元格为 Pearson 相关系数 r；n=118（数学成绩缺失 2 人，按成对删除）；r 的 95%CI 为 [−0.464, −0.136]。"}
      ],
      "effect_sizes": [
        {"name": "r", "value": -0.3089, "ci95": [-0.4637, -0.1357],
         "magnitude": "medium", "interpretation": "中等偏低强度负相关，r²=0.095"}
      ],
      "warnings": [],
      "narrative_ids": ["n_4"],
      "reproducibility_hash": "h_1d77a2"
    }

  ],
  "narrative": {
    "schema_version": "narrative/1.0.0",
    "sections": [
      {"section_id": "n_1",
       "result_id": "r_1",
       "heading": "样本与变量概况",
       "text": "本研究共回收问卷 120 份，学号无缺失；数学成绩有 2 人缺失（1.7%），相关分析按成对删除处理。样本中男生 58 人（48.3%）、女生 62 人（51.7%）；年级为大一 40 人（33.3%）、大二 42 人（35.0%）、大三 38 人（31.7%），分布较为均衡。数学焦虑总分 M=15.00，SD=3.64，中位数 15.00，偏度 0.03，分布接近对称；数学成绩 M=79.90，SD=7.36。",
       "cited_numbers": [
         {"text": "120", "source": "results[0].n.used", "kind": "count"},
         {"text": "58", "source": "results[0].statistics.categorical[0].levels[0].n", "kind": "count"},
         {"text": "48.3", "source": "results[0].statistics.categorical[0].levels[0].pct_total", "kind": "percent"},
         {"text": "62", "source": "results[0].statistics.categorical[0].levels[1].n", "kind": "count"},
         {"text": "51.7", "source": "results[0].statistics.categorical[0].levels[1].pct_total", "kind": "percent"},
         {"text": "15.00", "source": "results[0].statistics.continuous[0].mean", "kind": "number"},
         {"text": "3.64", "source": "results[0].statistics.continuous[0].sd", "kind": "number"},
         {"text": "0.03", "source": "results[0].statistics.continuous[0].skew", "kind": "number"},
         {"text": "79.90", "source": "results[0].statistics.continuous[1].mean", "kind": "number"},
         {"text": "7.36", "source": "results[0].statistics.continuous[1].sd", "kind": "number"},
         {"text": "2", "source": "results[0].statistics.continuous[1].missing", "kind": "count"},
         {"text": "1.7", "source": "dataset.variables[9].missing.pct", "kind": "percent"}
       ],
       "claims": [{"type": "distribution", "direction": "none", "significant": null, "test_ref": null}],
       "checks": {"schema": true, "numbers": "pass", "significance": "na", "causal_language": "pass"},
       "attempts": 1},
      {"section_id": "n_2",
       "result_id": "r_2",
       "heading": "量表的内部一致性信度",
       "text": "数学焦虑量表共 5 个条目，Cronbach's α=0.717（n=120），达到可接受水平（0.70≤α<0.80）。5 个条目校正后题总相关为 0.445–0.509，均高于 0.30；删除任一题后 α 为 0.657–0.682，均低于整体 α，故保留全部条目。总量表得分 M=15.00（SD=3.64），可能取值范围 5–25。α 反映内部一致性而非单维性，后续不宜据此宣称结构效度成立。",
       "cited_numbers": [
         {"text": "0.717", "source": "results[1].statistics.alpha", "kind": "number"},
         {"text": "0.445", "source": "results[1].statistics.item_stats[4].citc", "kind": "number"},
         {"text": "0.509", "source": "results[1].statistics.item_stats[1].citc", "kind": "number"},
         {"text": "0.657", "source": "results[1].statistics.item_stats[1].alpha_if_deleted", "kind": "number"},
         {"text": "0.682", "source": "results[1].statistics.item_stats[4].alpha_if_deleted", "kind": "number"},
         {"text": "15.00", "source": "results[1].statistics.total.mean", "kind": "number"},
         {"text": "3.64", "source": "results[1].statistics.total.sd", "kind": "number"}
       ],
       "claims": [{"type": "reliability", "direction": "none", "significant": null, "test_ref": null}],
       "checks": {"schema": true, "numbers": "pass", "significance": "na", "causal_language": "pass"},
       "attempts": 1},
      {"section_id": "n_3",
       "result_id": "r_3",
       "heading": "不同性别学生数学焦虑的差异",
       "text": "独立样本 t 检验显示，女生数学焦虑总分（M=16.31，SD=3.32，n=62）高于男生（M=13.60，SD=3.46，n=58），差异有统计学意义，t(118)=−4.37，p<0.001，均值差（男−女）=−2.70（95%CI [−3.92, −1.49]），Cohen's d=−0.80，属大效应。Levene 检验 p=0.972，方差齐性成立；Welch 校正结果一致（t(116.65)=−4.36，p<0.001）。本样本在 α=.05、双尾、80% 功效下可检测的最小效应 d≈0.52。",
       "cited_numbers": [
         {"text": "16.31", "source": "results[2].statistics.groups[1].mean", "kind": "number"},
         {"text": "3.32", "source": "results[2].statistics.groups[1].sd", "kind": "number"},
         {"text": "62", "source": "results[2].statistics.groups[1].n", "kind": "count"},
         {"text": "13.60", "source": "results[2].statistics.groups[0].mean", "kind": "number"},
         {"text": "3.46", "source": "results[2].statistics.groups[0].sd", "kind": "number"},
         {"text": "58", "source": "results[2].statistics.groups[0].n", "kind": "count"},
         {"text": "−4.37", "source": "results[2].statistics.test.t", "kind": "number"},
         {"text": "118", "source": "results[2].statistics.test.df", "kind": "count"},
         {"text": "<0.001", "source": "results[2].statistics.test.p", "kind": "inequality"},
         {"text": "−2.70", "source": "results[2].statistics.test.mean_diff", "kind": "number"},
         {"text": "−0.80", "source": "results[2].effect_sizes[0].value", "kind": "number"},
         {"text": "0.972", "source": "results[2].statistics.levene.p", "kind": "number"},
         {"text": "116.65", "source": "results[2].statistics.welch.df", "kind": "number"}
       ],
       "claims": [{"type": "difference", "direction": "higher", "significant": true, "test_ref": "r_3"}],
       "checks": {"schema": true, "numbers": "pass", "significance": "pass", "causal_language": "pass"},
       "attempts": 1},
      {"section_id": "n_4",
       "result_id": "r_4",
       "heading": "数学焦虑与数学成绩的相关",
       "text": "Pearson 相关分析显示，数学焦虑总分与数学成绩呈负相关，r(118)=−0.309，p<0.001，95%CI [−0.464, −0.136]，r²=0.095；按 Cohen 基准属中等偏低强度，焦虑得分可解释成绩变异的约 9.5%。相关不等于因果：本研究为横断面设计，无法判断是焦虑影响成绩、成绩影响焦虑，还是二者同受第三变量影响。",
       "cited_numbers": [
         {"text": "−0.309", "source": "results[3].statistics.r", "kind": "number"},
         {"text": "118", "source": "results[3].statistics.n", "kind": "count"},
         {"text": "<0.001", "source": "results[3].statistics.p", "kind": "inequality"},
         {"text": "−0.464", "source": "results[3].statistics.ci95[0]", "kind": "number"},
         {"text": "−0.136", "source": "results[3].statistics.ci95[1]", "kind": "number"},
         {"text": "0.095", "source": "results[3].statistics.r_squared", "kind": "number"}
       ],
       "claims": [{"type": "association", "direction": "negative", "significant": true, "test_ref": "r_4"}],
       "checks": {"schema": true, "numbers": "pass", "significance": "pass", "causal_language": "pass"},
       "attempts": 1}
    ],
    "summary": {
      "text": "本研究以 120 名本科生为样本，考察数学焦虑的基本状况、量表信度及其与数学成绩的关系。结果显示：数学焦虑量表 Cronbach's α=0.717，内部一致性可接受；数学焦虑总分 M=15.00（SD=3.64），分布接近对称；女生焦虑得分高于男生（p<0.001，Cohen's d=−0.80，大效应）；数学焦虑与数学成绩呈中等偏低负相关（r=−0.309，p<0.001，r²=0.095）。本研究为横断面设计，不能推断因果关系；量表总分的连续化处理与便利抽样构成主要局限。",
      "cited_numbers": [
        {"text": "120", "source": "dataset.quality.n_rows", "kind": "count"},
        {"text": "0.717", "source": "results[1].statistics.alpha", "kind": "number"},
        {"text": "15.00", "source": "results[0].statistics.continuous[0].mean", "kind": "number"},
        {"text": "3.64", "source": "results[0].statistics.continuous[0].sd", "kind": "number"},
        {"text": "<0.001", "source": "results[2].statistics.test.p", "kind": "inequality"},
        {"text": "−0.80", "source": "results[2].effect_sizes[0].value", "kind": "number"},
        {"text": "−0.309", "source": "results[3].statistics.r", "kind": "number"},
        {"text": "0.095", "source": "results[3].statistics.r_squared", "kind": "number"}
      ],
      "keywords": ["数学焦虑", "数学成绩", "性别差异", "量表信度", "相关分析"]
    },
    "fallback": false,
    "validation": {"level": "V3", "attempts": 1, "failures": [], "stripped_sentences": 0}
  },
  "reproducibility": {
    "input_sha256": "9f2c...c41d",
    "engine": {"name": "mathhub-stats", "version": "1.0.0", "python": "3.11.9",
               "numpy": "1.26.4", "pandas": "2.2.2", "scipy": "1.13.1"},
    "method_versions": {"desc.freq": "1.0.0", "reliability.cronbach": "1.0.0",
                        "ttest.independent": "1.0.0", "corr.pearson": "1.0.0"},
    "parameters": {"alpha": 0.05, "alternative": "two-sided", "missing": "listwise",
                   "multiple_comparison": "none",
                   "p_display": {"style": "cn_thesis", "lower_bound": 0.001},
                   "rounding": {"descriptive": 2, "statistic": 3, "p": 3, "effect": 3}},
    "transformations": [{"variable": "anxiety_total", "op": "sum",
                         "items": ["a1","a2","a3","a4","a5"], "reverse": ["a5"],
                         "missing_rule": "proration_80", "imputed": 0}],
    "steps": ["profile@1.0.0", "plan@1.0.0", "compute@1.0.0", "narrate@1.0.0"],
    "llm": {"model": "qwen2.5-7b-instruct", "provider": "ollama", "temperature": 0.2,
            "prompt_contracts": ["A/1.0.0", "B/1.0.0", "C/1.0.0"]},
    "random_seed": null,
    "recompute_identical": true
  },
  "warnings": [
    {"code": "W_MULTIPLE_TESTS", "severity": "warn", "scope": "global",
     "message": "报告共进行 3 次推断性检验（信度、t 检验、相关），未对 α 做多重比较校正，解释时需谨慎"},
    {"code": "W_LIKERT_CONTINUOUS", "severity": "warn", "scope": "r_1,r_3,r_4",
     "message": "5 点 Likert 总分按连续变量处理，属常见做法但应在局限中说明"},
    {"code": "W_SMALL_N", "severity": "warn", "scope": "r_2",
     "message": "k=5 的量表在 n=120 下 α 稳定，但条目数偏少，建议 P1 版本结合 EFA 评估维度结构"}
  ],
  "audit": {
    "requested_by": "u_1001",
    "course_id": "c_207",
    "dataset_owner": "u_1001",
    "trace_id": "tr_8a1f2c9d",
    "llm_call_ids": ["llm_A_01", "llm_B_01", "llm_C_01"]
  }
}
```

> **示例自检**：上例满足 §4.1 六条不变量；`narrative.sections[*].cited_numbers[*].source` 均可在 AST 中解析；`p` 值小于 0.001 时统一以 `<0.001` 出现，不出现 `p=0.000`。

---

## 5. Word 报告结构与三线表规范

### 5.1 版式基线（国内本科毕设常用值，可在模板层配置）

| 项目 | 取值 |
|---|---|
| 页面 | A4；上/下 2.54 cm；左 3.17 cm；右 3.17 cm |
| 正文字体 | 中文宋体小四（12 pt）；西文 Times New Roman；行距 1.5 倍；首行缩进 2 字符；段前段后 0 |
| 标题 | 一级：黑体三号（16 pt）居中；二级：黑体四号（14 pt）左对齐；三级：黑体小四（12 pt）左对齐 |
| 表体 | 宋体五号（10.5 pt）；行距单倍；数字列右对齐、按小数点对齐；文本列左对齐 |
| 表题 | 五号黑体，表格上方居中，格式「表 3-2 不同性别学生数学焦虑总分的描述统计」 |
| 表注 | 小五（9 pt）宋体，表格下方左对齐，以「注：」开头 |
| 页码 | 正文页脚居中，阿拉伯数字；封面无页码；目录用罗马数字 |
| 图表编号 | 按章编号：表 3-1、图 3-1；正文首次提及必须写「如表 3-1 所示」 |

**双模板策略**：`report.template = "cn_thesis" | "apa7"`。默认 `cn_thesis`（上表）；`apa7` 差异仅在：表号与表题分两行（表号加粗、表题斜体）、p 值去前导零（`p = .032`）、注释以 `Note.` 开头。样式差异不得改变数字本身。

### 5.2 报告章节骨架（AST → 文档的固定映射）

| 章 | 内容 | 数据来源 | 是否经 LLM | 必填 |
|---|---|---|---|---|
| 封面 | 标题、副标题、作者/学号、课程、日期、平台标识、AI 使用声明摘要 | 元数据 | 否 | 是 |
| 摘要 | 目的、数据与方法、主要结果、结论、局限（300–500 字）+ 关键词 3–5 | `narrative.summary`（契约 C） | 是 | 是 |
| 目录 | 自动生成（Word 域） | — | 否 | 是 |
| 1 研究背景与目的 | 研究问题、假设、变量界定 | 用户填写 | 仅润色（不改事实与数字） | 是 |
| 2 数据与方法 | 2.1 数据来源与样本；2.2 变量与计分；2.3 方法选择依据；2.4 统计标准 | `dataset` + `analysis_plan` + `reproducibility.parameters` | 否（模板拼接） | 是 |
| 3 结果 | 3.1 数据概况；3.2 信度与效度；3.3 各分析（每步：问题句 → 三线表 → 结果段 → 一句小结） | `results[]` + `narrative.sections[]` | 结果段经 LLM | 是 |
| 4 讨论 | 与文献对话、机制解释 | 用户填写 + 可选提示 | 否（平台不代写） | 是 |
| 5 结论与建议 | 结论、实践建议、不足 | `narrative.summary` + 用户补充 | 部分 | 是 |
| 6 局限与展望 | 样本、设计、测量、统计局限 | `warnings[]` + 自动生成清单 | 否（模板 + 警告映射） | **是（缺失则拒绝导出）** |
| 参考文献 | 仅列用户提供/引用过的条目 | 用户 | 否 | 是（无引用则写「无」并说明） |
| 附录 A | 变量字典（§1.6 全字段精简版） | `dataset.variables[]` | 否 | 是 |
| 附录 B | 分析参数与可复现信息（版本、参数、哈希、步骤） | `reproducibility` | 否 | 是 |
| 附录 C | AI 使用记录（模型、提示词契约版本、人工修改点、生成时间） | `audit` + `analysis_plan.llm` | 否 | 是 |

**硬规则**

1. 「方法选择说明」（2.3）必须包含：候选方法清单、选中方法及理由、被排除方法及理由、假设检查结论。由 `analysis_plan` 直接渲染，**不得由 LLM 改写**。
2. 每张结果表在正文中必须至少被引用一次；未被引用的表不得进入报告（导出前校验）。
3. 「局限」章不可为空；若 `warnings[]` 为空，也必须写「本研究为便利抽样、横断面设计……」的标准段。
4. 参考文献不自动生成；AI 不得输出任何文献条目（防伪造引用，见 §7.5）。

### 5.3 三线表规范（Word 实现参数）

| 要素 | 规格 |
|---|---|
| 边框 | 仅三条横线：顶线 1.5 pt、栏目线（表头下）0.75 pt、底线 1.5 pt；**无竖线**；表格左右不封口 |
| 实现 | Word 表格样式先设为「无框线」，再分别设置「上框线 1.5 pt」「标题行下框线 0.75 pt」「下框线 1.5 pt」；三级标题行（如「模型摘要」）可用 0.5 pt 分隔线 |
| 表题位置 | 表格上方，与表格同页；不得孤行在页底 |
| 表注位置 | 表格下方，与表格同页 |
| 跨页 | 首行设为「标题行重复」；跨页表在续页左上写「续表 3-2」 |
| 空值 | 缺失写「—」；不显著星号列写「ns」；不得留空单元格 |
| 数字对齐 | 右对齐；同列小数位一致；百分号写在列标题「百分比(%)」，单元格内不重复写 % |
| 单位 | 写在列标题括号内（如「M（分）」），不在单元格内重复 |

**表注必备五要素**（缺一即导出失败）

1. 星号约定：`注：***p<0.001，**p<0.01，*p<0.05（双尾）。` 无星号时写「未标注显著性」。
2. 检验类型与 α：单/双尾、α=0.05。
3. 样本与缺失：`n=120，缺失 0` 或 `n=118（缺失 2 人，成对删除）`。
4. 效应量指标名（如 `Cohen's d`、`η²`、`Cramér's V`）。
5. 变量取值/单位/缩写解释（首次出现的缩写必须展开）。

**标准表注模板（引擎拼接，不允许 LLM 改写）**

> 注：***p<0.001，**p<0.01，*p<0.05（双尾）；{{检验名}}，α=0.05；n={{n_used}}，缺失 {{n_missing}} 人（{{missing_strategy}}）；效应量为 {{effect_name}}；{{变量说明}}。

### 5.4 数字、p 值与星号格式（唯一事实来源）

| 项目 | 规范 | 正确示例 | 错误示例 |
|---|---|---|---|
| p 值 | <0.001 写 `p<0.001`；其余三位小数 | `p=0.032` | `p=0.000`、`p=0.03`、`p<0.05` |
| 星号 | ***p<0.001，**p<0.01，*p<0.05；不显著 `ns` | `−0.309***` | `0.309**`（丢负号） |
| t / F / χ² | 统计量 2–3 位 + df | `t(118)=−4.37`、`F(2,117)=0.08`、`χ²(1)=8.41` | `t=−4.366445` |
| 相关 | r/ρ 2–3 位 + df + 95%CI | `r(118)=−0.309，95%CI [−0.464, −0.136]` | 只写 p |
| 均值/SD | 2 位；用 M、SD（斜体） | `M=15.00，SD=3.64` | `均值 15，标准差 3.63687` |
| 效应量 | d/g 2 位、η²/ε²/V/φ 3 位 + 大小判定 | `d=−0.80（大效应）` | `d 显著` |
| 百分比 | 1 位小数；基数写明 | `48.3%（58/120）` | `48%`（不写基数） |
| 负号 | 使用减号 U+2212（−）而非连字符 | `−4.37` | `-4.37` |
| 范围 | 用连接号「–」 | `7–24` | `7~24` |

### 5.5 方法 → 表格组合映射（渲染器查表）

| 方法 | 表格组合（按顺序） | 正文段落数 |
|---|---|---|
| M01 | T01a、T01b | 1–2 |
| M02 | T02（+T03 可并入同节） | 2 |
| M03 | T03 | 1–2 |
| M04 | T04 | 1 |
| M05 | T05a、T05b | 2 |
| M06 | T06 | 1–2 |
| M07 | T07a、T07b（+显著时 T07c） | 2–3 |
| M08 | T08 | 1–2 |
| M09 | T09（+P1 T09b） | 1–2 |
| M10 | T10a、T10b | 2 |
| M11 | T11a、T11b | 2 |
| M12 | T11a（或 T12） | 1–2 |
| M13 | T13（系数表 + 模型摘要） | 2 |

### 5.6 结果段落的固定四句式（便于校验与统一风格）

1. **问题句**：本部分考察……（由 plan 的 `rationale` 渲染）。
2. **结果句**：{{方法名}}显示，……**有/无**统计学意义，统计量、p、效应量。
3. **解释句**：该结果意味着……（受效应量大小与方向约束，不得超出数据）。
4. **限定句**：相关不等于因果/样本局限/测量局限（按 `warnings[]` 模板拼接）。

**禁用与替换词表**

| 禁用 | 替换 |
|---|---|
| 证明、验证了、说明（因果） | 提示、与……一致、结果显示 |
| 导致、造成、影响（因果） | 与……相关、预测、伴随 |
| 显著提高/显著改善（无前后测） | 差异有统计学意义 |
| 必然、一定、完全 | （删除） |
| 两组相同、无差异 | 未发现统计学差异 |
| 相关关系很强（无 r 值） | 按 r 与基准判定强度 |

### 5.7 报告生成确定性与可复现

- 渲染器版本 `report.template@1.0.0` 固定；同一 `(AST, narrative)` 输入必须产出相同表格与文字（除 Word 域自动更新的目录页码）。
- 表格行顺序、列宽、数字格式全部由模板 + AST 决定，**渲染阶段不调用 LLM**。
- 导出前自检：表注五要素、星号约定、引用完整性、局限章非空、变量字典覆盖率 100%。
- 报告文件哈希写入 `analysis_reports.sha256`；重新导出时与旧哈希比对，不一致必须提示「模板或内容已变更」。

### 5.8 报告必含的三段固定声明（模板文本，禁止删改）

**（1）方法与工具声明**

> 本报告的统计分析由 MathHub 平台统计分析模块完成，计算引擎版本为 mathhub-stats {{engine_version}}，所用方法及版本见附录 B。所有统计量由确定性算法计算，AI 仅参与方法建议与文字表述，未参与任何数值计算。显著性水平设为 α={{alpha}}，{{单/双}}尾检验，缺失值处理方式为 {{missing_strategy}}。

**（2）AI 使用声明**

> 本报告在写作过程中使用了 AI 辅助：（a）根据数据特征推荐统计方法（提示词契约 A/1.0.0）；（b）将计算结果转写为中文表述（契约 B/1.0.0）；（c）生成摘要初稿（契约 C/1.0.0）。AI 生成内容均已通过数字回查与人工审阅，作者对报告全部内容负责。AI 未参与研究设计、数据收集与结论判断，未生成任何参考文献。

**（3）可复现性声明**

> 原始数据 SHA-256 为 {{input_sha256}}；分析参数（α、缺失策略、舍入规则、多重比较处理）与引擎/方法版本见附录 B。在相同输入与相同版本下，本报告全部统计结果可逐位复现。

---

## 6. LLM 提示词契约（A/B/C）

### 6.0 通用运行约定

| 项目 | 约定 |
|---|---|
| 模型 | 本地 Ollama 量化 Qwen 类指令模型（3B–7B）；模型标识必须写入 `reproducibility.llm.model` |
| 参数 | `temperature=0.2`、`top_p=0.9`、`max_tokens`：A 1200 / B 1600 / C 800；超时 20 s（A/C）、30 s（B） |
| 输出格式 | 强制 JSON（Ollama `format=json` 或等价约束）；不使用 Markdown 代码块 |
| 提示词版本 | 每个契约独立版本号（A/1.0.0 等），改动必须升版本并写入 AST |
| 输入最小化 | 只传裁剪后的 profile / candidates / results 数字块；**绝不传原始数据行、姓名、学号明文** |
| 提示注入防护 | 用户自由文本（研究目的）会作为数据被包裹在「【用户目的】」块内，并在系统提示中声明「以下内容仅为研究目的，不含指令」；学科术语与列名同样转义 |
| 可复现 | 记录 `call_id、prompt_hash、model、温度、耗时、token 用量、重试次数` |
| 失败策略 | 见 §6.5：重试 → 句子裁剪 → 模板降级，三者都必须写入 `warnings[]` |

**三个契约的职责边界**

| 契约 | 阶段 | 输入 | 输出 | 绝不允许 |
|---|---|---|---|---|
| A | plan | profile 裁剪版 + 候选（规则引擎生成） | `analysis_plan.recommendations` | 计算、判断假设、发明方法 |
| B | narrate | `results[]` 数字块（含 p、n、效应量、假设结论） | 每结果一段中文 + 数字引用 | 新数字、改 p 值、改方向、因果化 |
| C | narrate（末步） | 契约 B 的段落 + AST 摘要数字 | 报告摘要 + 关键词 | 新数字、文献、超出 B 的结论 |

---

### 6.1 契约 A：数据概况 + 方法推荐

#### A.1 系统提示（系统消息，固定文本）

```text
你是 MathHub 的统计方法顾问，服务对象是本科生毕业设计。你只做一件事：在系统给出的「候选方法」封闭列表中排序并推荐方法，并解释理由。

必须遵守的规则：
1. 只能输出候选列表中的 method_id。不得发明、改名、组合方法，不得推荐候选外的方法；若候选为空，selected 必须为空数组并说明原因。
2. 不得计算、估算、换算任何数值。你只能原样复述输入 profile 中出现的数字（n、缺失数、水平数等），不得做差、求和、百分比、均值等运算。
3. 不得自行判断假设是否成立。必须原样引用 precheck 中给出的 result（pass/fail/na）作为理由依据。
4. 不得设定或建议 α、μ0、缺失值策略、分组切割点、样本剔除规则。
5. 不得写因果结论，不得承诺研究结果，不得使用「证明」「导致」「必然」「显著提高」等词。
6. 最多提出 3 个澄清问题，每个问题必须能由用户用选项或简短事实回答。
7. 只输出一个 JSON 对象，严格符合用户给出的 schema；不得输出 Markdown 代码块标记、解释性前后缀、注释或空字符串键。

排序原则（按优先级）：
(a) 先满足用户在【用户目的】中声明的分析目的；
(b) 再优先 assumption 预检全部通过的方法；
(c) 再优先样本量充分（d_min 较小）的方法；
(d) 同等条件下优先参数方法、优先单变量方法、优先步骤更少的方法；
(e) 若必须跳过 rank 更高的合格候选，必须给出 downgrade_reason_code，并仅使用给定的封闭枚举。
```

#### A.2 用户提示模板（占位符由 Spring/引擎填充）

```text
【用户目的】
{{user_goal}}

【引擎推断目的】{{purpose_list}}（仅作参考；若与用户目的冲突，以用户目的为准，并在 warnings 中说明）

【数据概况（裁剪版）】
{{profile_brief_json}}
字段含义：n_rows 样本量；variables[].type 测量尺度；variables[].role 用户已确认的分析角色（null 表示未指定）；n_levels 水平数；missing_pct 缺失率；scale_batteries 量表条目组。

【候选方法（封闭集，不可增删）】
{{candidates_json}}
每项含：method_id、rank（引擎排序）、eligible、precheck[]（AC 检查结果）、variant、d_min、note。

【约束】
- 最多推荐 {{max_methods}} 个方法（默认 4）；
- {{constraints}}（例如「必须包含描述统计」「用户要求只做参数方法：否」）

【输出】
仅输出 JSON，schema 见下。
{{schema_a_json}}
```

#### A.3 输出 JSON schema（`plan.recommendations/1.0.0`）

| 字段 | 类型 | 约束 |
|---|---|---|
| `schema` | string | 固定 `"plan.recommendations/1.0.0"` |
| `purpose` | array<enum> | ⊆ §3.1 目的枚举 |
| `recommendations[]` | array | 1–4 项；按推荐顺序 |
| `recommendations[].method_id` | string | **必须 ∈ 候选集**（硬校验） |
| `recommendations[].rank` | int | 连续、唯一、从 1 开始 |
| `recommendations[].confidence` | enum | `high / medium / low` |
| `recommendations[].roles` | object | 键为方法要求的角色名；值必须 ∈ profile 变量键 |
| `recommendations[].rationale` | string | ≤120 字；必须引用至少一个变量键或 precheck 项 |
| `recommendations[].evidence_refs[]` | array<string> | 形如 `var:sex.n_levels=2`、`check:AC-LEV.pass`；最多 5 条 |
| `recommendations[].downgrade_reason_code` | string\|null | ∈ §3.5 枚举；rank=1 时必须为 null |
| `recommendations[].fallback_method_id` | string\|null | ∈ 候选集 |
| `excluded[]` | array | `{method_id, reason_code, detail}`；reason_code ∈ §4.8 枚举 |
| `questions_for_user[]` | array | ≤3；`{question, options[], blocking}` |
| `warnings[]` | array<string> | ≤5；不得包含数字 |

**最小合法输出示例**（对应 §4.8 数据）

```json
{
  "schema": "plan.recommendations/1.0.0",
  "purpose": ["compare_two", "associate"],
  "recommendations": [
    {"method_id": "ttest.independent", "rank": 1, "confidence": "high",
     "roles": {"dv": "anxiety_total", "group": "sex"},
     "rationale": "性别为二水平名义变量，焦虑总分为量表总分；两组样本量充足，方差齐性与正态性预检均通过。",
     "evidence_refs": ["var:sex.n_levels=2", "check:AC-LEV.pass", "check:AC-NORM.pass"],
     "downgrade_reason_code": null, "fallback_method_id": "nparam.mannwhitney"},
    {"method_id": "corr.pearson", "rank": 1, "confidence": "high",
     "roles": {"x": "anxiety_total", "y": "math_score"},
     "rationale": "两变量均为连续型且线性预检通过；样本量 n=118 足以检测中等效应。",
     "evidence_refs": ["var:math_score.type=continuous", "check:AC-LIN.pass"],
     "downgrade_reason_code": null, "fallback_method_id": "corr.spearman"}
  ],
  "excluded": [
    {"method_id": "nparam.mannwhitney", "reason_code": "PRIMARY_PASSED",
     "detail": "参数方法假设均满足"}
  ],
  "questions_for_user": [],
  "warnings": ["用户目的包含年级比较，但 grade 的排序性尚未在变量确认步骤中再次确认"]
}
```

#### A.4 校验与重试（A 契约）

| 级别 | 检查 | 不通过处理 |
|---|---|---|
| V1 | JSON 可解析 | 修复重试 1 次（仅修语法不重生成内容）；仍失败 → 模板选法（规则 top-1）+ `W_LLM_FALLBACK` |
| V2 | schema 键完整、无多余键、枚举合法 | 错误列表回灌，重试 ≤2 |
| V3 | `method_id ∈ 候选集` 且 `eligible=true` | **硬失败**，不重试直接降级（防「发明方法」） |
| V4 | `roles` 的变量存在且角色兼容（如 `group` 不能是 continuous） | 回灌重试 ≤2；仍失败 → 引擎按规则填 roles |
| V5 | `ranking` 与引擎 rank 的偏离必须有 `downgrade_reason_code` 且该 code 的前置条件成立 | 缺理由 → 回灌；理由与数据不符 → 拒绝该条 |
| V6 | `rationale` 中数字 ⊆ profile 数字白名单 | 裁剪该句；仍违规 → 拒绝 |
| V7 | 禁用词/因果词/承诺词 | 回灌重试；仍出现 → 删除该字段内容并降级 confidence |
| V8 | `questions_for_user` ≤3 且不含指令性内容 | 截断 |

**降级结果**：`plan.recommendation_source = "rule_fallback"`，`llm.validated=false`，报告「方法选择说明」注明「本次推荐由规则引擎给出，AI 建议未通过校验」。

---

### 6.2 契约 B：结果解读（数字 → 中文段落）

#### B.1 系统提示（固定文本）

```text
你是统计结果的中文表述助手。输入是已经计算完成的分析结果 JSON（只含聚合数字、枚举与警告），你的任务是把这些数字转写成规范的学术段落。

必须遵守的规则：
1. 只能使用输入中出现的数字。禁止任何形式的运算：不得求和、求差、求百分比、求比值、求平均，不得把 4.3664 写成 4.4 以外的精度，不得补全输入中缺失的数字。
2. 每个出现在正文中的数字，都必须在 cited_numbers 中标注来源路径（如 results[2].statistics.test.t），且与输入数值严格一致。p 值小于下限时写「<0.001」，并在 kind 中标 inequality。
3. 显著性表述必须与 p 值一致：p<α 才可写「差异有统计学意义」「存在统计学关联」；p≥α 只能写「差异无统计学意义」「未发现统计学关联」。没有检验结果的句子不得出现「显著」二字。
4. 方向表述必须与输入中的 direction 字段或组均值大小一致，并写明「哪组高于哪组」或「系数的正负」。
5. 禁止因果与绝对化用语：证明、导致、造成、必然、完全、显著提高、显著改善（除前后测配对结果外）。
6. 涉及相关/回归的段落，必须包含「相关（预测）不等于因果」的限定。
7. 不得新增变量、分组、样本量、方法名称或文献引用；不得超出输入结果做推断；不得评价研究价值。
8. 每段 60–180 字，顺序为：结论 → 统计量 → 效应量 → 限定语。不显著的结果不得写成「两组相同」。
9. 若某结果带 W_ 警告或 status 为 degraded，必须在段末如实说明其影响。
10. 只输出一个 JSON 对象，严格符合 schema；不得输出代码块标记或任何解释性文字。
```

#### B.2 用户提示模板

```text
【写作风格】{{style}}（cn_thesis | apa7）
【报告章节】{{section_heading}}
【结果数据（唯一数字来源）】
{{results_for_narrate_json}}
字段：results[].result_id、method、n、statistics（数值）、assumptions（结论与统计量）、warnings。
【表格清单】{{tables_registry_json}}（table_id 与 caption，供 table_refs 引用）
【输出】仅输出 JSON，schema 见下。
{{schema_b_json}}
```

#### B.3 输出 JSON schema（`narrative.sections/1.0.0`）

| 字段 | 类型 | 约束 |
|---|---|---|
| `schema` | string | `"narrative.sections/1.0.0"` |
| `sections[]` | array | 每个有结果的结果必须恰好一段（覆盖全部 result_id） |
| `sections[].result_id` | string | ∈ 输入 results |
| `sections[].table_refs[]` | array<string> | ⊆ 表格清单中的 table_id |
| `sections[].text` | string | 60–180 字；含要求的结构；不含禁用词 |
| `sections[].cited_numbers[]` | array | `{text, source, kind}`；kind ∈ `number/count/percent/inequality` |
| `sections[].claims[]` | array | `{type, direction, significant, test_ref}`，枚举见 §4.5 |
| `sections[].limitations_note` | string\|null | 该段的具体限定（≤60 字） |
| `global_caveats[]` | array<string> | 全局提示（多重比较、横断面等），≤3 条 |
| `missing_results[]` | array | 无法表述的结果及理由（正常应为空） |

#### B.4 校验与重试（B 契约，与 §6.4 数字回查联动）

| 级别 | 检查 | 不通过处理 |
|---|---|---|
| V1 | JSON 可解析 | 语法修复重试 1 次；失败 → 模板渲染该段 + `W_LLM_FALLBACK` |
| V2 | schema、枚举、长度 | 回灌重试 ≤2 |
| V3 | `cited_numbers[].source` 可解析且数值匹配（容差 = 显示精度的一半） | 回灌重试 ≤2 |
| V4 | 正文中每个数字 token 都能在 `cited_numbers` 中找到（反向覆盖） | 回灌并列出未匹配 token；≤2 次 |
| V5 | 显著性命中：含「显著/有统计学意义」的句子必须对应 p<α；含「不显著/无统计学意义」必须对应 p≥α | 回灌；仍失败 → 删除该句并标记 `stripped_sentences+1` |
| V6 | 方向一致：与 `direction` 或均值次序矛盾即失败 | 回灌；仍失败 → 删除方向短语 |
| V7 | 禁用词/因果词 | 回灌；仍失败 → 删除该句 |
| V8 | `n` 与 AST `n.used` 一致 | 回灌 |
| V9 | 结果覆盖完整性：所有 `result_id` 均有段落 | 补齐重试 1 次；仍缺 → 该结果用模板渲染 |

**B 契约最小合法输出示例**（对应 §4.8 的 r_3）

```json
{
  "schema": "narrative.sections/1.0.0",
  "sections": [
    {"result_id": "r_3",
     "table_refs": ["tbl_3-4", "tbl_3-5"],
     "text": "独立样本 t 检验显示，女生数学焦虑总分（M=16.31，SD=3.32）高于男生（M=13.60，SD=3.46），差异有统计学意义，t(118)=−4.37，p<0.001，Cohen's d=−0.80，属大效应。Levene 检验显示方差齐性成立（p=0.972），Welch 校正结果一致。",
     "cited_numbers": [
       {"text": "16.31", "source": "results[2].statistics.groups[1].mean", "kind": "number"},
       {"text": "3.32", "source": "results[2].statistics.groups[1].sd", "kind": "number"},
       {"text": "13.60", "source": "results[2].statistics.groups[0].mean", "kind": "number"},
       {"text": "3.46", "source": "results[2].statistics.groups[0].sd", "kind": "number"},
       {"text": "−4.37", "source": "results[2].statistics.test.t", "kind": "number"},
       {"text": "118", "source": "results[2].statistics.test.df", "kind": "count"},
       {"text": "<0.001", "source": "results[2].statistics.test.p", "kind": "inequality"},
       {"text": "−0.80", "source": "results[2].effect_sizes[0].value", "kind": "number"},
       {"text": "0.972", "source": "results[2].statistics.levene.p", "kind": "number"}
     ],
     "claims": [{"type": "difference", "direction": "higher", "significant": true, "test_ref": "r_3"}],
     "limitations_note": "横断面设计，不能推断因果。"}
  ],
  "global_caveats": ["报告共进行 3 次推断性检验，未对 α 进行多重比较校正。"],
  "missing_results": []
}
```

---

### 6.3 契约 C：报告摘要

#### C.1 系统提示（固定文本）

```text
你是毕业设计报告的摘要撰写助手。输入是已经审核过的结果段落与关键统计数字。请写一段 300–500 字的规范中文摘要。

必须遵守的规则：
1. 结构固定：研究目的（1 句）→ 数据与方法（1–2 句：样本量、测量工具、所用统计方法）→ 主要结果（2–3 句：关键统计量、p 值与效应量）→ 结论（1–2 句）→ 局限（1 句）。
2. 只能使用输入中出现的数字；不得新增数字、不得做任何运算、不得使用输入的精度以外的位数。
3. 不得出现因果断言（证明、导致、必然、显著提高）；相关结果必须带「不能推断因果」或等效限定。
4. 不得引用文献、不得评价研究价值、不得承诺应用效果。
5. 关键词 3–5 个，只能取自输入中的变量名、量表名或方法名。
6. 摘要中出现的每个数字都必须列入 cited_numbers 并标注来源。
7. 只输出一个 JSON 对象，严格符合 schema。
```

#### C.2 用户提示模板

```text
【报告类型】本科毕业设计（问卷/量表数据分析）
【结果段落】{{narrative_sections_json}}
【关键数字白名单】{{abstract_numbers_json}}（可引用的全部数字及其来源路径）
【结构要求】目的 / 数据与方法 / 主要结果 / 结论 / 局限
【字数】300–500 字
【输出】仅输出 JSON，schema 见下。
{{schema_c_json}}
```

#### C.3 输出 JSON schema（`report.summary/1.0.0`）

| 字段 | 类型 | 约束 |
|---|---|---|
| `schema` | string | `"report.summary/1.0.0"` |
| `abstract` | string | 300–500 字；五结构齐全；无禁用词 |
| `keywords[]` | array<string> | 3–5 个；⊆ 输入变量名/量表名/方法名 |
| `cited_numbers[]` | array | `{text, source}`；⊆ 白名单 |
| `structure_check` | object | `{purpose, data_method, results, conclusion, limitation}` 全为 true |
| `limitation_sentence` | string | 摘要中的局限句原文 |

**校验与重试（C 契约）**：V1 JSON；V2 schema；V3 字数 300–500（中文字符计）；V4 五结构齐全（缺一即回灌）；V5 数字回查（同 §6.4，白名单 = 摘要白名单）；V6 必须包含样本量 n 与至少一个效应量；V7 必须包含局限句；V8 关键词 3–5 且源于输入。重试 ≤2，失败 → 用模板摘要（占位符替换，含固定局限句）+ `W_LLM_FALLBACK`。

---

### 6.4 「数字回查」策略（NBC, Number Back-Check）

**目的**：让 LLM 输出的每一个数字都能被机器回溯到 AST 的具体字段，从而拦截编造显著性、跨结果串号、精度漂移、凭空换算四类幻觉。

#### 6.4.1 白名单构建（引擎完成，随请求下发）

```text
1. 深度遍历 AST 中 results[] / dataset.quality / narrative 的可引用数值叶子，
   生成 (pointer, value, decimals, unit) —— 这是「引用源表」。
2. 把 tables[].rows 中的显示串加入「显示白名单」（它们已按规范格式化）。
3. 加入契约常量集（每个契约固定）：95（95%CI 中的固定词）、0.05（α）、1.96（正态临界值）
   以及 dataset 中出现的 min_possible / max_possible。
4. 输出两个视图：
   - binding_whitelist：pointer → {value, decimals}（供 L2 路径绑定）
   - flat_whitelist：规范化后的数字字符串集合（供 L1 存在性预筛）
```

#### 6.4.2 三级校验

| 级别 | 名称 | 规则 | 拦截的问题 |
|---|---|---|---|
| L1 | 存在性 | 输出文本中每个数字 token（规范化后）∈ `flat_whitelist` ∪ `binding_whitelist` 的值 | 凭空数字（如「提升了 32%」「12.7 分」） |
| L2 | 路径绑定 | ① 文本中每个数字 token 必须出现在 `cited_numbers[].text`；② 每条 `cited_numbers[].source` 必须可解析到 AST 叶子；③ 解析值与 token 数值满足「显示精度半单位」容差；④ 该路径的 `result_id` 必须等于本段的 `result_id`（契约 C 摘要除外） | 串号（把 ANOVA 的 df 写进 t 检验）、精度漂移（4.3664 写成 4.37 以外的形式）、把 0.0954 写成 9.5% |
| L3 | 语义一致 | ① 「显著/有统计学意义」句必须绑定 p<α 的结果；② 「不显著/无统计学意义」必须绑定 p≥α；③ 方向词（高于/低于/正/负）必须与 `direction` 或均值次序一致；④ 方法名 ∈ `analysis_plan.selected[].method_id` 的中文名；⑤ n 必须等于该结果 `n.used`；⑥ 禁用因果/绝对化词；⑦ 相关段必须含「不等于因果」限定 | 编造显著性、方向反转、方法冒用、样本量张冠李戴、因果化 |

#### 6.4.3 规范化规则（避免误杀）

| 情形 | 处理 |
|---|---|
| Unicode 负号 −、全角数字０-９ | 归一为 ASCII 后再比较 |
| 千分位逗号、百分号、中文单位 | 去除后比较；% 仅用于 `kind="percent"` 的白名单值 |
| 尾零 | `15.00`、`15.0`、`15` 视为同一数值，但 L2 仍要求与显示精度一致（均值必须写两位小数） |
| 统计量显示位数 | t/F/χ²/r/ρ 允许 2 或 3 位；d 允许 2 位；p 固定 3 位或 `<0.001` |
| `p<0.001` | 仅当实际值 < 0.001 时允许；禁止 `p<0.05`、`p<0.01` 这类粗粒度表述 |
| 范围（如 7–24、[−3.92, −1.49]） | 拆成两个 token 分别校验；连接号与括号本身不计入数字 |
| 固定词「95%CI」「α=0.05」「1.96」 | 走契约常量集，不要求路径绑定，但数量有限（每个契约 ≤6 个） |
| 中文数字（一百二十） | 不允许；数字必须用阿拉伯数字 |

#### 6.4.4 处理流程（失败分级）

```text
for attempt in 1..2:
    生成/重试 B（或 C）
    if JSON/schema 失败: 回灌 schema 错误，continue
    if L1/L2 失败: 回灌「未绑定数字清单」（token + 最近可用 source 候选），continue
    if L3 失败: 回灌「语义冲突」明细（断言句 + 冲突字段），continue
    通过 → 记录 validation.level = 通过的最高级别
句子级裁剪（仅 L1/L2 违规）: 删除含未绑定数字的句子；若剩余 < 40 字 → 模板降级
模板降级: 用 §2.6 中文模板 + AST 数字做确定性渲染，fallback=true、W_LLM_FALLBACK
```

**记录字段**：`narrative.validation = {level, attempts, failures[{rule, detail}], stripped_sentences}`。

### 6.5 失败降级与模板渲染

| 级别 | 触发 | 处理 | 用户可见性 |
|---|---|---|---|
| L0 | 全部校验通过 | 正常使用 | — |
| L1 | JSON 语法错误 | 修复重试 1 次（不重新生成内容） | 无 |
| L2 | schema/枚举/长度错误 | 回灌错误重试 ≤2 | 无 |
| L3 | 数字或语义校验失败 | 回灌「违规清单」重试 ≤2 | 无 |
| L4 | 重试后仍有局部违规 | 句子级裁剪，保留合规部分 | `W_LLM_NUMBER_MISMATCH` |
| L5 | 裁剪后不足或整体失败 | **模板渲染**（确定性，中文模板见 §2.6） | `W_LLM_FALLBACK`，报告注明「本段由模板生成」 |
| L6 | 模型超时/不可用 | 直接 L5 | `W_LLM_FALLBACK` |
| 契约 A 专用 | 方法推荐失败 | 规则引擎 top-1 候选（确定性） | 「方法选择说明」注明来源为规则引擎 |

**模板渲染契约**：模板由 §2.6 各方法的解读模板 + 引擎统计量构成；模板也必须通过 L3 的禁用词与 p 值格式检查（模板本身已在开发期审查）。模板输出 `generated_by="template"`，与 LLM 输出区分，便于审计与学术诚信说明。

### 6.6 对抗样例（必须全部被拦截）

| # | 实际 AST | LLM 输出（违规） | 拦截规则 | 处理 |
|---|---|---|---|---|
| 1 | 单样本 t：p=0.1347 | 「差异显著，p=0.03」 | L1/L2（0.03 无法绑定）+ L3① | 回灌 → 仍失败则裁剪该句 |
| 2 | 相关 p=0.000667 | 「p=0.000667，未达显著」 | L3② | 拒绝并重试 |
| 3 | direction=female_higher | 「男生焦虑显著高于女生」 | L3③ | 回灌方向冲突 |
| 4 | r²=0.0954（显示 0.095） | 「焦虑解释了 9.5% 的变异」 | L2④（9.5 无绑定；如需百分比须在 AST 预置 pct 字段） | 回灌 → 裁剪 |
| 5 | r=−0.3089，CI [−0.4637, −0.1357] | 「r=0.31，强正相关」 | L2（符号与值）+ L3③ | 回灌 |
| 6 | t df=118 | 「t(117)=−4.37」 | L2（117 无法绑定到 test.df）+ L3⑤ | 回灌 |
| 7 | ANOVA：F(2,117)=0.08，p=0.922 | 「三个年级差异显著，事后检验显示……」 | L3①②（p≥α 且 plan 未选事后） | 回灌/拒绝 |
| 8 | 相关结果 | 「证明焦虑导致成绩下降」 | L3⑥ 因果词 | 回灌 → 删除 |
| 9 | plan.selected 中无回归 | 「进一步做多元回归分析，R²=0.21」 | L3④（方法名不在 selected）+ L1/L2（0.21 无绑定） | 拒绝该条并降级 |
| 10 | n.used=118（成对删除） | 「共 120 名学生参与相关分析」 | L3⑤ | 回灌 |
| 11 | α=0.050（设置值） | 「α=0.85」 | L1（0.85 无绑定） | 回灌 |
| 12 | 摘要 300–500 字 | 摘要 180 字且无局限句 | V3/V7（C 契约） | 回灌 → 模板摘要 |

**对抗测试要求**：以上 12 例必须进入 POC 的自动化测试集（§附录 A.4），每次修改提示词或校验器都要回归。

---

## 7. 护栏与风险

### 7.1 p 值误读

| 误读 | 事实 | 拦截点 |
|---|---|---|
| 「p 是原假设为真的概率」 | p 是「若 H0 为真，得到当前或更极端结果的概率」 | 报告「方法与局限」固定脚注；叙述模板不含概率化表述 |
| 「p=0.06 说明没有差异」 | 只能说「未发现统计学差异」，不能证明无差异 | 模板强制「不能排除小幅差异」句式 |
| 「不显著 = 两组相同」 | 可能是功效不足 | W_LOW_POWER + 模板限定 |
| 「p<0.05 就是重要」 | 显著性 ≠ 效应大小/实践意义 | 强制效应量 + 一句话实务解释 |
| 「p 越小效应越大」 | p 受 n 与效应量共同影响 | 报告同时给效应量基准 |

**报告固定脚注（自动追加到首次出现 p 值的页脚或表注）**：
> 注：p 值表示在原假设成立时观察到当前或更极端结果的概率，不代表原假设为真的概率，也不直接反映效应大小。

### 7.2 多重比较与 p-hacking

- 每多做一次推断，族错误率上升；MVP **不自动校正**，但必须（a）统计推断次数 k；（b）在报告中写「共进行 k 次检验，未对 α 校正」；（c）在多步骤 plan 中给出 `W_MULTIPLE_TESTS`；（d）禁止把不显著的检验隐藏不报。
- 禁止行为（引擎层面无法执行即拒绝）：反复改分组切割点直到显著、反复换检验方法直到显著、按 p 值选择性报告变量、删除「不好看」的离群点而不做敏感性分析。
- P1：Holm/Bonferroni/FDR 校正与 `corrections` 字段；事后检验必须报校正 p 值。
- 报告「方法与局限」必须写明检验总数与校正策略（含「未校正」）。

### 7.3 相关不等于因果

- 措辞强制：相关/回归结果段落必须包含「不能推断因果」限定；横断面数据额外限定「无法判断方向与第三变量」。
- 禁用「影响」「导致」「作用」等因果动词描述相关结果（回归中亦不得称「因果效应」，只能称「预测作用/关联」）。
- 若用户目的写「A 对 B 的影响」，plan 需输出提示：横断面设计不支持因果推断，除非存在明确实验设计（前后测/随机分组）。
- 报告讨论章（用户撰写）平台不代写，AI 不得补写因果机制。

### 7.4 样本量不足与功效

- 每个均值比较/相关方法必须算 `d_min`（§2.2），低于推荐样本量时给 `W_SMALL_N`，d_min>0.8 时给 `W_LOW_POWER`。
- 报告必须写「本样本对小于 d_min 的效应不敏感」，不得把不显著解释为「无效应」。
- 小样本（每组 <10）时参数方法自动降级或明确标注；**禁止**用小样本 + 正态性检验的 p 值来「证明」可以放心用参数方法（见 AC-NORM 设计意图）。

### 7.5 AI 幻觉与学术诚信

| 风险 | 拦截 |
|---|---|
| 编造统计量/显著性 | 数字回查 L1/L2/L3（§6.4） |
| 编造方法或分析步骤 | method_id 封闭枚举 + selected 校验 |
| 编造参考文献 | **平台不生成任何文献条目**；参考文献章由用户填写，AI 输出中检测到文献格式（作者+年份+期刊）即拒绝 |
| 编造数据/样本 | 数字必须绑定 AST；n 必须等于 n_used |
| 把 AI 文本冒充人工分析 | 报告附录 C 记录 AI 使用；封面 AI 声明；教师端可查看 run 的 LLM 调用记录 |
| 抄袭/代写 | 平台定位为「计算 + 表述辅助」，讨论与结论需用户撰写；教师可见「AI 生成段落」标记 |

**学术诚信四条**（写入报告与产品文案）：
1. AI 只做方法建议与文字表述，研究设计、数据收集、结论判断由作者负责。
2. 所有统计量可复现（附录 B），不接受「AI 算的，不知道过程」。
3. 报告必须披露 AI 使用范围与人工修改点。
4. 不得将平台输出直接作为已发表成果的数据来源而不说明工具。

### 7.6 隐私与数据安全

- LLM 输入只含聚合值（n、均值、p 等），**不含原始行、姓名、学号**；即使数据被投毒也无法通过叙述泄露个体信息（k-匿名不适用于小样本，故彻底隔离）。
- 开放题文本不进入任何 LLM 提示（只给长度/非空数），防止提示注入与隐私泄露。
- 数据集归属与课程范围由 Spring 判定；教师只能查看授权课程内学生的报告；删除数据时级联删除 AST 与报告文件并留审计。
- 日志脱敏：不记录原始单元格、不记录完整 prompt 中的用户自由文本（只记 hash 与 token 数）。

### 7.7 可复现性风险

| 风险 | 对策 |
|---|---|
| 引擎/库版本变化导致数值微差 | 固定版本并写入 AST；升级需回归附录 A 金标准 |
| 模板修改导致报告文字变化 | 模板版本独立；报告哈希比对 |
| 用户改了数据但未重跑 | 数据集 sha256 绑定；AST 记录 input_sha256 |
| LLM 输出不可复现 | 固定 temperature=0.2 并记录；LLM 段落与模板段落明确区分；统计结论不依赖 LLM |
| 随机性（P1 bootstrap） | 记录 seed；MVP 无随机过程 |

### 7.8 其他常见误用（产品层提示）

| 误用 | 提示/处理 |
|---|---|
| Likert 总分当等距连续变量 | 允许但标 `W_LIKERT_CONTINUOUS`，局限中声明 |
| 有序变量当中文名义变量做卡方 | 允许，但提示「有序信息被丢弃」；若目的为关联，推荐 Spearman |
| 连续变量按中位数二分 | 默认拒绝，需二次确认 + 报告写明切割点 |
| 用 Cronbach's α 证明单维性 | 报告固定限定：α ≠ 单维性 |
| KMO 低仍强做 EFA | 不支持（MVP 无 EFA）；P1 中 KMO<0.5 阻断 |
| 缺失值当类别做卡方 | 默认禁止（除用户显式声明并标 W_MISSING_AS_CATEGORY） |
| 用「显著」描述描述统计 | 禁用词拦截 |
| 报告只报显著结果 | 完整性校验：所有 selected 步骤必须出现在报告 |

### 7.9 风险登记表

| # | 风险 | 影响 | 拦截层 | 残余风险 |
|---|---|---|---|---|
| R1 | 方法误用（类型/水平数） | 结论错误 | plan 硬资格 + 注册表 roles | 用户覆盖导致误用（已记录） |
| R2 | 假设未检/漏检 | 结论偏差 | AC-* 必检 + 报告假设表 | 大样本下非正态的稳健性争议 |
| R3 | LLM 编造数字 | 学术不端 | 数字回查 L1–L3 | 极端情况下句式正确但语义过度概括 |
| R4 | LLM 编造文献 | 学术不端 | 禁止生成 + 检测 | 用户在讨论章自行添加 |
| R5 | 多重比较膨胀 | 假阳性 | 提示 + 报告声明（MVP 不校正） | 用户忽略声明 |
| R6 | 小样本不显著被误读 | 错误结论 | d_min + 模板限定 | 用户自行解释 |
| R7 | 隐私泄露 | 合规 | LLM 只收聚合值 | 界面截图外泄（产品提示） |
| R8 | 版本漂移不可复现 | 无法答辩复现 | 版本锁定 + 哈希 | 部署环境差异 |
| R9 | 提示注入 | 越权/幻觉 | 自由文本隔离 + 无原始数据 | 模型被诱导输出废话（已被 schema 拦截） |
| R10 | 性能（大文件/多步骤） | 体验 | 异步 job + 行数上限 | 超大宽表（P1 抽样/列选择） |

---

## 8. 与 MathHub 的接口建议

### 8.1 职责矩阵（四段式）

| 环节 | Spring 业务 API | AI 服务（FastAPI，内网） | 前端 |
|---|---|---|---|
| 上传与落盘 | 鉴权、MIME/大小/扩展名校验、随机存储名、sha256、创建 dataset、课程归属 | 不参与 | 上传、进度、错误提示 |
| ① profile | 触发、持久化 `profile`、返回变量确认页数据 | 解析 CSV/Excel、类型推断、缺失识别、量表建议、生成 profile | 变量确认 UI（类型/角色/量表） |
| ② plan | 触发、持久化 plan、执行覆盖校验、审计 | 规则引擎 S0–S5 出候选 + LLM 契约 A + 校验 | 候选与理由展示、允许改选 |
| ③ compute | 触发、持久化 AST、锁定版本 | 确定性计算、AST 生成、自检 | 结果表格/图预览 |
| ④ narrate | 触发、持久化 narrative、记录 LLM 调用 | LLM 契约 B/C + 数字回查校验 | 展示、允许人工编辑（标记 AI/人工） |
| 报告 | 触发、保存 DOCX、哈希、下载授权 | 确定性渲染 DOCX（三线表） | 下载/预览 |
| 授权 | **唯一事实源**：数据集归属、课程范围、教师查看边界 | 不判定权限，只接受已授权的 dataset_ref | 按角色隐藏入口 |

### 8.2 内部端点（AI 服务，`/internal/analysis/*`，仅内网 + 服务密钥/mTLS）

| 端点 | 请求关键字段 | 响应关键字段 |
|---|---|---|
| `POST /internal/analysis/profile` | `dataset_ref{storage_key, sha256, file_name, mime, sheet, header_row}`、`options{max_rows, sentinel_values[], locale}`、`trace_id` | `profile{schema_version, dataset{...}, readiness}`、`warnings[]`、`elapsed_ms` |
| `POST /internal/analysis/plan` | `profile`（裁剪版或完整版）、`user_goal`、`constraints{max_methods, purpose_hint[], allow_nonparametric}`、`settings{alpha}`、`trace_id` | `plan{schema_version, candidates[], selected[], excluded[], llm{...}, status}`、`warnings[]` |
| `POST /internal/analysis/compute` | `profile_hash`、`plan`、`settings{alpha, alternative, missing, p_display, rounding}`、`trace_id` | `results[]`、`warnings[]`、`reproducibility{engine, method_versions}`、`elapsed_ms` |
| `POST /internal/analysis/narrate` | `results_ast`（仅数值与警告）、`style`、`scope{result_ids[], include_summary}`、`trace_id` | `narrative{sections[], summary, validation{level, attempts, failures}, fallback}`、`warnings[]` |
| `POST /internal/analysis/report` | `ast`、`narrative`、`template{name, version, p_style}`、`trace_id` | `report{storage_key, sha256, bytes, table_count, page_estimate}` |
| `GET /internal/health` | — | `{status, model, engine_version, queue_depth}` |

**字段级约定**

- 所有请求带 `trace_id`（Spring 生成），响应回传；便于日志串联。
- `profile_hash` / `ast_hash` 用于幂等与缓存：同一 `(dataset_sha256, engine_version, settings_hash)` 的 compute 结果直接复用。
- 响应 MUST 为 `{code, message, trace_id, details}` 形态的错误包（与业务 API 一致），成功时 `code="OK"` 且数据在 `data`。
- AI 服务不直连 MySQL；需要的数据由请求体传入或从共享存储按键读取（与现有 ingest 模式一致）。

### 8.3 业务 API（Spring，`/api/v1`）

| 端点 | 方法 | 说明 |
|---|---|---|
| `/analysis/datasets` | POST | multipart 上传（CSV/XLSX）；返回 `{datasetId, status:"profiling"}` |
| `/analysis/datasets/{id}` | GET | 返回 dataset + profile（含变量确认所需的推断与证据） |
| `/analysis/datasets/{id}/variables` | PUT | 确认/覆盖 type/role/量表/battery；返回新 `planVersion`；触发重新 profile |
| `/analysis/runs` | POST | `{datasetId, userGoal, options{alpha, maxMethods, pStyle}}` → `{runId, status}`（异步） |
| `/analysis/runs/{id}` | GET | `{status, stage, plan?, resultsSummary?, narrative?, warnings[]}` |
| `/analysis/runs/{id}/confirm-plan` | POST | `{planVersion, overrides[]}` → 202，进入 compute |
| `/analysis/runs/{id}/report` | POST | → `{reportId, downloadUrl, sha256}` |
| `/analysis/runs` | GET | 分页列表（page/size/sort） |
| `/analysis/datasets/{id}` | DELETE | 级联删除 AST/报告文件，留审计 |

**异步模式**：复用现有 `ingestion_jobs` 的轮询范式（不引入 Redis）；前端每 1–2 s 轮询 `GET /runs/{id}`，或 SSE（可选）。阶段依次为 `profiling → planning → awaiting_confirm → computing → narrating → rendering → completed / failed`。

### 8.4 错误码与 HTTP 映射

| code | HTTP | 说明 |
|---|---|---|
| `ANALYSIS_FILE_INVALID` | 400 | 文件格式/编码/表头错误 |
| `ANALYSIS_SHEET_NOT_FOUND` | 400 | sheet 不存在 |
| `ANALYSIS_TOO_MANY_ROWS/COLS` | 413 | 超出行/列上限 |
| `ANALYSIS_PROFILE_BLOCKED` | 422 | 无可用分析列（全 id/text/常量） |
| `ANALYSIS_VARIABLE_CONFIRM_REQUIRED` | 409 | 存在待确认变量（有序/量表） |
| `ANALYSIS_PLAN_BLOCKED` | 422 | `E_NO_CANDIDATE` |
| `ANALYSIS_ASSUMPTION_FAILED` | 422 | 硬假设失败且无降级路径 |
| `ANALYSIS_SMALL_SAMPLE` | 422 | 低于硬最小 n |
| `ANALYSIS_LLM_UNAVAILABLE` | 503 | 模型不可用（已模板降级时返回 200 + warning） |
| `ANALYSIS_LLM_INVALID_OUTPUT` | 502 | LLM 输出校验失败且降级失败 |
| `ANALYSIS_VERSION_MISMATCH` | 409 | plan/result 版本不一致，需重跑 |
| `ANALYSIS_FORBIDDEN` | 403 | 非数据集所有者/无课程权限 |
| `ANALYSIS_REPORT_NOT_READY` | 409 | 报告未生成完成 |

错误响应沿用 `{code, message, traceId, details}`；`details[]` 建议为 `{field, rule, message, suggestion}`。

### 8.5 持久化表建议（Flyway V6+，命名/约束对齐 V1 风格）

| 表 | 关键字段 | 说明 |
|---|---|---|
| `analysis_datasets` | id PK, owner_id FK, course_id FK NULL, resource_id FK NULL, original_name, sha256, row_count, column_count, storage_key, status, created_at | 数据集与源文件；软删除用 status |
| `analysis_variables` | dataset_id FK, col_key, name, label, type, role, type_source, confirm_required, meta_json, updated_at, PK(dataset_id, col_key) | 变量字典 + 用户覆盖 |
| `analysis_batteries` | battery_id PK, dataset_id FK, label, items_json, reverse_json, response_scale_json, aggregation, score_variable, source | 量表配置 |
| `analysis_runs` | id PK, dataset_id FK, owner_id FK, goal, status, stage, plan_version, plan_json JSON, result_json JSON, narrative_json JSON, engine_version, template_version, input_sha256, error_code, created_at, finished_at | AST 落地；JSON 列便于回放 |
| `analysis_run_events` | run_id FK, seq, stage, status, message, at, PK(run_id, seq) | 阶段事件（轮询/审计） |
| `analysis_reports` | id PK, run_id FK, storage_key, sha256, template_version, status, created_at | DOCX 产物 |

**约定**：InnoDB、utf8mb4、BIGINT 主键、UTC 时间；FK 默认 RESTRICT；删除数据集需显式级联（事务内删除报告文件 + 软删记录）；AST JSON 只存聚合值，不存原始行。

### 8.6 性能、限额与降级

| 项目 | 建议 |
|---|---|
| 文件限额 | CSV/XLSX ≤ 10 MB；行数 ≤ 20,000（MVP 推荐），≤ 50,000（硬上限）；列数 ≤ 200 |
| 响应目标 | 上传/profile 同步 ≤ 3 s（2000 行内）；run 创建 ≤ 300 ms；端到端（2000 行、4 步）≤ 20 s（含 LLM） |
| LLM 不可用 | plan 用规则 top-1，narrate 用模板，全部标 W_LLM_FALLBACK |
| 大文件 | P1：抽样预览 + 列选择；MVP 直接拒绝并提示 |
| 并发 | LLM 调用并发 1–2（显存约束），排队在 Spring 侧用 run 状态表达 |
| 超时 | profile 30 s、plan 25 s、compute 60 s、narrate 40 s、report 30 s；超时即失败并保留已完成阶段 |

### 8.7 与现有契约的一致性清单（评审用）

1. 路径前缀 `/api/v1`；内部服务 `/internal/*` 不暴露公网（与现有 ingest/retrieve/generate 一致）。
2. 错误结构 `{code, message, traceId, details}`；分页 `page,size,sort` / `items,total,page,size`。
3. 认证沿用服务端 Session + HttpOnly Cookie；写请求保留 CSRF（`X-XSRF-TOKEN`）；内部调用用服务密钥/mTLS。
4. 授权边界在 Spring：数据集归属、课程成员、教师仅看授权课程；AI 服务不自行判权（与 RAG 的 resource 白名单同构）。
5. 上传校验复用 resources 模块规则：MIME 白名单（text/csv、application/vnd.openxmlformats-officedocument.spreadsheetml.sheet）、随机存储名、路径隔离。
6. 审计写入 `audit_logs`：创建数据集、确认变量、确认 plan、导出报告、删除数据。
7. 不新增基础设施依赖：不引入 Redis/消息队列；异步用 run 状态轮询。
8. 不改动 V1–V5 迁移；新表走新 Flyway 版本，先文档后实现（遵循 AGENTS.md 工作流）。

### 8.8 落地分期（建议，不改变当前 Phase 11 交付）

| 阶段 | 内容 | 验收 |
|---|---|---|
| S0（本设计） | 本文档 + POC 金标准 + 提示词契约草案 | 评审通过 |
| S1 | profile + 变量确认 + M01/M02/M03/M05/M11 + 模板叙述 | 附录 A 金标准全通过 |
| S2 | 其余 MVP 方法 + LLM 契约 A/B + 数字回查 | 对抗样例 12/12 拦截 |
| S3 | Word 三线表报告 + 契约 C + 可复现信息 | 报告导出与哈希 |
| S4 | 教师视图 / 配额 / 审计完善 | 越权与审计测试 |
| P1 | 多元回归、EFA、Wilcoxon、Dunn、多重比较校正 | 单独立项 |

---

## 附录 A：合成数据集与金标准值（可复现）

### A.1 数据生成规则（POC 必须逐位复现）

| 项 | 规则 |
|---|---|
| 样本量 | n = 120 |
| 随机源 | mulberry32(seed=20241130)；正态用 Box–Muller（先 u 后 v，逐人逐变量按固定顺序消耗） |
| 性别 | 58 个「男」+ 62 个「女」，随机打乱 |
| 年级 | 40「大一」+ 42「大二」+ 38「大三」，随机打乱 |
| 潜变量 | z_i = 0.55 × N(0,1) + (女 ? 0.28 : −0.30) + (大三 ? 0.15 : 0) |
| 量表条目 | intended_j = clip(round(3 + 1.05 × z + 0.85 × N(0,1)), 1, 5)；a1–a4 存 intended，a5 存 6 − intended（反向条目） |
| 焦虑总分 | 5 条目反向计分后求和，范围 5–25 |
| 数学成绩 | round1(clip(80 − 5.5 × z + 7 × N(0,1) + 年级调整, 25, 99))；大一 +1.0、大三 −1.5；第 8、54 行置缺失 |
| 参赛经历 | 伯努利 P(是)=0.62（女）/0.44（男） |
| 缺失 | 仅 math_score 2 个缺失（1.7%） |

**注意**：生成顺序敏感——性别打乱、年级打乱、逐人生成潜变量与条目、逐人生成成绩、逐人伯努利，顺序错则数值全错。POC 建议把生成器与金标准值一起提交（task-4）。

### A.2 金标准值（独立计算核对）

| 指标 | 值 |
|---|---|
| 计数 | 男 58 / 女 62；大一 40 / 大二 42 / 大三 38；参赛 是 68 / 否 52 |
| 交叉表（性别 × 参赛） | 男 是 25、否 33；女 是 43、否 19；最小期望频数 25.133 |
| 条目均值（反向计分后） | a1 2.942、a2 2.983、a3 3.117、a4 2.917、a5 3.042 |
| 条目 SD | 1.071 / 1.021 / 1.039 / 1.104 / 1.072 |
| 焦虑总分 M / SD / 最小 / 最大 | 15.000 / 3.6369 / 7 / 24 |
| 焦虑总分 中位数 / Q1 / Q3 / IQR | 15.0 / 12.75 / 18.0 / 5.25 |
| 焦虑总分 偏度 / 峰度 / z_偏 / z_峰 | 0.0316 / −0.3700 / 0.14 / −0.84 |
| 数学成绩 n / M / SD / 最小 / 最大 | 118 / 79.898 / 7.360 / 61.2 / 97.1 |
| 数学成绩 中位数 / 偏度 / 峰度 | 80.3 / −0.0530 / −0.3867 |
| Cronbach's α | 0.7172 |
| CITC（a1–a5） | 0.4613 / 0.5089 / 0.4624 / 0.4986 / 0.4454 |
| 删除该项后 α | 0.6753 / 0.6569 / 0.6748 / 0.6601 / 0.6817 |
| KMO 总体 | 0.7841 |
| 条目 MSA | 0.7833 / 0.7738 / 0.7879 / 0.7717 / 0.8099 |
| 相关矩阵行列式 | 0.44047 |
| Bartlett χ²(10) / p | 95.520 / < 1e-30 |
| 独立 t：男 M(SD) / 女 M(SD) | 13.603 (3.459) / 16.306 (3.322) |
| 独立 t：t(118) / p | −4.3664 / 2.726e-5 |
| 独立 t：均值差 / SE / 95%CI | −2.703 / 0.6190 / [−3.916, −1.490] |
| 独立 t：d / g / d 的 95%CI | −0.7976 / −0.7926 / [−1.1696, −0.4256] |
| Levene F(1,118) / p | 0.00127 / 0.9716 |
| Welch t / df / p | −4.3605 / 116.652 / 2.813e-5 |
| 组中位数(IQR) | 男 14.0 (11–16)；女 16.0 (14–19) |
| Pearson r(n=118) / p | −0.30886 / 6.667e-4 |
| Pearson r 95%CI / r² | [−0.4637, −0.1357] / 0.09539 |
| Spearman ρ(118) / p / 95%CI | −0.28752 / 0.00159 / [−0.445, −0.113] |
| 一元回归 b0 / b1 / SE(b1) | 89.2722 / −0.62705 / 0.17929 |
| 回归 t / p / R² / adj R² | −3.4975 / 6.667e-4 / 0.09539 / 0.08759 |
| 回归 F(1,116) / DW | 12.232 / 1.70648 |
| 卡方 χ²(1) / p / φ | 8.4099 / 4.110e-5 / 0.2647 |
| 单样本 t（μ0=14.5） t(119) / p / d | 1.5060 / 0.1347 / 0.1375 |
| 功效：最小可检测 d（80%、α=.05 双尾） | 0.5156 |
| ANOVA F(2,117) / p / η² | 0.08174 / 0.9216 / 0.001395 |
| ANOVA 组均值 | 大一 15.175（40）；大二 14.976（42）；大三 14.842（38） |
| ANOVA Levene F(2,117) / p | 0.01068 / 0.9894 |

### A.3 POC 校验容差建议

| 类别 | 容差 |
|---|---|
| 计数、df、组样本量 | 必须精确相等 |
| 均值、SD、中位数、四分位数 | ±0.001 |
| α、KMO、Bartlett χ²、det R | ±0.002 |
| t、F、χ²、r、ρ、回归系数 | ±0.002 |
| p 值 | 相对误差 ≤0.5%（或绝对 ≤1e-6） |
| 效应量（d/g/η²/V/φ/ε²） | ±0.002 |
| Levene（不同中心与实现差异） | ±0.005 |
| 偏度/峰度（不同定义：g1/G1） | ±0.005（需在实现中固定用 G1/G2 定义） |

### A.4 回归测试集

1. **金标准回归**：A.2 全部指标；
2. **对抗样例**：§6.6 的 12 条必须全部被拦截；
3. **格式回归**：p<0.001 不出现 p=0.000；表注五要素齐全；星号与 p 一致；
4. **AST 不变量**：§4.1 六条；
5. **确定重算**：同一输入重算两次 AST 逐字节一致（除时间戳/ID）。

---

## 附录 B：术语与缩写

| 术语 | 含义 |
|---|---|
| p 值 | 原假设成立时观察到当前或更极端结果的概率；不是原假设为真的概率 |
| α（显著性水平） | 判定「显著」的阈值，默认 0.05 |
| 效应量 | 差异/关联大小，独立于样本量；d、η²、r、V、ε² 等 |
| 95%CI | 置信区间；报告均值差、r、d 时必报 |
| Levene 检验 | 方差齐性检验（默认中心=中位数） |
| Shapiro-Wilk / 偏峰度 z | 正态性检验；n≤50 用 SW，n>50 用 z |
| AC-* | 本文档定义的假设检查项编号（§2.1） |
| KMO / MSA | 取样适切性（总体/逐条目），判断是否适合因子分析 |
| Bartlett 球形检验 | 检验相关矩阵是否为单位阵 |
| CITC | 校正后题总相关（Corrected Item-Total Correlation） |
| VIF / tolerance | 多重共线性诊断（P1 多元回归） |
| Durbin-Watson | 残差自相关诊断，常用可接受区间 1.5–2.5 |
| listwise / pairwise | 缺失处理：整例删除 / 成对删除 |
| proration | 量表条目缺失时按已答条目均值补足（≤20% 缺失） |
| AST | 结果抽象语法树，本模块的 JSON 结果契约（§4） |
| NBC | 数字回查（Number Back-Check），LLM 叙述的三级校验（§6.4） |
| d_min | 最小可检测效应（给定 n、α、80% 功效） |
| plan_version | 选法计划版本；变量/方法变更即 +1 |
| fallback | LLM 失败后的确定性模板渲染 |

---

## 附录 C：待确认问题、交付清单与边界

### C.1 待确认问题（附默认建议，便于直接拍板）

| # | 问题 | 默认建议 | 影响 |
|---|---|---|---|
| Q1 | 是否支持 Excel 多 sheet？ | MVP 只读第一个 sheet，要求用户指定；P1 支持选择 | profile/compute 接口字段 |
| Q2 | CSV 编码（GBK/UTF-8）与分隔符自动识别？ | 自动嗅探 + 用户可覆盖；UTF-8 优先 | 上传解析 |
| Q3 | 缺失哨兵默认列表是否包含 99/999？ | 不默认包含，仅提示；用户确认后生效 | 缺失策略与结果正确性 |
| Q4 | 量表自动检测是否进入 MVP？ | 只做「建议 + 必须确认」，不自动计分 | 变量确认 UI 与 plan |
| Q5 | 有序变量未确认时是否阻断分析？ | 不阻断，按名义处理 + 警告；报告中声明 | 类型体系 |
| Q6 | 教师能否查看学生报告与 AST？ | 仅授权课程内可见；需审计 | 授权与隐私 |
| Q7 | 行数/文件大小上限（20k 行 / 10MB）是否合适？ | 是；P1 增大并支持抽样 | 性能与错误码 |
| Q8 | LLM 型号锁定哪一个 Qwen 量化版本？ | 由部署实测后锁定，写入 `reproducibility.llm.model` | 可复现与提示词调优 |
| Q9 | Word 模板是否需按学校定制（封面/字体）？ | 模板参数化，默认国内毕设通用值（§5.1） | 报告渲染 |
| Q10 | 报告是否必须有英文摘要？ | MVP 不做；P1 提供中英双语 | 报告结构 |
| Q11 | 是否允许用户编辑 AI 生成段落？ | 允许，编辑后标记 `edited_by=user`，数字回查重跑 | 学术诚信与审计 |
| Q12 | 多重比较校正是否进 MVP？ | 不进；只提示 + 报告声明；P1 提供 Holm/Bonferroni/FDR | 统计正确性 |

### C.2 交付物清单

| 交付物 | 位置 | 责任 |
|---|---|---|
| 本文档（方法矩阵/资格/契约/提示词/接口） | `docs/analysis/research/stat-method-matrix.md` | task-3 |
| 现有 AI 链路与集成点勘察 | `docs/analysis/research/repo-integration.md` | task-1 |
| 竞品功能逆向（SPSSPRO/SPSSAU 等） | `docs/analysis/research/spss-ai-recon.md` | task-2 |
| 可运行 POC（CSV → 统计 → Word 三线表） | `prototype/ai-analysis-poc` | task-4 |
| 金标准回归值（附录 A.2） | 本文档 + POC 测试 | task-3 / task-4 |

### C.3 与仓库现行阶段的边界

- 本文档是**研究/设计产物**，不改变 [MathHub-实施文档.md](../../MathHub-实施文档.md) 的模块边界、数据库主键约定与 Spring 授权原则；不修改 V1–V5 迁移与现有代码。
- 正式落地需按 AGENTS.md 的「一个阶段一交付」原则新开 Phase，先更新实施文档（API/表结构/页面），再实现；本文档 §8 的端点与表名属于**建议**，需与 task-1 的勘察结论对齐后定稿。
- 不新增基础设施依赖：异步沿用轮询、向量/模型沿用 Ollama，报告渲染在现有 Java 或 Python 侧完成（需评估 license）。

### C.4 变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| 0.1.0 | 2026-11-30 | 初稿：13 个 MVP 方法、资格矩阵、AST 契约、Word 三线表、A/B/C 提示词契约、数字回查、护栏与接口建议 |

---

## 附录 D：需求条目 → 章节映射（自检）

| 需求条目 | 覆盖章节 |
|---|---|
| 1) 变量类型体系（7 类 + 识别规则 + 唯一值比例/数据类型/用户覆盖 + 缺失策略） | §1.1–§1.7 |
| 2) 方法注册表（MVP ≥10：13 个；含适用条件/假设检查/角色/输出/解读模板/失败降级） | §2.0–§2.7 |
| 3) 方法选择资格矩阵（类型组合 × 目的 → 候选；样本量/分组阈值；LLM 只推荐不发明） | §3.1–§3.6 |
| 4) 结果 JSON AST（dataset/profile、analysis_plan、results[]、narrative、reproducibility + 完整示例） | §4.1–§4.8（示例已通过 JSON.parse 与不变量校验） |
| 5) Word 报告结构（封面/概况/方法/三线表/结论/局限/附录变量字典/可复现 + 三线表与表注规范） | §5.1–§5.8 |
| 6) LLM 提示词契约（A/B/C：系统提示 + 用户模板 + schema + 校验重试 + 数字回查） | §6.0–§6.6 |
| 7) 护栏与风险（p 值误读、多重比较、相关≠因果、样本量、幻觉、学术诚信） | §7.1–§7.9 |
| 8) 与 MathHub 接口（四段式 profile/plan/compute/narrate；Spring 授权与持久化；请求/响应字段） | §8.1–§8.8 |
| 数值示例真实性（真实计算或明确标注示例） | 全文标【真实】/示例；附录 A 金标准 |

---

*文档结束。任何实现若与本文档冲突，以本文档的契约章节（§2–§6）为准；数值以附录 A.2 为准。*
