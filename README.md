# JobPilot

JobPilot 是一个本地运行的智能求职工作台，用于管理简历和岗位、调用大语言模型完成岗位解析与匹配分析、生成岗位定制简历，并通过“自动投递中心”和 Edge/Chrome 浏览器助手辅助用户完成单个岗位的阅读、筛选、消息准备与投递跟踪。

本项目把“投递任务”和“投递记录”作为两类数据：

- 投递任务描述投递发生前的准备、填写、等待和异常处理过程。
- 投递记录只保存已经确认提交成功的申请，不再用“计划投递”记录表示自动化任务。

## 近期新增功能

- **Chromium 浏览器助手**：支持 Edge 和 Chrome，通过六位配对码连接本机 JobPilot，使用侧栏分析用户主动打开的单个岗位页。
- **跨网站岗位读取**：通用采集器优先读取 `JobPosting` JSON-LD 和页面可见文字，不依赖单一招聘网站的 CSS 结构。
- **截图视觉兜底**：结构化信息不足时，可向当前模型接口发送一张当前视口截图；该能力需要用户明确授权，并绑定到当前 API origin。
- **Kimi / Moonshot 兼容**：支持通过 OpenAI Chat Completions 兼容接口接入 Moonshot Kimi，但日常岗位读取和匹配优先推荐 DeepSeek Flash；Kimi 适合作为可选配置或视觉能力补充。
- **多模型 API 管理**：设置页可保存多个模型配置，分别维护 Base URL、模型名称、API Key、请求超时和截图授权，并切换当前使用模型。
- **字段证据与确认**：岗位标题、公司、地点、薪资、经验、学历、职责和要求会附带来源与置信度；关键字段缺失或推断时要求用户确认。
- **当前岗位智能筛选**：先执行关键词、城市、薪资、经验、学历、工作类型和公司黑名单等硬性检查，再进行模型辅助匹配，默认推荐阈值为 70 分。
- **首句消息辅助**：通用网站可复制消息；BOSS 具体岗位页可由适配器填入消息输入框，但不会自动点击沟通、申请、提交或发送。
- **幂等投递记录**：只有扩展观察到明确提交成功证据后才创建投递记录，重复成功信号不会生成重复记录。
- **求职约束持久化**：自动投递中心保存统一的岗位约束和推荐阈值，供当前岗位分析复用。
- **历史分析快照**：匹配记录保存分析当时的简历和岗位名称；原简历或岗位被删除后，历史记录会明确标记为“已删除”，不会错误替换成新记录名称。历史详情旁支持红色“删除”按钮。
- **任务事件浮窗**：任务事件通过可关闭浮窗展示，支持关闭按钮、遮罩点击和 `Esc` 关闭。
- **任务状态分页**：自动投递中心的任务列表改为服务端分页，默认每页显示 4 条，任务状态面板与新建任务面板等高，避免历史任务较多时一次渲染全部内容。
- **配对码复制**：生成六位配对码后可直接点击“复制”，并显示复制成功反馈。
- **模型输出容错**：兼容模型在缺失可选字段中附带说明文字、包装 JSON 或使用不同证据类型别名等常见格式。
- **连接与页面身份恢复**：处理扩展 WebSocket 重连竞态，并过滤 BOSS 动态 `securityId`、`_security_check` 参数，避免同一岗位因安全参数变化被误报为 `page_changed`。

## 功能概览

- 工作台：展示简历、岗位、匹配记录和已确认投递记录数量。
- 简历管理：维护联系方式、技能、教育经历、工作经历和项目经历。
- 简历导入：上传 PDF 或 DOCX 文件，提取文本后调用大模型整理为结构化简历，支持 Word 文本框内容。
- 岗位管理：手动录入岗位，或使用大模型从招聘文本中提取岗位信息。
- 智能匹配：比较简历与岗位，输出匹配评分、优势、差距和优化建议。
- AI 定制简历：生成岗位定制简历、优化说明、事实缺口提醒和求职信。
- 简历 PDF：支持 HTML/CSS 版本、AI 智能排版版本，以及 AI 选择重点内容后生成的智能重点版。
- 自动投递中心：创建半自动或全自动任务，保存岗位约束、任务状态、事件时间线和人工处理结果。
- Chromium 浏览器助手：在 Edge 或 Chrome 中连接本地服务，授权当前 HTTPS 页面，读取和分析单个岗位，并展示可追溯的字段证据。
- BOSS 半自动辅助：在具体 BOSS 岗位页识别岗位和消息输入框，执行受控的“填入当前页面”；最终发送由用户完成。
- 常用回答：集中维护投递表单的补充答案及是否允许自动填写。
- 投递台账：手动补录已完成的投递，维护渠道、实际投递时间和六个跟进状态。
- 模拟申请页：提供本地招聘表单，用于开发 Browser Worker 和验证投递任务状态流转。
- 模型设置：保存多个 OpenAI 兼容接口配置，单独测试并切换当前模型；每个模型可独立授权页面截图上传，API Key 仅保存在本机 `.env`。

## 自动投递中心

### 三种投递方式

| 模式 | 当前能力 |
| --- | --- |
| 手动投递 | 用户在招聘网站自行提交后，在“投递记录”页面补录成功申请。 |
| 半自动投递 | 创建关联简历、岗位和目标地址的任务；扩展可分析当前岗位、生成消息并在受支持的 BOSS 页面填入，最终发送由用户完成。 |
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

- 跨网站通用采集目前只处理用户主动授权并打开的单个 HTTPS 岗位详情页，不支持自动搜索、翻页或批量浏览。
- 页面读取可以跨网站使用，但页面填入和提交成功判定仍需要经过验证的站点操作适配器；目前真实站点仅提供 BOSS 具体岗位页适配器。
- 没有操作适配器的网站只提供“复制消息”，不能自动填入或发送。
- Browser Worker 仅允许访问本地 `/ui/mock-application`，目前只做表单字段识别，不执行真实投递。
- 全自动模式标记为实验性，当前只提供任务、约束、事件和控制接口。
- 系统不破解验证码、不绕过登录或平台风控，也不会在成功结果不明确时创建投递记录。
- 当前不自动抓取企业查看、沟通、面试或录用状态。

## 浏览器助手（Edge / Chrome）

浏览器助手以 Chromium Manifest V3 扩展形式运行，支持 Edge 和 Chrome，后台只连接本机 JobPilot，不依赖云端扩展服务。

### 使用流程

1. 在“自动投递中心”生成六位配对码，并在扩展弹窗中完成配对。
2. 用户在浏览器中自行登录招聘网站，主动打开一个具体岗位详情页。
3. 点击扩展的“授权当前页面”，再打开“岗位分析侧栏”。
4. 选择一份简历并点击“分析当前岗位”。
5. 检查识别出的岗位字段、字段证据、硬性检查和匹配结论；低置信字段需要确认后重新分析。
6. 通用网站可复制生成的首句消息；BOSS 页面可点击“填入当前页面”。
7. 用户回到招聘网站检查消息并亲自点击发送；只有观察到明确发送成功证据时，JobPilot 才写入一条半自动投递记录。

### 岗位读取策略

- 优先使用唯一且有效的 `JobPosting` JSON-LD 做确定性提取。
- 结构化信息不足时，读取经过裁剪的页面标题、标题层级和可见文字。
- 仍无法可靠确认标题、公司或描述时，可在用户已授权的前提下附加一张当前视口截图，调用支持视觉输入的 OpenAI 兼容模型。
- 视觉接口不可用时降级为纯文字提取，不会自动切换或修改用户模型配置。
- 页面导航、单页应用岗位切换、授权标签页变化或分析过程中页面身份变化都会使旧结果失效。

### 安全与隐私边界

- 扩展只使用 `activeTab` 等必要权限，不申请访问所有网站的持续权限，也不读取 Cookie、认证令牌、输入框内容或完整 HTML。
- 截图授权绑定到当前模型接口的协议、域名和端口；更换 origin 后必须重新授权。
- 每次分析最多发送一张当前视口截图，不自动滚动或后台截屏。
- 截图、完整可见文字、原始 JSON-LD 和模型原始响应只存在于本次请求内存中，不写入数据库、磁盘或日志。
- 任务草稿只保留标准化岗位字段、置信度、证据类型、用户确认结果和有限长度的证据摘要。
- 扩展不会自动点击“立即沟通”“申请”“提交”或“发送”。登录失效、验证码、风控、页面变化或输入框不唯一时必须停止并等待用户。

安装、配对、截图授权和人工验收步骤见 [浏览器扩展安装与本地验收](docs/browser-extension-setup.md)；BOSS 单岗位验收见 [BOSS 当前岗位人工验收](docs/boss-current-job-acceptance.md)；跨网站验收清单见 [通用岗位采集器人工验收清单](docs/universal-job-collector-acceptance.md)。

## 插件使用规范

### 基本操作

1. 确认 JobPilot 本地服务和当前模型配置正常。
2. 只打开一个具体的 HTTPS 岗位详情页，职位列表、搜索结果、登录页和验证码页不能作为岗位分析目标。
3. 点击扩展的“授权当前页面”后再点击“分析当前岗位”。
4. 页面刷新、导航、切换标签页或单页应用切换岗位后，必须重新授权。
5. 后端服务重启会清空扩展会话，需要重新生成配对码并配对。
6. 分析完成后检查岗位字段、字段证据、硬性约束和匹配结论。低置信或缺失字段需要人工确认。
7. “复制消息”或“填入当前页面”只用于准备沟通内容，最终发送必须由用户核对并亲自完成。

### 低频与账号安全

- 只对用户主动打开、确实需要评估的单个岗位执行分析。
- 当前任务未完成前不要连续点击分析或重复创建任务。
- 不要批量打开岗位、自动翻页、高频截图或快速重试模型请求。
- 不要用插件绕过登录、验证码、滑块、访问限制或平台风控。
- 招聘网站可能有自己的自动化使用规则；即使技术上可以运行，也应遵守站点条款并控制使用频率。
- 本工具降低不必要的页面访问和自动操作，但不保证账号不会触发平台限制。

### 截图与隐私

- 页面截图默认不发送；只有在“模型设置”中明确开启截图授权后才允许上传。
- 截图前仍会优先读取 JSON-LD 和可见文字，截图只作为结构化证据不足时的视觉兜底。
- 每次分析最多发送一张当前视口截图，可能包含页面上可见的招聘者姓名、头像或导航信息。
- 截图授权绑定当前模型 API 的协议、域名和端口；更换模型接口 origin 后必须重新授权。
- 截图、完整页面文字、原始 JSON-LD 和模型原始响应不写入数据库、磁盘或常规日志。

### 故障处理

- **显示未连接**：确认 `http://127.0.0.1:8000` 正常运行；后端重启后重新配对。
- **一直显示收集中**：先查看任务事件。若停留在 `collect_job_page` 且没有再收到提取请求，关闭并重开侧栏、重新授权当前详情页，不要连续重试。
- **视觉模型不可用**：先检查截图授权是否开启；如果已开启仍然失败，检查当前模型是否支持图片输入。服务在模型明确不支持图片，或视觉返回未通过岗位 JSON 校验时，会自动改用纯文字提取一次；如果仍反复失败，建议切换回 DeepSeek Flash。
- **页面变化或安全校验**：停止分析，由用户手动完成登录或安全校验，再进入具体岗位页重新授权。
- **历史记录显示简历或岗位已删除**：这是保护历史语义的预期行为，不会把旧分析错误关联到后来复用的 ID。
- **扩展更新后仍提示旧错误**：在 `chrome://extensions` 中重新加载 JobPilot 扩展，然后刷新目标岗位页、重新授权并重开侧栏。仅刷新网页不会替换已经运行的旧 Service Worker。
- **岗位页面读取失败或出现 `content_script_error`**：在扩展管理页打开 JobPilot 的“错误”或 Service Worker 开发者工具，确认是否有页面脚本、授权标签页或本地服务通信错误。不要对同一页面连续快速重试。
- **长时间分析后出现 `page_changed`**：页面身份现在使用规范化 URL 和稳定的岗位主标题，不把动态页面标题、次要标题、计时器或推荐内容计入身份。如果仍然出现，确认分析期间没有切换岗位或重新加载页面。

## 多模型与 API 配置

“模型设置”页面支持同时保存多个 OpenAI Chat Completions 兼容配置：

- 每个配置拥有独立的名称、Base URL、模型名称、请求超时和 API Key。
- 可以分别测试每个模型的连接，并选择一个“当前使用”配置。
- 岗位解析、智能匹配、简历定制、PDF 优化和浏览器岗位分析统一使用当前配置。
- 删除当前配置后，系统会自动启用另一个已保存配置；至少保留一个模型配置。
- API Key 不保存在数据库，也不在页面或接口中回显。每个新增配置使用独立的本机环境变量保存密钥。
- 页面截图授权属于单个模型配置，并绑定该配置的 API origin；切换配置后使用该配置自己的授权状态。

推荐做法是先为每个配置使用不同的名称，例如 `DeepSeek Flash`、`Qwen Vision` 和 `GPT-4.1 mini`，保存并测试后再切换为当前模型。

视觉模型处理包含截图和长岗位文本的请求时通常更慢，可把该配置的请求超时设置为 `120–180` 秒；普通文本模型可保持 `60` 秒。

日常使用优先推荐 DeepSeek Flash：它通常更快、成本更低，输出格式也更稳定，适合岗位解析、智能匹配和批量文本任务。建议先测试并设为当前模型；纯文本配置无需开启页面截图授权。

部分支持图片输入的模型（包括 Kimi）能够接收页面截图，但视觉输出的字段格式、证据摘录或 JSON 结构可能不完全稳定。遇到这种情况，服务会自动再发起一次纯文字提取；如果仍失败，应切回 DeepSeek Flash，而不是继续重复提交同一岗位。

Kimi 可选配置：

| 配置项 | 示例值 |
| --- | --- |
| 配置名称 | `Kimi` |
| API Base URL | `https://api.moonshot.cn/v1` |
| 模型名称 | `kimi-k3`（以 Moonshot 账号实际开放的模型名为准） |
| 请求超时 | `120–180` 秒 |
| 页面截图授权 | 使用页面视觉分析时开启 |

保存后先点击“测试当前配置”。连接测试通过后可临时将 Kimi 设为当前模型；日常使用仍建议切回 DeepSeek Flash。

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
- 数据库：SQLite（默认位置 `data/jobpilot.db`），Alembic 管理迁移
- 页面模板：Jinja2
- 前端：原生 HTML、CSS、JavaScript
- 大模型调用：HTTPX，兼容 OpenAI Chat Completions 协议
- 文件解析：pypdf、python-docx
- 浏览器自动化与 PDF：Playwright、本机 Microsoft Edge
- 浏览器助手：Manifest V3、Side Panel API、原生 JavaScript、WebSocket
- PDF 检查：PyMuPDF
- 兼容 PDF 生成：ReportLab
- 测试：pytest、pytest-asyncio、respx、Node.js `node:test`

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
browser_extension/              # Edge/Chromium Manifest V3 浏览器助手
├── adapters/                   # BOSS 与本地模拟页操作适配器
├── shared/                     # 通用采集、协议和侧栏状态
├── tests/                      # 扩展单元测试
└── sidepanel.*                 # 当前岗位分析侧栏
docs/                           # 扩展安装、人工验收和设计记录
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

### 6. 安装浏览器助手

1. 在 Edge 打开 `edge://extensions`，或在 Chrome 打开 `chrome://extensions`。
2. 开启“开发人员模式”。
3. 选择“加载解压缩的扩展”，目录指向项目中的 `browser_extension`。
4. 打开 <http://127.0.0.1:8000/ui/automation> 生成六位配对码，再点击扩展完成连接。

扩展详细安装、页面授权、截图授权和模拟申请验收见 [浏览器扩展安装与本地验收](docs/browser-extension-setup.md)。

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
| `LLM_TIMEOUT_SECONDS` | 初始化模型配置时使用的默认请求超时；每个模型可在设置页覆盖 | `60` |

不要把包含真实密钥的 `.env` 提交到 Git。项目已经通过 `.gitignore` 忽略 `.env`、数据库、虚拟环境和本地 VS Code 配置。

## 主要 API

| 路径 | 方法 | 用途 |
| --- | --- | --- |
| `/api/health` | GET | 健康检查 |
| `/api/config/status` | GET | 查询模型配置状态 |
| `/api/model-config` | GET、PUT | 查询或更新当前启用模型配置；API Key 不回显 |
| `/api/model-configs` | GET、POST | 查询全部模型配置或新增模型配置 |
| `/api/model-configs/{id}` | PUT、DELETE | 编辑或删除指定模型配置 |
| `/api/model-configs/{id}/activate` | POST | 将指定模型设为当前使用 |
| `/api/model-configs/{id}/test` | POST | 测试指定模型的连接 |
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
| `/api/job-matches/{id}` | DELETE | 删除一条历史匹配记录，不删除简历或岗位 |
| `/api/automation-tasks` | GET、POST | 查询任务或创建半自动/全自动任务 |
| `/api/automation-tasks/page` | GET | 分页查询任务，支持 `page`、`page_size` 和 `include_terminal` 参数 |
| `/api/automation-tasks/{id}` | GET | 查询单个任务 |
| `/api/automation-tasks/{id}/events` | GET | 查询任务事件时间线 |
| `/api/automation-tasks/{id}/actions` | POST | 执行 `start`、`continue`、`skip`、`cancel`、`generate_message`、`fill_message` 或 `confirm_job` |
| `/api/automation-preference` | GET、PUT | 查询或保存默认岗位约束和匹配阈值 |
| `/api/answer-profile` | GET | 查询常用回答 |
| `/api/answer-profile/{field_key}` | PUT、DELETE | 保存或删除常用回答 |
| `/api/job-applications` | GET、POST | 查询已确认投递或手动补录投递 |
| `/api/job-applications/{id}` | GET、PATCH、DELETE | 查询、更新跟进状态或删除投递记录 |
| `/api/mock-application/submit` | POST | 接收本地模拟招聘表单 |
| `/api/browser-extension/pairing-code` | POST | 生成一次性六位扩展配对码 |
| `/api/browser-extension/pair` | POST | 使用配对码换取扩展会话令牌 |
| `/api/browser-extension/status` | GET | 查询扩展连接和当前授权页面 |
| `/api/browser-extension/resume-options` | GET | 获取侧栏可选择的简历摘要 |
| `/api/browser-extension/job-extraction` | POST | 接收授权页证据并执行通用岗位提取 |
| `/api/browser-extension/job-page-identity-changed` | POST | 页面身份变化时使旧岗位分析失效 |
| `/api/browser-extension/ws` | WebSocket | 扩展与本机服务之间的版本化任务协议 |

创建自动化任务的请求示例：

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

全自动任务必须提供正整数 `max_submissions`。半自动任务必须提供已关联岗位，或同时提供 HTTPS 地址和采集器；使用 `collector_key: "universal"` 时可以不预先创建岗位，由当前页面提取结果创建或更新岗位。使用 BOSS 适配器时必须打开受支持的 BOSS 具体岗位页，通用页面则只能读取、匹配和复制消息，除非同时存在经过验证的站点操作适配器。

## Browser Worker 开发验证

启动本地服务并创建一个状态为 `running` 的半自动任务后，可以运行：

```powershell
python -m app.workers.browser_worker --task-id 1
```

Worker 会使用本机 Microsoft Edge 打开指定的本地模拟申请页，记录识别到的表单字段，并把任务转入 `waiting_user`。该命令仅用于开发验证，不支持真实招聘网站，也不会自动提交表单。

## 测试

后端测试：

```powershell
python -m pytest -q
```

浏览器扩展测试与 JavaScript 语法检查：

```powershell
node --test browser_extension/tests/*.test.mjs
Get-ChildItem browser_extension -Recurse -Filter *.js |
    ForEach-Object { node --check $_.FullName }
```

测试覆盖模型客户端、多模型配置与独立密钥、模型切换、岗位导入、简历管理、简历文件解析、简历 PDF、匹配分析、匹配快照与删除、自动化任务状态机、事件脱敏、投递记录语义、数据迁移、模拟申请页、Browser Worker、扩展配对与协议、BOSS/模拟页适配器、通用岗位采集、字段确认、当前岗位分析、截图压缩及幂等投递等场景。

## 安全与数据说明

- 大模型配置保存在本机数据库，API Key 保存在本机 `.env`。
- 浏览器扩展、配对、授权状态查询和岗位提取接口只允许本机回环地址访问，并使用短期配对码与有有效期的会话令牌。
- 任务事件不会保存 API Key、登录凭证、Cookie 或完整敏感回答；嵌套字典中的敏感键会统一脱敏。
- AI 简历审核使用脱敏版本，最终 PDF 在本地恢复真实联系方式后生成。
- 自动化任务不会因为页面加载、表单填写或结果不明确而创建投递记录。
- 真实投递成功必须由具备明确成功证据的适配器确认，并使用幂等键避免重复记录。
- 扩展不读取 Cookie、认证令牌、表单值、`localStorage`、`sessionStorage`、请求头或完整 HTML。
- 页面截图仅在结构化岗位证据不足且用户已授权时捕获，一次分析最多一张；授权绑定当前模型 API origin。
- 截图、完整页面文字、原始 JSON-LD 和模型原始响应不会持久化，任务草稿只保存标准化字段、有限证据摘要和用户确认结果。
- 历史分析保存分析当时的简历、岗位标题和公司名称快照；删除历史分析只删除该匹配记录，不影响关联的简历和岗位。

## 修改日志

### 2026-11-05

#### 浏览器岗位助手与通用岗位采集

- 新增 Edge/Chrome 扩展配对、WebSocket 协议、标签页授权和岗位分析侧栏。
- 新增跨网站页面证据采集、`JobPosting` JSON-LD 确定性提取和视觉/文字模型提取。
- 新增字段置信度与证据、人工确认、硬性约束、匹配评分和可编辑首句消息。
- 新增 BOSS 具体岗位页受控填入、页面身份失效检测和成功投递幂等记录。
- 新增截图上传授权绑定模型 API origin，并限制单张截图的内存流转与大小。
- 增加 Kimi/Moonshot OpenAI 兼容配置支持；连接测试、岗位字段提取和匹配分析均已通过实际 BOSS 岗位验证。
- 加强岗位提取 JSON 校验、字段归一化和模型输出兼容性。
- 增加对不支持 `response_format` 的模型接口自动降级重试，并规范 URL 查询参数顺序；前后端统一过滤 BOSS `securityId` 等跟踪参数，避免合法页面误判为地址变化。
- 页面身份改用规范化 URL 和稳定的岗位主标题，忽略动态页面标题、次要标题、计时器和推荐内容，避免 Kimi 长时间分析期间误报 `page_changed`。
- 截图被识别为可选视觉兜底；截图捕获或预处理失败时自动降级为文字提取，不再中断整个岗位读取。
- 视觉模型返回的岗位 JSON 无效时自动改用纯文字重试一次，避免支持图片输入的模型因单次格式异常导致整次分析失败。
- BOSS 岗位页以含唯一岗位 ID 的规范化 URL 作为最终页面校验，通用网站继续使用内容页身份检测。
- Service Worker 重启后自动恢复并校验已授权标签页；扩展更新后刷新目标页并重新授权即可恢复。
- 同一简历的新分析任务发现相同岗位时，会接续并取消旧活动任务，避免命中唯一约束或留下重复等待任务。
- 自动投递中心的任务状态区域改为服务端分页，默认每页 4 条，提供上一页、下一页和总数显示，并与新建任务面板等高对齐。
- 增加历史分析快照、历史记录删除、红色删除按钮和任务事件浮窗。
- 修复投递记录页时间输入框在窄面板中的横向溢出。
- 增加多模型配置管理，支持独立 API Key、逐项连接测试、切换当前模型和安全删除。
- 增加每个模型独立的请求超时设置，视觉模型可设置为 `120–180` 秒。
- 增加配对码复制按钮及剪贴板失败时的兼容回退。
- 修复扩展重连时关闭已失效 WebSocket 引发的异常，稳定保留新的连接状态。
- 兼容模型将缺失可选字段附带说明文字的情况，不再因此拒绝完整岗位结果。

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

- 为岗位、简历、智能匹配和投递表单增加自定义校验。
- 使用 `novalidate` 阻止浏览器原生校验自动聚焦输入框，消除交互按钮触发的闪烁文本光标。
- 将“新建简历”和“选择简历文件”改为不会自动把焦点送入输入框的交互方式。
- 使用 `showPicker()` 调用文件选择器，并保留 `click()` 作为兼容回退。
- 在简历卡片中增加“导出 PDF”入口，支持原始简历和 AI 定制简历。
- 为投递记录补充简历、岗位必选校验和投递地址格式校验。

#### `85833d7` feat: extract DOCX text from embedded text boxes

- 支持提取 Word 文本框中的简历内容，解决内容全部位于文本框时提示“未从 DOCX 中提取到有效文本”的问题。
- 避免 Office 兼容性 `AlternateContent/Fallback` 导致文本重复。
- 增加 DOCX 文本框提取和兼容性重复内容过滤测试。

### 原有版本里程碑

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
