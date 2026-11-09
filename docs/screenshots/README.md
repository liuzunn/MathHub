# 截图索引

截图用于设计审计与验收证据，统一由 Playwright 在 Chromium 下以 1x 缩放、`prefers-reduced-motion: reduce` 拍摄。拍摄日期：2026-11-07（Phase 10）。

## 本轮（Phase 10–11）

| 文件 | 页面 | 视口 |
|---|---|---|
| `home-1440.png` / `home-768.png` / `home-390.png` | 门户首页 | 1440 / 768 / 390 |
| `login-1440.png` | 登录页（含密码可见与限速提示位） | 1440 |
| `competitions-1440.png` | 竞赛目录 | 1440 |
| `competition-detail-1440.png` | 竞赛详情与赛题/论文条目 | 1440 |
| `competition-filters-1440.png` | 年份 + 类型筛选结果（1/8 条） | 1440 |
| `course-detail-1440.png` | 课程详情与资料预览入口 | 1440 |
| `resource-manager-1440.png` | 教师资源管理（拖放、筛选） | 1440 |
| `resource-preview-1280.png` | PDF 在线预览弹窗（无头 Chromium，内容区空白属已知限制） | 1280 |
| `resource-preview-edge-1280.png` | PDF 在线预览（系统 Edge，正常渲染页面内容） | 1280 |
| `resource-confirm-1440.png` | 撤回资源二次确认 | 1440 |
| `assistant-conversation-1440.png` | AI 助手回答与引用 | 1440 |
| `assistant-render-1440.png` | 回答渲染（markdown-it + KaTeX） | 1440 |
| `assistant-render-edge-1440.png` | 回答渲染复核（系统 Edge，公式/列表/粗体） | 1440 |
| `assistant-citations-1440.png` | PDF 第 1 页与 PPTX 第 2 张幻灯片引用 | 1440 |
| `pagination-courses-1440.png` / `pagination-courses-390.png` | 课程目录分页条 | 1440 / 390 |
| `pagination-resources-1440.png` / `pagination-resources-390.png` | 课程资料分页条 | 1440 / 390 |
| `competition-pagination-1440.png` | 竞赛赛题/论文分页与筛选 | 1440 |
| `search-1440.png` / `search-390.png` | 全局搜索分组结果 | 1440 / 390 |
| `home-latest-1440.png` | 首页“最新资料”卡片 | 1440 |
| `resource-manager-pagination-1440.png` | 资源管理分页与筛选 | 1440 |
| `assistant-390.png` | AI 助手移动端 | 390 |
| `teacher-feedback-1440.png` | 教师问答反馈概览 | 1440 |
| `admin-users-1440.png` / `admin-users-390.png` | 管理员账号与角色 | 1440 / 390 |
| `admin-audit-1440.png` | 管理员审计日志 | 1440 |
| `admin-audit-tab-1440.png` | 管理员审计日志（切换标签后） | 1440 |
| `student-dashboard-1440.png` | 学生工作台 | 1440 |
| `account-settings-1440/390.png` | 账号设置（资料 + 改密） | 1440 / 390 |
| `admin-courses-1440/390.png` | 管理员课程授权（列表、成员、负责人） | 1440 / 390 |
| `knowledge-graph-1440.png` | 知识图谱 | 1440 |

> 2026-11-07 复核补充：`assistant-render-1440.png` 与 `admin-audit-tab-1440.png` 由 Playwright（系统 Edge channel）拍摄。

## 早期留存

`home-before-1440.png` 为首页改版前对照；`course-detail.png`、`course-members.png`、`resource-failed.png`、`resource-retry*.png`、`competition-detail.png`、`tool-detail.png`、`assistant.png`、`knowledge-graph.png`、`admin-users.png`、`student-dashboard.png` 为 Phase 9 证据，保留用于对比，不再代表当前界面。

> 预览截图中 PDF 内容区为空白，是无头 Chromium 不加载 PDF 插件的已知限制；`resource-preview-edge-1280.png` 已用系统 Edge 确认真实浏览器可正常渲染。无头截图仅用于证明弹窗、内联响应与查看器壳层可用。