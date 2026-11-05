# JobPilot

JobPilot 是一个本地运行的智能求职工作台，用于管理简历和岗位、调用大语言模型完成岗位解析与匹配分析、生成岗位定制简历，并通过独立的“自动投递中心”组织投递任务、登记已确认投递和跟踪后续进度。

本项目把“投递任务”和“投递记录”作为两类数据：

- 投递任务描述投递发生前的准备、填写、等待和异常处理过程。
- 投递记录只保存已经确认提交成功的申请，不再用“计划投递”记录表示自动化任务。

## 功能概览

- 工作台：展示简历、岗位、匹配记录和已确认投递记录数量。
- 简历管理：维护联系方式、技能、教育经历、工作经历和项目经历。
- 简历导入：上传 PDF 或 DOCX 文件，提取文本后调用大模型整理为结构化简历，支持 Word 文本框内容。
- 岗位管理：手动录入岗位，或使用大模型从招聘文本中提取岗位信息。
- 智能匹配：比较简历与岗位，输出匹配评分、优势、差距和优化建议。
- AI 定制简历：生成岗位定制简历、优化说明、事实缺口提醒和求职信。
- 简历 PDF：支持 HTML/CSS 版本、AI 智能排版版本，以及 AI 选择重点内容后生成的智能重点版。
- 自动投递中心：创建半自动或全自动任务，保存岗位约束、任务状态、事件时间线和用户操作。
- 常用回答：集中维护投递表单的补充答案及是否允许自动填写。
- 投递台账：手动补录已完成的投递，维护渠道、实际投递时间和六个跟进状态。
- 模拟申请页：提供本地招聘表单，用于开发 Browser Worker 和验证投递任务状态流转。
- 模型设置：在 Web 页面更新 OpenAI 兼容接口配置，API Key 仅保存在本机 `.env`。

## 自动投递中心

### 三种投递方式

| 模式 | 当前能力 |
| --- | --- |
| 手动投递 | 用户在招聘网站自行提交后，在“投递记录”页面补录成功申请。 |
| 半自动投递 | 创建关联简历、岗位和目标地址的任务；系统保存任务并支持启动、等待用户、继续、跳过和终止。真实网站填写适配器尚未接入。 |
| 全自动投递 | 保存岗位约束和单次最大投递数量，作为实验性任务基础。当前不执行真实网站投递。 |

### 数据边界

自动化任务与投递记录相互独立。任务可以在没有投递记录的情况下创建和运行，只有确认提交成功后，才通过投递服务创建记录。

任务状态固定为：

```text
draft | ready -> cancelled
ready -> running -> succeeded | failed | cancelled
running -> waiting_user -> running | skipped | cancelled
```

投递来源固定为 `manual`、`semi_auto` 和 `full_auto`。跟进状态固定为 `submitted`、`contacting`、`interviewing`、`offered`、`rejected` 和 `closed`。

全自动任务可以保存岗位关键词、排除词、城市、远程要求、薪资、经验、学历、工作类型、公司黑名单和发布时间等约束快照。任务启动后使用创建时的快照，避免运行中的规则发生漂移。

### 当前限制

- 半自动和全自动真实招聘网站适配器尚未实现。
- Browser Worker 仅允许访问本地 `/ui/mock-application`，目前只做表单字段识别，不执行真实投递。
- 全自动模式标记为实验性，当前只提供任务、约束、事件和控制接口。
- 系统不破解验证码、不绕过登录或平台风控，也不会在成功结果不明确时创建投递记录。
- 当前不自动抓取企业查看、沟通、面试或录用状态。

## 常用回答

“常用回答”嵌入自动投递中心。字段值优先从用户选定的简历中读取，简历没有的信息才使用常用回答；无法可靠判断的必填项会进入等待用户状态。每个回答可以单独控制是否允许自动填写，敏感字段仍应由用户人工处理。

## 简历 PDF

当前提供三个 PDF 接口：

| 接口 | 用途 |
| --- | --- |
| `GET /api/resumes/{id}/pdf` | 使用 HTML/CSS 和 Microsoft Edge 生成标准简历 PDF。 |
| `GET /api/resumes/{id}/ai-pdf` | 由 AI 设计方案、渲染、检查并最多迭代三次，选择最佳排版结果。 |
| `GET /api/resumes/{id}/highlighted-pdf` | 由 AI 选择重点词句，在原始简历内容上生成重点标亮版。 |

AI 排版流程会使用 PyMuPDF 检查页数、空白页、横向溢出、最小字号和末页利用率。发给 AI 审核的版本会隐藏姓名、电话、邮箱和所在地；最终下载版本再使用本地原始信息生成。

## 技术栈

- Web 框架：FastAPI、Uvicorn
- 数据模型：Pydantic、SQLAlchemy Async
- 数据库：SQLite，Alembic 管理迁移
- 页面模板：Jinja2
- 前端：原生 HTML、CSS、JavaScript
- 大模型调用：HTTPX，兼容 OpenAI Chat Completions 协议
- 文件解析：pypdf、python-docx
- 浏览器自动化与 PDF：Playwright、本机 Microsoft Edge
- PDF 检查：PyMuPDF
- 兼容 PDF 生成：ReportLab
- 测试：pytest、pytest-asyncio、respx

## 项目结构

```text
app/
├── api/routes/                 # FastAPI API 路由
├── core/                       # 环境配置
├── database/                   # 数据库模型、会话和初始化
├── repositories/               # 数据访问层
├── schemas/                    # Pydantic 请求与响应模型
├── services/                   # 大模型、简历、匹配、投递和 PDF 服务
├── static/                     # CSS 与 JavaScript
├── templates/                  # Jinja2 页面和 PDF 模板
├── web/                        # Web 页面路由
├── workers/                    # Browser Worker 基础
└── main.py                     # FastAPI 应用入口
docs/superpowers/               # 自动投递中心设计与实施记录
migrations/                     # Alembic 数据库迁移
tests/                          # 自动化测试
```

## 本地启动

### 1. 创建虚拟环境

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. 安装依赖

```powershell
python -m pip install -r requirements-dev.txt
```

简历 PDF 和 Browser Worker 使用 Microsoft Edge。若 Playwright 无法启动 Edge，可执行：

```powershell
python -m playwright install msedge
```

### 3. 创建本地配置

```powershell
Copy-Item .env.example .env
```

编辑 `.env`，填写模型接口地址、API Key 和模型名称。也可以启动服务后在“模型设置”页面修改配置。

### 4. 初始化或升级数据库

新环境或从旧版本升级时，先运行数据库迁移：

```powershell
python -m alembic upgrade head
```

再初始化默认模型配置：

```powershell
python -c "import asyncio; from app.database.seed import seed_default_model_config; asyncio.run(seed_default_model_config())"
```

升级已有数据库前，建议先备份 `data/jobpilot.db`。旧版 `planned` 投递数据会在迁移中被转换为独立任务，不再作为投递记录展示。

### 5. 启动服务

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 页面入口

| 页面 | 地址 |
| --- | --- |
| 工作台 | <http://127.0.0.1:8000/ui> |
| 我的简历 | <http://127.0.0.1:8000/ui/resumes> |
| 岗位管理 | <http://127.0.0.1:8000/ui/jobs> |
| 智能匹配 | <http://127.0.0.1:8000/ui/matches> |
| 自动投递 | <http://127.0.0.1:8000/ui/automation> |
| 投递记录 | <http://127.0.0.1:8000/ui/applications> |
| 模型设置 | <http://127.0.0.1:8000/ui/settings> |
| 模拟招聘申请 | <http://127.0.0.1:8000/ui/mock-application> |
| API 文档 | <http://127.0.0.1:8000/docs> |
| 健康检查 | <http://127.0.0.1:8000/api/health> |

旧地址 `/ui/answer-profile` 会重定向到 `/ui/automation#common-answers`。

## 环境变量

| 变量 | 说明 | 示例 |
| --- | --- | --- |
| `LLM_BASE_URL` | OpenAI 兼容 API 基础地址 | `https://api.openai.com/v1` |
| `LLM_API_KEY` | 模型服务 API Key | `your-api-key-here` |
| `LLM_MODEL` | 使用的模型名称 | `your-model-name` |
| `LLM_TIMEOUT_SECONDS` | 单次模型请求超时时间 | `60` |

不要把包含真实密钥的 `.env` 提交到 Git。项目已经通过 `.gitignore` 忽略 `.env`、数据库、虚拟环境和本地 VS Code 配置。

## 主要 API

| 路径 | 方法 | 用途 |
| --- | --- | --- |
| `/api/health` | GET | 健康检查 |
| `/api/config/status` | GET | 查询模型配置状态 |
| `/api/model-config` | GET、PUT | 查询或更新模型配置；API Key 不回显 |
| `/api/llm/test` | POST | 测试模型接口连接 |
| `/api/resumes` | GET、POST | 查询或创建简历 |
| `/api/resumes/{id}` | GET、PATCH、DELETE | 查询、更新或删除简历 |
| `/api/resumes/import-file` | POST | 上传并解析 PDF/DOCX 简历 |
| `/api/resumes/tailor` | POST | 生成岗位定制简历 |
| `/api/resumes/{id}/pdf` | GET | 导出 HTML/CSS 简历 PDF |
| `/api/resumes/{id}/ai-pdf` | GET | 生成 AI 设计、检查并迭代的简历 PDF |
| `/api/resumes/{id}/highlighted-pdf` | GET | 生成 AI 智能重点版简历 PDF |
| `/api/jobs` | GET、POST | 查询或创建岗位 |
| `/api/jobs/import-text` | POST | 使用模型解析岗位文本 |
| `/api/job-matches` | GET | 查询匹配记录 |
| `/api/job-matches/analyze` | POST | 创建简历与岗位匹配分析 |
| `/api/automation-tasks` | GET、POST | 查询任务或创建半自动/全自动任务 |
| `/api/automation-tasks/{id}` | GET | 查询单个任务 |
| `/api/automation-tasks/{id}/events` | GET | 查询任务事件时间线 |
| `/api/automation-tasks/{id}/actions` | POST | 执行 `start`、`continue`、`skip` 或 `cancel` |
| `/api/answer-profile` | GET | 查询常用回答 |
| `/api/answer-profile/{field_key}` | PUT、DELETE | 保存或删除常用回答 |
| `/api/job-applications` | GET、POST | 查询已确认投递或手动补录投递 |
| `/api/job-applications/{id}` | GET、PATCH、DELETE | 查询、更新跟进状态或删除投递记录 |
| `/api/mock-application/submit` | POST | 接收本地模拟招聘表单 |

创建自动化任务的请求示例：

```json
{
  "mode": "semi_auto",
  "resume_id": 1,
  "job_id": 1,
  "target_url": "http://127.0.0.1:8000/ui/mock-application",
  "adapter_key": "local_mock"
}
```

全自动任务必须提供正整数 `max_submissions`，半自动任务必须提供 `job_id`。

## Browser Worker 开发验证

启动本地服务并创建一个状态为 `running` 的半自动任务后，可以运行：

```powershell
python -m app.workers.browser_worker --task-id 1
```

Worker 会使用本机 Microsoft Edge 打开指定的本地模拟申请页，记录识别到的表单字段，并把任务转入 `waiting_user`。该命令仅用于开发验证，不支持真实招聘网站，也不会自动提交表单。

## 测试

```powershell
python -m pytest -q
```

测试覆盖模型客户端、岗位导入、简历管理、简历文件解析、简历 PDF、匹配分析、模型配置、自动化任务状态机、事件脱敏、投递记录语义、数据迁移、模拟申请页、Browser Worker 和三个新增页面等场景。

## 安全与数据说明

- 大模型配置保存在本机数据库，API Key 保存在本机 `.env`。
- 任务事件不会保存 API Key、登录凭证、Cookie 或完整敏感回答；嵌套字典中的敏感键会统一脱敏。
- AI 简历审核使用脱敏版本，最终 PDF 在本地恢复真实联系方式后生成。
- 自动化任务不会因为页面加载、表单填写或结果不明确而创建投递记录。
- 真实投递成功必须由具备明确成功证据的适配器确认，并使用幂等键避免重复记录。

## 修改日志

### 2026-10-29

#### `b611bc9` feat: implement JobPilot application workflow foundation

- 新增自动投递中心、常用回答和相关 Web 页面。
- 将自动化任务与投递记录拆分，投递记录只表示确认提交成功的申请。
- 增加任务约束、状态机、动作接口、事件时间线和递归敏感信息脱敏。
- 增加手动补录、成功投递幂等服务和旧 `planned` 数据迁移。
- 增加模型设置页面、本地模拟招聘申请页和 Browser Worker 基础。
- 增加简历 AI 排版设计、渲染、质量检查和复核流程。

#### `fe3fd2e` feat: add AI-selected resume highlights

- 增加 AI 选择简历重点词句并生成智能重点版 PDF 的能力。
- 增加 HTML/CSS 简历模板、PDF 样式和基于 Microsoft Edge 的渲染。

### 2026-10-27

#### `270984b` fix: improve web form interactions and resume export

- 改进岗位、简历、智能匹配和投递表单校验与交互。
- 在简历卡片中增加导出 PDF 入口。

#### `85833d7` feat: extract DOCX text from embedded text boxes

- 支持提取 Word 文本框中的简历内容。
- 避免 Office 兼容性 `AlternateContent/Fallback` 导致文本重复。

### 原有里程碑

- `63ead86`：初始化 FastAPI 项目。
- `ce3a892`：增加可配置的大模型连接测试。
- `1b6c64b`：增加数据库迁移。
- `caa4179`：增加模型配置持久化。
- `1a02647`：大模型调用改为使用数据库配置。
- `5af914b`：增加简历创建和查询 API。
- `c7ea9a9`：增加简历更新和删除 API。
- `b588740`：增加岗位管理 API。
- `6609a91`：增加简历与岗位 AI 匹配。
- `d56677a`：增加投递记录。
- `a0eff29`：增加 Web 工作台和岗位导入界面。
- `dc19823`：增加 AI 岗位文本导入 API。
- `04d7ed3`：增加多页面 Web 界面。
- `c3241c0`：增加多页面界面和 AI 简历导入。
- `3f0aa77`：增加结构化经历编辑器。
- `5a08b3f`：拆分前端样式。
- `69aa06d`：修复简历经历计数。
- `c2814ea`：增加投递管理界面。
- `97a12e9`：增加 AI 定制简历流程。
- `c5c3710`：增加简历 PDF 导出后端接口。
## 最新浏览器扩展与通用岗位采集

以下能力来自 `feature/application-center-foundation` 的远程最新提交 `114746b`。远程分支用浏览器扩展扩展了原有自动投递中心，最终发送或申请仍由用户完成。

JobPilot 是一个本地运行的 AI 求职辅助应用，统一管理简历、岗位、智能匹配和真实投递记录。当前半自动流程可以读取用户主动授权的 HTTPS 岗位详情页，按指定简历分析匹配度，并在安全边界内复制或填入首句消息；最终发送或申请仍由用户完成。

### 当前能力

- 解析和管理多份简历，包括 PDF、DOCX 和常见文本格式。
- 管理岗位约束，生成岗位与指定简历的匹配分析。
- 通用采集器读取 JSON-LD、有限可见文字，并在用户明确授权后使用单张当前视口截图作为视觉兜底。
- 通用网站提供“复制消息”；具备受验证操作适配器的 BOSS 岗位页可“填入当前页面”。
- “投递记录”只保存真正提交成功的申请，也允许用户补录手动投递。

JobPilot 不绕过登录、验证码、反机器人或平台风控，不读取 Cookie/令牌，不自动点击沟通、申请、提交或发送。截图、完整页面文本和原始模型响应不会持久化。

### 本地启动

```powershell
cd JobPilot
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000/ui/automation`。扩展安装、配对、模型截图授权和验收方法见 [浏览器扩展安装与本地验收](docs/browser-extension-setup.md)。

### 开发与验证

后端测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

浏览器扩展测试与语法检查：

```powershell
node --test browser_extension/tests/*.test.mjs
Get-ChildItem browser_extension -Recurse -Filter *.js | ForEach-Object { node --check $_.FullName }
```

人工跨网站验收见 [通用岗位采集器人工验收清单](docs/universal-job-collector-acceptance.md)。真实账号登录、验证码处理与最终发送必须由测试者本人完成。

### 关键目录

- `app/`：FastAPI 后端、数据库模型、服务、页面和静态资源。
- `browser_extension/`：Edge/Chromium Manifest V3 浏览器助手。
- `migrations/`：Alembic 数据库迁移。
- `tests/`：后端与工作流测试。
- `docs/`：安装、设计、开发计划和人工验收文档。
