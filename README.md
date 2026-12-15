# JobPilot

JobPilot 是一个本地运行的智能求职工作台，用于管理简历和岗位、调用大语言模型完成岗位解析与匹配分析、生成岗位定制简历，并通过「智能匹配」页内置的 Edge/Chrome 浏览器插件助手完成单个岗位的实时读取、硬性约束预筛、匹配评分与首句消息准备，在「投递记录」中跟踪已确认提交的申请。

本项目把“浏览器分析过程记录（底层沿用 `application_tasks`）”和“投递记录（`job_applications`）”作为两类独立数据：

- 分析过程记录描述单个岗位在投递发生前的页面读取、字段确认、约束筛选、消息准备和异常处理过程。
- 投递记录只保存已经确认提交成功的申请（手动补录或受支持页面观察到明确发送成功证据后写入），不再用“计划投递”记录表示前置过程。

## 近期新增功能

- **代码去冗余与前端模块化瘦身**：清理了 10 个 0 引用历史遗留文件及前端未接入的 `/ai-pdf` 多轮 AI 排版服务，精简 `requirements.txt`（移除 `reportlab`、`PyMuPDF`、`opentelemetry-api` 与多余传递依赖）；移除 `/ui/matches` 隐藏常用回答区块的后台空转加载与不生效的占位约束项；将简历可视化排版工作台拆分为独立模块 `resume_preview.js`（并修复工作经历编辑器重复绑定问题），统一 `common.js` 中的 `escapeHtml` 与 `renderPagination` 公共工具。
- **简历可视化排版工作台与实时预览**：新增 `layout_settings` 数据库持久化与 `GET /api/resumes/{id}/preview` 实时预览接口，支持三套简历模板（经典专业 / 现代商务 / 极简网格）、自定义主题色与 WCAG 打印对比度检测/一键加深、5:7 证件照自动裁剪与边框切换、模块拖拽与按钮排序。
- **岗位、投递台账与模型设置增强**：岗位删除新增活动自动化任务与进行中投递记录保护（返回 409 提示）；投递记录支持与岗位来源链接双向同步，将“已结束”归并至“已拒绝”视图简化跟进状态；岗位管理与模型设置页补充筛选抽屉、供应商预设与配置复制。
- **业务架构收敛（智能匹配与浏览器插件助手归并）**：移除了名不副实的侧栏「自动投递」一级入口与空壳的「全自动投递」表单，将导航精简为工作台、我的简历、岗位管理、智能匹配、投递记录、模型设置六个页面；原 `/ui/automation` 自动 307 重定向至 `/ui/matches?tab=assistant`。
- **智能匹配双 Tab 与统一历史**：`/ui/matches` 升级为「库内匹配与定制」与「浏览器插件助手」两个 Tab。Tab 1 保留选岗打分、AI 定制简历及全站统一的历史分析（支持按最新时间/匹配分切换排序，每页 5 条），并新增“我已投递，记入台账”快捷按钮自动预填投递表单；Tab 2 集中承载插件连接状态、六位配对码与浏览器分析记录（每页 3 条、事件浮窗及一键清空无用事件）。
- **全局岗位约束独立化与填写须知**：将「岗位约束」抽离为「智能匹配」顶部独立可折叠面板，实时展示已启用约束条数与推荐分数线，并补充完整的填写后果说明（仅对浏览器插件实时分析生效；留空不限制；不符直接跳过大模型打分；页面缺失或推断时先暂停要求人工确认）。浏览器扩展侧栏同步升级为可展开约束摘要，支持一键跳转 `/ui/matches#automation-constraints` 修改规则。
- **浏览器插件视觉统一与交互优化**：Edge/Chrome 扩展弹窗与岗位分析侧栏统一为主站的纸白、暖墨、普鲁士蓝与琥珀视觉系统，补齐 16/32/48/128px 扩展图标；弹窗新增在线状态指示灯、配对码回车提交与已授权后的主次按钮切换；侧栏将匹配评分卡与结果置顶，按语义区分推荐徽章和洞察分块，提供首句消息实时字数统计与复制反馈，并在只读查看时默认折叠识别岗位详情与字段证据，需人工确认时自动展开并提供底部粘性确认条。
- **工程质量基线**：项目统一使用 Python 3.15，CI 增加 Ruff、Pyright 和覆盖率门槛，并通过 Dependabot 跟踪 Python 依赖和 GitHub Actions 更新。
- **运行可靠性**：健康检查会实际执行数据库 `SELECT 1`；LLM 客户端对超时、连接错误、429 和临时 5xx 执行有限指数退避重试。
- **配置与可观测性**：数据库 URL、数据目录、监听地址、端口和重试参数均可通过环境变量配置；运行日志带请求 ID、任务 ID 和协议消息 ID。
- **浏览器自动化模块拆分**：原 `browser_automation.py` 拆分为兼容门面、任务操作、事件处理、目标匹配和填充计划模块，同时消除 Repository → Service 和 API Route → API Route 的反向依赖。
- **界面视觉系统改版**：六个主站页面统一为纸白底、墨黑正文与普鲁士蓝主操作，去掉渐变、发光和重阴影；侧栏改为暖墨分组导航，长表单主操作改为面板底部粘性操作条，并补齐 900px 以下的单行导航。
- **Chromium 浏览器助手**：支持 Edge 和 Chrome，通过六位配对码连接本机 JobPilot，使用侧栏分析用户主动打开的单个岗位页。
- **跨网站岗位读取**：通用采集器优先读取 `JobPosting` JSON-LD 和页面可见文字，不依赖单一招聘网站的 CSS 结构。
- **前程无忧岗位读取**：支持用户授权的 `jobs.51job.com/.../<job-id>.html` 具体岗位页；优先确定性读取页面 JSON-LD（含标题、公司、薪资、地点、经验、学历和职责），JSON-LD 缺失时使用 51job 页面结构兜底。当前仅支持分析、匹配和复制消息，不自动投递。
- **截图视觉兜底**：结构化信息不足时，可向当前模型接口发送一张当前视口截图；该能力需要用户明确授权，并绑定到当前 API origin。
- **Kimi / Moonshot 兼容**：支持通过 OpenAI Chat Completions 兼容接口接入 Moonshot Kimi，但日常岗位读取和匹配优先推荐 DeepSeek Flash；Kimi 适合作为可选配置或视觉能力补充。
- **多模型 API 管理**：设置页可保存多个模型配置，分别维护 Base URL、模型名称、API Key、请求超时和截图授权，并切换当前使用模型。
- **字段证据与确认**：岗位标题、公司、地点、薪资、经验、学历、职责和要求会附带来源与置信度；关键字段缺失或推断时要求用户确认。
- **当前岗位智能筛选**：先执行关键词、城市、薪资、经验、学历、工作类型和公司黑名单等硬性检查，再进行模型辅助匹配，默认推荐阈值为 70 分。
- **首句消息辅助**：通用网站可复制消息；BOSS 具体岗位页可由适配器填入消息输入框，但不会自动点击沟通、申请、提交或发送。
- **幂等投递记录**：只有扩展观察到明确提交成功证据后才创建投递记录，重复成功信号不会生成重复记录。
- **历史分析快照**：匹配记录保存分析当时的简历和岗位名称；原简历或岗位被删除后，历史记录会明确标记为“已删除”，不会错误替换成新记录名称。历史详情旁支持红色“删除”按钮。
- **历史来源分类与回看**：历史分析保存岗位来源平台和 URL 快照，并以标签展示 BOSS直聘、前程无忧、手动录入或其他网站；详情页支持复制岗位链接，岗位删除或来源地址变化后仍保留分析当时的来源。
- **分析记录分页与事件清理**：浏览器分析记录使用服务端分页（每页 3 条），事件通过可关闭浮窗展示（支持关闭按钮、遮罩点击和 `Esc`），并支持一键清理可恢复错误提示及未识别到具体岗位的重试失败记录。
- **简历与岗位列表分页**：我的简历和岗位管理均按每页 2 条展示，列表面板与相邻编辑或导入面板动态等高；智能匹配历史分析按每页 5 条展示。
- **常用回答后台保留**：常用回答的后端 API（`/api/answer-profile`）、数据库表和自动填写逻辑继续保留，已从前端页面移除隐藏区块及后台轮询请求，后续可按需恢复。
- **配对码复制**：生成六位配对码后可直接点击“复制”，并显示复制成功反馈。
- **模型输出容错**：兼容模型在缺失可选字段中附带说明文字、包装 JSON 或使用不同证据类型别名等常见格式。
- **连接与页面身份恢复**：处理扩展 WebSocket 重连竞态，并过滤 BOSS 动态 `securityId`、`_security_check` 参数，避免同一岗位因安全参数变化被误报为 `page_changed`。
- **岗位匹配流程分层**：匹配接口将资源校验、模型调用和结果持久化交给应用服务，API 路由只负责 HTTP 参数、异常映射和响应转换。

## 功能概览

- **工作台**：展示简历、岗位、匹配记录和已确认投递记录数量。
- **我的简历**：维护联系方式、技能、教育经历、工作经历和项目经历；支持上传 PDF/DOCX（含 Word 文本框）调用大模型解析为草稿后确认保存；内置可视化排版工作台（三套模板、主题色对比度检测、5:7 证件照裁剪、模块排序与实时预览），支持导出标准 PDF 和 AI 智能重点版 PDF。
- **岗位管理**：粘贴招聘原文使用大模型提取并保存结构化岗位（后端 API 同时支持手动建岗、编辑、删除与状态筛选）；浏览器插件分析过的岗位也会自动去重入库。
- **智能匹配（核心评估中心）**：
  - 顶部公共「岗位约束」折叠面板：集中配置全局硬性筛选条件与推荐分数线。
  - Tab 1「库内匹配与定制」：比较库内简历与岗位，输出匹配评分、优势、差距和优化建议；统一汇总网页与插件已打分历史记录（带来源网站标签、复制链接与删除）；支持生成岗位定制简历、优化说明、事实缺口提醒与求职信，并支持一键带参跳转「投递记录」补录。
  - Tab 2「浏览器插件助手」：管理 Edge/Chrome 扩展六位配对码、连接状态与授权页面，查看浏览器分析过程记录、事件浮窗并一键清理无用失败记录。
- **Chromium 浏览器助手**：在 Edge 或 Chrome 中连接本地服务，授权当前 HTTPS 岗位详情页，侧栏展示可展开的当前生效约束并支持跳转修改，完成跨站读取、字段证据确认、硬性预筛、匹配打分和首句消息准备（BOSS 页支持受控填入消息框，发送由用户完成）。
- **投递记录**：集中跟踪已确认向企业提交的申请，支持手动补录（支持从智能匹配跳转预填）与受支持页面发送成功自动幂等记账，维护渠道、实际投递时间、岗位链接双向同步、五个跟进状态视图（历史“已结束”归并至“已拒绝”）和下次跟进提醒。
- **模型设置**：保存多个 OpenAI 兼容接口配置，支持常见供应商预设、复制配置、单独测试并切换当前模型；每个模型可独立授权页面截图上传，API Key 仅保存在本机 `.env`。
- **常用回答（后端保留）**：后端保留 `/api/answer-profile` 接口、数据表与自动填写策略，前端页面不再渲染隐藏区块以避免无效请求。
- **模拟申请页**：提供本地招聘表单 `/ui/mock-application`，用于开发验证表单识别与受控填表流程。
- **界面系统**：六个主站页面与浏览器扩展共用一套纸白、墨黑、普鲁士蓝的色板与排版规则，使用 1px 细线、编号和等宽数字建立层级；900px 以下改为单行可滚动导航与 2×2 指标布局。

## 智能匹配与浏览器分析流程

### 两种匹配场景与投递记录边界

| 环节 | 当前能力与职责 |
| --- | --- |
| 库内匹配与定制 | 在「智能匹配 → 库内匹配与定制」中选择已有简历与岗位直接调大模型打分（不受硬性岗位约束拦截），查看全站统一匹配历史，生成岗位定制简历与求职信，并可一键跳转「投递记录」补录。 |
| 浏览器实时匹配 | 在「智能匹配 → 浏览器插件助手」完成扩展配对后，于真实 HTTPS 岗位详情页侧栏发起分析：先做结构化提取与置信度确认，再按「岗位约束」硬性过滤并打分、生成首句消息；通用站支持复制消息，BOSS 详情页支持受控填入输入框，最终发送必须由用户亲自完成。 |
| 投递记录台账 | 仅保存已确认向企业提交成功的申请：包括用户在「投递记录」手动补录（`manual`），或扩展在受支持页面观察到明确发送成功证据后幂等写入（`semi_auto`）。 |

### 全局岗位约束说明

「岗位约束」位于「智能匹配」页面顶部折叠面板，保存为全局默认偏好（`GET/PUT /api/automation-preference`），**当前对浏览器插件实时分析生效，留空表示不限制**：

- **生效范围**：每次插件发起新分析时会锁定当时的规则快照，避免运行中规则漂移；库内手动选岗匹配直接打分不受此约束拦截。
- **不符跳过打分**：目标关键词（仅匹配标题）、排除关键词（仅匹配标题）、城市、薪资区间、经验要求、学历要求、用工类型或公司黑名单中，任一已填条件不满足时，岗位将直接判为「暂不推荐」并跳过大模型打分（侧栏仍允许人工点击“仍然生成”覆盖）。
- **缺失先拦截确认**：已填条件对应的岗位信息若在页面中缺失或属于模型推断，侧栏会暂停分析并要求用户先核对补全，确认后再继续筛选与打分。
- **推荐分数线（默认 70）**：硬性约束全部通过且模型匹配分达到该分数线时，自动生成首句打招呼消息。
- **扩展字段兼容**：底层配置模型仍兼容保留 `remote_preference` 与 `posted_within_days` 字段，前端界面已移除暂未参与硬性过滤的占位输入框。

### 数据边界与状态机

浏览器分析过程记录（底层表 `application_tasks`）与投递记录（`job_applications`）相互独立。分析记录可以在没有投递记录的情况下创建和运行，只有确认提交成功后，才通过投递服务创建记录。

过程记录状态固定为：

```text
draft | ready -> cancelled
ready -> running -> succeeded | failed | cancelled
running -> waiting_user -> running | succeeded | skipped | cancelled
```

投递来源固定为 `manual`、`semi_auto` 和 `full_auto`（底层枚举保留）。跟进状态固定为 `submitted`、`contacting`、`interviewing`、`offered`、`rejected` 和 `closed`。

### 分析记录分页与事件清理

「浏览器插件助手」中的浏览器分析记录使用服务端分页，每页显示 3 条；点击“查看事件”通过浮窗按发生顺序展示脱敏后的事件时间线。

“一键清空无用事件”遵循以下规则：

- 删除“岗位页面读取失败，等待用户重试”和“岗位页面已变化，需要重新分析”等可恢复失败提示。
- 删除没有识别到具体岗位、停留在读取失败或重试状态的记录。
- 已关联具体岗位记录的有效步骤全部保留。
- 已完成、失败、已跳过和已终止记录只保留最后一条有效结果，避免重复过程事件长期堆积。
- 草稿、已就绪和正在运行的记录不会被整体删除。

### 当前限制

- 跨网站通用采集目前只处理用户主动授权并打开的单个 HTTPS 岗位详情页，不支持自动搜索、翻页或批量浏览。
- 页面读取可以跨网站使用，前程无忧具体岗位页可通过通用采集器和 51job 页面兜底读取；但页面填入和提交成功判定仍需要经过验证的站点操作适配器，目前真实站点仅提供 BOSS 具体岗位页适配器。
- 没有操作适配器的网站只提供“复制消息”，不能自动填入或发送。
- 原实验性「全自动投递」表单与 Web 端「新建任务」表单已从主界面移除；底层 `/api/automation-tasks` 接口保留兼容，但系统不执行真实网站无人值守批量投递。
- Browser Worker 仅允许访问本地 `/ui/mock-application`，目前只做表单字段识别，不执行真实投递。
- 系统不破解验证码、不绕过登录或平台风控，也不会在成功结果不明确时创建投递记录。
- 当前不自动抓取企业查看、沟通、面试或录用状态。

## 浏览器助手（Edge / Chrome）

浏览器助手以 Chromium Manifest V3 扩展形式运行，支持 Edge 和 Chrome，后台只连接本机 JobPilot，不依赖云端扩展服务。扩展弹窗与岗位分析侧栏采用与主站一致的纸白、暖墨与普鲁士蓝视觉系统，并配备独立的工具栏图标。

### 使用流程

1. 在「智能匹配 → 浏览器插件助手」生成六位配对码，并在扩展弹窗中完成配对。
2. 用户在浏览器中自行登录招聘网站，主动打开一个具体岗位详情页。
3. 点击扩展的“授权当前页面”，再打开“岗位分析侧栏”。
4. 侧栏顶部可展开查看当前生效的岗位约束（或点击链接直达主站修改），选择一份简历并点击“分析当前岗位”。
5. 检查识别出的岗位字段、字段证据、硬性检查和匹配结论；低置信或约束必需的缺失字段需要确认后重新分析。
6. 通用网站可复制生成的首句消息；BOSS 页面可点击“填入当前页面”。
7. 用户回到招聘网站检查消息并亲自点击发送；只有观察到明确发送成功证据时，JobPilot 才写入一条半自动投递记录。

### 岗位读取策略

- 优先使用唯一且有效的 `JobPosting` JSON-LD 做确定性提取。
- 前程无忧具体岗位页优先读取 `jobs.51job.com` 页面提供的 `JobPosting`，确定性解析标题、公司、薪资、地点、经验、学历和职责。
- 51job JSON-LD 缺失时，使用页面标题、公司、地点、经验、学历、薪资和职位描述结构生成受限兜底证据。
- 51job 的 `s`、`t`、`req` 等动态查询参数会从页面身份计算中移除，避免刷新后误报 `page_changed`。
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

## 大模型客户端

`app/services/llm_client.py` 提供统一的 OpenAI Chat Completions 兼容客户端：

- `generate()` 处理纯文本请求，`generate_with_images()` 支持带图片的多模态请求。
- Base URL 未包含 `/chat/completions` 时会自动补全接口路径。
- 统一校验 API Key 和模型名称，并将超时、连接错误、认证失败、限流和服务端错误转换为可处理的 `LLMClientError`。
- 接口明确不支持 `response_format` 时，会降级为不带结构化输出参数的请求并重试一次。
- 请求超时、连接错误、HTTP 429 和临时 5xx 默认最多尝试 3 次，使用指数退避，并支持服务端 `Retry-After`。
- 认证失败、模型不存在和普通请求参数错误不会重试。
- 客户端本身最多接收两张图片；浏览器岗位截图流程仍限制每次分析最多发送一张当前视口截图。

## 常用回答（后端保留）

“常用回答”当前已从前端页面移除隐藏区域与静态脚本加载，避免访问「智能匹配」页时产生不必要的后台请求；后端 `/api/answer-profile` API、数据库表和自动填写逻辑均完整保留（原前端脚本可在 Git 历史中随时找回）。字段值优先从用户选定的简历中读取，简历没有的信息才使用常用回答；敏感字段仍由用户人工处理。

## 简历预览与 PDF

当前提供三个渲染与导出接口：

| 接口 | 用途 |
| --- | --- |
| `GET /api/resumes/{id}/preview` | 结合已保存或临时传入的模板、主题色、模块顺序和证件照配置，实时返回简历 HTML 预览。 |
| `GET /api/resumes/{id}/pdf` | 使用 HTML/CSS 和本机 Microsoft Edge 生成标准简历 PDF。 |
| `GET /api/resumes/{id}/highlighted-pdf` | 由 AI 选择重点词句，在原始简历内容上生成重点标亮版 PDF。 |

## 技术栈

- Python 3.15
- Web 框架：FastAPI、Uvicorn
- 数据模型：Pydantic、SQLAlchemy Async
- 数据库：SQLite（默认位置 `data/jobpilot.db`），Alembic 管理迁移
- 页面模板：Jinja2
- 前端：原生 HTML、CSS、JavaScript
- 大模型调用：HTTPX，兼容 OpenAI Chat Completions 协议
- 文件解析：pypdf、python-docx
- 浏览器自动化与 PDF：Playwright、本机 Microsoft Edge
- 浏览器助手：Manifest V3、Side Panel API、原生 JavaScript、WebSocket
- 测试：pytest、pytest-asyncio、respx、pytest-cov、Node.js `node:test`
- 静态检查：Ruff、Pyright

## 分层架构

项目采用适合本地单体应用的常规分层架构：

```text
API Route → Application Service → Repository → SQLAlchemy DB
          ↘ Pydantic Schema
```

- `api/routes/`：HTTP 参数、鉴权、异常映射和响应转换。
- `api/dependencies.py`：跨路由共享的 FastAPI 依赖提供者，避免 API 模块之间互相导入。
- `services/`：AI 调用、岗位分析、匹配工作流、浏览器任务和文件处理等应用逻辑。
- `repositories/`：数据库查询与持久化。
- `database/models/`：SQLAlchemy ORM 模型和表结构。
- `schemas/`：API 请求、响应及跨层数据模型。
- `core/`：全局配置、环境变量文件写入和日志上下文。
- `web/`、`templates/`、`static/`：Jinja2 页面和原生前端资源。

当前没有独立的纯 `domain/` 层，部分领域规则仍位于 Service、Schema 或 ORM 模型附近。因此项目符合实用的分层工作流，但不等同于严格依赖倒置的 DDD 或 Clean Architecture。

浏览器自动化服务以 [browser_automation.py](app/services/browser_automation.py) 作为兼容门面，具体职责拆分在 `browser_event_handler.py`、`browser_task_actions.py`、`browser_targeting.py`、`browser_fill_plan.py` 和 `browser_errors.py` 中。

## 项目结构

```text
app/
├── api/
│   ├── dependencies.py         # 跨路由共享依赖
│   └── routes/                 # FastAPI API 路由
├── core/                       # 环境配置、日志上下文和本地环境变量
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
.github/                        # CI 与 Dependabot 配置
```

## 本地启动

### 1. 创建虚拟环境

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

项目版本声明位于 `.python-version`，当前为 Python 3.15。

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
python -m app
```

### 6. 安装浏览器助手

1. 在 Edge 打开 `edge://extensions`，或在 Chrome 打开 `chrome://extensions`。
2. 开启“开发人员模式”。
3. 选择“加载解压缩的扩展”，目录指向项目中的 `browser_extension`。
4. 打开 <http://127.0.0.1:8000/ui/matches?tab=assistant>（智能匹配 → 浏览器插件助手）生成六位配对码，再点击扩展完成连接。

浏览器扩展的服务地址集中配置在 `browser_extension/shared/config.js`。如果修改了 `SERVICE_HOST` 或 `SERVICE_PORT`，同步修改该文件中的 `serviceBaseUrl`，然后重新加载扩展。

扩展详细安装、页面授权、截图授权和模拟申请验收见 [浏览器扩展安装与本地验收](docs/browser-extension-setup.md)。

## 页面入口

| 页面 | 地址 |
| --- | --- |
| 工作台 | <http://127.0.0.1:8000/ui> |
| 我的简历 | <http://127.0.0.1:8000/ui/resumes> |
| 岗位管理 | <http://127.0.0.1:8000/ui/jobs> |
| 智能匹配（含浏览器插件助手与岗位约束） | <http://127.0.0.1:8000/ui/matches> |
| 投递记录 | <http://127.0.0.1:8000/ui/applications> |
| 模型设置 | <http://127.0.0.1:8000/ui/settings> |
| 模拟招聘申请 | <http://127.0.0.1:8000/ui/mock-application> |
| API 文档 | <http://127.0.0.1:8000/docs> |
| 健康检查 | <http://127.0.0.1:8000/api/health>，会检查数据库连接 |

旧地址 `/ui/automation` 会重定向到 `/ui/matches?tab=assistant`，旧地址 `/ui/answer-profile` 会重定向到 `/ui/matches#common-answers`。

## 环境变量

| 变量 | 说明 | 示例 |
| --- | --- | --- |
| `LLM_BASE_URL` | OpenAI 兼容 API 基础地址 | `https://api.openai.com/v1` |
| `LLM_API_KEY` | 模型服务 API Key | `your-api-key-here` |
| `LLM_MODEL` | 使用的模型名称 | `your-model-name` |
| `LLM_TIMEOUT_SECONDS` | 初始化模型配置时使用的默认请求超时；每个模型可在设置页覆盖 | `60` |
| `LLM_RETRY_ATTEMPTS` | 超时、连接错误、429 和临时 5xx 的最大尝试次数 | `3` |
| `LLM_RETRY_BASE_DELAY_SECONDS` | 指数退避基础等待时间 | `0.5` |
| `LLM_RETRY_MAX_DELAY_SECONDS` | 单次重试的最长等待时间 | `4` |
| `DATA_DIRECTORY` | 本地 SQLite 数据目录 | `data` |
| `DATABASE_URL` | 完整数据库 URL；留空时根据数据目录自动生成 SQLite URL | `sqlite+aiosqlite:///...` |
| `SERVICE_HOST` | Uvicorn 监听地址 | `127.0.0.1` |
| `SERVICE_PORT` | Uvicorn 监听端口 | `8000` |
| `SERVICE_BASE_URL` | 浏览器助手使用的本地服务基础地址 | `http://127.0.0.1:8000` |

不要把包含真实密钥的 `.env` 提交到 Git。项目已经通过 `.gitignore` 忽略 `.env`、数据库、虚拟环境和本地 VS Code 配置。

## 主要 API

| 路径 | 方法 | 用途 |
| --- | --- | --- |
| `/api/health` | GET | 健康检查；数据库异常时返回 503 |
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
| `/api/resumes/{id}/preview` | GET | 渲染带排版配置的简历 HTML 实时预览 |
| `/api/resumes/{id}/pdf` | GET | 导出 HTML/CSS 简历 PDF |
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
| `/api/automation-tasks/events/cleanup` | POST | 清理可恢复失败事件和未识别岗位的重试失败任务 |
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

Worker 会使用本机 Microsoft Edge 打开指定的本地模拟申请页，记录识别到的表单字段，并把任务转入 `waiting_user`。该命令仅用于开发验证，不支持真实招聘网站，也不会自动提交表单。真实招聘网站操作由用户主动连接、授权页面的浏览器扩展完成，不使用 Playwright 直接接管账号。

## 测试

后端测试：

```powershell
python -m pytest -q --cov=app --cov-report=term-missing --cov-fail-under=70
```

静态检查：

```powershell
python -m ruff check app tests migrations
python -m pyright
```

浏览器扩展测试与 JavaScript 语法检查：

```powershell
node --test browser_extension/tests/*.test.mjs
Get-ChildItem browser_extension -Recurse -Filter *.js |
    ForEach-Object { node --check $_.FullName }
```

测试覆盖模型客户端、多模型配置与独立密钥、模型切换、岗位导入、简历管理、简历文件解析、简历 PDF、匹配分析、匹配与来源快照、历史来源分类、自动化任务状态机、任务分页、无用事件清理、事件脱敏、投递记录语义、数据迁移、模拟申请页、Browser Worker、扩展配对与协议、BOSS/模拟页适配器、通用岗位采集、51job JSON-LD 与 DOM 兜底、字段确认、当前岗位分析、截图压缩及幂等投递等场景。

当前基线：后端 246 项测试通过，应用代码语句覆盖率 80.34%；浏览器扩展 37 项测试通过。测试覆盖率为 `pytest-cov` 基于 `coverage.py` 生成的语句覆盖率，不包含 JavaScript 覆盖率。

## 持续集成

项目使用 GitHub Actions 执行持续集成。

`.github/workflows/ci.yml` 在以下场景自动运行：

- 推送到 `master` 或 `feature/**` 分支；
- 创建或更新 Pull Request；

CI 包含后端和浏览器扩展两个并行任务：

- 后端任务：使用 Python 3.15 安装 `requirements-dev.txt`，执行依赖一致性检查、Python 编译检查、Ruff、Pyright 和完整 `pytest`；应用代码覆盖率不得低于 70%。
- 浏览器扩展任务：使用 Node.js 内置测试运行器执行扩展测试，并对前端与扩展 JavaScript 执行语法检查。

## 依赖更新

[.github/dependabot.yml](.github/dependabot.yml) 每周一检查：

- `pip` 依赖和 `requirements*.txt`
- GitHub Actions 版本

Python 小版本和补丁更新会合并成一个 Dependabot PR，主版本更新保持独立 PR。Dependabot 配置需要提交到 GitHub 默认分支 `master` 后生效。

## 安全与数据说明

- 大模型配置保存在本机数据库，API Key 保存在本机 `.env`。
- 浏览器扩展、配对、授权状态查询和岗位提取接口只允许本机回环地址访问，并使用短期配对码与有有效期的会话令牌。
- 任务事件不会保存 API Key、登录凭证、Cookie 或完整敏感回答；嵌套字典中的敏感键会统一脱敏。
- 简历排版设置与证件照数据仅保存在本机数据库，不上传至第三方服务。
- 自动化任务不会因为页面加载、表单填写或结果不明确而创建投递记录。
- 真实投递成功必须由具备明确成功证据的适配器确认，并使用幂等键避免重复记录。
- 扩展不读取 Cookie、认证令牌、表单值、`localStorage`、`sessionStorage`、请求头或完整 HTML。
- 页面截图仅在结构化岗位证据不足且用户已授权时捕获，一次分析最多一张；授权绑定当前模型 API origin。
- 截图、完整页面文字、原始 JSON-LD 和模型原始响应不会持久化，任务草稿只保存标准化字段、有限证据摘要和用户确认结果。
- 历史分析保存分析当时的简历、岗位标题、公司名称、来源平台和岗位 URL 快照；删除历史分析只删除该匹配记录，不影响关联的简历和岗位。
- 应用日志包含随机请求 ID、任务 ID 和协议消息 ID，不记录 API Key、Cookie、认证令牌或完整页面内容。

## 修改日志

完整版本演进与历史改动记录见 [CHANGELOG.md](CHANGELOG.md)。
