# JobPilot Edge Extension Browser Control Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 JobPilot 通过用户安装并明确授权的 Edge 扩展接管当前标签页，在本地模拟申请页完成识别、自动填写、人工提交和成功投递记录闭环。

**Architecture:** Manifest V3 扩展负责当前标签页授权、DOM 识别和正常表单交互；FastAPI 本地服务通过版本化 WebSocket 协议维护一个活动扩展会话并编排现有自动化任务。半自动模式永不点击最终提交，只有 mock adapter 观察到明确成功状态后，后端才幂等创建 `semi_auto` 投递记录。

**Tech Stack:** FastAPI、Pydantic、SQLAlchemy async、WebSocket、Edge Manifest V3、原生 JavaScript、Node.js built-in test runner、pytest/httpx。

**Spec:** `docs/superpowers/specs/2026-10-29-browser-extension-control-design.md`

## Global Constraints

- 当前阶段只允许 `http://127.0.0.1:8000/ui/mock-application` 和等价的 `localhost` 地址。
- 扩展权限限定为 `activeTab`、`scripting`、`storage` 与本地 JobPilot 地址，不申请全部网站权限。
- 半自动模式只能识别、填写和上传文件，不能点击最终提交。
- 验证码、登录失效、未知必填项、敏感字段、页面变化和不明确结果必须进入 `waiting_user`。
- 不记录 Cookie、认证信息、完整简历内容、API Key 或敏感字段值。
- 一个 JobPilot 进程只维护一个活动扩展连接；新连接成功后旧连接失效。
- 协议版本固定从 `1` 开始，所有命令和事件必须包含唯一 `message_id`。
- 当前传输使用仅监听本机的 WebSocket，协议层不得依赖 WebSocket 细节，以便未来切换 Native Messaging。
- 不新增前端构建链；扩展 JavaScript 使用浏览器原生能力和 Node.js 内置测试。

## Review Focus

- 过期、错误或重复兑换的配对码必须拒绝，且不能产生可用会话令牌；Task 1 覆盖。
- 第二个扩展连接建立时必须撤销旧连接，旧令牌或旧 socket 不能继续下发事件；Task 2 覆盖。
- 标签页关闭、跳转到不支持地址或扩展掉线时，任务必须暂停且不能创建投递记录；Task 3 和 Task 4 覆盖。
- 重复或乱序的 `message_id`、特别是重复 `submission_confirmed`，必须幂等处理；Task 2 和 Task 6 覆盖。
- 缺失必填字段、敏感字段和简历文件下载失败必须保留已安全填写的内容并转入人工处理；Task 3 和 Task 4 覆盖。

---

## File Structure

### Backend

- Create `app/schemas/browser_extension.py`: 协议信封、配对请求/响应、连接状态和字段动作模型。
- Create `app/services/browser_session.py`: 配对码、短时令牌、活动 WebSocket、授权标签页和去重消息的内存状态。
- Create `app/services/browser_automation.py`: 任务启动、字段映射、浏览器事件处理和成功记录编排。
- Create `app/api/routes/browser_extension.py`: 配对、状态、WebSocket 和扩展所需本地 API。
- Modify `app/api/routes/automation_task.py`: 启动半自动任务时调用浏览器编排服务。
- Modify `app/main.py`: 注册浏览器扩展路由。

### Edge Extension

- Create `browser_extension/manifest.json`: Manifest V3、最小权限和本地 host 权限。
- Create `browser_extension/popup.html`: 配对码、连接状态和授权当前页面 UI。
- Create `browser_extension/popup.css`: 独立 popup 样式。
- Create `browser_extension/popup.js`: 配对、状态读取和授权请求。
- Create `browser_extension/background.js`: WebSocket、心跳、命令路由、脚本注入和文件下载。
- Create `browser_extension/shared/protocol.js`: 协议版本、消息构造和校验。
- Create `browser_extension/adapters/mock.js`: 模拟站点字段识别、填写和成功状态观察。
- Create `browser_extension/content.js`: 授权标签页中的命令执行与事件上报。
- Create `browser_extension/tests/protocol.test.mjs`: 协议和消息去重测试。
- Create `browser_extension/tests/mock_adapter.test.mjs`: mock adapter 字段和安全行为测试。

### Web UI and Documentation

- Modify `app/templates/automation.html`: 浏览器连接卡片、配对码和任务启动控件。
- Modify `app/static/js/automation.js`: 连接状态、配对、当前授权页面和启动动作。
- Modify `app/static/css/automation.css`: 连接状态与配对控件样式。
- Modify `app/templates/mock_application.html`: 提供稳定、可测试的成功状态标记。
- Modify `app/static/js/mock_application.js`: 明确提交成功事件的页面状态，不直接写投递记录。
- Create `docs/browser-extension-setup.md`: Edge 加载未打包扩展、配对和验收说明。

### Tests

- Create `tests/test_browser_extension_pairing.py`: 配对、令牌和连接状态。
- Create `tests/test_browser_extension_protocol.py`: WebSocket 协议、连接替换和事件去重。
- Create `tests/test_browser_automation.py`: 字段映射、启动、暂停和成功编排。
- Modify `tests/test_automation_page.py`: 自动投递中心连接 UI。
- Modify `tests/test_mock_application.py`: 稳定成功标记。
- Modify `tests/test_automation_task_api.py`: 启动任务要求浏览器连接。

---

### Task 1: 配对模型与本地会话状态

**Files:**
- Create: `app/schemas/browser_extension.py`
- Create: `app/services/browser_session.py`
- Create: `tests/test_browser_extension_pairing.py`
- Include in commit: `docs/superpowers/specs/2026-10-29-browser-extension-control-design.md`
- Include in commit: `docs/superpowers/plans/2026-10-29-browser-extension-control.md`

**Interfaces:**
- Consumes: Python `secrets`、`datetime` 和 `asyncio.Lock`。
- Produces: `PROTOCOL_VERSION = 1`；`BrowserSessionManager.issue_pairing_code() -> PairingChallenge`；`BrowserSessionManager.redeem_pairing_code(code: str) -> str`；`BrowserSessionManager.get_status() -> BrowserConnectionStatus`；模块级 `browser_session_manager`。

- [ ] **Step 1: 编写配对失败测试**

在 `tests/test_browser_extension_pairing.py` 中覆盖：配对码为 6 位、五分钟过期、只能兑换一次、错误码拒绝、状态默认 `connected=False`，并使用可注入时钟避免真实等待。

- [ ] **Step 2: 运行测试并确认失败**

Run: `pytest tests/test_browser_extension_pairing.py -q`

Expected: FAIL，因为 `BrowserSessionManager` 和浏览器协议模型尚不存在。

- [ ] **Step 3: 实现协议模型与会话管理器**

在 `app/schemas/browser_extension.py` 定义 `PairingChallenge`、`PairingRequest`、`PairingResponse`、`AuthorizedTabState`、`BrowserConnectionStatus` 和 `ProtocolEnvelope`。所有模型使用 `extra="forbid"`，`ProtocolEnvelope.protocol_version` 固定为 `1`。

在 `app/services/browser_session.py` 实现一次性配对码、短时会话令牌、过期清理和状态快照；默认配对码有效期 300 秒，会话令牌只保存在内存中。

- [ ] **Step 4: 运行测试并确认通过**

Run: `pytest tests/test_browser_extension_pairing.py -q`

Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/schemas/browser_extension.py app/services/browser_session.py tests/test_browser_extension_pairing.py docs/superpowers/specs/2026-10-29-browser-extension-control-design.md docs/superpowers/plans/2026-10-29-browser-extension-control.md
git diff --cached --check
git commit -m "feat: add browser extension pairing state"
```

### Task 2: FastAPI 配对接口与 WebSocket 协议

**Files:**
- Create: `app/api/routes/browser_extension.py`
- Modify: `app/main.py`
- Create: `tests/test_browser_extension_protocol.py`

**Interfaces:**
- Consumes: Task 1 的 `browser_session_manager`、`PairingRequest`、`PairingResponse`、`ProtocolEnvelope` 和 `BrowserConnectionStatus`。
- Produces: `POST /api/browser-extension/pairing-code`；`POST /api/browser-extension/pair`；`GET /api/browser-extension/status`；`WS /api/browser-extension/ws?token=...`；`BrowserSessionManager.send_command(message_type: str, task_id: int | None, payload: dict) -> str`。

- [ ] **Step 1: 编写 HTTP 与 WebSocket 失败测试**

在 `tests/test_browser_extension_protocol.py` 断言：

- 本机请求可以生成和兑换配对码；
- 无效令牌的 WebSocket 被关闭；
- 非 `chrome-extension://` 来源（测试客户端除外）的 WebSocket 被关闭；
- 有效连接使状态变为在线；
- 第二个有效连接替换第一个连接；
- 重复 `message_id` 只处理一次；
- 超过 64 KiB、版本错误或 schema 错误的消息被拒绝且不写入敏感内容。

- [ ] **Step 2: 运行测试并确认失败**

Run: `pytest tests/test_browser_extension_protocol.py -q`

Expected: FAIL，因为路由和 WebSocket 生命周期尚不存在。

- [ ] **Step 3: 实现本地路由和连接生命周期**

在 `app/api/routes/browser_extension.py` 实现四个接口，只允许 `request.client.host` 为 `127.0.0.1`、`::1` 或测试客户端。WebSocket 先验证 token 再 `accept()`，按 `ProtocolEnvelope` 解析消息，通过 `message_id` 有界集合去重，并在断开时清理状态。

在 `app/services/browser_session.py` 增加活动 socket、发送锁、一个已授权标签页、最多 1000 个近期消息 ID 和“新连接撤销旧连接”逻辑。在 `app/main.py` 注册路由。

- [ ] **Step 4: 运行测试并确认通过**

Run: `pytest tests/test_browser_extension_protocol.py tests/test_browser_extension_pairing.py -q`

Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/api/routes/browser_extension.py app/main.py app/services/browser_session.py tests/test_browser_extension_protocol.py
git diff --cached --check
git commit -m "feat: add local browser extension protocol"
```

### Task 3: 半自动任务编排与安全字段映射

**Files:**
- Create: `app/services/browser_automation.py`
- Modify: `app/api/routes/browser_extension.py`
- Modify: `app/api/routes/automation_task.py`
- Modify: `app/repositories/automation_task.py`
- Modify: `tests/test_automation_task_api.py`
- Create: `tests/test_browser_automation.py`

**Interfaces:**
- Consumes: `BrowserSessionManager.send_command(...)`、`get_automation_task_by_id(...)`、`transition_automation_task(...)`、`list_answer_profiles(...)`、`get_resume_by_id(...)` 和 `get_job_by_id(...)`。
- Produces: `build_fill_plan(resume: Resume, answers: list[ApplicationAnswerProfile], fields: list[dict]) -> FillPlan`；`start_semi_auto_task(session: AsyncSession, task: ApplicationTask, manager: BrowserSessionManager) -> ApplicationTask`；`handle_browser_event(session: AsyncSession, envelope: ProtocolEnvelope, manager: BrowserSessionManager) -> None`。

- [ ] **Step 1: 编写任务启动和字段映射失败测试**

在 `tests/test_browser_automation.py` 与 `tests/test_automation_task_api.py` 覆盖：

- 浏览器离线、无授权标签页或 URL 不匹配时，启动返回 409 且任务不进入 `running`；
- 在线且 URL 匹配时，启动发送 `inspect_form`；
- `form_inspected` 后姓名、邮箱、电话、所在地映射为文本动作，简历映射为文件动作；
- `work_authorization`、`sponsorship`、人工验证和未知必填项不自动填写；
- 允许自动填写的常用回答可以进入计划，禁止项不能进入；
- 安全字段先填写，剩余人工字段通过 `form_filled` 结果使任务进入 `waiting_user/review_before_submit`；
- 标签页关闭、跳转或断连使运行中任务进入 `waiting_user`，不创建投递记录。

- [ ] **Step 2: 运行测试并确认失败**

Run: `pytest tests/test_browser_automation.py tests/test_automation_task_api.py -q`

Expected: FAIL，因为编排服务和浏览器启动门禁尚不存在。

- [ ] **Step 3: 实现编排服务并接入任务动作**

`FillPlan` 包含 `actions`、`manual_fields` 和 `resume_file_url`。文件动作使用 `/api/resumes/{resume_id}/pdf`，不把 PDF 或完整简历内容写入任务事件。

修改 `automation_task_action_endpoint`：`semi_auto + start` 必须先通过浏览器连接校验，再转为 `running` 并发送 `inspect_form`；`full_auto` 保留现有实验性行为。修改 WebSocket 路由，把扩展事件交给 `handle_browser_event(...)`，并在断连时暂停关联任务。为断连暂停增加仓储函数 `pause_running_tasks_for_browser_loss(session, reason: str) -> list[int]`。

- [ ] **Step 4: 运行测试并确认通过**

Run: `pytest tests/test_browser_automation.py tests/test_automation_task_api.py tests/test_browser_extension_protocol.py -q`

Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/services/browser_automation.py app/api/routes/browser_extension.py app/api/routes/automation_task.py app/repositories/automation_task.py tests/test_browser_automation.py tests/test_automation_task_api.py
git diff --cached --check
git commit -m "feat: orchestrate semi automatic browser tasks"
```

### Task 4: Edge 扩展骨架、授权与 mock adapter

**Files:**
- Create: `browser_extension/manifest.json`
- Create: `browser_extension/popup.html`
- Create: `browser_extension/popup.css`
- Create: `browser_extension/popup.js`
- Create: `browser_extension/background.js`
- Create: `browser_extension/shared/protocol.js`
- Create: `browser_extension/adapters/mock.js`
- Create: `browser_extension/content.js`
- Create: `browser_extension/tests/protocol.test.mjs`
- Create: `browser_extension/tests/mock_adapter.test.mjs`

**Interfaces:**
- Consumes: Task 2 的配对和 WebSocket 接口；Task 3 的 `inspect_form`、`fill_form` 命令及字段动作格式。
- Produces: Manifest V3 未打包扩展；`JobPilotProtocol.createEnvelope(...)`；`JobPilotMockAdapter.inspect(document) -> FieldDescriptor[]`；`JobPilotMockAdapter.fill(document, actions) -> FillResult`；`JobPilotMockAdapter.observeSubmission(document, callback) -> () => void`。

- [ ] **Step 1: 编写扩展协议和适配器失败测试**

使用 `node:test` 和轻量 fake DOM 覆盖：

- 协议信封强制版本 `1`、唯一 message ID 和允许的消息类型；
- adapter 只接受两个本地模拟页 URL；
- 文本、select 和文件字段生成稳定描述；
- 填写动作会触发 `input`/`change`，但从不触发 submit 或点击提交按钮；
- 人工确认、敏感字段和未知必填项保留为 manual fields；
- 文件下载失败返回 `file_upload_failed`；
- 成功观察器只在 `#mock-success` 明确可见时发送一次事件；
- 页面跳转到不支持地址后授权失效。

- [ ] **Step 2: 运行测试并确认失败**

Run: `node --test browser_extension/tests/protocol.test.mjs browser_extension/tests/mock_adapter.test.mjs`

Expected: FAIL，因为扩展脚本尚不存在。

- [ ] **Step 3: 实现扩展、配对和当前标签页授权**

`manifest.json` 使用 `manifest_version: 3`，权限精确为 `activeTab`、`scripting`、`storage`，host 权限精确为 `http://127.0.0.1:8000/*` 和 `http://localhost:8000/*`；扩展页 CSP 的 `connect-src` 只允许对应的本地 HTTP 与 WebSocket 地址。

popup 允许输入一次性配对码并授权当前标签页。background 保存运行时 token、连接 WebSocket、每 20 秒发送心跳、按顺序注入共享协议/adapter/content scripts，并代表 content script 下载本地简历 PDF。content script 只接受 background 命令，将当前任务 ID 与授权标签页会话绑定，并且绝不执行 submit/click submit。

- [ ] **Step 4: 运行扩展测试与语法检查**

Run: `node --test browser_extension/tests/protocol.test.mjs browser_extension/tests/mock_adapter.test.mjs`

Expected: PASS。

Run: `node --check browser_extension/background.js; node --check browser_extension/popup.js; node --check browser_extension/content.js; node --check browser_extension/adapters/mock.js`

Expected: 所有命令退出码为 0。

- [ ] **Step 5: 提交**

```bash
git add browser_extension
git diff --cached --check
git commit -m "feat: add Edge extension mock adapter"
```

### Task 5: 自动投递中心浏览器连接 UI

**Files:**
- Modify: `app/templates/automation.html`
- Modify: `app/static/js/automation.js`
- Modify: `app/static/css/automation.css`
- Modify: `tests/test_automation_page.py`

**Interfaces:**
- Consumes: Task 2 的 pairing/status API 和 Task 3 的 start action。
- Produces: `loadBrowserConnectionStatus()`；`createBrowserPairingCode()`；自动投递中心的连接、授权页面、配对码和任务启动 UI。

- [ ] **Step 1: 编写页面失败测试**

在 `tests/test_automation_page.py` 断言页面包含：`browser-connection-status`、`browser-authorized-tab`、`browser-pairing-code`、`browser-create-pairing`、`data-task-action="start"`，且不再显示“真实浏览器控制将在下一阶段接入”。

- [ ] **Step 2: 运行测试并确认失败**

Run: `pytest tests/test_automation_page.py -q`

Expected: FAIL，因为连接 UI 与启动按钮尚不存在。

- [ ] **Step 3: 实现连接状态、配对和启动交互**

每五秒读取一次 `/api/browser-extension/status`，离线时显示配对入口，在线时显示当前授权页面、适配器和最近心跳。创建半自动任务时目标 URL 和 adapter 必须来自授权页面状态，而不是让用户手填；任务卡在 `ready` 状态显示“开始填写”。

- [ ] **Step 4: 运行页面测试和 JS 检查**

Run: `pytest tests/test_automation_page.py tests/test_automation_task_api.py -q`

Expected: PASS。

Run: `node --check app/static/js/automation.js`

Expected: 退出码为 0。

- [ ] **Step 5: 提交**

```bash
git add app/templates/automation.html app/static/js/automation.js app/static/css/automation.css tests/test_automation_page.py
git diff --cached --check
git commit -m "feat: show browser connection in automation center"
```

### Task 6: 人工提交成功与投递记录闭环

**Files:**
- Modify: `app/services/browser_automation.py`
- Modify: `app/templates/mock_application.html`
- Modify: `app/static/js/mock_application.js`
- Modify: `tests/test_browser_automation.py`
- Modify: `tests/test_mock_application.py`
- Create: `docs/browser-extension-setup.md`

**Interfaces:**
- Consumes: `create_confirmed_application(...)`、Task 3 的事件处理器和 Task 4 的 `submission_confirmed`。
- Produces: `submission_confirmed` 到 `JobApplication(source="semi_auto", status="submitted")` 的幂等闭环；Edge 未打包扩展安装与验收说明。

- [ ] **Step 1: 编写成功、重复和不明确结果失败测试**

覆盖：

- mock 页面成功区域具有稳定的 `data-submission-status="confirmed"` 和申请摘要；
- 有效 `submission_confirmed` 使用幂等键 `automation-task:{task_id}:submission` 创建一条 `semi_auto` 记录并把任务转为 `succeeded`；
- 相同或不同 message ID 的重复成功事件仍然只有一条投递记录；
- 任务、标签页会话、URL 或 job 不匹配时拒绝成功事件；
- 结果不明确、页面关闭或扩展断开时不创建记录。

- [ ] **Step 2: 运行测试并确认失败**

Run: `pytest tests/test_browser_automation.py tests/test_mock_application.py -q`

Expected: FAIL，因为成功回调尚未连接投递记录服务。

- [ ] **Step 3: 实现明确成功回调和安装说明**

mock 页面提交成功后仅更新稳定 DOM 标记。`handle_browser_event(...)` 验证任务处于 `waiting_user`、授权标签页会话匹配、URL 仍受支持，然后调用 `create_confirmed_application(...)`，channel 使用 `mock-extension`，applied_at 使用 UTC 当前时间，幂等键使用固定任务格式。

在 `docs/browser-extension-setup.md` 写明 Edge `edge://extensions` 开发者模式、加载 `browser_extension`、JobPilot 生成配对码、扩展配对、授权模拟页、启动任务、人工提交和检查投递记录的步骤。

- [ ] **Step 4: 运行完整自动化验证**

Run: `pytest -q`

Expected: 全部 PASS，无挂起或未处理协程警告。

Run: `node --test browser_extension/tests/protocol.test.mjs browser_extension/tests/mock_adapter.test.mjs`

Expected: 全部 PASS。

Run: `git diff --check`

Expected: 无输出且退出码为 0。

- [ ] **Step 5: 真实 Edge 手工验收**

按 `docs/browser-extension-setup.md` 加载未打包扩展并完成一次模拟投递。验收结果必须满足：自动填写姓名/邮箱/电话/所在地和简历；敏感字段与人工确认留给用户；扩展不点击提交；人工提交后任务为 `succeeded` 且只新增一条 `semi_auto` 记录。

- [ ] **Step 6: 提交**

```bash
git add app/services/browser_automation.py app/templates/mock_application.html app/static/js/mock_application.js tests/test_browser_automation.py tests/test_mock_application.py docs/browser-extension-setup.md
git diff --cached --check
git commit -m "feat: complete semi automatic application loop"
```
