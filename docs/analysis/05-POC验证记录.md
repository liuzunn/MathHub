# POC 验证记录：可运行数据分析原型

| 项 | 内容 |
|---|---|
| 验证对象 | `prototype/ai-analysis-poc/`（独立原型，不进入生产构建） |
| 验证日期 | 2026-11-30 |
| 运行环境 | Windows 11；Python 3.12.14；numpy 2.3.5；pandas 3.0.1；python-docx 1.2.0；openpyxl；FastAPI/uvicorn/httpx（可选服务化） |
| 目的 | 证明「CSV/XLSX → 确定性统计 → AI 解读钩子 → Word 三线表报告」在 MathHub 技术栈内可落地，并为生产实现提供金标准与集成注意 |
| 结论 | **通过**：89 项 unittest 全绿；demo 生成 13 个分析、24 张三线表；报告可打开、无空白页；关键统计量与 scipy 交叉校验一致（≤1e-9） |

## 1. 复现命令与结果

```powershell
cd prototype/ai-analysis-poc
python -m unittest discover -s tests        # Ran 89 tests - OK（约 6.2 s）
python -m analysis demo                     # 生成 out/sample-report.docx + out/sample-result.json
python -m analysis run --input data/sample_questionnaire.csv --out out/report.docx --json out/result.json
```

| 检查项 | 结果 |
|---|---|
| 单元测试 | **89 passed / 0 failed**（6.2 s）：分布函数、α/KMO/Bartlett、t/配对 t/ANOVA、MW/KW、卡方、Pearson/Spearman、OLS、Word/JSON、路由、CLI、parser-only 惰性导入回归 |
| demo | 成功：N=176、21 变量、13 个分析、24 张三线表 |
| 样例数据 | `data/sample_questionnaire.csv`，176×21，种子 20241130，SHA-256 `2FC26EE13A4CEF9630504511A70AB7FE7239AA4A159146C3FCF54C625F9B4902` |
| 结果 JSON | `out/sample-result.json`，93,399 B，SHA-256 `BA9D6E9D9BCFADC91B70931F449528A9E6D395C6EF64E25204E4134696E99649` |
| Word 报告 | `out/sample-report.docx`，54,457 B，SHA-256 `C1A42AFC4D4CC75B4B3027881141151F59DB1637E2D32EF65E8D0629DF9523CA`；26 张表 |
| 报告页数 | Word COM 复核 13 页；LibreOffice/office_render 渲染 16 页（字体替换差异）。第 3 页起均为表格/正文，**无「一两行 + 大段空白」页**（修复前存在，已删除「三、分析结果」前的强制分页） |
| 视觉检查 | 三线表（无竖线）、表题/表注、p 值与星号、宋体+Times New Roman、附录变量字典与 SHA-256 均正常（见渲染截图/报告） |

## 2. 结果 JSON 契约（POC 版）

顶层键：`schema_version / meta / dataset / plan / results / summary / report / reproducibility / limitations`；`results` 13 项、`tables` 24 张、`dataset.variables` 21 个；数值与报告来自同一 JSON（`test_deterministic_results` 覆盖确定性复算）。

POC 方法 ID 与生产注册表的映射：

| POC method | 生产 method_id | 说明 |
|---|---|---|
| `descriptives` | `desc.freq` | 描述统计 + 频数 |
| `reliability` | `reliability.cronbach` | α + 项总计 |
| `kmo_bartlett` | `validity.kmo_bartlett` | KMO + Bartlett |
| `independent_t_test` / `paired_t_test` | `ttest.independent` / `ttest.paired` | POC 自动按 Levene 选 Student/Welch |
| `one_way_anova` | `anova.oneway` | POC 未含事后检验（P1） |
| `mann_whitney` / `kruskal_wallis` | `nparam.mannwhitney` / `nparam.kruskal` | 结校正近似 |
| `chi_square` | `crosstab.chisq` | 期望频数警告 |
| `correlation` | `corr.pearson` / `corr.spearman` | 同一结果内输出两种 |
| `ols_simple` | `regression.linear` | 一元 OLS |
| `ols_multiple` | **P1**（多元回归） | POC 演示用，MVP 方法表不含 |
| `normality` | 假设检查（AC-NORM），非独立方法 | POC 作为独立结果展示，生产并入 assumptions[] |

> 生产实现必须以 `stat-method-matrix.md` §2–§3 的方法 ID/资格/假设检查为准；POC 的 method 命名只用于原型演示，接入时需映射。

## 3. 统计正确性

- 与 scipy 交叉校验（`scripts/validate_against_scipy.py`）：正态/t/F/卡方/不完全贝塔/伽马/Shapiro-Wilk 相对误差 ≤1e-9；t/F/卡方/回归/相关/ANOVA 关键数值一致。
- 已知差异（生产需决定口径）：Levene 采用**均值绝对离差**（SPSS 默认口径），scipy 默认中位数版 p 值可能不同；MW/KW 用带结校正的正态/卡方近似，小样本与 scipy 精确 p 值可能不同；POC 自实现分布函数在极端尾部（p<1e-12）精度略低。
- 生产方案：统计量改用 scipy/statsmodels 成熟实现，并以 `stat-method-matrix.md` 附录 A 金标准 + POC 结果双向对拍（1e-6），POC 数值不作为生产事实源。

## 4. 集成注意（POC → ai-service）

1. **惰性 import 已验证**：`analysis/router.py` 顶层只 import stdlib/FastAPI；`analysis/__init__.py` 为空/惰性重导出；`import server` 时 numpy/pandas/openpyxl/docx 均未加载。生产接入时必须保持这一约束，否则 `ai-service/tests/test_parser.py` 在 parser-only 环境会失败。
2. **路由挂载**：`router` 自带 `/internal/analysis` 前缀与路由级 key 鉴权；生产用 `app.include_router(analysis_router, dependencies=[Depends(require_service_key)])`，并新增 `internal_auth.py`（单向依赖）避免循环导入。
3. **依赖**：POC 运行时不依赖 scipy（自实现分布）；生产 `requirements.txt` 增加 pandas/numpy/scipy/openpyxl，并同步 parser-only 兼容（数值测试 skip 守卫 + CI parser-only 步骤）。
4. **服务化接口**：POC 提供 `POST /internal/analysis/profile`、`POST /internal/analysis/run`、`GET /internal/analysis/methods`、报告字节（demo/CLI 与 `render_docx` 选项）；生产按《02》合并为 profile/run/report 三个端点，`methods` 由 Spring 静态常量提供。
5. **不包含**：Spring 授权/持久化、CSRF、审计、数据库、Ollama 真实解读（`llm.py` 为离线钩子/模板）、20k 行性能、多 sheet 选择、E2E。这些在批 A–C 实现并验收。

## 5. 验收结论

- [x] 可运行：无 scipy/Ollama 也能出 13 个分析 + 24 张表；
- [x] 可复现：固定种子/JSON 契约/确定性复算测试；
- [x] 可展示：Word 三线表报告、表题表注、变量字典、SHA-256；
- [x] 可集成：FastAPI router + parser-only 惰性导入 + 依赖清单；
- [x] 风险已记录：自实现分布/Levene 口径/小样本近似/无 EFA、中介、多重比较。

> 生产落地仍以《02-技术方案与最小化改动》v0.2 与 `stat-method-matrix.md` 为准；本记录只证明原型可行与集成注意，不作为生产验收。
