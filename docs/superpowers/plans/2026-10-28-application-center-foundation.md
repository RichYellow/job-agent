# Application Center Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 建立独立自动投递中心，并保证投递记录只包含已确认成功的申请且支持手动补录。

**Architecture:** 将 `JobApplication` 收敛为成功投递事实，将 `ApplicationTask` 改为投递发生前的独立工作流，不再依赖投递记录。网页端把任务控制、常用回答和全自动约束放入 `/ui/automation`，把 `/ui/applications` 收敛为成功记录和人工跟进台账。

**Tech Stack:** Python 3、FastAPI、Pydantic、SQLAlchemy Async、Alembic、SQLite、Jinja2、Vanilla JavaScript、Pytest/httpx

**Spec:** `docs/superpowers/specs/2026-10-28-application-center-design.md`

## Global Constraints

- 投递记录只表示已确认提交成功的申请；不得再创建 `planned` 记录。
- 跟进状态仅允许 `submitted`、`contacting`、`interviewing`、`offered`、`rejected`、`closed`。
- 来源仅允许 `manual`、`semi_auto`、`full_auto`。
- 半自动和全自动任务创建在投递成功之前，因此任务不能依赖 `job_applications.id`。
- 全自动任务的 `max_submissions` 必须是正整数；本计划只保存和展示约束，不执行真实网站投递。
- 验证码、登录失效、未知必填项和不明确结果统一进入 `waiting_user`。
- 任务事件不得保存 API Key、登录凭证、Cookie 或完整敏感回答。
- 不实现验证码破解、指纹伪装、反爬绕过或后台跟踪招聘进度。
- 保留当前未提交工作树中的用户改动；每次提交前检查暂存差异，不夹带无关文件。
- Windows 沙箱内异步测试可能因 Proactor 本地套接字权限挂起；执行时使用已经验证的提升权限测试方式，不把该环境限制误判为项目故障。

## Review Focus

- 旧 `planned` 记录升级后必须变成任务且不再出现在投递记录 API；由 Task 1 的迁移测试固定。
- 同一个自动化成功回调重复到达时只能产生一条投递记录；由 Task 2 的幂等测试固定。
- 创建手动补录时缺少渠道或实际投递时间必须返回 422；由 Task 2 的 API 测试固定。
- 任务处于 `waiting_user` 时没有等待原因不得保存；由 Task 3 的状态机测试固定。
- 事件元数据包含 secret、token、cookie 或 api_key 键时必须拒绝或脱敏；由 Task 3 的事件测试固定。

---

### Task 1: 重建投递记录与自动化任务的数据边界

**Files:**
- Create: `migrations/versions/c9e4a2d7f130_reframe_application_workflow.py`
- Modify: `app/database/models/job_application.py`
- Modify: `app/database/models/automation_task.py`
- Modify: `app/database/models/__init__.py`
- Modify: `app/database/init_db.py`
- Modify: `migrations/env.py`
- Create: `tests/test_application_workflow_migration.py`

**Interfaces:**
- Produces: `JobApplication.source: Literal[manual, semi_auto, full_auto]`、新的六态跟进 `status`、必填 `channel` 与 `applied_at`、可空唯一 `idempotency_key`。
- Produces: 独立 `ApplicationTask(mode, resume_id, job_id, status, target_url, adapter_key, constraints_json, max_submissions, success_count, current_step, waiting_reason, error_code)`。
- Produces: 任务状态 `draft|ready|running|waiting_user|succeeded|failed|skipped|cancelled`。

- [x] **Step 1: 写迁移失败测试**

新增 `test_upgrade_moves_planned_application_to_task`：在临时 SQLite 数据库升级到 `b8d3f5a1c204`，插入一条 `planned` 记录，升级到 head 后断言该记录不在 `job_applications`，且存在 `mode='semi_auto'`、相同 `resume_id/job_id` 的任务。新增 `test_upgrade_maps_existing_follow_up_statuses`，断言 `viewed -> contacting`、`withdrawn -> closed`，其余已成功状态保留并补齐 `source='manual'`、缺失渠道为 `未记录`、缺失投递时间取原 `created_at`。

- [x] **Step 2: 运行迁移测试并确认失败**

Run: `pytest tests/test_application_workflow_migration.py -q`
Expected: FAIL，因为新迁移和新字段尚不存在。

- [x] **Step 3: 实现模型和 Alembic 数据迁移**

迁移先扩展任务表并从旧投递记录复制 `resume_id`、`job_id`、URL 和旧计划备注，再把旧任务状态映射为新状态：`waiting_review|blocked -> waiting_user`、`submitted -> succeeded`。没有任务的 `planned` 记录创建 `draft` 半自动任务；完成复制后移除这些非成功记录。重建约束时移除 `application_id` 依赖，并为 `mode`、`status`、`max_submissions` 与来源增加数据库检查约束。

- [x] **Step 4: 运行迁移测试和模型导入测试**

Run: `pytest tests/test_application_workflow_migration.py tests/test_automation_task_api.py tests/test_job_application_api.py -q`
Expected: 迁移测试 PASS；旧 API 测试可以因接口语义尚未更新而失败，但不得出现模型导入或数据库建表错误。

- [x] **Step 5: 提交该任务**

```bash
git add migrations/versions/c9e4a2d7f130_reframe_application_workflow.py app/database/models/job_application.py app/database/models/automation_task.py app/database/models/__init__.py app/database/init_db.py migrations/env.py tests/test_application_workflow_migration.py
git diff --cached --check
git commit -m "refactor: separate application records from automation tasks"
```

### Task 2: 只允许创建成功投递记录

**Files:**
- Create: `app/services/application_submission.py`
- Modify: `app/schemas/job_application.py`
- Modify: `app/repositories/job_application.py`
- Modify: `app/api/routes/job_application.py`
- Modify: `tests/test_job_application_api.py`

**Interfaces:**
- Consumes: Task 1 的 `JobApplication` 新字段和约束。
- Produces: `create_confirmed_application(session: AsyncSession, *, resume_id: int, job_id: int, source: ApplicationSource, channel: str, applied_at: datetime, idempotency_key: str | None = None, application_url: str | None = None, cover_letter: str | None = None, notes: str | None = None) -> tuple[JobApplication, bool]`，布尔值表示是否新建。
- Produces: `POST /api/job-applications` 仅作为手动补录，服务端强制 `source='manual'` 和初始 `status='submitted'`。
- Produces: `PATCH /api/job-applications/{id}` 只允许修改跟进状态、备注、下次跟进时间和非事实性展示字段，不允许把记录改回计划状态。

- [x] **Step 1: 改写 API 失败测试**

覆盖：成功手动补录返回 `source='manual'`、`status='submitted'`；缺少 `channel` 或 `applied_at` 返回 422；请求体伪造 `source='full_auto'` 不被接受；状态只能更新为六个已批准值；列表不返回任何未确认计划数据。

- [x] **Step 2: 写成功回调幂等失败测试**

直接调用 `create_confirmed_application` 两次并使用相同 `idempotency_key='task:7:job:3'`，断言返回相同记录 ID，第一次 `created=True`、第二次 `created=False`，数据库中只有一条记录。

- [x] **Step 3: 运行测试并确认失败**

Run: `pytest tests/test_job_application_api.py -q`
Expected: FAIL，因为旧接口仍允许 `planned` 且没有来源和幂等服务。

- [x] **Step 4: 实现成功投递服务与 API**

`ManualJobApplicationCreate` 只接收 `resume_id`、`job_id`、`channel`、`applied_at`、URL、求职信和备注。`JobApplicationUpdate` 使用 `model_fields_set` 保证未提供字段不会被写成空值。幂等键命中时返回已有记录，不再触发唯一约束异常。

- [x] **Step 5: 运行投递记录测试**

Run: `pytest tests/test_job_application_api.py -q`
Expected: PASS。

- [x] **Step 6: 提交该任务**

```bash
git add app/services/application_submission.py app/schemas/job_application.py app/repositories/job_application.py app/api/routes/job_application.py tests/test_job_application_api.py
git diff --cached --check
git commit -m "feat: enforce confirmed application records"
```

### Task 3: 重构自动化任务 API 和状态机

**Files:**
- Modify: `app/schemas/automation_task.py`
- Modify: `app/repositories/automation_task.py`
- Modify: `app/api/routes/automation_task.py`
- Modify: `tests/test_automation_task_api.py`

**Interfaces:**
- Consumes: Task 1 的独立 `ApplicationTask`。
- Produces: `POST /api/automation-tasks`，请求为 `AutomationTaskCreate(mode, resume_id, job_id?, target_url?, adapter_key?, constraints?, max_submissions?)`。
- Produces: `POST /api/automation-tasks/{task_id}/actions`，请求动作仅允许 `start|continue|skip|cancel`。
- Produces: `GET /api/automation-tasks?include_terminal=false` 和现有任务、事件详情接口。
- Produces: `transition_automation_task(...)` 只允许 `draft -> ready|cancelled`、`ready -> running|cancelled`、`running -> waiting_user|succeeded|failed|cancelled`、`waiting_user -> running|skipped|cancelled`。

- [x] **Step 1: 改写任务 API 失败测试**

覆盖半自动任务无需投递记录即可创建；不存在的简历或岗位返回 404；全自动缺少正整数 `max_submissions` 返回 422；半自动缺少 `job_id` 返回 422；动作端点拒绝非法转换；终态不可继续转换。

- [x] **Step 2: 添加等待原因和事件脱敏失败测试**

断言转换到 `waiting_user` 但未提供原因时返回 409。调用 `append_automation_task_event` 时传入包含 `api_key`、`token`、`cookie`、`secret` 的嵌套字典，断言保存值统一为 `"[REDACTED]"`。

- [x] **Step 3: 运行测试并确认失败**

Run: `pytest tests/test_automation_task_api.py -q`
Expected: FAIL，因为任务仍依赖 `application_id` 且状态名称未更新。

- [x] **Step 4: 实现约束校验、动作 API、状态机和递归脱敏**

定义 `AutomationConstraints` 精确字段：`include_keywords`、`exclude_keywords`、`locations`、`remote_preference`、`salary_min`、`salary_max`、`experience_levels`、`education_levels`、`employment_types`、`company_blacklist`、`posted_within_days`。将其序列化为任务创建时的不可变 `constraints_json` 快照。

- [x] **Step 5: 运行任务测试**

Run: `pytest tests/test_automation_task_api.py -q`
Expected: PASS。

- [x] **Step 6: 提交该任务**

```bash
git add app/schemas/automation_task.py app/repositories/automation_task.py app/api/routes/automation_task.py tests/test_automation_task_api.py
git diff --cached --check
git commit -m "feat: add standalone automation workflow"
```

### Task 4: 将投递记录页面收敛为成功申请台账

**Files:**
- Modify: `app/templates/applications.html`
- Modify: `app/static/js/applications.js`
- Modify: `app/static/css/applications.css`
- Create: `tests/test_applications_page.py`

**Interfaces:**
- Consumes: Task 2 的手动补录、列表和更新接口。
- Produces: “补录已完成的投递”表单和成功记录列表；页面不再请求 `/api/automation-tasks`，不显示或触发任何自动化任务按钮。

- [x] **Step 1: 写页面结构失败测试**

请求 `/ui/applications`，断言包含“补录已完成的投递”和六个中文跟进状态，不包含“计划投递”“创建自动化任务”“启动任务”。读取 `applications.js`，断言不存在 `/api/automation-tasks` 和 `automation-create`。

- [x] **Step 2: 运行页面测试并确认失败**

Run: `pytest tests/test_applications_page.py -q`
Expected: FAIL，因为当前页面仍混合计划和自动化任务。

- [x] **Step 3: 重写页面表单、统计、筛选与卡片**

创建表单时渠道和投递时间必填且不允许选择初始状态；编辑时只展示六个跟进状态。统计卡改为全部投递、沟通中、面试中、已录用。保留删除、备注和跟进时间编辑。

- [x] **Step 4: 运行页面与 API 测试**

Run: `pytest tests/test_applications_page.py tests/test_job_application_api.py -q`
Expected: PASS。

- [x] **Step 5: 提交该任务**

```bash
git add app/templates/applications.html app/static/js/applications.js app/static/css/applications.css tests/test_applications_page.py
git diff --cached --check
git commit -m "feat: make applications a confirmed-only ledger"
```

### Task 5: 建立独立自动投递中心

**Files:**
- Create: `app/templates/automation.html`
- Create: `app/static/js/automation.js`
- Create: `app/static/css/automation.css`
- Modify: `app/templates/base.html`
- Modify: `app/web/routes.py`
- Modify: `app/static/js/matches.js`
- Modify: `app/templates/answer_profile.html`
- Create: `tests/test_automation_page.py`

**Interfaces:**
- Consumes: Task 3 的任务 API以及现有 `/api/answer-profile`、`/api/resumes`、`/api/jobs`。
- Produces: `/ui/automation`，包含模式、简历、半自动岗位与目标 URL、全自动约束、必填单次上限、常用回答、任务列表和事件时间线。
- Produces: `/ui/answer-profile` 兼容重定向到 `/ui/automation#common-answers`。
- Produces: 智能匹配页的“开始投递”只创建自动化任务或带预选参数跳转自动投递中心，不再创建 `planned` 投递记录。

- [x] **Step 1: 写信息架构失败测试**

请求 `/ui/automation` 并断言模式选择、浏览器状态、常用回答、任务状态和全自动约束存在。请求基础页面断言侧边栏有“自动投递”且没有独立“投递资料”。请求 `/ui/answer-profile` 断言重定向到锚点。读取 `matches.js` 断言不再发送 `status: "planned"`。

- [x] **Step 2: 运行页面测试并确认失败**

Run: `pytest tests/test_automation_page.py -q`
Expected: FAIL，因为自动投递中心尚不存在。

- [x] **Step 3: 创建自动投递页面和导航**

半自动模式要求简历、岗位和目标 URL；全自动模式要求简历、约束、适配器和正整数单次上限。没有真实适配器时，全自动启动按钮显示“实验性功能，尚未接入真实网站”，允许保存配置但不伪装成可运行。

- [x] **Step 4: 迁移常用回答 UI**

复用现有 answer profile API 和安全策略，将列表、保存、删除和 `auto_fill_allowed` 控件移入 `automation.js`；旧模板仅保留兼容提示或由路由直接重定向，不再出现在导航。

- [x] **Step 5: 更新智能匹配页投递入口**

把“创建投递计划”改为“开始投递”，将 `resume_id`、`job_id` 和求职信草稿通过明确的任务创建请求或 URL 预选参数交给自动投递中心；不得调用 `/api/job-applications`。

- [x] **Step 6: 运行页面、任务和记录测试**

Run: `pytest tests/test_automation_page.py tests/test_applications_page.py tests/test_automation_task_api.py tests/test_job_application_api.py -q`
Expected: PASS。

- [x] **Step 7: 提交该任务**

```bash
git add app/templates/automation.html app/static/js/automation.js app/static/css/automation.css app/templates/base.html app/web/routes.py app/static/js/matches.js app/templates/answer_profile.html tests/test_automation_page.py
git diff --cached --check
git commit -m "feat: add application automation center"
```

### Task 6: 全量回归与第一阶段验收

**Files:**
- Modify: `docs/superpowers/plans/2026-10-28-application-center-foundation.md`（仅勾选完成项）

**Interfaces:**
- Consumes: Tasks 1–5 的模型、API 与页面。
- Produces: 可测试的第一阶段基础；后续“模拟站点半自动闭环”计划以 `POST /api/automation-tasks`、动作 API 和成功投递服务为稳定接口。

- [x] **Step 1: 升级真实本地数据库前创建备份并检查 Alembic 当前版本**

只备份 `data/jobpilot.db` 到带时间戳的 `data/backups/` 文件，不覆盖已有备份；运行 `alembic current` 后再执行 `alembic upgrade head`。

- [x] **Step 2: 运行完整测试套件**

Run: `pytest -q`
Expected: 全部 PASS，无挂起、无未处理协程警告。

- [x] **Step 3: 运行静态差异检查**

Run: `git diff --check`
Expected: 无输出且退出码为 0。

- [x] **Step 4: 本地页面冒烟验证**

依次验证 `/ui/automation`、`/ui/applications`、`/ui/matches`、`/ui/settings` 返回 200；确认导航中只有一个自动投递入口，手动补录可创建记录，创建半自动任务不会提前增加投递记录数量。

- [x] **Step 5: 记录验收结果**

在本计划勾选完成项并记录测试总数；不在本计划内实现模拟站点自动填写或真实招聘网站适配器。

- [x] **Step 6: 提交验收状态**

```bash
git add docs/superpowers/plans/2026-10-28-application-center-foundation.md
git diff --cached --check
git commit -m "docs: record application center foundation verification"
```


## Verification Result

- Completed: 2026-10-29
- Test suite: 55 passed in 8.33s
- Alembic head: d4f6a8b2c501
- Local pages: automation, applications, matches, settings all returned HTTP 200
- JavaScript syntax: automation.js, application_ledger.js, matches.js passed `node --check`
- Real application data: 2 records, 0 unapproved statuses
- Legacy planned data: 497-character cover letter and note preserved in internal task draft payload
- Git commits: intentionally skipped per execution ledger because the workspace contained overlapping pre-existing user changes
