# API 参考、架构与开发指南

本文档面向开发者与进阶用户，涵盖系统分层架构、数据状态机、主要 API 端点、简历渲染接口、本地模拟验证以及测试与 CI 基线。

---

## 1. 分层架构与目录结构

项目采用面向本地单体应用的实用分层架构（未引入独立纯 `domain/` 层，部分领域规则就近位于 Service、Schema 或 ORM 模型中）：

```text
API Route → Application Service → Repository → SQLAlchemy DB (SQLite)
          ↘ Pydantic Schema
```

- `app/api/routes/`：HTTP 参数解析、鉴权、异常映射与响应转换。
- `app/api/dependencies.py`：跨路由共享的 FastAPI 依赖提供者，避免 API 模块互相导入。
- `app/services/`：LLM 调用、简历解析/排版/PDF、匹配工作流、投递台账及浏览器任务编排。
  - 浏览器自动化以 `browser_automation.py` 为兼容门面，具体职责拆分为 `browser_event_handler.py`、`browser_task_actions.py`、`browser_targeting.py`、`browser_fill_plan.py` 与 `browser_errors.py`。
- `app/repositories/`：数据库查询与持久化。
- `app/database/models/`：SQLAlchemy Async ORM 模型定义。
- `app/schemas/`：Pydantic 请求/响应及跨层数据模型。
- `app/core/`：全局配置、本地 `.env` 写入与日志上下文（请求 ID、任务 ID、协议消息 ID）。
- `app/web/`、`app/templates/`、`app/static/`：Jinja2 页面路由与原生 HTML/CSS/JS 前端资源。

### 仓库目录一览

```text
app/
├── api/
│   ├── dependencies.py         # 跨路由共享依赖
│   └── routes/                 # FastAPI API 路由
├── core/                       # 环境配置、日志上下文和本地环境变量
├── database/                   # 数据库模型、会话与初始化脚本
├── repositories/               # 数据访问层
├── schemas/                    # Pydantic 请求与响应模型
├── services/                   # 大模型、简历、匹配、投递和 PDF 服务
├── static/                     # 原生 CSS 与 JavaScript 模块
├── templates/                  # Jinja2 页面与简历 PDF 模板
├── web/                        # Web 页面路由
├── workers/                    # Browser Worker（仅本地模拟验证）
└── main.py                     # FastAPI 应用入口
browser_extension/              # Edge / Chrome Manifest V3 浏览器助手
├── adapters/                   # BOSS 与本地模拟页操作适配器
├── icons/                      # 16/32/48/128px 扩展图标
├── shared/                     # 通用采集、协议、配置和侧栏状态
├── tests/                      # 扩展单元测试（node:test）
└── sidepanel.*                 # 岗位分析侧栏
docs/                           # 指南、验收清单与设计记录
migrations/                     # Alembic 数据库迁移脚本
tests/                          # 后端自动化测试（pytest）
.github/                        # GitHub Actions CI 与 Dependabot 配置
```

---

## 2. 数据边界与状态机

系统将 **浏览器分析过程记录**（表 `application_tasks`）与 **已确认投递记录**（表 `job_applications`）严格解耦：

- 分析过程记录描述单个岗位在投递前的读取、字段确认、约束筛选、消息准备与异常处理，可在无投递记录时独立运行。
- 投递记录仅记录已确认提交成功的申请（手动补录 `manual`，或受支持页面观察到明确发送成功证据后幂等写入 `semi_auto`；底层枚举保留 `full_auto`）。

### 分析过程状态机（`application_tasks`）

```text
draft | ready -> cancelled
ready -> running -> succeeded | failed | cancelled
running -> waiting_user -> running | succeeded | skipped | cancelled
```

### 投递跟进状态（`job_applications`）

固定枚举：`submitted`（已投递）、`contacting`（沟通中）、`interviewing`（面试中）、`offered`（已录用）、`rejected`（已拒绝）、`closed`（已结束，前端视图归并至「已拒绝」）。

---

## 3. 主要 API 端点

服务启动后可访问 Swagger UI（`http://127.0.0.1:8000/docs`）查看完整请求/响应 Schema。

### 系统与模型配置

| 路径 | 方法 | 用途 |
| --- | --- | --- |
| `/api/health` | `GET` | 健康检查（执行 `SELECT 1`，数据库异常时返回 503） |
| `/api/config/status` | `GET` | 查询模型配置状态 |
| `/api/model-config` | `GET`, `PUT` | 查询或更新当前启用模型配置（API Key 不回显） |
| `/api/model-configs` | `GET`, `POST` | 查询全部模型配置或新增模型配置 |
| `/api/model-configs/{id}` | `PUT`, `DELETE` | 编辑或删除指定模型配置 |
| `/api/model-configs/{id}/activate` | `POST` | 将指定模型设为当前启用 |
| `/api/model-configs/{id}/test` | `POST` | 测试指定模型的连接 |
| `/api/llm/test` | `POST` | 测试模型接口连接 |

### 简历与 PDF 渲染

| 路径 | 方法 | 用途 |
| --- | --- | --- |
| `/api/resumes` | `GET`, `POST` | 查询或创建简历 |
| `/api/resumes/{id}` | `GET`, `PATCH`, `DELETE` | 查询、更新或删除简历 |
| `/api/resumes/import-file` | `POST` | 上传并解析 PDF/DOCX 简历（含 Word 文本框） |
| `/api/resumes/tailor` | `POST` | 生成岗位定制简历与求职信 |
| `/api/resumes/{id}/preview` | `GET` | 结合模板、主题色、模块顺序和证件照配置实时返回 HTML 预览 |
| `/api/resumes/{id}/pdf` | `GET` | 使用 HTML/CSS 和本机 Microsoft Edge 导出标准简历 PDF |
| `/api/resumes/{id}/highlighted-pdf` | `GET` | 由 AI 选取重点词句，在原始简历内容上导出重点标亮版 PDF |

### 岗位、匹配与投递台账

| 路径 | 方法 | 用途 |
| --- | --- | --- |
| `/api/jobs` | `GET`, `POST` | 查询或创建岗位 |
| `/api/jobs/import-text` | `POST` | 使用大模型从招聘原文解析结构化岗位 |
| `/api/job-matches` | `GET` | 查询历史匹配记录 |
| `/api/job-matches/analyze` | `POST` | 执行简历与岗位匹配分析 |
| `/api/job-matches/{id}` | `DELETE` | 删除一条历史匹配记录（不影响简历与岗位） |
| `/api/job-applications` | `GET`, `POST` | 查询已确认投递或手动补录投递 |
| `/api/job-applications/{id}` | `GET`, `PATCH`, `DELETE` | 查询、更新跟进状态或删除投递记录 |

### 浏览器助手、分析任务与约束

| 路径 | 方法 | 用途 |
| --- | --- | --- |
| `/api/automation-preference` | `GET`, `PUT` | 查询或保存全局岗位约束与推荐分数线 |
| `/api/automation-tasks` | `GET`, `POST` | 查询或创建分析任务 |
| `/api/automation-tasks/page` | `GET` | 分页查询任务（支持 `page`、`page_size`、`include_terminal`） |
| `/api/automation-tasks/{id}` | `GET` | 查询单个任务 |
| `/api/automation-tasks/{id}/events` | `GET` | 查询脱敏后的任务事件时间线 |
| `/api/automation-tasks/{id}/actions` | `POST` | 执行 `start` / `continue` / `skip` / `cancel` / `generate_message` / `fill_message` / `confirm_job` |
| `/api/automation-tasks/events/cleanup` | `POST` | 一键清理可恢复失败事件与未识别岗位的重试失败任务 |
| `/api/browser-extension/pairing-code` | `POST` | 生成一次性六位扩展配对码 |
| `/api/browser-extension/pair` | `POST` | 用配对码换取短期会话令牌 |
| `/api/browser-extension/status` | `GET` | 查询扩展连接状态与当前授权页面 |
| `/api/browser-extension/resume-options` | `GET` | 获取侧栏可选简历摘要 |
| `/api/browser-extension/job-extraction` | `POST` | 接收授权页证据并执行通用岗位提取 |
| `/api/browser-extension/job-page-identity-changed` | `POST` | 页面身份变化时使旧分析失效 |
| `/api/browser-extension/ws` | `WebSocket` | 扩展与本机服务之间的版本化任务协议 |
| `/api/mock-application/submit` | `POST` | 接收本地模拟招聘申请表单 |

### 常用回答（后端保留）

| 路径 | 方法 | 用途 |
| --- | --- | --- |
| `/api/answer-profile` | `GET` | 查询常用回答配置 |
| `/api/answer-profile/{field_key}` | `PUT`, `DELETE` | 保存或删除指定字段的常用回答 |

> 「常用回答」前端隐藏区域与静态轮询脚本已移除以避免无效请求，后端接口、数据表与自动填写优先级策略（优先取简历字段，缺失再取常用回答，敏感字段始终交由人工）完整保留。

#### 创建分析任务请求示例

```json
{
  "mode": "semi_auto",
  "resume_id": 1,
  "job_id": 1,
  "target_url": "http://127.0.0.1:8000/ui/mock-application",
  "collector_key": "mock",
  "adapter_key": "mock"
}
```

> 说明：使用 `collector_key: "universal"` 时可不预先创建岗位，由当前授权页面提取结果自动建岗或更新；真实站点仅在存在已验证的操作适配器（当前为 BOSS 具体岗位页）时支持填入消息。

---

## 4. Browser Worker 本地开发验证

本地提供模拟招聘申请页 `/ui/mock-application` 用于验证表单识别与受控填表流程。启动本地服务并创建一个 `running` 状态的半自动任务后，可执行：

```powershell
python -m app.workers.browser_worker --task-id 1
```

Worker 会调用本机 Microsoft Edge 打开模拟申请页、记录识别到的表单字段并将任务转入 `waiting_user`。该命令仅用于本地开发验证，**不支持真实招聘网站，也不会自动提交表单**。

---

## 5. 测试、静态检查与 CI

### 常用校验命令

```powershell
# 后端单元测试与覆盖率（门槛 >= 70%）
python -m pytest -q --cov=app --cov-report=term-missing --cov-fail-under=70

# 静态检查（Ruff + Pyright）
python -m ruff check app tests migrations
python -m pyright

# 浏览器扩展单测与 JS 语法检查
node --test browser_extension/tests/*.test.mjs
Get-ChildItem app/static/js, browser_extension -Recurse -Filter *.js |
    ForEach-Object { node --check $_.FullName }
```

### CI 与依赖更新

- **GitHub Actions**（[`.github/workflows/ci.yml`](../.github/workflows/ci.yml)）：在推送到 `master` / `feature/**` 或创建/更新 PR 时自动运行两个并行任务：
  - `backend`（Python 3.15）：依赖一致性检查（`pip check`）、字节码编译检查、Ruff、Pyright 与完整 `pytest`（语句覆盖率 ≥ 70%）。
  - `browser-extension`（Node.js 22）：运行 `node --test` 与全量 JS 语法检查。
- **Dependabot**（[`.github/dependabot.yml`](../.github/dependabot.yml)）：每周一检查 `pip` 依赖和 GitHub Actions 版本，小版本与补丁更新合并 PR，主版本保持独立 PR。
