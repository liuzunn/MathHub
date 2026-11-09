# E2E 交互回归

零框架依赖的 Playwright 脚本，覆盖 Phase 10/11 的 27 条关键交互。默认访问开发环境 `http://localhost:5173`，也可指向生产栈 `http://localhost:8081`。

## 前置条件

1. 前端与后端已启动，数据库已执行 V1–V5 迁移。
2. 至少存在以下数据（与当前演示库一致）：
   - 一门可管理课程（默认 id `4`，可用 `MATHHUB_COURSE_ID` 覆盖），课程内有已发布的 PDF 资源；
   - 竞赛 `cmcm` 至少有 2024 年与「优秀论文」条目；
   - 管理员、教师、学生各一个可用账号。
3. 安装浏览器：`npx playwright install chromium`；如果本机只有 Edge，脚本会自动回退到 `channel: msedge`，也可用 `MATHHUB_BROWSER_CHANNEL=msedge` 强制指定。

## 运行

```powershell
cd frontend
$env:MATHHUB_WEB_URL = "http://localhost:5173"
$env:MATHHUB_STUDENT_USER = "audit-student"
$env:MATHHUB_STUDENT_PASSWORD = "<student-password>"
$env:MATHHUB_TEACHER_USER = "audit-teacher"
$env:MATHHUB_TEACHER_PASSWORD = "<teacher-password>"
$env:MATHHUB_ADMIN_USER = "admin"
$env:MATHHUB_ADMIN_PASSWORD = "<admin-password>"
npm run test:e2e
```

缺少某个角色账号时，该角色的用例标记为 `SKIP`，不会误报通过；任何失败以退出码 1 结束，并把截图写入 `frontend/test-results/`。

## CI

仓库根目录的 `.github/workflows/ci.yml` 在推送/PR 时运行后端测试与前端构建。E2E 任务仅在仓库变量 `MATHHUB_E2E_URL` 指向一个可访问环境时运行，账号通过 `MATHHUB_*_USER` / `MATHHUB_*_PASSWORD` Secrets 注入；缺少账号时用例标记 SKIP。本地仍按上面的命令运行完整 27 条。

## 覆盖清单

| 用例 | 角色 | 说明 |
|---|---|---|
| assistant-suggestions | student | 助手空态显示建议问题 |
| assistant-answer-render | student | 含 LaTeX 的历史回答生成 KaTeX 节点且无残留定界符 |
| assistant-clear-session | student | 新建 → 清空 → 会话数回到初始值 |
| competition-year-filter | 公开 | 2024 筛选减少条目 |
| competition-type-filter | 公开 | 年份 + 优秀论文双重筛选继续收窄 |
| resource-withdraw-confirm | teacher | 撤回弹窗出现，取消后状态不变 |
| resource-dropzone | teacher | 拖入 PDF 夹具后被接受 |
| resource-preview-dialog | teacher | 预览弹窗与 iframe 正常打开/关闭 |
| admin-audit-tab | admin | 审计页有记录或空状态 |
| admin-self-protection | admin | 自己的停用按钮被禁用 |
| pagination-legacy-and-envelope | student | 无参数返回数组，`page=0&size=10` 返回 envelope 并回显 |
| pagination-stable-pages | student | 资源两页无重复、`total` 一致 |
| pagination-ui-total | student | 课程目录显示“共 N 条”与页码，上下页状态正确 |
| pagination-session-list | student | 会话 legacy 数组 + 分页 envelope |
| pagination-admin-users | admin | 管理员用户 legacy 数组 + 分页 envelope |
| pagination-competition-filter-total | 公开 | 竞赛 year/type 过滤与分页 total 同时生效 |
| legacy-pagination-metric | admin | `/actuator/metrics/mathhub.pagination.legacy` 记录端点标签 |
| search-grouped-results | student | 关键词分组搜索 + type 过滤不泄漏其它分组 |
| latest-resources | student | 最新资料 API 与首页卡片一致（≤5） |
| directory-course-filter | student | 课程目录关键词筛选与无结果空态 |
| resource-manager-pagination | teacher | 资源管理分页条与关键词筛选 |
| account-profile-update | student | 修改显示名 → 头部同步 → 还原 |
| account-password-validation | student | 两次新密码不一致时前端拦截，不发请求 |
| admin-course-authorization | admin | 课程授权页加载成员、负责人切换与还原 |
| login-throttle | 公开 | 第 6 次错误登录返回限速提示 |

> 脚本只读业务数据；仅「新建/清空会话」与「登录限速」会产生可回收的临时数据。