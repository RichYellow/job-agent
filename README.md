# JobPilot

JobPilot 是一个本地运行的 AI 求职辅助应用，统一管理简历、岗位、智能匹配和真实投递记录。当前半自动流程可以读取用户主动授权的 HTTPS 岗位详情页，按指定简历分析匹配度，并在安全边界内复制或填入首句消息；最终发送或申请仍由用户完成。

## 当前能力

- 解析和管理多份简历，包括 PDF、DOCX 和常见文本格式。
- 管理岗位约束，生成岗位与指定简历的匹配分析。
- 通用采集器读取 JSON-LD、有限可见文字，并在用户明确授权后使用单张当前视口截图作为视觉兜底。
- 通用网站提供“复制消息”；具备受验证操作适配器的 BOSS 岗位页可“填入当前页面”。
- “投递记录”只保存真正提交成功的申请，也允许用户补录手动投递。

JobPilot 不绕过登录、验证码、反机器人或平台风控，不读取 Cookie/令牌，不自动点击沟通、申请、提交或发送。截图、完整页面文本和原始模型响应不会持久化。

## 本地启动

```powershell
cd JobPilot
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000/ui/automation`。扩展安装、配对、模型截图授权和验收方法见 [浏览器扩展安装与本地验收](docs/browser-extension-setup.md)。

## 开发与验证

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

## 关键目录

- `app/`：FastAPI 后端、数据库模型、服务、页面和静态资源。
- `browser_extension/`：Edge/Chromium Manifest V3 浏览器助手。
- `migrations/`：Alembic 数据库迁移。
- `tests/`：后端与工作流测试。
- `docs/`：安装、设计、开发计划和人工验收文档。
