# JobPilot

JobPilot 是一个本地运行的智能求职工作台，用于管理简历和岗位、调用大语言模型完成岗位解析与匹配分析、生成岗位定制简历，并跟踪求职投递进度。

## 项目原有功能

截至提交 `c5c3710`，项目已经具备以下能力：

- 工作台：展示简历、岗位、匹配记录和投递记录数量。
- 简历管理：创建、查询、编辑、删除简历，维护联系方式、技能、教育经历、工作经历和项目经历。
- 简历导入：上传 PDF 或 DOCX 文件，提取文本后调用大模型整理为结构化简历。
- 岗位管理：手动录入岗位，或粘贴招聘文本后由大模型提取岗位名称、公司、地点、薪资、职责和要求。
- 智能匹配：比较指定简历与岗位，输出匹配评分、优势、差距和优化建议。
- AI 定制简历：根据岗位要求生成定制简历预览、优化说明、事实缺口提醒和求职信，并可保存为新简历。
- PDF 导出：根据已保存的简历生成 PDF 下载文件。
- 投递管理：记录简历、岗位、投递状态、渠道、求职信、备注和跟进时间。
- 模型配置：通过环境变量和数据库保存 OpenAI 兼容接口配置。
- API 文档：FastAPI 自动生成 Swagger 和 OpenAPI 文档。

## 技术栈

- Web 框架：FastAPI、Uvicorn
- 数据模型：Pydantic、SQLAlchemy Async
- 数据库：SQLite（默认位置 `data/jobpilot.db`）
- 页面模板：Jinja2
- 前端：原生 HTML、CSS、JavaScript
- 大模型调用：HTTPX，兼容 OpenAI Chat Completions 协议
- 文件解析：pypdf、python-docx
- PDF 生成：ReportLab
- 测试：pytest、pytest-asyncio、respx

## 项目结构

```text
app/
├── api/routes/       # FastAPI API 路由
├── core/             # 环境配置
├── database/         # 数据库模型、会话和初始化
├── repositories/     # 数据访问层
├── schemas/          # Pydantic 请求与响应模型
├── services/         # 大模型、简历解析、匹配和 PDF 服务
├── static/           # CSS 与 JavaScript
├── templates/        # Jinja2 页面
├── web/              # Web 页面路由
└── main.py           # FastAPI 应用入口
migrations/           # Alembic 数据库迁移
tests/                # 自动化测试
```

## 本地启动

1. 创建并激活虚拟环境：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. 安装依赖：

```powershell
python -m pip install -r requirements-dev.txt
```

3. 创建本地配置：

```powershell
Copy-Item .env.example .env
```

4. 编辑 `.env`，填写模型接口地址、API Key 和模型名称。

5. 初始化数据库和默认模型配置：

```powershell
python -c "import asyncio; from app.database.seed import seed_default_model_config; asyncio.run(seed_default_model_config())"
```

6. 启动服务：

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

启动后可访问：

- 工作台：<http://127.0.0.1:8000/ui>
- 简历管理：<http://127.0.0.1:8000/ui/resumes>
- 岗位管理：<http://127.0.0.1:8000/ui/jobs>
- 智能匹配：<http://127.0.0.1:8000/ui/matches>
- 投递记录：<http://127.0.0.1:8000/ui/applications>
- API 文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/health>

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
| `/api/model-config` | GET、PUT | 查询或更新默认模型配置 |
| `/api/llm/test` | POST | 测试模型接口连接 |
| `/api/resumes` | GET、POST | 查询或创建简历 |
| `/api/resumes/{id}` | GET、PATCH、DELETE | 查询、更新或删除简历 |
| `/api/resumes/import-file` | POST | 上传并解析 PDF/DOCX 简历 |
| `/api/resumes/tailor` | POST | 生成岗位定制简历 |
| `/api/resumes/{id}/pdf` | GET | 导出简历 PDF |
| `/api/jobs` | GET、POST | 查询或创建岗位 |
| `/api/jobs/import-text` | POST | 使用模型解析岗位文本 |
| `/api/job-matches` | GET | 查询匹配记录 |
| `/api/job-matches/analyze` | POST | 创建简历与岗位匹配分析 |
| `/api/job-applications` | GET、POST | 查询或创建投递记录 |

## 测试

```powershell
python -m pytest -q
```

测试覆盖模型客户端、岗位导入、简历管理、匹配分析、模型配置、投递管理和 DOCX 文本框解析等场景。

## 修改日志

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
