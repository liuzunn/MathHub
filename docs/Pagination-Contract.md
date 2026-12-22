# 分页契约（Pagination Contract）

| 项目 | 内容 |
|---|---|
| 文档状态 | **已评审通过（v0.2）**；评审决议与实施约束见第 13 节 |
| 适用范围 | Phase 11 B1 / B2 列表分页 |
| 生效条件 | 评审通过后随 B1 后端实现一起生效；评审前不改任何接口 |
| 关联文档 | `docs/Phase-11-Plan.md` 3.2–3.6、`docs/MathHub-实施文档.md` API 章节 |
| 基线 | Phase 11 P0 完成；后端 76 例、前端 Vitest 16 例、E2E 11 例通过 |

## 1. 目的与范围

### 1.1 目的

为当前返回 JSON 数组的列表接口引入统一、可验证的分页语义，同时保证兼容期内现有调用方不中断。契约先于实现，后端与前端均以本文件为验收依据。

### 1.2 范围内（B1 / B2）

| 批次 | 端点 |
|---|---|
| B1 | `GET /api/v1/courses`、`GET /api/v1/courses/{courseId}/resources` |
| B2 | `GET /api/v1/chat/sessions`、`GET /api/v1/admin/users`、`GET /api/v1/competitions/{slug}/items`、`GET /api/v1/admin/audit`（对齐） |

### 1.3 范围外（明确不做）

| 端点/能力 | 原因 | 后续 |
|---|---|---|
| `GET /api/v1/competitions`、`GET /api/v1/tools` | 公开目录，数据量小且为完整清单 | 若超过 100 条再评估 |
| `GET /api/v1/courses/{courseId}/members` | 课程成员管理页，当前规模小 | B4 管理员授权页时评估 |
| `GET /api/v1/graph` | 返回 `nodes + edges` 聚合，不是列表 | 不套分页 |
| `GET /api/v1/chat/sessions/{id}` 内嵌 `messages` | 会话详情整体读取，分页会改变阅读模型 | 单独设计消息游标 |
| `GET /api/v1/teacher/feedback` 内嵌数组 | 概览聚合，最多 5 条低分反馈 | 不套分页 |
| 全文搜索、keyset/游标分页、总数估算 | 非本期目标 | 按需单独立项 |

## 2. 术语

| 术语 | 定义 |
|---|---|
| 旧数组模式（legacy） | 请求未出现 `page`/`size` 参数时，响应体仍为 JSON 数组 |
| 分页模式（paged） | 请求出现任一 `page`/`size` 参数时，响应体为统一 envelope |
| envelope | `{ items, total, page, size }` |
| 稳定排序 | 业务排序字段之后追加唯一键（`id`）作为最终排序，保证同一数据集下翻页不重复、不遗漏 |
| total | 应用鉴权与过滤条件、未应用 `LIMIT/OFFSET` 前的记录总数 |
| 空页 | `page` 超出最后一页，仍返回 200，`items=[]`，`total` 不变 |

## 3. 统一响应

### 3.1 envelope

```json
{
  "items": [],
  "total": 0,
  "page": 0,
  "size": 20
}
```

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `items` | array | 可为空 | 元素结构与现行端点完全一致，不因分页改变 |
| `total` | number (long) | ≥ 0 | 鉴权 + 过滤后的总数，不受分页影响 |
| `page` | number (int) | ≥ 0 | 从 0 开始，回显请求值或默认 0 |
| `size` | number (int) | 1–100 | 回显生效值（默认 20） |

约束：

- 不新增其他顶层字段；客户端必须忽略未知字段，便于后续扩展。
- `items` 元素字段不变，禁止在 B1/B2 中顺带修改 DTO。
- 响应 `Content-Type: application/json`、HTTP 200 不变。
- `total=0` 时 `items` 必须为 `[]`，不得为 `null`。

### 3.2 旧数组模式

```json
[
  { "id": 4, "code": "DASH-2026", "title": "双端演示课程" }
]
```

仅用于兼容期；B2 结束时移除（见 5.3）。

### 3.3 参数与校验

| 参数 | 默认值 | 合法范围 | 非法输入 | 结果 |
|---|---|---|---|---|
| `page` | 0 | 整数，≥ 0 | `-1`、`abc`、`1.5`、空值 | 400 `VALIDATION_FAILED` |
| `size` | 20 | 整数，1–100 | `0`、`101`、`abc`、空值 | 400 `VALIDATION_FAILED` |
| 其他参数 | — | — | — | 忽略；各端点既有过滤参数语义不变 |

校验规则：

- **超限不截断**：`size=101` 返回 400，不静默改为 100；`page=-1` 返回 400，不静默改为 0。
- **空值视为非法**：显式出现 `page=` 或 `size=` 且值为空时返回 400，不按缺省处理。
- **重复参数不保证行为**：客户端不得重复传参；服务端行为不作契约承诺。
- 参数解析失败必须返回 400，不得落到 500。当前 `ApiExceptionHandler` 缺少类型转换异常处理，B1 必须补 `MethodArgumentTypeMismatchException`（同时覆盖 `year`、`actorId` 等既有参数）。

错误响应复用全局结构：

```json
{
  "code": "VALIDATION_FAILED",
  "message": "请检查提交内容。",
  "traceId": "6f1c2f6e-8a4e-4f0e-9f5e-2b6f0f2f7a11",
  "details": {
    "page": "必须为大于等于 0 的整数"
  }
}
```

- `details` 的键使用参数名；一次多个参数非法时全部列出。
- 401/403 的响应结构不变，不因分页改造而变化。

## 4. 兼容期规则

### 4.1 模式判定

以**原始查询参数是否出现**为准，不以绑定后的值是否为空为准：

| 请求示例 | 模式 | 响应 |
|---|---|---|
| `GET /courses` | legacy | 数组 |
| `GET /courses?page=0` | paged | envelope，`size=20` |
| `GET /courses?size=10` | paged | envelope，`page=0` |
| `GET /courses?page=1&size=20` | paged | envelope |
| `GET /courses?page=` | paged（非法） | 400 |
| `GET /admin/audit` | 始终 paged | 已是 envelope，不适用 legacy |

> **决策 D1（已采纳，2026-11-08）**：任一 page/size 参数出现即进入分页模式；v0.1 提到的“仅 page 触发、size 单独出现返回 400”备选方案不再使用。理由：size 单独出现时返回数组会被静默忽略，违反最小惊讶原则。

### 4.2 旧数组的排序变化

为稳定排序，旧数组在原有排序字段后追加 `id`：

- 仅当原排序字段取值相同（如课程同标题、资源同一时间戳）时，顺序可能与本版本不同。
- 主排序字段与方向不变；不视为语义破坏，但需在验收记录中注明。

### 4.3 兼容窗口

| 阶段 | 行为 | 退出条件 |
|---|---|---|
| B1 起 | 后端支持两种模式；前端先迁移课程、资源 | 两个页面 E2E 通过 |
| B2 | 迁移会话、用户、竞赛条目；审计对齐 | 仓库内所有调用方均显式传参 |
| B2 结束 | 删除 legacy 分支，数组响应不再返回 | 至少一个发布周期 + 验收清单登记 |

> **决策 D5（已采纳）**：移除 legacy 分支必须同时满足：① 13.3 的仓库内调用方全部显式传参；② 服务端 legacy 调用计数在一个发布周期内为 0；③ 验收清单登记。任一不满足则顺延，不得仅凭计划日期删除。

### 4.4 部署与回滚顺序

1. 先部署后端（兼容双模式），此时旧前端不受影响。
2. 再部署前端（显式传参）。
3. 回滚时**先回滚前端、再回滚后端**；若只回滚后端，已传参的前端会收到数组而解析失败。
4. 不涉及数据库迁移，回滚无需数据修复。

### 4.5 可观测性

- 兼容期在服务端记录 legacy 调用计数（日志字段或指标均可），用于判断何时可以移除分支。
- 不新增 `Deprecation`/`Sunset` 响应头，避免中间层缓存与客户端兼容问题；以文档与发布说明告知。

## 5. 端点矩阵

### 5.1 纳入分页的端点

| # | 端点 | 鉴权与过滤 | 现状 | 目标批次 | 稳定排序（追加 id） | 备注 |
|---|---|---|---|---|---|---|
| 1 | `GET /api/v1/courses` | 已登录；管理员全部，其余为 owner 或成员 | 数组，`ORDER BY title` | B1 | `title ASC, id ASC` | `DISTINCT` 查询需同步 count |
| 2 | `GET /api/v1/courses/{courseId}/resources` | `canReadCourse`；学生仅 `published`，上传者/课程 owner/管理员可见全部 | 数组，`created_at DESC` | B1 | `created_at DESC, id DESC` | `total` 必须与可见性条件一致 |
| 3 | `GET /api/v1/chat/sessions` | 已登录；仅本人 | 数组，`created_at DESC` | B2 | `created_at DESC, id DESC` | 会话标题等字段不变 |
| 4 | `GET /api/v1/admin/users` | `ROLE_ADMIN` | 数组，`ORDER BY id` | B2 | `id ASC` | 角色批量查询需按当前页 user id 限定 |
| 5 | `GET /api/v1/competitions/{slug}/items` | 公开；`year`、`type` 过滤 | 数组，`year DESC, item_type, id` | B2 | `year DESC, item_type ASC, id ASC` | `year IS NULL` 按 MySQL 规则排最后 |
| 6 | `GET /api/v1/admin/audit` | `ROLE_ADMIN`；`action`、`targetType`、`actorId` 过滤 | 已 envelope，`created_at DESC, id DESC` | B2 | 已稳定 | 仅统一默认值/校验；见 5.3 |

### 5.2 逐端点说明

**1. 课程列表**

- `total` 与列表使用同一 `WHERE`（owner、成员、admin 分支）与同一 `DISTINCT` 语义。
- `DISTINCT` + `COUNT(DISTINCT c.id)`；排序在主查询完成，count 不排序。
- 学生/教师只应看到自己可访问课程；管理员看到全部，与现行一致。

**2. 课程资源列表**

- 可见性条件：`r.status='published' OR r.uploader_id=当前用户 OR c.owner_id=当前用户 OR 管理员`。
- `total` 必须应用相同条件，不能只按 `course_id` 统计。
- 排序 `created_at DESC, id DESC`，避免同一秒上传的资源跨页漂移。

**3. 会话列表**

- `WHERE user_id = ?`；不得因分页泄露他人会话。
- `total` 为本人会话数。

**4. 管理员用户列表**

- 稳定排序 `id ASC`。
- 角色查询必须在分页后的用户 id 集合上执行，禁止先全表加载角色再切片。
- `total` 为全部用户数；当前无过滤参数，后续加搜索时再扩展。

**5. 竞赛条目**

- 过滤参数 `year`、`type` 与鉴权无关；`total` 为过滤后的条目数。
- 条目 DTO 不变；无附件条目的 `resourceId=null` 保持。

**6. 审计日志（对齐）**

- 已是 envelope，无 legacy 模式；B2 只做：
  - `page`/`size` 非法值从“静默截断”改为 400（见 D2）；
  - 默认值与上限与其他端点一致（0 / 20 / 100）；
  - `items` 字段名不变。
- 排序 `created_at DESC, id DESC` 已稳定，不改。

### 5.3 审计的特殊性

审计端点自 Phase 10 起返回 envelope，因此：

- 不参与 4.1 的模式判定；
- 不参与 B2 的 legacy 分支删除（本来就没有）；
- 兼容风险仅来自“非法参数由截断改为 400”，需在 B2 发布说明中标注。

## 6. 稳定排序与分页语义

### 6.1 SQL 模式

```sql
-- 列表
SELECT ... FROM ...
WHERE <鉴权 + 过滤>
ORDER BY <业务字段> <方向>, id <方向>
LIMIT ? OFFSET ?;

-- 总数
SELECT COUNT(*) FROM ... WHERE <同一鉴权 + 过滤>;
```

- `LIMIT` 使用 `size`，`OFFSET` 使用 `page * size`（`long` 计算，避免溢出）。
- 不允许对 `ORDER BY` 使用非确定性表达式（如 `RAND()`、无 `id` 兜底的 `created_at`）。
- 数据在两页请求之间发生增删时，offset 分页仍可能重复/遗漏；契约只保证“数据集不变时稳定”。需要强一致时另立 keyset 方案。

### 6.2 边界语义

| 场景 | 行为 |
|---|---|
| `total=0` | 200，`items=[]`，`page=0`，`size=默认/请求值` |
| `page` 超出最后一页 | 200，`items=[]`，`total` 不变 |
| `size` 等于 100 | 允许 |
| `size` 大于 100 | 400 |
| `page=0&size=20` 且总数 5 | `items` 5 条，`total=5` |
| 过滤后无结果 | 200，`items=[]`，`total=0` |

## 7. 迁移清单

### 7.1 后端（B1）

- [ ] 新增 `PageRequest`：解析原始字符串参数，区分“未出现 / 出现且合法 / 出现且非法”；提供 `offset()`。
- [ ] 新增 `PageResponse<T>`：`items,total,page,size`，静态工厂 `of(items,total,request)`。
- [ ] `ApiExceptionHandler` 增加 `MethodArgumentTypeMismatchException` → 400 `VALIDATION_FAILED`，`details` 使用参数名；覆盖既有 `year`、`actorId`。
- [ ] Controller 使用原始参数（`String page`/`String size` 或 `HttpServletRequest`）判定是否出现，禁止仅用 `Integer` 默认值判断。
- [ ] Service 增加 count + limit/offset；鉴权与过滤条件与列表查询完全一致。
- [ ] 稳定排序按第 5 节矩阵落地；`ORDER BY` 追加 `id`。
- [ ] `courses` 的 `DISTINCT` 与 count 语义对齐。
- [ ] `admin/users` 的角色查询改为按当前页 id 集合查询。
- [ ] Controller 负责模式判定；Service 统一返回 PageResponse，legacy 模式仅取 items 且不执行 count 查询（避免无谓开销）。
- [ ] 不新增数据库迁移；B1 必须对课程资源列表执行 EXPLAIN 并把结果记录到验收清单；若 filesort/扫描行数明显，另立 B1.1 评估 resources(course_id, created_at, id) 索引（D6）。

### 7.2 后端（B2）

- [ ] 会话、用户、竞赛条目接入分页。
- [ ] 审计校验从截断改为 400（若 D2 通过）。
- [ ] 删除 legacy 分支（仅在 4.3 退出条件满足后）。
- [ ] 更新 `docs/MathHub-实施文档.md` 的 API 说明与变更记录。

### 7.3 前端（B1）

- [ ] 新增 `usePagination`：`page,size,total,items,loading,error,load(),next(),prev(),reset()`；请求显式带 `page`/`size`。
- [ ] 新增 `PaginationBar.vue`：显示“共 N 条”、上一页/下一页、当前页/总页数；`aria-label`、键盘可达、390px 不溢出。
- [ ] 课程目录、课程详情资源列表迁移；空态、错误态、加载态不回归。
- [ ] usePagination 用 AbortController 丢弃过期响应，快速翻页不得让旧响应覆盖新页。
- [ ] PaginationBar 在 total ≤ size 时仍显示“共 N 条”，上/下页按钮禁用；显示当前页/总页数。
- [ ] 兼容期对数组响应保留 Array.isArray 解析；B2 删除。
- [ ] 兼容期保留对数组响应的解析（`Array.isArray`），B2 删除。
- [ ] URL 查询参数同步可后置，不阻塞 B1。

### 7.4 前端（B2）

- [ ] 会话列表、管理员用户、竞赛条目迁移。
- [ ] 审计页对齐错误处理（400 提示）。
- [ ] E2E 新增翻页用例，保留既有 11 条。

### 7.5 测试与文档

- [ ] 每个端点补契约测试（见第 8 节）。
- [ ] 前端补 `usePagination`/`PaginationBar` 组件测试。
- [ ] E2E 增加“翻页数据变化、总数不变、无重复”用例（目标 12+）。
- [ ] 更新 `docs/Acceptance-Checklist.md`，记录命令、结果、提交号。
- [ ] 更新 README 的 API/开发说明（如有）。

## 8. 测试矩阵

### 8.1 通用用例

| 编号 | 输入 | 期望 | 层级 |
|---|---|---|---|
| C1 | 不带 `page`/`size` | 旧数组，元素与改造前一致 | Controller 契约 |
| C2 | `page=0` | envelope，`size=20`，`page=0` | Controller 契约 |
| C3 | `page=1&size=5` | envelope 回显 1/5，`items≤5` | Controller 契约 |
| C4 | `size=100` | 200，允许 | Controller 契约 |
| C5 | `size=101`、`size=0` | 400，`details.size` | Controller 契约 |
| C6 | `page=-1` | 400，`details.page` | Controller 契约 |
| C7 | `page=abc`、`size=abc` | 400（不得 500） | Controller 契约 |
| C8 | `page=`、`size=` | 400 | Controller 契约 |
| C9 | `page` 超出最后一页 | 200，`items=[]`，`total` 不变 | Controller 契约 |
| C10 | 有过滤条件且结果非空 | `total` 与过滤后总数一致 | Service / 集成 |
| C11 | 连续两页 | 两页无交集，并集大小 = `min(total, 2*size)` | 本地集成 / E2E |
| C12 | 未登录/无权限 | 401/403 结构与改造前一致 | Controller 契约 |
| C13 | 元素 DTO | 字段与改造前完全一致 | Controller 契约（快照） |
| C14 | 分页 + 既有过滤参数（year/type/action） | 过滤仍生效，total 为过滤后数量 | Controller/集成 |

### 8.2 端点覆盖

| 端点 | 批次 | 必须覆盖 |
|---|---|---|
| `GET /courses` | B1 | C1–C13（C10 用管理员/成员两种视角） |
| `GET /courses/{id}/resources` | B1 | C1–C13（C10 用学生仅已发布、教师全部两种视角） |
| `GET /chat/sessions` | B2 | C1–C13（C10 为本人会话） |
| `GET /admin/users` | B2 | C1–C13 |
| `GET /competitions/{slug}/items` | B2 | C1–C13（C10 用 `year`/`type` 过滤） |
| `GET /admin/audit` | B2 | C2–C13（无 C1；C5/C6/C8 为“改 400”验证） |

说明：

- Controller 契约测试使用 `@WebMvcTest` + mock service，验证 HTTP 契约、校验与 envelope。
- `total` 正确性与排序稳定性依赖真实 SQL，无法在无数据库的 CI 中完全覆盖；由本地集成测试（MySQL）与 E2E 兜底，CI 保证契约层不回归。
- 若后续引入 Testcontainers，可将 C10/C11 纳入 CI；本期不新增该依赖。

## 9. 验收标准（Definition of Done）

- B1+B2 的 6 个端点契约测试通过；非法参数 400、空页 200 + 空数组、`total` 正确。
- 至少一个端点完成双页稳定性验证（两页无重复、无遗漏）。
- 课程目录与课程资源页在 390/768/1440 可翻页，键盘可达，显示“共 N 条”。
- E2E 12 条以上通过（既有 11 条 + 翻页），CI 绿色。
- 旧数组模式在 B1/B2 期间可用；B2 结束后按计划移除。
- 默认页性能 p95 < 1.5 s（沿用现有基线）。
- 文档、验收清单、发布说明同步；无数据库迁移。

## 10. 风险与对策

| 风险 | 影响 | 对策 |
|---|---|---|
| 排序不稳定 | 翻页重复/遗漏 | 所有列表追加 `id` 兜底；C11 双页测试 |
| `DISTINCT` + count 不一致 | `total` 与 `items` 矛盾 | 使用 `COUNT(DISTINCT c.id)`；同一 WHERE |
| 兼容分支长期残留 | 双模式维护成本 | B2 退出条件 + 验收清单登记；legacy 调用计数 |
| 前端一次性迁移 | 回归面大 | 先迁移两个页面，其余 B2；按页提交、可单页回滚 |
| 审计非法参数改 400 | 行为变化 | 发布说明标注；仅影响非法输入 |
| 大 offset 性能 | 深页变慢 | 当前数据量小；文档标注后续 keyset/summary 方案 |
| 参数存在性判断错误 | `size` 单独出现被忽略 | 使用原始查询参数判定；C2/C3 覆盖 |

## 11. 决策项（已评审，见第 13 节）

| 编号 | 议题 | 建议 | 备选 |
|---|---|---|---|
| D1 | 模式触发条件 | 任一 `page`/`size` 出现即 envelope | 仅 `page` 触发，`size` 单独出现返回 400 |
| D2 | 审计非法参数 | 与其他端点一致，返回 400 | 保留静默截断（不推荐） |
| D3 | 默认值与上限 | `size=20`，上限 100 | 其他值需给出理由 |
| D4 | 范围外清单 | 按 1.3 执行 | 将 members/competitions 纳入 B2 |
| D5 | legacy 移除时点 | B2 结束 + 一个发布周期 | 延后至 B3 |
| D6 | 资源列表索引 | 先不加，EXPLAIN 后决定 | B1 直接加复合索引 |

## 12. 变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v0.1 | 2026-11-08 | 首版草案：envelope、兼容规则、端点矩阵、迁移清单、测试矩阵、待评审决策 |
| v0.2 | 2026-11-08 | 评审通过：D1–D6 决议、调用方清单与 legacy 移除闸门、参数错误映射、Service 返回形态、AbortController、C14、D6 的 EXPLAIN 要求 |

## 13. 评审决议与实施约束（2026-11-08）

### 13.1 D1–D6 决议

| 编号 | 议题 | 决议 |
|---|---|---|
| D1 | 模式触发条件 | **采纳建议**：任一 page/size 出现即 envelope；size 单独出现不得返回数组 |
| D2 | 审计非法参数 | **采纳**：B2 起与其它端点一致返回 400；发布说明标注行为变化 |
| D3 | 默认值与上限 | **采纳**：size 默认 20、上限 100；page 默认 0 |
| D4 | 范围外清单 | **采纳** 1.3；competitions/tools 目录、成员、图谱、会话消息、教师反馈不纳入 B1/B2 |
| D5 | legacy 移除时点 | **采纳并加闸门**：B2 结束 + 一个发布周期 + 调用方清零 + legacy 计数为 0 |
| D6 | 资源列表索引 | **采纳**：B1 不加索引，但必须记录 EXPLAIN；filesort/扫描行数异常时另立 B1.1 |

### 13.2 实施约束（覆盖 7.1/7.3 的补充）

1. **错误映射**：B1 先补 MethodArgumentTypeMismatchException（以及手动解析的 NumberFormatException）→ 400 VALIDATION_FAILED，details 键为参数名；同时覆盖既有 year、actorId。禁止落到 500。
2. **参数判定**：Controller 用原始字符串参数（或 HttpServletRequest）判断“是否出现”，不得用 Integer 默认值反推；空串、空白串、重复参数按 3.3 与 4.1 处理。
3. **Service 形态**：Service 返回 PageResponse；legacy 路径只取 items，不执行 count；分页路径 count 与列表使用同一 WHERE/鉴权条件。
4. **排序兜底**：id 与主排序同向（如 created_at DESC, id DESC；title ASC, id ASC）；单一 id 排序用 id ASC。
5. **兼容计数**：legacy 模式记录计数（DEBUG 日志或轻量指标，含 endpoint），作为 D5 的移除依据；不得在响应里新增 Deprecation 头。
6. **测试分层**：CI 以 @WebMvcTest 契约层（C1–C13；C14 自 B2 起，B1 两个端点没有 year/type/action 过滤参数）为主；真实 SQL 的 total/双页稳定性用本地 MySQL 集成测试与 E2E 兜底，并在验收清单记录命令。
7. **范围控制**：B1 不改 DTO、不改数据库、不改鉴权；前端只迁移课程目录与课程详情资源两个页面。

### 13.3 仓库内调用方清单（legacy 移除前必须全部迁移）

| 端点 | 当前前端调用方 | B1 | B2 |
|---|---|---|---|
| GET /courses | DirectoryPage、HomePage、StudentDashboardPage、TeacherDashboardPage、ResourceManagerPage、CourseDetailPage（课程头部） | 课程目录 | 其余全部 |
| GET /courses/{id}/resources | CourseDetailPage、ResourceManagerPage、StudentDashboardPage、TeacherDashboardPage、KnowledgeManagerPage | 课程详情 | 其余全部 |
| GET /chat/sessions | AssistantPage、StudentDashboardPage | — | 全部 |
| GET /admin/users | AdminDashboardPage、CourseDetailPage（成员候选） | — | 全部 |
| GET /admin/audit | AdminDashboardPage | — | 全部 |
| GET /competitions/{slug}/items | CompetitionDetailPage | — | 全部 |

> B2 退出条件：上表“B2”列全部迁移，仓库内 grep 不再有未带 page/size 的调用（首页/仪表盘的少量计数型请求可改为显式 size=100 或新 summary 端点，需在 B2 说明）。

### 13.4 B1 执行顺序

1. PageRequest/PageResponse + 参数解析 + 400 映射（先写测试）；
2. 课程、课程资源 count/limit/offset 与稳定排序；
3. 契约测试 C1–C13（两端点）+ 本地集成双页校验（C14 于 B2 补齐）；
4. 前端 usePagination + PaginationBar，迁移课程目录与课程详情资源；
5. E2E 翻页用例（12+），更新验收清单与发布说明，CI 绿后提交。

### 13.5 遗留风险

- 本地 E2E 依赖演示账号与运行中的 dev 栈；CI 只跑契约层，真实 SQL 的 total/排序稳定性无法在 CI 自动验证（文档 8.2 已注明）。
- legacy 调用计数需要实现，否则 D5 闸门缺少证据；B1 可先落日志，B2 决定指标形态。
- 竞赛条目 year IS NULL 的排序依赖 MySQL 默认（DESC 时 NULL 最后）；若未来接入其它数据库需显式 NULLS LAST。
- 首页/仪表盘对 /courses 的调用可能只需要少量数据，B2 迁移时应评估 “size=100 + 前端切片” 是否合适，必要时另立 summary 端点。

## 14. Phase 12 数据分析端点（2026-12-01）

适用范围：`GET /api/v1/analysis/datasets`、`GET /api/v1/analysis/datasets/{id}/runs`。

| 项 | 规则 |
|---|---|
| 响应 | 仅 envelope：`{items,total,page,size}`；**不提供 legacy 数组模式** |
| 参数 | `page` 从 0 开始，默认 0；`size` 默认 20、范围 1–100；非数字/越界 400 |
| 排序 | 稳定排序 `created_at DESC, id DESC`；`total` 为过滤条件下总数 |
| 过滤 | datasets 支持 `courseId`；只返回当前用户有权数据集（uploader ∨ admin ∨ 课程可读） |
| 调用方 | `frontend/src/pages/AnalysisPage.vue`；随本端点实现一起迁移 |
| 测试 | 默认页、自定义页、上限、非法参数、空页、total 正确、双页不重复不遗漏 |

> 本端点不属于 B1/B2 的 legacy 兼容窗口，无兼容分支；未来移除 legacy 不影响本节。