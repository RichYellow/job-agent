<div align="center">

<img src="browser_extension/icons/icon-128.png" width="76" height="76" alt="JobPilot Logo">

# JobPilot

**本地运行的 AI 智能求职工作台与 Chromium 浏览器助手**

管理简历与岗位、可视化排版导出 PDF、调用大模型进行匹配评估与简历定制，并通过 Edge / Chrome 侧栏辅助完成单岗位读取、硬性约束预筛与投递台账跟踪。

<p align="center"><a href="https://github.com/RichYellow/job-agent/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/RichYellow/job-agent/ci.yml?branch=master&label=CI" height="20" alt="CI"></a> <img src="https://img.shields.io/badge/Python-3.15-3776AB?logo=python&logoColor=white" height="20" alt="Python 3.15"> <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white" height="20" alt="FastAPI"> <img src="https://img.shields.io/badge/Extension-Manifest%20V3-4285F4?logo=googlechrome&logoColor=white" height="20" alt="Manifest V3"> <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" height="20" alt="MIT License"></a></p>

<p>
  <a href="#界面预览">界面预览</a> ·
  <a href="#核心功能">核心功能</a> ·
  <a href="#工作原理">工作原理</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#安全与隐私边界">安全边界</a> ·
  <a href="#文档索引">文档索引</a>
</p>

</div>

---

## 简介

JobPilot 面向个人本地使用，将求职过程中的**简历维护、岗位解析、匹配评估、浏览器实时辅助与投递跟进**整合在同一个本地 Web 工作台中。系统将数据严格划分为两类独立台账：

- **浏览器分析过程记录（`application_tasks`）**：记录单个岗位在投递前的页面读取、字段证据确认、硬性约束预筛、首句消息准备与异常处理。
- **投递记录（`job_applications`）**：仅保存已确认向企业提交成功的申请（手动补录或受支持页面观察到明确发送成功证据后幂等写入）。

---

## 界面预览

> 以下截图均基于隔离环境的虚构示例数据生成。

<table>
  <tr>
    <td width="50%">
      <img src="docs/assets/dashboard.png" alt="求职工作台总览">
      <p align="center"><sub>求职工作台总览</sub></p>
    </td>
    <td width="50%">
      <img src="docs/assets/resume-workbench.png" alt="简历可视化排版工作台">
      <p align="center"><sub>简历可视化排版工作台与 A4 实时预览</sub></p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/assets/smart-match.png" alt="智能匹配分析与历史记录">
      <p align="center"><sub>智能匹配评分、优势差距分析与来源快照</sub></p>
    </td>
    <td width="50%">
      <img src="docs/assets/applications.png" alt="投递记录台账">
      <p align="center"><sub>投递记录台账与跟进状态视图</sub></p>
    </td>
  </tr>
</table>

---

## 核心功能

- **我的简历与可视化排版工作台**：维护多份简历的结构化信息，支持上传 PDF / DOCX（含 Word 文本框）由大模型解析为草稿；内置三套模板（经典专业 / 现代商务 / 极简网格）、主题色与 WCAG 打印对比度检测、5:7 证件照自动裁剪及模块拖拽排序，支持导出标准 PDF 与 AI 智能重点版 PDF。
- **岗位管理**：粘贴招聘原文自动提取结构化岗位，浏览器助手分析过的岗位也会自动去重入库；删除岗位时自动校验关联的活跃任务与进行中投递。
- **智能匹配与全局岗位约束**：
  - **库内匹配与定制**：对库内简历与岗位打分，输出优势、差距、优化建议，生成岗位定制简历与求职信；全站统一汇总匹配历史（带来源平台快照与链接复制），支持一键带参记入投递台账。
  - **全局岗位约束**：顶部可折叠面板配置关键词、排除词、城市、薪资、经验、学历、用工类型、公司黑名单与推荐分数线（默认 70），用于浏览器实时分析前置过滤，不符直接跳过大模型打分，缺失或推断字段先暂停交由人工确认。
- **Chromium 浏览器助手（Edge / Chrome）**：通过六位配对码连接本机服务，在用户主动打开并授权的单个 HTTPS 岗位详情页中运行侧栏分析。优先确定性读取 `JobPosting` JSON-LD（含前程无忧专项兜底），不足时裁剪可见文本或在显式授权下附加单张当前视口截图；通用站点支持复制首句消息，BOSS 具体岗位页支持受控填入消息框，最终发送始终由用户完成。
- **投递记录**：跟踪已确认投递，支持手动补录与受支持页面发送成功后的幂等记账，支持与岗位链接双向同步、按跟进状态筛选与下次跟进提醒。
- **多模型 API 管理**：同时维护多个 OpenAI Chat Completions 兼容配置（内置常见供应商预设），支持单独测试与一键切换；每个配置独立管理超时与截图授权，API Key 仅保存于本机 `.env`。

---

## 工作原理

### 端到端业务流程

```mermaid
flowchart LR
    A["打开单个 HTTPS 岗位页并授权"] --> B["跨站采集：JSON-LD → 可见文本 → 截图兜底"]
    B --> C{"字段置信度 / 必填约束校验"}
    C -- "缺失或推断" --> D["侧栏暂停，人工确认字段"]
    D --> E["硬性岗位约束预筛"]
    C -- "通过" --> E
    E -- "不满足" --> F["判为暂不推荐（跳过打分）"]
    E -- "通过" --> G["大模型匹配评分与首句消息生成"]
    G --> H["复制消息 / BOSS 页受控填入"]
    H --> I["用户核对并亲自发送"]
    I -- "观察到明确发送成功证据" --> J["幂等写入投递记录"]
```

### 技术栈与分层架构

- **后端**：Python 3.15、FastAPI、Uvicorn、Pydantic、SQLAlchemy Async、SQLite + Alembic、HTTPX、Playwright（本机 Edge PDF 渲染）
- **前端与扩展**：Jinja2、原生 HTML / CSS / JavaScript、Chromium Manifest V3（Side Panel API + WebSocket）
- **工程质量**：Ruff、Pyright、pytest（覆盖率门槛 ≥ 70%）、Node.js `node:test`、GitHub Actions CI

```text
Web UI / Browser Extension ──▶ API Route ──▶ Application Service ──▶ Repository ──▶ SQLite
                                   └── Pydantic Schema ──┘
```

完整分层说明与仓库目录树见 [API 参考、架构与开发指南](docs/api-and-development.md)。

---

## 快速开始

### 1. 创建虚拟环境并安装依赖

要求 Python 3.15（版本声明见 `.python-version`）：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

简历 PDF 导出使用本机 Microsoft Edge；如 Playwright 无法自动找到 Edge，可执行：

```powershell
python -m playwright install msedge
```

### 2. 配置本地环境变量

```powershell
Copy-Item .env.example .env
```

编辑 `.env` 填入 OpenAI 兼容接口的 `LLM_BASE_URL`、`LLM_API_KEY` 与 `LLM_MODEL`（也可以启动后在 **「模型设置」** 页配置）。

> 日常文本分析推荐速度快、JSON 输出稳定的纯文本模型（如 DeepSeek Flash，超时 60s）；多模态视觉兜底（如 Kimi 等）可作为独立配置按需切换。详见 [配置指南](docs/configuration.md)。

### 3. 初始化或升级数据库

```powershell
python -m alembic upgrade head
python -c "import asyncio; from app.database.seed import seed_default_model_config; asyncio.run(seed_default_model_config())"
```

> 升级已有数据库前建议先备份 `data/jobpilot.db`。

### 4. 启动本地服务

```powershell
python -m app
```

默认访问地址为 <http://127.0.0.1:8000/ui>。

### 5. 加载浏览器助手（可选）

1. 在 Edge 打开 `edge://extensions`（或 Chrome 打开 `chrome://extensions`），开启 **开发人员模式**。
2. 点击 **加载解压缩的扩展**，选择本仓库中的 `browser_extension` 目录。
3. 打开 <http://127.0.0.1:8000/ui/matches?tab=assistant> 生成六位配对码，在扩展弹窗中完成配对。

### 页面入口速查

| 页面 | 地址 |
| --- | --- |
| 工作台 | <http://127.0.0.1:8000/ui> |
| 我的简历 | <http://127.0.0.1:8000/ui/resumes> |
| 岗位管理 | <http://127.0.0.1:8000/ui/jobs> |
| 智能匹配（含浏览器插件助手与岗位约束） | <http://127.0.0.1:8000/ui/matches> |
| 投递记录 | <http://127.0.0.1:8000/ui/applications> |
| 模型设置 | <http://127.0.0.1:8000/ui/settings> |
| API 文档（Swagger UI） | <http://127.0.0.1:8000/docs> |
| 健康检查（含数据库连接校验） | <http://127.0.0.1:8000/api/health> |

---

## 安全与隐私边界

> [!IMPORTANT]
> 本项目不做无人值守批量海投，不破解验证码，不绕过登录或招聘平台风控；请遵守目标网站使用条款并控制低频手动使用。

- **本机优先**：简历、岗位、排版设置与证件照仅存储在本机 SQLite，API Key 仅存于本机 `.env` 且不回显。
- **最小扩展权限**：扩展仅申请 `activeTab` 等必要权限，仅允许回环地址通信并使用短期配对码与会话令牌；不读取 Cookie、认证令牌、表单值、`localStorage` 或完整 HTML。
- **显式截图授权且不落盘**：默认不发送页面截图；仅在对应模型配置显式开启授权（绑定协议 + 域名 + 端口）且文本信息不足时发送最多 1 张当前视口截图，截图与页面原始文本仅驻留当次请求内存，不写入数据库或日志。
- **人工确认与脱敏日志**：扩展不自动点击“沟通 / 申请 / 发送”；应用日志带请求 ID 与任务 ID，自动脱敏敏感键，不记录密钥与凭证。

---

## 文档索引

| 文档 | 内容说明 |
| --- | --- |
| [浏览器助手使用规范与故障排查](docs/extension-guide.md) | 跨站读取策略、操作规范、事件清理规则、能力边界与 FAQ |
| [配置指南](docs/configuration.md) | 全部环境变量、多模型管理、DeepSeek/Kimi 建议、客户端重试与岗位约束细则 |
| [API 参考、架构与开发指南](docs/api-and-development.md) | 完整 API 端点表、状态机、分层架构、目录结构、Browser Worker 调试与 CI |
| [浏览器扩展安装与本地验收](docs/browser-extension-setup.md) | 扩展安装、配对、页面授权、截图授权与本地模拟验收步骤 |
| [BOSS 当前岗位人工验收](docs/boss-current-job-acceptance.md) | BOSS 直聘具体岗位页单岗分析与受控填表验收清单 |
| [通用岗位采集器人工验收清单](docs/universal-job-collector-acceptance.md) | 跨网站岗位采集、JSON-LD 与视觉兜底验收清单 |
| [修改日志](CHANGELOG.md) | 完整版本演进与历史功能更新记录 |

---

## 开发与测试

```powershell
# 后端单元测试与语句覆盖率（CI 门槛 >= 70%）
python -m pytest -q --cov=app --cov-report=term-missing --cov-fail-under=70

# 代码规范与类型检查
python -m ruff check app tests migrations
python -m pyright

# 浏览器扩展单测与 JS 语法检查
node --test browser_extension/tests/*.test.mjs
Get-ChildItem app/static/js, browser_extension -Recurse -Filter *.js |
    ForEach-Object { node --check $_.FullName }
```

> 参考基线：后端 246 项测试通过（语句覆盖率 80.34%），浏览器扩展 37 项测试通过。

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
