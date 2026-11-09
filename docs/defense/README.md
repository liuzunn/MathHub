# MathHub 毕业设计答辩材料

本目录包含 2026 届毕业设计答辩用的 PPT、架构图、证据图与可复现构建脚本。

## 交付物

| 文件 | 用途 |
|---|---|
| MathHub-毕业设计答辩.pptx | 答辩主文件，14 页，含演讲者备注 |
| MathHub-毕业设计答辩.pdf | 固定版式预览/备份 |
| mathhub-architecture.drawio | 可编辑的系统架构图（draw.io） |
| mathhub-architecture.png | 架构图位图（PPT 使用其裁切版） |
| mathhub-evidence.png | 工程证据图（性能与测试） |
| assets/ | 答辩用的页面截图裁切 |
| build/ | 可复现的生成脚本（Python + PIL / matplotlib / python-pptx） |

## 页面结构

1. 封面
2. 背景与目标：资料、AI 依据、课程权限三个断点
3. 系统架构：Vue SPA → Nginx → Spring Boot → MySQL / FastAPI / Chroma / Ollama
4. 身份与授权：会话/CSRF、角色、课程、资源四层判断
5. 资源闭环：上传 → 解析 → 嵌入 → 发布 → 检索，失败可重试
6. AI 问答：授权范围 → 检索 → 引用 → 拒答
7. 知识图谱：节点、关系、资料关联
8. 门户与搜索：首页、全局搜索、竞赛/工具入口
9. 三种工作台：学生、教师、管理员
10. 工程证据：151 后端 / 42 前端 / 27 E2E，p95 与 LCP
11. 部署与运维：单机 HTTP、备份、恢复、日志、健康检查
12. 现场演示：5 分钟学习路径
13. 边界与下一步：Redis、HTTPS、全文检索、OCR/SSE、legacy 分页
14. 致谢

## 演示数据快照（开发库，2026-11-09）

- 11 个账号、1 门课程、4 个课程成员
- 5 份资料、9 个可检索片段
- 3 个 AI 会话、10 条消息
- 10 个竞赛、22 条赛题/论文条目、4 个工具
- 6 个知识节点、5 条关系（答辩前补种）

## 重建方式

在仓库根目录执行：

~~~powershell
# 1) 生成架构图与 drawio
python docs/defense/build/make_architecture.py

# 2) 生成工程证据图（需要 matplotlib）
python docs/defense/build/make_evidence_figure.py

# 3) 生成 PPTX（读取 docs/screenshots 与 docs/defense/assets）
python docs/defense/build/build_pptx.py

# 4) 可选：用 PowerPoint 导出 PDF / PNG
powershell -File docs/defense/build/export.ps1
~~~

> 构建脚本使用 bundled Python；若本机没有 matplotlib，先执行 pip install matplotlib。

## 注意事项

- PPT 不写入任何账号密码；演示账号与密码见验收清单/密码管理器。
- 截图来自开发环境：audit-student、audit-teacher、admin。
- 架构图与证据图是答辩辅助材料；真实运行状态以现场演示为准。
- B5 公网 HTTPS/Redis/Prometheus 已按毕设范围简化，不在本 PPT 中承诺。
