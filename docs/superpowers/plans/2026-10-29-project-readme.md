# JobPilot Project README Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 JobPilot 编写一份同时服务普通用户、接手开发者和二次开发者的分层 README。

**Architecture:** `README.md` 是统一入口，前半部分提供 Windows 快速开始与 Edge 扩展使用，后半部分提供架构、状态机、测试和 adapter 扩展指南。复杂细节通过相对链接复用 `docs/` 中的已验证文档。

**Tech Stack:** Markdown、PowerShell、Python/FastAPI、Alembic、Edge Manifest V3、Node.js test runner、pytest。

**Spec:** `docs/superpowers/specs/2026-10-29-project-readme-design.md`

## Global Constraints

- 不引入新依赖或修改产品代码。
- 不写入真实密钥、Cookie、登录凭据或用户数据。
- 未完成功能必须标记为“规划中”或“未实现”。
- 快速开始命令以 Windows PowerShell 和项目根目录为基准。
- BOSS直聘边界明确为风险告知，不承诺规避平台检测。

## Review Focus

- 全新环境不存在 `.venv`、`.env` 和数据表时，快速开始顺序必须可执行。
- 未配置 LLM API 时，README 必须说明哪些基础功能仍可使用、哪些 AI 功能会受限。
- 扩展安装路径、配对页和模拟页链接必须与当前代码一致。
- 投递记录必须描述为“只记录已确认成功”，不与自动化任务混淆。
- BOSS直聘 adapter 必须明确标记为下一阶段，不能让读者误以为可用。

---

### Task 1: 编写并验证分层 README

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: `.env.example`、`requirements*.txt`、`app/main.py`、`app/database/session.py`、`docs/browser-extension-setup.md` 与已批准设计文档。
- Produces: 项目首页、可执行的 Windows 快速开始、开发者索引和后续 adapter 入口。

- [ ] **Step 1: 运行 README 内容基线检查并确认失败**

Run:

```powershell
$text = Get-Content README.md -Raw
@('# JobPilot', '快速开始', 'Edge 扩展', '项目结构', '任务状态', 'BOSS直聘', 'pytest', 'node --test') | ForEach-Object { if (-not $text.Contains($_)) { throw "README 缺少：$_" } }
```

Expected: FAIL，因为当前 `README.md` 为空。

- [ ] **Step 2: 编写 `README.md` 的用户层**

包含项目定位、能力状态、Windows PowerShell 快速开始、`.env` 示例、数据库迁移、启动 URL、功能导航、Edge 扩展本地验收和人工最终提交边界。

- [ ] **Step 3: 编写 `README.md` 的开发者层**

包含目录结构、HTTP/WebSocket 数据流、任务状态、扩展组件分工、Python/Node 测试命令、Alembic 工作流、站点 adapter 扩展点和 `docs/` 文档索引。

- [ ] **Step 4: 写入风险边界和路线图**

明确 BOSS直聘 adapter 尚未实现，第一版拟采用单岗位、当前标签页授权、低频、用户确认最终沟通；不绕过登录、验证码、风控和平台规则。

- [ ] **Step 5: 运行内容、链接和项目回归检查**

Run:

```powershell
$text = Get-Content README.md -Raw
@('# JobPilot', '快速开始', 'Edge 扩展', '项目结构', '任务状态', 'BOSS直聘', 'pytest', 'node --test') | ForEach-Object { if (-not $text.Contains($_)) { throw "README 缺少：$_" } }
@('docs/browser-extension-setup.md', 'docs/superpowers/specs/2026-10-28-application-center-design.md', 'docs/superpowers/specs/2026-10-29-browser-extension-control-design.md') | ForEach-Object { if (-not (Test-Path $_)) { throw "README 链接目标不存在：$_" } }
& '.\.venv\Scripts\python.exe' -m pytest -q
node --test browser_extension/tests/protocol.test.mjs browser_extension/tests/mock_adapter.test.mjs
git diff --check
```

Expected: README 检查无错，Python 和 Node 测试全部 PASS，`git diff --check` 无输出。

- [ ] **Step 6: 提交**

```powershell
git add README.md docs/superpowers/specs/2026-10-29-project-readme-design.md docs/superpowers/plans/2026-10-29-project-readme.md
git diff --cached --check
git commit -m "docs: add project onboarding readme"
```
