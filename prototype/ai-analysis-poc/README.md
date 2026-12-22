# MathHub AI 智能数据分析 POC

> 最小验证原型：CSV / XLSX 问卷数据 → 变量识别与数据概况 → 确定性统计分析 → result.json + 中文 Word 三线表报告。

本目录是**自包含、可运行、可展示**的 POC，所有代码与样例数据均在 `prototype/ai-analysis-poc/` 内，不修改仓库其他模块，也不依赖 scipy / statsmodels / LLM 才能出结果。LLM 仅预留结论润色钩子，统计数值始终由确定性引擎计算。

---

## 1. 目标与边界

**已实现（MVP）**

| 能力 | 实现 |
| --- | --- |
| 数据读取 | CSV（自动识别 UTF-8 / GB18030 / GBK 编码）、XLSX（多 sheet 选择）、中文列名、缺失值处理、数值列自动转换 |
| 变量识别 | 连续 / 名义 / 有序 / ID / 文本，自动推断角色（分组、量表题、数值、标识、文本），支持 options 显式覆盖 |
| 数据概况 | N、缺失、唯一值、均值/标准差/四分位数/偏度、频数分布、样本量与适用性警告 |
| 描述统计与频数 | 连续变量描述统计 + 分类变量频数表 |
| 信度 | Cronbach's alpha、项总计统计（校正项总相关、删除后 alpha） |
| 效度前置检验 | KMO（含单项 MSA）+ Bartlett 球形检验 |
| 差异检验 | 独立样本 t（Levene + Welch）、配对 t、单因素 ANOVA、Mann-Whitney U、Kruskal-Wallis H |
| 关联检验 | 卡方独立性（含期望频数警告、Cramér's V）、Pearson / Spearman 相关 |
| 回归 | 一元 / 多元 OLS（B、SE、t、p、95%CI、标准化 β、VIF、R²、调整 R²、F、p；分类预测变量自动哑变量化） |
| 正态性 | Shapiro-Wilk（Royston AS R94，3 ≤ n ≤ 5000，纯 Python 实现） |
| 输出 | `out/sample-result.json`（版本化契约）+ `out/sample-report.docx`（中文三线表报告） |
| 服务化 | `analysis/router.py` FastAPI APIRouter + `server.py` 独立演示服务 |
| 工程质量 | 纯 Python unittest 89 项（新增 parser-only 惰性导入回归），覆盖分布函数、各统计方法、加载/报告/路由/CLI |

**明确不在 POC 范围**：探索性因子分析（EFA）、中介/调节、多层模型、生存分析、复杂抽样加权、多表关联、因果推断、自动变量筛选；这些是生产版扩展方向，见第 12 节。

---

## 2. 目录结构

```
prototype/ai-analysis-poc/
├─ analysis/                  # 核心包（无 scipy 依赖）
│  ├─ distributions.py        # 正态/t/F/卡方/不完全贝塔/伽马 + Shapiro-Wilk
│  ├─ data_loader.py          # CSV/XLSX 读取、缺失值、SHA-256
│  ├─ profiling.py            # 变量类型/角色识别、数据概况、警告
│  ├─ formatting.py           # p 值、星号、三线表契约
│  ├─ planner.py              # profile → plan（显式/自动）
│  ├─ stat_methods.py         # 确定性统计方法实现
│  ├─ engine.py               # plan → compute → result 文档
│  ├─ report.py               # result 文档 → Word（三线表、表题表注、附录）
│  ├─ llm.py                  # LLM 结论钩子（默认离线回退模板）
│  ├─ demo.py                 # 样例问卷的演示分析计划
│  ├─ router.py               # FastAPI APIRouter
│  └─ __main__.py             # CLI：demo / run
├─ data/sample_questionnaire.csv   # 176 行样例问卷（固定种子生成）
├─ examples/options-demo.json      # 与 demo 等价的选项文件
├─ scripts/
│  ├─ make_sample_data.py          # 可复现的数据生成脚本
│  └─ validate_against_scipy.py    # 开发期 scipy 交叉校验（可选）
├─ tests/                     # unittest：89 项
├─ out/
│  ├─ sample-report.docx      # 真实交付的 Word 报告
│  └─ sample-result.json      # 真实交付的结果 JSON
├─ server.py                  # FastAPI 独立演示服务
├─ requirements.txt
└─ README.md
```

---

## 3. 环境与安装

- Python 3.10+；本 POC 在 **Python 3.12.14 / numpy 2.3.5 / pandas 3.0.1 / python-docx 1.2.0** 上验证通过。
- 运行依赖：numpy、pandas、python-docx、openpyxl（见 `requirements.txt`）。
- 可选依赖：FastAPI / uvicorn / python-multipart / httpx（服务化演示与路由测试）。
- 可选开发依赖：scipy（仅用于 `scripts/validate_against_scipy.py` 交叉校验，运行期不需要）。

```powershell
cd prototype/ai-analysis-poc

# 用本机 Python 解释器（Python 3.10+）
python -m pip install -r requirements.txt
```

> 若不需要 FastAPI 演示，仅运行 `python -m analysis demo` 时，numpy/pandas/python-docx/openpyxl 四项即可。

---

## 4. 快速开始

### 4.1 生成演示报告（必需）

```powershell
python -m analysis demo
```

生成并覆盖：

- `out/sample-result.json`：完整结果文档（schema 见第 8 节）
- `out/sample-report.docx`：中文 Word 报告（标题、数据概况、方法、13 个分析 + 24 张三线表、结论、局限、变量字典、可复现信息）

### 4.2 对任意 CSV / XLSX 运行

```powershell
# 自动计划（依据数据概况选择可用分析）
python -m analysis run --input data/sample_questionnaire.csv --out out/report.docx --json out/result.json

# 使用显式分析计划（推荐；--options 见 examples/options-demo.json）
python -m analysis run --input data/sample_questionnaire.csv --options examples/options-demo.json --out out/report.docx --json out/result.json

# 指定 Excel 工作表（名称或 0 基索引）
python -m analysis run --input data/survey.xlsx --sheet "问卷数据" --out out/report.docx --json out/result.json
```

### 4.3 运行测试（交付前必须通过）

```powershell
python -m unittest discover -s tests
```

最近一次实际运行结果：**Ran 89 tests ... OK（约 6 秒）**。测试覆盖：

- 分布函数：t/F/卡方临界值、正态分位数、不完全贝塔/伽马恒等式、Shapiro-Wilk（与 scipy 参考值逐位对比）
- 信度 / KMO / Bartlett
- 独立样本 t（含 Welch）、配对 t、ANOVA
- Mann-Whitney U、Kruskal-Wallis H（含结校正）
- 卡方（含期望频数警告）
- Pearson / Spearman 相关
- 一元/多元 OLS（含手算值、哑变量、VIF 警告）
- 数据加载（CSV 编码/缺失/数值转换、XLSX 多 sheet）、变量识别
- Word 报告 smoke（可打开、三线表、表题表注、星号、字体、附录 SHA-256）
- 引擎契约、自动计划、确定性复算
- FastAPI 路由（鉴权、profile、run、report base64、错误码）
- CLI（demo、run、错误退出码）

---

## 5. 架构：profile → plan → compute → report

```
输入文件（CSV/XLSX）
   │  data_loader：编码/分隔符识别、缺失值、SHA-256
   ▼
DataFrame
   │  profiling：变量类型/角色、描述统计、样本适用性警告
   ▼
profile ──► planner：显式 options.analyses 或自动启发式
   │
   ▼
plan（方法、变量、选择依据）
   │  engine + stat_methods：确定性统计计算（p 值来自自实现分布函数）
   ▼
result 文档（result.json：meta/dataset/plan/results/summary/reproducibility）
   │  report：python-docx 三线表 + 模板结论（可注入 LLM 结论钩子）
   ▼
Word 报告（report.docx），数值与 result.json 完全一致
```

模块职责：

- **profile**：`data_loader.py` + `profiling.py`，只做读取与识别，不做推断。
- **plan**：`planner.py`，把「数据类型 + 用户选项」翻译成方法清单；显式计划优先，缺失时自动计划。
- **compute**：`engine.py` 调度 `stat_methods.py`，全部确定性、无随机性；LLM 不参与数值计算。
- **report**：`report.py` 只消费 result 文档，不重新计算统计量，保证 JSON 与 Word 一致。
- **llm.py**：`ConclusionProvider` 钩子；默认 `TemplateProvider`（返回 None → 使用模板结论），接入 LLM 时只允许替换文字，禁止改数值。

---

## 6. 支持的分析方法与 options

方法代码（用于 `options.analyses[].method`，同时支持中文别名如 `anova`、`ttest`、`chi2`、`regression`）：

| method | 说明 | 必填参数 |
| --- | --- | --- |
| `descriptives` | 描述统计 + 频数 | `numeric` / `categorical`（可省略，默认自动选列） |
| `reliability` | Cronbach's alpha + 项总计 | 默认使用 `options.scales` |
| `kmo_bartlett` | KMO + Bartlett（+ 单项 MSA） | `items` 或 `options.scales` |
| `normality` | Shapiro-Wilk | `variables`（默认全部连续变量） |
| `independent_t_test` | 独立样本 t 检验 | `group`、`outcome` |
| `paired_t_test` | 配对样本 t 检验 | `var1`、`var2` |
| `one_way_anova` | 单因素 ANOVA | `factor`、`outcome` |
| `mann_whitney` | Mann-Whitney U | `group`、`outcome` |
| `kruskal_wallis` | Kruskal-Wallis H | `factor`、`outcome` |
| `chi_square` | 卡方独立性 | `row`、`column` |
| `correlation` | Pearson / Spearman | `pairs` 或 `variables`；`methods` |
| `ols_simple` / `ols_multiple` | 一元 / 多元 OLS | `dependent`、`predictors` |

常用全局选项：

```json
{
  "sheet": "问卷数据",
  "missing_values": ["", "NA", "缺失", "-"],
  "scales": [{"name": "学习动机", "items": ["Q1", "Q2", "Q3", "Q4"]}],
  "variable_types": {"年级": "ordinal", "建议": "text"},
  "roles": {"建议": "text"},
  "level_orders": {"年级": ["大一", "大二", "大三", "大四"]},
  "analyses": [{"method": "independent_t_test", "group": "性别", "outcome": "成绩"}],
  "render_docx": false
}
```

---

## 7. Word 报告规范

- **结构**：标题页 → 一、数据概况（含数据质量/适用性提示）→ 二、分析方法 → 三、分析结果（13 个分析）→ 四、结论与建议 → 五、研究局限 → 附录 A 变量字典 → 附录 B 可复现信息。
- **三线表**：仅保留顶线（1.5pt）、表头下线（0.75pt）、底线（1.5pt），无竖线与内部横线；表头行跨页重复（`tblHeader`），行不跨页（`cantSplit`）。
- **表题在上、表注在下**；表注含显著性规则与统计口径；p 值统一格式：`<0.001` / `0.012`，并附 `***/**/*` 星号。
- **字体**：正文中文宋体（`w:eastAsia="宋体"`）+ 西文 Times New Roman；标题中文黑体；表格 8–9pt。
- **可复现信息**：输入文件名、SHA-256、文件大小、生成时间、工具/结果 schema 版本、Python/NumPy/pandas 版本、分析计划来源与数量、复现命令。
- **结论**：每个分析后为模板生成的「结论：」，可在 `build_report(..., provider=...)` 注入 LLM 结论；若 provider 失败/未配置，自动回退模板。

---

## 8. result.json 契约（`mathhub.analysis.result/1.0`）

### 8.1 顶层字段

| 字段 | 说明 |
| --- | --- |
| `schema_version` | 固定 `"mathhub.analysis.result/1.0"`，破坏性变更时升级 |
| `meta` | `generated_at`、`tool`（name/version）、`engine`、`input`（filename/sha256/size_bytes/sheet/sheet_names/encoding/delimiter/n_rows/n_columns）、`options`、`warnings` |
| `dataset` | `n_rows`、`n_columns`、`n_complete_rows`、`missing_cells`、`missing_rate`、`counts`（各类型数量）、`variables`、`warnings` |
| `plan` | `source`（`explicit` / `auto`）、`items`（id/method/method_label/title/variables/rationale） |
| `results` | 分析结果数组，见 8.2 |
| `summary` | `title`、`n_analyses`、`n_tables`、`significant_findings`（自然语言摘要） |
| `report` | 报告标题/副标题/机构/作者/章节列表 |
| `reproducibility` | `input_sha256`、`input_filename`、`input_size_bytes`、`generated_at`、`tool_version`、`schema_version`、`python_version`、`numpy_version`、`pandas_version`、`deterministic` |
| `limitations` | 静态 + 动态局限清单（数组） |

`dataset.variables[]` 字段：`name`、`label`、`type`（continuous/nominal/ordinal/id/text）、`type_label`、`role`、`role_label`、`n_valid`、`n_missing`、`missing_rate`、`unique`、`declared`、`stats`（连续/有序变量）、`levels`（分类变量）、`warnings`。

### 8.2 results[] 字段

| 字段 | 说明 |
| --- | --- |
| `id` / `method` / `method_label` / `title` | 分析编号、方法代码、中文名、标题 |
| `variables` | 参与的变量名 |
| `n` | 本分析使用的有效样本量 |
| `statistics` | 方法相关的原始数值（完整精度，便于二次消费） |
| `tables` | 三线表数组：`number`、`caption`、`columns`、`rows`（字符串矩阵）、`note` |
| `conclusion` | 模板生成的中文结论 |
| `method_description` / `plan_rationale` | 方法说明与选择依据 |
| `assumption_note` | 假设检查补充说明（可选） |
| `warnings` | 方差齐性/正态性/期望频数/样本量等假设警告 |

`statistics` 关键约定：t 检验同时给出 `student_t/student_df/student_p` 与 `welch_t/welch_df/welch_p`，`used` 指明实际采用方案；回归 `coefficients[]` 每项含 `term/B/se/t/p/ci95/standardized_beta/vif`；相关 `pairs[]` 含 `n/pearson_r/pearson_p/pearson_ci95/spearman_rho/spearman_p`。

可直接查看交付物 `out/sample-result.json` 的完整实例。

```
{
  "schema_version": "mathhub.analysis.result/1.0",
  "dataset": { "n_rows": 176, "n_columns": 21, "missing_rate": 0.039, "counts": { "continuous": 7, "nominal": 3, "ordinal": 9, "id": 1, "text": 1 } },
  "plan": { "source": "explicit", "items": [ "13 项分析" ] },
  "results": [ "13 个方法结果；共 24 张三线表" ],
  "summary": { "n_analyses": 13, "n_tables": 24, "significant_findings": [ "Cronbach's α=0.805 / 0.798", "KMO=0.796，Bartlett p<0.001", "性别×成绩 t 检验 p<0.001", "专业×满意度 ANOVA p<0.001", "多元回归 R²=0.466，F 检验 p<0.001" ] },
  "reproducibility": { "input_sha256": "2fc26ee1…b4902", "deterministic": true },
  "limitations": [ "无 EFA/中介", "仅单表", "未做多重比较校正", "相关不等于因果" ]
}
```

---

## 9. FastAPI 适配层

### 9.1 本地演示服务

```powershell
# 1) 设置内部密钥（与 ai-service 保持一致的环境变量名）
$env:AI_INTERNAL_KEY = "demo-internal-key"

# 2) 启动（默认 127.0.0.1:8011）
python server.py

# 3) 调用 profile（PowerShell 单行命令）
$options = '{"scales":[{"name":"学习动机","items":["Q1","Q2","Q3","Q4"]}]}'
curl.exe -X POST http://127.0.0.1:8011/internal/analysis/profile -H "X-MathHub-Internal-Key: demo-internal-key" -F "file=@data/sample_questionnaire.csv" -F "options=$options"

# 4) 调用完整分析，并要求同时返回 Word（base64）
$options = '{"analyses":[{"method":"independent_t_test","group":"性别","outcome":"成绩"}],"render_docx":true}'
curl.exe -X POST http://127.0.0.1:8011/internal/analysis/run -H "X-MathHub-Internal-Key: demo-internal-key" -F "file=@data/sample_questionnaire.csv" -F "options=$options"
```

端点：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/internal/analysis/profile` | multipart `file` + `options`（JSON 字符串），只返回数据概况 |
| POST | `/internal/analysis/run` | 同上；执行全部分析，返回 `result`；`options.render_docx=true` 时额外返回 `report.content_base64` |
| GET | `/internal/analysis/methods` | 可用方法清单（便于前端渲染） |

鉴权：与现有 ai-service 完全一致的简单函数——环境变量 `AI_INTERNAL_KEY` 与请求头 `X-MathHub-Internal-Key` 常量时间比较（`hmac.compare_digest`）；未配置密钥或头不匹配返回 401。上传大小由 `AI_ANALYSIS_MAX_BYTES` 控制（默认 20MB）。业务授权仍由 Spring 层负责，本 router 只应部署在内部网络。

### 9.2 并入 ai-service/app/main.py 的 10 行改法

1. 把本目录的 `analysis/` 复制到 `ai-service/app/analysis/`（保持包内相对导入即可）；
2. 在 `ai-service/requirements.txt` 增加：`numpy>=1.24`、`pandas>=2.0`、`openpyxl>=3.1`（fastapi/python-multipart/python-docx 已存在）；
   **不要**修改 `requirements-parser.txt`——该文件用于 parser-only 测试，不应引入数值依赖；
3. 在 `ai-service/app/main.py` 顶部与 app 初始化处各加一行（`require_service_key` 为现有函数）：

```python
# ai-service/app/main.py
from app.analysis.router import router as analysis_router   # +1

app = FastAPI(title="MathHub AI document service", version="0.1.0")
app.include_router(analysis_router,
                   dependencies=[Depends(require_service_key)])   # +2
```

4. 部署环境设置 `AI_INTERNAL_KEY`（沿用现有值）和可选 `AI_ANALYSIS_MAX_BYTES`；
5. Spring 侧新增受授权保护的转发端点，带 `X-MathHub-Internal-Key` 调用上述接口，并保存 `result.json` 与分析审计记录。

> 顶层禁止 import 数值依赖：`analysis/__init__.py` 与 `analysis/router.py` 只 import 标准库 / FastAPI；`numpy`、`pandas`、`engine`、`profiling`、`report`、`stat_methods`、`data_loader` 全部延迟到 handler 首次请求时导入。因此 `ai-service/tests/test_parser.py` 的 `from app.main import app`（parser-only 环境）不会因缺少 numpy/pandas 而失败；**禁止**在 `main.py` 或 `analysis` 包顶层 import 上述数值模块。router 已带路由级鉴权，include 时再叠加 `require_service_key` 属幂等双重校验。
>
> 不需要修改现有 `/internal/parse`、`/internal/retrieve`、`/internal/generate`；新增 router 与旧接口互不影响。

---

## 10. 样例数据与演示效应

- `data/sample_questionnaire.csv`：**176 行 × 21 列**，UTF-8-SIG（Excel 直接打开无乱码），固定随机种子 `20241130`，由 `scripts/make_sample_data.py` 可复现生成。
- 变量：`编号`（ID）、`性别`、`年级`（有序）、`专业`（4 类）、`Q1–Q8`（两个维度各 4 题 Likert 1–5）、`学习动机得分`、`学习策略得分`、`每周学习时长`（右偏）、`前测成绩`、`后测成绩`、`成绩`、`满意度`（1–10）、`是否使用AI`、`建议`（长文本、缺失 81.8%）。
- 构造的演示效应（均为主演示分析）：

| 分析 | 结果（样例数据） |
| --- | --- |
| 学习动机 / 学习策略量表 Cronbach's α | 0.805 / 0.798 |
| KMO + Bartlett（Q1–Q8） | KMO=0.796，p<0.001 |
| 性别 × 成绩（独立样本 t） | p<0.001（Levene p>0.05，采用 Student t） |
| 前测 → 后测（配对 t） | p<0.001 |
| 专业 × 满意度（ANOVA） | p<0.001，η²≈0.24 |
| 性别 × 满意度（Mann-Whitney U） | p=0.005 |
| 年级 × 每周学习时长（Kruskal-Wallis） | p<0.001 |
| 年级 × 是否使用AI（卡方） | p<0.001 |
| 成绩 ~ 学习动机（简单回归） | R²≈0.21，p<0.001 |
| 成绩 ~ 动机 + 策略 + 时长 + 性别（多元回归） | R²≈0.466，调整 R²≈0.454，F 检验 p<0.001 |

> 数据为教学演示用模拟数据，不代表真实调查结论。

---

## 11. 可复现性

- 每次运行都会记录输入文件 SHA-256、大小、生成时间、工具版本、Python/NumPy/pandas 版本与结果 schema 版本。
- 统计计算无随机性：同一输入 + 同一 options 必得同一 `results`（测试 `test_deterministic_results` 覆盖）。
- 报告与 JSON 来自同一 result 文档，数值一致；附录 B 记录复现命令。
- 可复现命令：

```powershell
python -m analysis run --input data/sample_questionnaire.csv --options examples/options-demo.json --out out/sample-report.docx --json out/sample-result.json
```

- 开发期交叉校验（可选，需 scipy）：`python scripts/validate_against_scipy.py`，对正态/t/F/卡方/贝塔/伽马/Shapiro-Wilk 与 scipy 逐项比较，相对误差 < 1e-9 量级（见脚本输出）。

---

## 12. 已知局限与生产化映射

### 12.1 与生产 scipy / statsmodels 实现的差异

| 项目 | 本 POC 实现 | scipy / statsmodels 生产实现 | 影响 |
| --- | --- | --- | --- |
| 分布函数 | 自实现正则化不完全贝塔/伽马、Acklam 逆正态 | scipy.special / scipy.stats | 与 scipy 交叉校验相对误差 ≤1e-9；极端尾部（p<1e-12）精度略低 |
| Levene 检验 | 基于均值绝对离差（SPSS 默认口径） | scipy 默认基于中位数（Brown-Forsythe），center="mean" 时一致 | 两种口径 p 值可能不同，报告注明采用均值口径 |
| Mann-Whitney / Kruskal-Wallis | 带结校正的正态/卡方近似 | scipy 小样本默认精确 p 值 | 小样本且无结时 p 值可能有差异，结果页已提示 |
| Spearman p 值 | t 近似（与 scipy 一致） | 同左 | 无差异 |
| 回归 | 标准 OLS（普通标准误） | statsmodels OLS 同设定一致 | 不提供 HC1/聚类稳健标准误 |
| Shapiro-Wilk | Royston AS R94，3≤n≤5000 | scipy.stats.shapiro | n>5000 时跳过并标注 |
| 高级方法 | 无 EFA/CFA/中介/调节/多层模型 | semopy/lavaan/statsmodels | 生产结论需用专业库复核 |

> 关键数值已用 scipy 交叉校验（scripts/validate_against_scipy.py）；若用于正式研究/出版，建议以 scipy、statsmodels 或 R 复核。

### 12.2 POC 局限

**POC 局限（报告「五、研究局限」中同样列出）**

1. 无 scipy/statsmodels：分布与 Shapiro-Wilk 为自实现并已与 scipy 交叉校验；生产建议以成熟库复核关键结论。
2. 无 EFA / CFA / 中介 / 调节 / 多层模型 / 生存分析；信效度仅覆盖 α、KMO、Bartlett。
3. 仅单表（CSV 或 XLSX 单 sheet），不支持多表关联、多文件合并、复杂抽样加权。
4. 差异检验未做事后多重比较（Tukey/LSD），相关/回归未做 FDR 校正。
5. 缺失值按分析内可用样本处理（t/ANOVA 用 listwise，相关用 pairwise），未做多重插补。
6. 横断面观察数据只能说明关联，不能推断因果。
7. 报告文字为模板生成；LLM 接入后必须人工复核，且只能改文字、不能改数值。

**生产化映射**

| POC 组件 | 生产化落点 |
| --- | --- |
| `analysis/` 包 | 并入 `ai-service/app/analysis/`，作为内部模块；FastAPI router 挂在 ai-service |
| `result.json` 契约 | 作为前后端/报告服务的稳定契约（版本号 `schema_version`），Spring 保存快照与审计 |
| `report.py` | 可替换为统一报告模板服务（学校/期刊格式），保留三线表与表注规范 |
| `llm.py` | 复用 ai-service 现有 Ollama/生成接口，加「只改文字、数值白名单校验」防护栏 |
| 授权 | 继续由 Spring 统一鉴权，ai-service 仅校验内部 key；不直接暴露公网 |
| 可观测性 | 记录输入哈希、options、耗时、警告数量、失败原因，便于复现与审计 |

---

## 13. 安全与合规提示

- 问卷数据常含个人信息：生产环境应做字段级脱敏/加密存储，报告不展示可识别个体信息。
- `server.py` 仅为本地演示，生产部署需置于内网、加网关限流与审计。
- 内部密钥 `AI_INTERNAL_KEY` 不写入仓库（使用环境变量），本 POC 不含任何真实密钥。

---

## 14. 交付物清单

| 路径 | 说明 |
| --- | --- |
| `out/sample-report.docx` | 真实生成的 Word 报告（可用 Microsoft Word 打开；三线表、宋体/Times New Roman、表题表注、附录、SHA-256） |
| `out/sample-result.json` | 真实生成的 result.json（13 个分析、24 张三线表、完整结果契约） |
| `analysis/` | 可复用核心包（CLI / FastAPI 共用） |
| `tests/` | 89 项 unittest（含惰性导入回归） |
| `README.md` | 本文件 |
