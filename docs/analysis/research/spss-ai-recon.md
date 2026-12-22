# SPSS AI 竞品逆向调研：从「上传数据 → AI 出报告」到可实现功能规格

| 项 | 内容 |
|---|---|
| 调研对象 | SPSSPRO（spsspro.com）、SPSSAU（spssau.com / ai.spssau.com）、ChatSPSS（chatspss.cn）及其他候选（SPSSAI、Smart Vision Europe 的 ChatSPSS） |
| 调研目的 | 把「SPSS 的 AI 网站，能用大模型自动构建 SPSS 数据分析」拆成可实现的功能规格，供 MathHub「AI 智能数据分析」模块参考 |
| 调研方法 | 公开网页 + 公开静态 JS 资源 + 公开 API 文档；**不登录、不绕过付费/权限、不抓取任何用户数据、不调用需鉴权接口** |
| 证据标注 | **【已验证】**＝本次公开取证直接读到；**【推断】**＝基于证据的合理推断或二手来源，需进一步核实 |
| 访问时间 | 2026-11-30 22:00–22:15（Asia/Shanghai）；逐条清单见 `raw/evidence-access-log.txt` |
| 证据文件 | 访问日志 `docs/analysis/research/raw/evidence-access-log.txt` 随公开仓库保留；原始 HTML/JS 快照与逐字摘录（约 0.88 MB）因第三方内容版权原因仅本地留存，不提交公开仓库 |
| 关联文档 | 方法学契约见 [stat-method-matrix.md](./stat-method-matrix.md)；现有代码集成勘察见 [repo-integration.md](./repo-integration.md) |

> 合规声明：本文只做**功能级**参考。所有接口路径、Schema、页面文案均为公开信息摘录，用于理解产品形态与数据流；不复制对方代码、提示词或文案，不在 MathHub 中复用其接口，不做整站镜像；公开仓库不包含竞品原始页面、JS 或模板快照。合规分析见 G 节。

---

## A. 结论先行

### A.1 最匹配的产品

**最匹配：SPSSAU 的 AI Agent（`ai.spssau.com`，入口在 spssau.com）。** 一句话概括它的工作方式：

> **用户传一份数据、说一句研究目的 → 大模型只负责「理解需求 + 选方法 + 解读」→ 调用 SPSSAU 确定性统计引擎真实计算 → 产出带三线表、图表和文字结论的报告，并可导出 Word。**

它完整覆盖用户印象中的五步链路，且五步都有公开证据（官网/帮助文档/公开前端 JS/公开静态资源）：

| 用户印象中的步骤 | SPSSAU 的实现 | 证据等级 |
|---|---|---|
| 上传数据 | Excel/CSV/SPSS/Stata/SAS 等 9 种格式，点击/拖拽/粘贴；10MB/文件、100 份/账号 | **【已验证】** 帮助文档 + 前端 JS |
| 自动识别变量/推荐方法 | 上传时解析工作表、自动编码字符列、识别定量/定类；AI 读变量清单后匹配统计方法，必要时弹「提问卡」 | **【已验证】** 帮助文档 + 前端 JS 的 `localstats_*` 工具 |
| 运行分析 | 单次 `POST /api/run` 建 SSE 长连接，后台 Agent 通过 MCP 工具调用统计引擎；工具卡展示每步 | **【已验证】** 前端 JS |
| 大模型生成解读/报告 | 报告为 Markdown（表格+公式），含方法概述、结果、结论与建议；数字统一 3 位小数；11 种语言 | **【已验证】** 帮助文档 + 前端 JS |
| 导出 Word/PDF | Word：`POST /api/report/docx`，三线表排版；PDF：公开页面未提供 | Word **【已验证】**；PDF **【推断】** 无 |

**次匹配：SPSSPRO（spsspro.com）** —— 更偏向「传统在线 SPSS + 规则型自动求解 + 每结果 AI 解读」，不是对话式 Agent；但它有最完整的**公开开放 API 文档**与报告导出/分享能力，是「工程化形态」的最佳参考。

**第三候选：ChatSPSS（chatspss.cn）** —— 名称与交互形态最像用户口中的「SPSS 的 AI 网站」（自然语言对话、50+ 方法、三线表、解读），但公开文档与可验证证据较少，且名称与欧洲的 SPSS AI 教学工具同名，身份需进一步核实。

### A.2 用户印象从哪来（推断）

三家的营销话术高度同构，都会让用户形成「大模型自动帮我做 SPSS 分析」的印象：

- SPSSAU："AI 负责听懂你，SPSSAU 引擎负责算对"；"一句话，一份专业报告"；"500+ 分析方法和 42 种图型"【已验证】。
- SPSSPRO："一键生成智能分析报告，所有算法配备分析步骤与智能分析，AI 大模型自动生成专业解读结论"；"AI 自动求解，AI 自动识别数据结构，推荐最佳算法"【已验证】。
- ChatSPSS："AI 智能数据分析助手，支持 CSV/Excel/SPSS(.sav)/Stata(.dta) 在线分析……自动生成三线表与图表并提供专业解读"【已验证】。

**关键差异（决定实现难度）**：SPSSAU 是「LLM Agent + 工具调用 + 确定性引擎」；SPSSPRO 的「自动求解」本质是**规则专家系统**（按变量类型/个数推荐检验方法），LLM 只用于结果解读和文本分析；ChatSPSS 是「对话壳 + 统计引擎」【推断】。MathHub 应对齐 SPSSAU 的分层，而不是让 LLM 直接做统计。

---

## B. 用户旅程逐步拆解

以 **SPSSAU AI Agent** 为主（证据最全），并标注 SPSSPRO 对照。

### B.1 进入与数据上传

| 维度 | AI Agent 实测形态 | 系统动作（证据） |
|---|---|---|
| 界面元素 | 左侧「我的数据」：文件列表、变量列表、行×列、上传/下载/预览/删除、账号与 AI 点余额；中间对话区；右侧图表区 | 前端 HTML 注释与结构：本地快照 `raw/spssau-aiagent-app.html`（未随公开仓库分发） |
| 上传方式 | 点击选择、拖拽到输入框、粘贴表格；也可「授权」SPSSAU 平台数据、载入示例数据 | 帮助文档 2.2【已验证】 |
| 支持格式 | `.xlsx/.xls/.csv/.sav/.zsav/.por/.dta/.sas7bdat/.xpt`（9 种） | 帮助文档 + 前端 JS 注释【已验证】 |
| 限制 | 单文件 10MB；单账号最多 100 份；同名文件视为更新；单次提问 ≤3000 字 | 帮助文档 + 前端 `MAX_INPUT`【已验证】 |
| 请求 | `POST /api/upload`（FormData：file；预检时附 `inspect=true`） | 前端 `inspectUpload()`【已验证】 |

**SPSSPRO 对照**：登录后「我的数据」上传，免费版算法只分析前 100 行（会员解除）【已验证】；数据文件可保存为在线数集（API/DB）【已验证：价格页】。

### B.2 解析、变量识别与数据标签

| 步骤 | AI Agent 行为 | 证据 |
|---|---|---|
| 多工作表 | 预检返回 `{ok, sheets:[{name, tags}]}`；只有一个非 tags 数据表时直接用，多表弹选择框；`tags` 表约定为值标签表 | 前端 JS 注释【已验证】 |
| 编码规则 | 整列文字 → 自动数字编码并设数据标签；文字+数字混合 → 文字置 NULL；某列不同文字 >500 → 整列置 NULL | 帮助文档【已验证】 |
| 变量画像 | 变量列表展示编号、类型（定量/定类）、取值，支持搜索；「数据体检」工具卡 | 帮助文档 + 前端 JS【已验证】 |
| 数据预览/筛选 | 分页预览、条件筛选（只影响预览/下载，不改原数据）；分析筛选走 `_filter` 参数 | 前端 JS【已验证】 |
| 下载 | Excel 数字格式、Excel 文本格式、SPSS、Stata 四种；主平台免费版只能下载 Excel 数字格式 | 帮助文档【已验证】 |

**SPSSAU 主平台（非 Agent）对照**：上传限制 10M/5 万行/1024 列；第 1 行必须为列名、不能合并单元格；日期仅支持 Excel 解析【已验证】。

### B.3 需求理解与方法推荐

| 环节 | AI Agent 行为 | 证据 |
|---|---|---|
| 输入 | 一句自然语言（≤3000 字），不需要报方法名；输入框下提供示例问题 | 帮助文档【已验证】 |
| 理解与匹配 | 流程：理解需求 → 识别数据类型 → 匹配方法 → 调引擎 → 写报告；AI 会做统计规范校验（如 Y 为定类不会硬跑线性回归，改选 Logit） | 帮助文档 1.1/1.2【已验证】 |
| 工具链 | Agent 通过 MCP 工具完成：`localstats_load_data`（查看数据）、`localstats_create_dataset`（建立数据集）、`localstats_data_prep`（数据清洗，含 profile/dry_run/apply/undo 动作）、`localstats_methods`（方法导航/查看方法说明）、`localstats_get_method`、`localstats_run_analysis`（统计分析）、`localstats_propose_plan`（旧版分析计划） | 前端 `TOOL_LABELS`【已验证】 |
| 追问卡 | 参数必须由用户决定时（因子个数、聚类类别数、模型编号）弹「提问卡」，2 分钟不答作废并中断本轮；结果 `POST /api/answer` | 帮助文档 + 前端 JS【已验证】 |
| 权限卡 | 涉及改数据集的操作先确认：「仅本次允许 / 总是允许 / 不允许」 | 帮助文档【已验证】 |
| 报告语言 | 11 种语言（简中/繁中/英/日/韩/德/法/西/意/波/俄）；选择后把一句「请使用 X 撰写报告」拼到最后一条提问里 | 前端 `LANGS`/`LANG_TAIL`【已验证】 |

**SPSSPRO 对照（规则型）**：差异性分析「自动求解器」把变量拖入后，按「变量个数×类型×是否正态」推荐方法：单定量→单样本 t；一定量一定类（二类）→独立样本 t；两定类→卡方；偶数个定量且正态→配对 t；单定类→卡方拟合优度；需要配对关系/期望比例的仍要用户手填【已验证：帮助页】。这证明其「自动推荐方法」不是 LLM，而是专家规则。

### B.4 执行分析（一次请求 → 流式过程）

| 维度 | AI Agent 实测形态 | 证据 |
|---|---|---|
| 请求 | `POST /api/run`，body：`{doc_id, request, session_id, allow_no_data, attachment_ids}`；`allow_no_data` 用于纯参数方法（如 AHP） | 前端 JS【已验证】 |
| 传输 | SSE：`event: start/item/question/permission/report/done/log/mcp_tool_call/agent_message`；空行分帧；服务端 15s 发 `: ping` 保活 | 前端 `handleEventBlock/consumeSSE`【已验证】 |
| 过程可见 | 每个 MCP 工具调用渲染一张工具卡（如「统计分析 · 方差分析」），展开「执行过程」看变量与参数 | 帮助文档 + 前端 JS【已验证】 |
| 超时/上限 | 单回合 10 分钟、单回合最多 60 次工具调用；提问卡/权限卡 2 分钟；前端连接保护 210s、空闲 90s | 帮助文档 + 前端常量【已验证】 |
| 中断/续接 | `POST /api/stop` 停止；刷新后 `GET /api/run/{run_id}/status` 每 1.5s 轮询续接（上限 15 分钟） | 前端 JS【已验证】 |
| 图表 | 分析完 `POST /api/visualize`（`{method, doc_id, params}`）取图；42 种图型、206 个方法可自动出图；Plotly 渲染，CFA/SEM/路径图用 Cytoscape | 产品页 + 前端 JS【已验证】 |

**SPSSPRO 对照**：分析是同步 REST 调用，如 `POST /algorithm/{method}?vid=...&project_id=...&project_name=...`，157 个算法端点均为此模式；「PRO 模型」走 `/openapi/v1/domain/spsspro/v2/pro-model/service/{service_key}` 并**轮询任务状态**（0 等待/1 执行/2 等下一节点/3 成功/4 失败）【已验证：公开文档 Schema】。

### B.5 计算（谁在算数）

- **SPSSAU**：官网明确「统计计算全部由 SPSSAU 引擎完成，AI 只负责理解与解读，数值不出自 AI 生成」；报告里每个数字可顺着工具卡「执行过程」追溯到对应分析结果编号【已验证】。引擎是 SPSSAU 原有分析平台同一套口径【已验证】。
- **SPSSPRO**：算法计算在服务端，AI 解读通过 `GET /v1/analysis/reports/{id}/ai-result` 取结果解读；「智能分析」文本按固定模板生成（见 E 节），不参与计算【已验证：接口 + 帮助页】。
- **结论**：三家都遵循「LLM 不算数」；差异只在 LLM 参与度（Agent 全流程调度 vs 单点解读）。

### B.6 解读与报告生成

- 报告结构【已验证】：分析方法概述 → 各方法结果（表格）→ 结论与建议；数字统一保留 3 位小数；指标完整给出（均值、t/F/χ²、p、系数、标准误、置信区间等）；超长表折叠为摘要，可「查看完整表格」。
- 渲染【已验证】：Markdown 由 `marked` 渲染，公式用 KaTeX；报告底部固定声明「本报告统计量由 SPSSAU 计算引擎实算；AI 只负责理解你的问题与解读结果，不编造数据」。
- 多轮追问【已验证】：同一份数据继续问，只做增量分析；换数据集对话自动重置。
- AI 报告模块（另一入口）【已验证】：AI 一键报告分「AI 思路（先给分析大纲，可编辑）→ AI 分析（执行并出报告）」，另有 AI 报告列表、AI 工具箱（三线表工具、数据类型检测、AI 图片识别——后者标注后续开通）、AI 报告整合（多份报告合并）。

**SPSSPRO 对照**：每个算法输出「输出结果 1..n」+「图表说明」+「智能分析」；线性回归示例输出结果表、拟合效果图、模型路径图、模型预测【已验证：帮助页】。

### B.7 导出

| 格式 | AI Agent | 主平台/AI 报告 | SPSSPRO |
|---|---|---|---|
| Word | `POST /api/report/docx`（body `{markdown}`）→ `.docx`，三线表、公式转换，文件名 `spssau_report_<年月日时分秒>.docx`【已验证】 | 分析结果一键 Word 导出，保持三线表并加入 AI 解读【已验证】 | 官网宣传可导出 PDF/Word/分享【检索摘要+第三方，未直接验证】 |
| 复制 | 复制报告粘贴到 Word 仍保持三线表【已验证】 | — | — |
| 图表 | PNG/SVG，单张或批量【已验证】 | — | PRO 绘图 43 种【已验证：官网】 |
| Excel | 数据下载 4 格式；分析表导出 Excel（三线表文档说明主站可导出 Excel）【已验证】 | — | — |
| PDF | 未发现【推断】 | 未发现 | 宣传支持【推断】 |
| HTML | 网页内报告即 HTML 渲染，无独立 HTML 导出【推断】 | 同左 | BI 看板/分享链接【已验证：路由与分享 API】 |

### B.8 历史记录与分享

- **SPSSAU**：AI 报告列表支持预览/下载/删除/搜索排序；每份报告记录对应「分析结果编号」，点击可回看原始分析结果；报告云端保存，系统会定期清理历史报告（如 2 年前）【已验证】。AI Agent 对话存浏览器 IndexedDB（`spssau_sessions_v1`）+ 服务端会话；刷新可恢复，长期不回来可能开新对话【已验证：前端 JS 注释/帮助】。
- **SPSSPRO**：`GET /v1/analysis/report/share?rid=...&pid=...` 生成分享；`/dashboards/share/:id` 看板分享；`/pro-model/report/:reportId` 报告详情【已验证：公开 JS 路由/接口】。
- **数据分享**：SPSSAU 支持把数据文档分享给其他用户，可设密码，接收方复制一份到自己的账号【已验证：上传帮助页】。

---

## C. 功能矩阵

> 评分：● 强 / ◐ 有 / ○ 未发现公开证据 / — 不适用。除注明外均为**【已验证】**。

| 能力域 | SPSSAU（AI Agent + 平台） | SPSSPRO | ChatSPSS |
|---|---|---|---|
| 数据准备 | ● 9 格式上传、自动编码+值标签、数据标签/编码/生成变量/缺失值/异常值；10MB、100 份、5 万行、1024 列 | ● 上传/我的数据/数据处理；免费版仅前 100 行 | ◐ 上传 .sav/.xlsx/.xls/.csv/.dta；清洗/缺失值（第三方描述） |
| 描述统计 | ● 频数/描述/分类汇总/正态性/多选 | ● 频数/描述/正态 | ● 描述/频数（第三方描述） |
| 信效度 | ● Cronbach α、折半、CFA/SEM/路径、效度（EFA/KMO） | ● 信度（Cronbach、折半）、效度、CFA、SEM、路径 | ● α、EFA/KMO（第三方描述） |
| 差异检验 | ● 单/配对/独立 t、单因素/多因素 ANOVA、事后多重、非参数、卡方、Kappa、Cochran Q | ● 同上 + 自动求解器（规则推荐） | ● t/ANOVA/卡方/非参数（第三方描述） |
| 相关回归 | ● Pearson/Spearman/Kendall、OLS/Logit/有序 Logit/岭/Lasso/分层/逐步/中介/调节/PLS | ● 相关、OLS/Logit/岭/分层/逐步/中介/调节/Deming | ● Pearson/Spearman、线性/二元 Logit、中介/调节（第三方描述） |
| 机器学习 | ● 决策树/随机森林/GBDT/CatBoost/XGBoost/KNN/SVM/BP/聚类/降维；Agent 已开通多数模块 | ● 分类/回归算法齐全（决策树、RF、AdaBoost、GBDT、CatBoost、XGBoost、KNN、SVM、BP 等） | ○ 未发现 |
| 报告导出 | ● Word 三线表（已验证）、复制、PNG/SVG、Excel 数据；PDF 未发现 | ● 智能分析文字 + 图表 + 导出 PDF/Word/分享（宣传）；开放 API 可导出结果 JSON | ◐ 三线表复制、图表；Word 导出未验证 |
| AI 能力 | ● 对话式 Agent、MCP 工具、多轮、提问/权限卡、11 语言、可追溯、数据体检 | ● 每结果 AI 解读接口、智能分析模板、文本分析 AI 情感分析（DeepSeek，公众号）、Coze 客服；无对话式分析 Agent 证据 | ◐ 对话式、方法推荐、结果解读（第三方描述）；模型未公开 |
| 协作计费 | ● 会员 + AI 点（Token/5 万 + 工具卡 ×0.5）；AI Agent 不要求会员、有 AI 点即可；报告成功才计费 | ● 免费版/会员（低至 1.06 元/天起）/企业版/私有化；开放 API 按商务开通 | ◐ 免费额度 + Pro（第三方描述） |

**矩阵结论**：SPSSAU 的「AI 能力 + 报告导出 + 计费」最接近用户印象；SPSSPRO 的「算法广度 + 开放 API + 私有化」工程化最成熟；ChatSPSS 是轻量对话壳，能力面窄但交互最直白。

---

## D. 技术逆向证据

### D.1 SPSSAU AI Agent：前端与后端形态

| 项 | 证据 | 等级 |
|---|---|---|
| 前端栈 | 原生 JS + jQuery（`/static/vendor/jquery.min.js`）；Markdown 用 `marked.min.js`，公式 KaTeX，图表 Plotly 1.0.0，路径图 Cytoscape 1.0.0，二维码 qrcode；**无 Vue/React 框架** | **【已验证】** `ai.spssau.com` HTML 的脚本清单 + 注释 |
| 后端栈 | 公开注释出现 `server.py`、`api/dataset.py`、`methodlib/shared/filters.py`、`mdtoword/mdtoword.py`、`agent_prompts`、`run_registry`、`event_stream` → **Python 后端 + 独立方法库 + Markdown→Word 转换器** | **【已验证】** 前端 JS 注释 |
| 会话/渲染 | 对话以 SSE 流式返回；报告 Markdown 前端渲染；工具卡记录存 localStorage/IndexedDB，刷新后回放由后端会话编号对齐 | **【已验证】** 前端 JS |
| 鉴权 | 同域方案：`credentials:'include'` 带主站会话 Cookie，另可带 `X-SPSSAU-Cookie`；`Authorization` 类头由前端统一注入；未登录访问 `/api/status` 返回 401 | **【已验证】** 前端 `apiFetch` + 实测 401 |
| 模型 | 公开页面未标模型名；前端从 `/api/status` 读 `vision` 布尔值决定是否开放「加图片」，单回合最多 4 张图、客户端预压长边 1568px、上限 10MB/张 → **多模态模型**；第三方报道称 SPSSAU 2025-02 接入 DeepSeek V3（经腾讯元宝渠道），但当前 AI Agent 未公开确认 | vision **【已验证】**；模型名 **【推断/二手】** |

**公开接口清单（从前端 JS 提取，均为站内相对路径）**【已验证】：

```text
POST /api/upload                      # 数据上传（FormData; inspect=true 预检 sheets）
GET  /api/dataset/variables?doc_id=   # 变量清单
GET  /api/dataset/preview?            # 数据预览/分页
GET  /api/dataset/hints?doc_id=       # 数据解析说明
GET  /api/dataset/download?doc_id=    # 下载数据
POST /api/dataset/delete
POST /api/dataset/demo                # 载入示例数据
POST /api/dataset/sync-spssau         # 授权同步平台数据
POST /api/dataset/spssau-grant
GET  /api/dataset/spssau-docs
POST /api/run                         # 发起一轮分析（SSE 响应）
POST /api/stop                        # 停止本轮
GET  /api/run/{run_id}/status         # 断线续接轮询
POST /api/answer                      # 回答提问卡
POST /api/permission                  # 权限卡应答
POST /api/visualize                   # 取图表
POST /api/attach                      # 对话图片上传
POST /api/report/docx                 # Markdown → Word 报告
GET  /api/status                      # 能力/配置（未登录 401）
POST /api/consult/*                   # 人工客服工单
POST /api/order/* , /api/pay/*        # 订单/支付
```

**SSE 事件帧**【已验证】：`start`（doc_id/session_id）、`item`（`item.started/completed`，item.type 含 `mcp_tool_call`/`agent_message`）、`question`、`permission`、`report`、`done`（state=done，含 blocks/report/usage）、`log`、`mcp_tool_call`。前端把每个 `mcp_tool_call.completed` 渲染成工具卡，把 `report` 当 Markdown 渲染。

**提示词线索（前端公开字符串，非服务端系统提示词）**【已验证】：
- 首页欢迎卡 prompt："请总共只做 3 个分析（其中一个是描述统计），做完直接写一份专业报告，不要再补做其它分析。"；另一张："请总共只做 3 个分析（其中一个是描述统计），按规范输出三线表和统计图，做完直接写报告……"
- 成本经验注释（开发注释）："'2~3 个方法'仍跑出 5~6 个分析、17~18 万 token"；"3 回合实测 9.3~12.9 万，中位 9.7 万"。
- 报告语言注入：`LANG_TAIL['zh-CN'] = '请使用中文撰写报告。'` 等 11 条；服务端 `agent_prompts` 含【输出语言】。
- 模型/Agent 框架：工具名 `localstats_*` + `mcp_tool_call` 事件 → **MCP 工具调用型 Agent 架构**；系统提示词与模型配置在服务端，前端不可见【推断】。

**计费公式**（产品页与帮助页一致）【已验证】：`AI 点 = 对话 Token ÷ 5 万 + 工具卡片数 × 0.5`（优惠期系数，默认 1）；每轮结束结算，中途停止按已产生用量结算。

### D.2 SPSSPRO：前端栈与站内接口

| 项 | 证据 | 等级 |
|---|---|---|
| 前端栈 | Vue 2.6.11 + vue-router 3.5.2 + vuex 3.6.2；webpack 多 chunk（`s0.spsspro.com/sp-webfed/`）；axios 0.21.4；帮助中心是 jQuery；Element UI 类组件（chunk 名 `wjUI`） | **【已验证】** 首页 script 标签 + chunk 内 axios 版本 |
| 接口基址 | axios `baseURL=''`（同源），预渲染时 `/api`；请求统一带 rid 参数与 `Authorization: <spss_token>` 头 | **【已验证】** chunk JS |
| 站内算法接口 | `POST /algorithm/{method}?vid={文件版本id}&project_id={项目id}&project_name={名称}`；通用 `POST /algorithm/v2`；共 157 个算法路径（频数、描述、信度、效度、t/F/卡方、相关、回归、岭、分层、聚类、PCA、AHP、TOPSIS、机器学习等） | **【已验证】** 公开 chunk |
| 报告/结果接口 | `GET/POST /v1/analysis/projects/{pid}/report/{rid}/config`；`/v1/analysis/projects/{pid}/report`；`/v1/analysis/reports/{rid}/ai-result`（AI 解读） | **【已验证】** 公开 chunk |
| 额度/付费 | `GET /v1/usage_limit/algorithm/check`（免费版 100 行限制）；`/v1/user/point`、`/v1/user/subscriptions/*`、`/v1/user/orders/*` | **【已验证】** 公开 chunk |
| 报告分享 | `/v1/analysis/report/share?rid=&pid=`；路由 `/dashboards/share/:id`、`/pro-model/report/:reportId` | **【已验证】** 公开 chunk |
| 客服 AI | 集成 Coze Web SDK（`botId: 7491566835553615911`，页脚「内容由 AI 生成，仅供参考」） | **【已验证】** 公开 chunk |
| 文件上传 | 未在已抓取 chunk 中直接定位上传端点；存在 `/v1/user/file/versions/{id}/preview-text-data` 与「vid」参数，推断上传后生成文件版本 ID | **【推断】** |

### D.3 SPSSPRO 开放接口平台（公开文档，最有工程参考价值）

**入口**：[openapi.spsspro.com/dev_doc/开放平台介绍](https://openapi.spsspro.com/dev_doc/%E5%BC%80%E6%94%BE%E5%B9%B3%E5%8F%B0%E4%BB%8B%E7%BB%8D)。文档说明：开放接口用于「数据分析-选择算法」与「PRO 绘图-研究模型」的二次开发；个人版申请后通过邮件发 AppID/Secret，企业可平台集成或私有化部署【已验证：文档页 JS chunk 解码】。

**鉴权（公开文档）**【已验证】：
```text
Authorization: <appKey> <signature>
signature = HMAC-SHA256( method + "\n" + path + "\n" + sortedQueryString + "\n" + body , appSecret )
```
Postman 预请求脚本由官方文档给出（排序 query、取 path、拼 body 后 HmacSHA256）。

**公开示例端点（文档中出现的全部 6 个）**【已验证】：
```text
POST https://openapi.spsspro.com/openapi/v1/domain/algorithm/analysis/quantify/reliability-analysis-cronbach
POST https://openapi.spsspro.com/openapi/v1/domain/algorithm/analysis/quantify/reliability-analysis-split-half
POST https://openapi.spsspro.com/openapi/v1/domain/algorithm/analysis/questionnaire/validity
POST https://openapi.spsspro.com/openapi/v1/domain/algorithm/analysis/parameter-test/paired-sample-t-test
POST https://openapi.spsspro.com/openapi/v1/domain/spsspro/v2/data-sources/{id}/file      # body: {"file_link": "..."}
GET  https://openapi.spsspro.com/openapi/v1/domain/spsspro/v2/pro-model/service/{service_key}
```

**请求/响应 Schema（公开 JSON Schema 摘录）**【已验证】：

- Cronbach 请求：`{"data": DataFrame[float]}`（`data` 必填，二维数值表）。
- Cronbach 响应：`{code, message, data:{cronbach_data:{cronbach_coef, std_cronbach_coef, items, total}, item_total_statistics:[{column, del_item_avg, del_item_var, del_item_corr, del_item_cronbach}]}}`。
- 折半信度响应：`{code,message,data:{split_half_data:{first_half_value, first_half_coef, second_half_value, second_half_coef, cronbach_total, corr, spearmen_brown_equal, spearmen_brown_unequal, split_half_coef}}}`。
- 效度请求：`{data, n_factors}`；响应含 `kmo_bartlett_result.{kmo_value, bartlett_value.{chi_square_value, df_value, p}}`、`explain_total_variance.characteristic_root[]` 等。
- PRO 模型调用响应（轮询）：`{err_code, message, data:{id, status(0–4), status_name, data_version, deployment_id, report:{id, created_at, last_modified, project_id, deployment_id, service_key, title, algorithm, data:{form:[{column, description, data:[{variable_name, frequency, percentage, cumulative_percentage}]}]}}}}` —— **说明其报告核心是「结构化 JSON 表格 + 元数据」，不是自由文本**。

**结论**：SPSSPRO 把「算法 → 结构化结果 JSON」开放为 API，再由上层生成报告；这种「计算与呈现分离」的设计值得 MathHub 直接借鉴。完整摘录见本地快照 `raw/evidence-spsspro-openapi-doc.txt`（未随公开仓库分发）。

### D.4 ChatSPSS：轻量对话壳

| 项 | 证据 | 等级 |
|---|---|---|
| 形态 | React SPA（webpack `/static/js/main.d54743ae.ic1.js`，Ant Design 组件、react-router）；有 `/help/` 白名单与 sitemap（大量分析教程页） | **【已验证】** 首页 HTML/JS |
| 上传白名单 | JS 中校验 `.xlsx/.xls/.csv/.sav/.dta`；PDF/Word/PPT 提示「请复制内容到对话框」 | **【已验证】** main.js |
| 公开接口 | 极少量：`/api/chatr/rollout/status`、`/api/chatr/auth/handoff-in`、`/api/chatr/rewards/claim`、`/api/chatr/auth/handoff-redeem`；登录与 chatsrs.com 互通 | **【已验证】** main.js |
| 能力宣称 | 官方 meta："支持 CSV/Excel/SPSS(.sav)/Stata(.dta) 在线分析，覆盖描述统计、t 检验、方差分析、卡方、回归、中介/调节、信效度、聚类、ROC 等，自动生成三线表与图表并提供专业解读" | **【已验证】** 官网 meta |
| 第三方描述 | 50+ 方法、免费额度+Pro、"基于 10 万+ 篇论文微调"（营销话术，无法验证） | **【二手】** 第三方目录 |
| 同名风险 | 另有英国 Smart Vision Europe 的「ChatSPSS – AI-Powered SPSS Tutor」，是教学问答工具，非分析平台 | **【已验证】** 该站介绍页 |

### D.5 上传与任务轮询模式对比（可借鉴的工程形态）

| 模式 | SPSSAU AI Agent | SPSSPRO | MathHub 建议 |
|---|---|---|---|
| 上传 | 同步 FormData → 返回 doc_id + 解析说明；多表先 inspect 再选 | 先上传数据源（file_link / data-source id），分析时引用 vid | 沿用 [repo-integration.md](./repo-integration.md) 的 Spring 鉴权 + 内网 multipart 给 FastAPI |
| 分析 | 单请求 + SSE 流；后台任务独立于连接；断线按 run_id 轮询续接 | 同步算法调用；PRO 模型按 service_key 轮询状态（0–4） | MVP 同步请求（2 万行内秒级）；解释与报告用 SSE 或轮询任务表 |
| 过程可见 | 工具卡 + 执行过程 | 输出结果 1..n + 图表说明 + 智能分析 | 结果 AST + 每步「方法/变量/参数/耗时」 |
| 导出 | 服务端 Markdown→docx；文件名带时间戳 | 结构化 JSON → 前端渲染 → PDF/Word/分享 | 结构化结果 → python-docx 三线表；报告文字模板化 |

### D.6 大模型使用痕迹汇总

| 产品 | 痕迹 | 判定 |
|---|---|---|
| SPSSAU | MCP 工具调用 Agent；`agent_prompts`、`LANG_TAIL`、欢迎卡 prompt、Token 计费；vision 开关；多语言输出 | **强证据**：LLM 参与理解/规划/解读，不参与计算；模型名未公开 |
| SPSSPRO | `/v1/analysis/reports/{id}/ai-result` 单结果 AI 解读；首页「AI 大模型自动生成专业解读结论」；公众号称文本分析调用 DeepSeek；Coze 客服 | **强证据**：LLM 做解读与文本分析；「自动求解」为规则 |
| ChatSPSS | 对话式交互 + 解读文案；前端未见模型名/系统提示词；上传校验提示 AI 识别文字 | **推断**：LLM 做理解与解读，模型未知 |

---

## E. 报告与输出规格

### E.1 三线表（论文表格）规范

**【已验证】** 通用规范（SPSSAU 帮助页「三线表」）：顶线、底线 + 栏目线（细），无竖线；表格宽度不超版心；断页需取消跨页断行或重复表头。

**【已验证】** 自动导出实现（SPSSAU AI Agent 前端）：
- 后端 `mdtoword.py` 把 Markdown 表格转 Word；
- 正文 11pt（Times New Roman + SimSun），标题 16/14/12pt 加粗，表格 10.5pt（五号）；
- 表尾「伪 R² / F 值 / 样本量」等稀疏行合并到整行（computed cell merge）；
- 公式转 Word 公式；
- 复制报告时前端按同样样式生成三线表（保证「复制」与「导出」一致）。

### E.2 统计量呈现（从帮助页样例反推）

**SPSSAU OLS 简化格式**【已验证原文】：

```text
OLS回归分析结果-简化格式
                值
常数            -3.220 (-2.572*)
Ln_起始工资      0.916 (17.815**)
性别             0.024 (0.861)
Ln_受雇月数      0.922 (3.722**)
Ln_受教育年限    0.228 (3.389**)
R²              0.797
调整R²          0.793
F 值            191.156 (0.000**)
因变量（Y）：Ln_当前工资
D-W值：1.825
```

呈现约定：系数 + 括号内 t 值 + 星号（`*`/`**`/`***`）；p 值保留 3 位（0.000 呈 `0.000***`）；模型级指标（R²、调整 R²、F、D-W）单列或在表尾，并注明因变量。SPSSPRO 线性回归输出表则给出「标准化系数、t 值、VIF、R²、调整 R²」，F(df1,df2) 的 df 计算规则写进帮助页【已验证】。

### E.3 文字结论模板

**SPSSPRO「智能分析」模板（逐字，可作句式参考，不可照抄）**【已验证】：

> F检验的结果分析可以得到，显著性P值为0.000***，水平上呈现显著性，拒绝回归系数为0的原假设，因此模型基本满足要求。
> 对于变量共线性表现，VIF全部小于10，因此模型没有多重共线性问题，模型构建良好。
> 模型的公式如下：y=-5.741 + 1.756 房间平方（m2） - 0.108 楼层（层） + 2.783 房龄（年） - 1.128 配套电梯。

**SPSSAU 文字分析模板（逐字节选）**【已验证】：

> 上表显示，模型 R² 值为 0.797，意味着「起始工资，性别，受雇月数和受教育年限」共四项可以解释当前工资 79.7% 的变化原因，而且模型通过 F 检验，意味着模型有意义。具体分析来看，起始工资的回归系数值为 0.916，并且呈现出 0.01 水平显著性（t=17.815，p=0.000）……

**可实现的模板结构**（MathHub 自研，不复制文案）：
1. 方法说明（为什么用这个方法、假设是否满足）；
2. 关键指标（按「统计量=值，p=值，显著性结论」三元组，数值全部从结果 JSON 取）；
3. 结论与建议（方向 + 程度 + 适用边界）；
4. **局限与 AI 使用说明**（样本量、正态性、可复现信息、AI 仅解读）。

### E.4 图表

- SPSSAU：42 种图型、206 个方法自动出图；单图/多图、配色/字号/小数位/刻度可调；PNG/SVG 单张或批量下载【已验证】。CFA/SEM/ISM/路径/回归路径图用 Cytoscape 渲染【已验证：HTML 注释】。
- SPSSPRO：拟合效果图、模型路径图、模型预测表 + PRO 绘图 43 种【已验证】。
- 报告配图建议「一方法一主图」；热力图/箱线图/散点图优先；导出矢量 SVG 供论文。

### E.5 导出格式与历史/分享（汇总）

| 输出 | 格式/字段 | 参考实现 |
|---|---|---|
| 报告正文 | Markdown（含标题层级、三线表、公式） | SPSSAU：marked + KaTeX |
| Word | .docx；三线表；公式；页脚声明；文件名含时间戳 | SPSSAU `/api/report/docx` + `mdtoword.py` |
| PDF | 宣传支持，未直接验证 | SPSSPRO（推断） |
| Excel | 数据 4 格式；分析表可导 Excel | SPSSAU |
| 图表 | PNG/SVG | SPSSAU；Plotly |
| 历史 | 报告列表 + 分析结果编号追溯 + 定期清理 | SPSSAU AI 报告列表 |
| 分享 | 报告分享链接/看板 | SPSSPRO `report/share` |

---

## F. 功能到实现的映射

### F.1 确定性统计（**严禁** LLM 计算）

| 能力 | 建议实现 | 关键输出 |
|---|---|---|
| 描述统计/频数/正态性 | pandas + scipy.stats（shapiro/wilcoxon 需注意 n） | N、均值、SD、偏度、峰度、S-W/K-S、p |
| 差异检验 | scipy.stats（ttest_ind/ttest_rel/f_oneway/chi2_contingency/mannwhitneyu/kruskal/friedman）+ pingouin（事后、效应量、球形检验） | 统计量、df、p、均值差、CI、效应量 |
| 信度 | 自实现 Cronbach α + 折半（Spearman-Brown），或 pingouin.cronbach_alpha | α、删项后 α、项总相关 |
| 效度 | 自实现 KMO/Bartlett + factor_analyzer（EFA、旋转、载荷、方差解释） | KMO、Bartlett χ²/df/p、载荷矩阵、累积方差 |
| 相关/回归 | statsmodels（OLS/Logit/稳健标准误/VIF/岭回归）+ scipy | 系数、SE、t/z、p、R²、调整 R²、F、VIF、CI |
| 聚类/降维 | scikit-learn（KMeans/PCA）+ 轮廓系数 | 类别中心、方差解释、轮廓系数 |
| 中介/调节 | statsmodels + bootstrap（或 semopy） | 间接效应、Boot CI、调节项系数 |
| 报告结构 | 结果 AST（强类型 JSON）+ 表格渲染器 | 数值路径可回查 |

### F.2 适合 LLM 的环节（只做语言，不碰数值）

| 环节 | 做法 | 护栏 |
|---|---|---|
| 需求解析 | 自然语言 → 结构化意图（研究目的、X/Y、比较组、量表维度） | 字段缺失触发提问卡，不猜 |
| 方法推荐 | 规则引擎先出候选（变量类型/个数/正态性/样本量），LLM 只做排序与解释 | 候选集封闭；LLM 输出不在候选集即拒绝 |
| 变量语义 | 变量名/值标签 → 建议重命名、维度归组 | 需用户确认后才改数据 |
| 结果解读 | 结构化结果 → 文字（方法、指标、结论、建议） | 每个数字必须绑定 result_id 路径；无来源数字拦截 |
| 报告撰写/多语言 | 模板 + LLM 润色；11 语言可做 | 导出前做数字一致性校验 |
| 追问/多轮 | 结合上下文增量分析 | 计算仍走引擎 |

### F.3 推荐开源栈（与 MathHub 现状对齐）

- **计算**：Python 3.12 + `pandas`、`numpy`、`scipy`、`statsmodels`、`pingouin`、`scikit-learn`、`factor_analyzer`（EFA）。全部为 BSD/MIT/Apache 系，需逐一复核许可证后锁定版本。
- **数据读取**：`openpyxl`（xlsx）、标准库 csv、`pyreadstat`（.sav/.dta；许可证需复核：pyreadstat 为 Apache-2.0，底层 ReadStat 为 MIT）。
- **报告**：`python-docx`（三线表/字体/页眉页脚）、`matplotlib` 或 `plotly`（PNG/SVG）、公式用文本 + 前端 KaTeX 或 `latex2mathml`（按需）。
- **服务**：FastAPI（项目已有 ai-service）+ 现有 Ollama 模型适配；**复用**现有 Spring 授权与内部 key，不新增权限模型。
- **不建议**：为 MVP 引入 R/Python 之外的重型统计服务，或让 LLM 生成表格数值。

### F.4 接口形态建议（与现有架构一致）

```text
Spring（唯一授权点）:
  POST /api/v1/courses/{courseId}/analysis/datasets        # multipart CSV/Excel
  POST /api/v1/analysis/datasets/{id}/runs                 # {analysisType, params}
  GET  /api/v1/analysis/runs/{id}                          # result AST + interpretation
  GET  /api/v1/analysis/runs/{id}/report.docx              # 服务端生成/流式下载
内部 FastAPI:
  POST /internal/analysis/profile    # 变量画像（无 LLM）
  POST /internal/analysis/compute    # 方法计算（无 LLM，纯函数）
  POST /internal/analysis/narrate    # 数值块→文字（LLM 唯一入口，含数字校验）
```

与 [repo-integration.md](./repo-integration.md) 的「同步 MVP、CSV 优先、Spring 授权、AI 无状态」原则一致；与 [stat-method-matrix.md](./stat-method-matrix.md) 的「计算/语言彻底分离、方法封闭枚举、数字可回查」公理一致。

---

## G. 合规与风险

### G.1 只做功能级参考

- 本次取证只访问公开页面与首页公开引用的静态资源；未登录、未提交表单、未上传数据、未调用任何需鉴权的接口；不抓取用户数据、不做整站镜像。
- robots：spsspro.com `Allow: /` 且有 sitemap；spssau.com 无 robots.txt（返回 404）；chatspss.cn 允许抓取（`/help/` 白名单）。**robots 允许抓取 ≠ 允许复制内容**。
- 产出文档只描述**功能、数据流、接口形态**；不复制对方代码、系统提示词、页面文案、表格模板原文；MathHub 实现必须独立编码、独立文案、独立数据模型。公开仓库不包含竞品原始页面/JS/模板快照；本地取证原文仅用于事实核对，不作为实现素材。
- 不接入、不代理对方接口；不做「换皮」；产品名与商标不使用 SPSSAU/SPSSPRO/ChatSPSS 及其近似标识。

### G.2 ToS / 著作权 / 商标

| 风险 | 事实 | 建议 |
|---|---|---|
| 服务协议 | SPSSPRO 用户服务协议主体为上海众言网络科技有限公司，含「不得未经允许进入计算机信息网络」等使用规范【已验证】 | 不爬取登录后内容、不绕过限流；不做接口逆向调用 |
| 著作权 | SPSSAU 版权声明：站内图标、文章等受著作权法保护，归北京青丝科技有限公司或权利人【已验证】 | 帮助文档的「结构/字段」可学习，文字与图表须重写；算法公式属通用数学知识，可独立实现 |
| 商标 | 「SPSS」是 IBM 商标；SPSSPRO/SPSSAU/ChatSPSS 为各自商业标识 | MathHub 不使用 SPSS 及其变体命名；对外称「统计分析与 AI 解读」 |
| 数据库/文档 | 帮助文档、报告模板、提示词属对方表达 | 不复制模板文案；三线表为通用学术排版规范，可自由实现 |

### G.3 数据与隐私合规

- 学生问卷/量表数据可能含个人信息与敏感信息；上传第三方 SaaS 涉及《个人信息保护法》与校方数据合规要求。MathHub 应**校内私有部署**、数据不出校、按课程授权、最小化留存、可删除、审计留痕。
- 参考现状：SPSSAU 隐私政策称数据存阿里云 RDS、双重备份、用户拥有数据知识产权、可删除、不向第三方共享【已验证】；ChatSPSS 营销称「数据不用于模型训练」【二手，无法验证】。这些只能作为产品文案参考，不构成 MathHub 的合规依据。
- LLM 调用：不把原始行级数据发给模型（与 stat-method-matrix 公理一致），只发送聚合结果；日志脱敏；记录 model_name、耗时、检索/上下文 hash（项目已有实践）。

### G.4 AI 生成内容的学术使用风险

- 国家标准《学术出版中人工智能生成合成内容（AIGC）使用边界指南》（GB/Z 290-2026，中国科学技术信息研究所等起草，[std.samr.gov.cn](https://std.samr.gov.cn/gb/search/gbDetailed?mode=p&id=Ykvpm6KrMHk%3D)）对 AIGC 在学术出版中的使用边界提出规范要求【已验证：标准页】。
- 高校/期刊普遍要求：AI 不得替代真实数据分析、不得编造数据与参考文献、使用需声明。产品层面应：报告固定「AI 使用说明 + 可复现信息」、数字可追溯、禁止 LLM 生成数值、导出附方法与局限。
- 对学生的教育风险：过度自动化会弱化方法理解。MathHub 应把「为什么选这个方法」「假设是否满足」做成教学内容（与课程 RAG 结合），而不是只给结论。

---

## H. 对 MathHub 的 MVP 建议

### H.1 MVP 能力（≤8 项，聚焦问卷/量表毕设）

| # | 能力 | 方法（首期） | 验收要点 |
|---|---|---|---|
| 1 | 数据集上传与变量识别 | CSV/Excel（.xlsx/.xls）上传；列名、类型推断（定量/定类/有序）、缺失、值标签 | 2 万行×60 列内秒级；变量类型可由用户修正 |
| 2 | 数据质量与描述统计 | 频数、描述（N/均值/SD/偏度/峰度）、缺失、正态性（S-W/K-S） | 与 SPSS 公开样例一致（容差内） |
| 3 | 信度 | Cronbach α、折半信度、删项后 α | α 与 SPSSAU 公开示例一致 |
| 4 | 效度 | KMO、Bartlett、EFA（载荷、方差解释） | 载荷与主成分解释可复现 |
| 5 | 差异检验 | 独立/配对 t、单因素 ANOVA + 事后、卡方、非参数 | 自动做假设检查并降级提示 |
| 6 | 相关与回归 | Pearson/Spearman；OLS/Logit、VIF、标准误 | 系数/SE/t/p/R² 与标准工具一致 |
| 7 | 中介/调节（P1 可选） | 简单中介/调节 + Bootstrap CI | 与 PROCESS 公开示例对照 |
| 8 | 报告导出 | 三线表 Word（python-docx）+ 图表 PNG；方法/结果/结论/局限 | 表格符合三线表规范；数字可回查 |

> 与 [stat-method-matrix.md](./stat-method-matrix.md) 的方法注册表保持同一 `method_id` 空间；MVP 先做确定性引擎 + 模板化解读，LLM 解读在数字校验通过后开启。

### H.2 差异化（相对 SPSSAU/SPSSPRO）

1. **问卷/量表毕设场景**：从「研究假设 → 变量映射 → 方法链」引导（信效度→差异/相关→回归→中介），而不是让用户自己报方法名；内置论文结果段落模板与三线表。
2. **与课程资料 RAG 结合**：方法选择与结果解读引用课程课件/教材页码（MathHub 现有 Chroma + BGE/引用链路），「为什么用独立样本 t 检验」可点回教师课件——这是三款竞品都没有的校内教学闭环。
3. **可追溯与可复现**：每个数字绑定 result JSON 路径与引擎版本；报告附「方法与局限 + AI 使用说明」；数据不出校。
4. **教学与诚信内建**：假设检查不通过时给教学提示；禁止把 AI 解读当结论；导出水印/声明。
5. **不做「500+ 方法」的广度竞赛**：聚焦问卷毕设 8 项，把一致性、解释力、教学价值做深。

### H.3 明确不做（MVP）

- 不做对话式 Agent 全流程（先做「表单/向导式 + LLM 解读」；Agent 化放 P1，且复用同一批方法工具）。
- 不做 500+ 算法、复杂计量（面板/DID/空间计量）、机器学习全家桶。
- 不做第三方数据抓取/接口代理；不做 PDF 导出（Word + 网页足够，P1 再加）。
- 不引入新的权限模型、不新增容器（复用 Spring + 现有 FastAPI/Ollama）。

### H.4 验收与风险控制

- 金标准：用公开数据集（如 iris、公开问卷数据）与 SPSS/R 结果对照，建立回归测试（容差：系数/统计量 1e-6，p 值按算法精度）。
- 一致性：同一数据集 + 同一方法 + 同一引擎版本，结果 JSON 逐字节一致。
- 安全：文件类型白名单、大小/行列限制、路径隔离、审计；LLM 不接触原始行；提示注入不影响授权与计算。
- 学术：报告含方法、局限、AI 使用说明；数字回查失败即阻断导出。

---

## 附录：证据文件与链接

### 证据文件（本地 `docs/analysis/research/raw/`，原始快照不提交公开仓库）

> 仅 `evidence-access-log.txt`（URL/时间/状态清单）随公开仓库提交；下表其余 HTML/JS/逐字摘录仅保留在本地用于事实核对，因第三方内容版权原因不提交公开仓库，也不作为 MathHub 的实现素材。

| 文件 | 内容 |
|---|---|
| `evidence-access-log.txt` | 逐条访问记录（URL/时间/状态/说明） |
| `evidence-spssau-aiagent-js-excerpt.txt` | AI Agent 前端 JS 摘录：接口、SSE 事件、工具名、提示词、Word 导出、字体规格、计费注释 |
| `evidence-spsspro-web-js-excerpt.txt` | SPSSPRO 网页 JS 摘录：`/v1/*`、`/algorithm/*`、鉴权头、AI 解读接口、Coze |
| `evidence-spsspro-openapi-doc.txt` | 开放平台文档解码：签名规则、6 个端点、Cronbach/效度/配对 t 请求响应 Schema、PRO 模型轮询 Schema |
| `evidence-report-templates-and-policies.txt` | 报告模板原文：SPSSPRO 智能分析、SPSSAU 三线表/文字分析、上传规则、计费、版权/隐私/服务协议 |
| `spssau-help-aiagent.html`、`spssau-help-aireports.html`、`spssau-help-upload.html`、`spssau-help-ols.html`、`spssau-help-membertypedetail.html`、`spssau-help-threelinetable.html`、`spssau-aiagent-app.html`、`spssau-aireports.html` | SPSSAU 原始 HTML 证据 |
| `spsspro-home.html`、`spsspro-price.html`、`spsspro-help-linear-regression.html`、`spsspro-help-auto-solver.html`、`spsspro-terms.html` | SPSSPRO 原始 HTML 证据 |
| `spssau-legal.html`、`spssau-privacy.html` | SPSSAU 版权/隐私证据 |

### 主要公开来源

- SPSSAU：[官网](https://spssau.com/)、[AI Agent 产品页](https://spssau.com/aiagent.html)、[AI 分析报告页](https://spssau.com/aireports.html)、[AI Agent 前端](https://ai.spssau.com/)、[AI Agent 帮助](https://spssau.com/helps/ai/aiagent.html)、[AI 报告帮助](https://spssau.com/helps/ai/aireports.html)、[AI Agent 技巧](https://spssau.com/helps/ai/aiagentskill.html)、[AI 报告技巧](https://spssau.com/helps/ai/aireportskill.html)、[上传数据](https://spssau.com/helps/basics/uploaddatas.html)、[OLS 帮助](https://spssau.com/helps/conometricstudy/olsregression.html)、[三线表](https://spssau.com/helps/otherdocuments/threelinetable.html)、[会员版本详情](https://spssau.com/helps/accountsrelated/membertypedetail.html)、[版权声明](https://spssau.com/legal.html)、[隐私政策](https://spssau.com/privacy.html)
- SPSSPRO：[官网](https://www.spsspro.com/)、[会员价格](https://www.spsspro.com/price/)、[线性回归帮助](https://www.spsspro.com/help/linear-regression/)、[差异分析自动求解器](https://www.spsspro.com/help/difference_analysis_automatic_solver/)、[服务协议](https://www.spsspro.com/terms/)、[robots.txt](https://www.spsspro.com/robots.txt)、[开放接口平台](https://openapi.spsspro.com/dev_doc/%E5%BC%80%E6%94%BE%E5%B9%B3%E5%8F%B0%E4%BB%8B%E7%BB%8D)、[S-HUB 连接器（第三方）](https://www.s-hub.cn/help/linkup/257510.html)
- ChatSPSS：[官网](https://chatspss.cn/)、[帮助/教程 sitemap](https://chatspss.cn/sitemap.txt)、[第三方目录介绍](https://shshi.cn/site/5355/)、[欧洲同名教学工具（区分）](https://www.sv-europe.com/meet-chatspss-your-ai-powered-spss-tutor/)
- 其他候选：SPSSAI（[spss-ai.com](https://xinlian.spss-ai.com/)，本次抓取失败，仅检索摘要）、百度百科 ChatSPSS 词条【二手】
- 学术合规：[GB/Z 290-2026 标准页](https://std.samr.gov.cn/gb/search/gbDetailed?mode=p&id=Ykvpm6KrMHk%3D)
- 二手报道（仅作旁证）：SPSSAU 接入 DeepSeek V3（知乎，403 限制，未取证成功）；SPSSPRO 文本分析调用 DeepSeek（公众号）；SPSSPRO AI 解读/导出 PDF·Word（知乎/检索摘要）

### 调研限制

1. 未登录，登录后界面（分析结果页、报告列表、付费流程）未实测；相关描述来自帮助文档与公开 JS。
2. 模型名、系统提示词、温度等参数在服务端，未获取；SPSSAU 认为多模态、模型名未公开。
3. 未调用任何需鉴权接口（`/api/status` 401 即停）；未上传数据、未做任何写操作。
4. PDF 导出、SPSSPRO 报告导出、ChatSPSS 模型等属于**推断/二手**，已在正文标注。
5. 页面与价格可能随版本变化；本文以 2026-11-30 快照为准。
